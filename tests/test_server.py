"""Test end-to-end: redirector HTTPS/XML (qui in chiaro) + Blaze Fire2."""
import asyncio
import re
import tempfile
import unittest
import urllib.request

from reanthem.__main__ import Services
from reanthem.blaze import tdf
from reanthem.blaze.components import Component
from reanthem.blaze.packet import MsgType, Packet, get_framing
from reanthem.blaze_server import BlazeServer
from reanthem.capture import CaptureLog
from reanthem.config import Config
from reanthem.db import Database
from reanthem.http_server import HttpServer
from reanthem.redirector import make_app as redirector_app


class EndToEnd(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = Config(public_host="127.0.0.1", framing="fire2")
        self.services = Services(self.cfg, Database(":memory:"), CaptureLog(self.tmp.name))
        self.blaze = BlazeServer("blaze", self.services, "127.0.0.1", 0, "fire2")
        await self.blaze.start()
        self.cfg.blaze_port = self.blaze._server.sockets[0].getsockname()[1]
        self.redirector = HttpServer(self.services, "127.0.0.1", 0, app=redirector_app(self.services),
                                     name="redirector")
        self.redirector.start()

    async def asyncTearDown(self):
        self.redirector.stop()
        await self.blaze.stop()
        self.tmp.cleanup()

    async def _calls(self, *requests):
        """Invia piu' richieste sulla STESSA connessione (come il client)."""
        f = get_framing("fire2")
        r, w = await asyncio.open_connection("127.0.0.1", self.cfg.blaze_port)
        replies = []
        self.events = []           # sequenza completa: ("reply"|"notif", comp, cmd)
        self.notifications = []
        buf = b""
        try:
            for mid, (comp, cmd, body) in enumerate(requests, 1):
                w.write(f.build(Packet(comp, cmd, msg_id=mid, payload=tdf.encode(body))))
                await w.drain()
                got_reply = False
                while not got_reply:
                    pkt, used = f.try_parse(buf)
                    if not pkt:
                        try:
                            chunk = await asyncio.wait_for(r.read(65536), 0.3 if got_reply else 5)
                        except asyncio.TimeoutError:
                            break
                        buf += chunk
                        continue
                    buf = buf[used:]
                    if pkt.msg_type == MsgType.NOTIFICATION:
                        self.notifications.append(pkt)
                        self.events.append(("notif", pkt.component, pkt.command))
                    else:
                        replies.append(pkt)
                        self.events.append(("reply", pkt.component, pkt.command))
                        got_reply = True
            # raccoglie le notifiche inviate dopo l'ultima risposta
            while True:
                pkt, used = f.try_parse(buf)
                if pkt:
                    buf = buf[used:]
                    self.notifications.append(pkt)
                    self.events.append(("notif", pkt.component, pkt.command))
                    continue
                try:
                    chunk = await asyncio.wait_for(r.read(65536), 0.3)
                except asyncio.TimeoutError:
                    break
                if not chunk:
                    break
                buf += chunk
        finally:
            w.close()
            await w.wait_closed()
        return replies

    def _redirect(self, path="/redirector/getServerInstance", method="POST"):
        body = b"<serverinstancerequest><name>anthem-1-pc</name><clientversion>1.7.0</clientversion></serverinstancerequest>"
        req = urllib.request.Request(f"http://127.0.0.1:{self.redirector.port}{path}", data=body, method=method)
        with urllib.request.urlopen(req) as resp:
            return resp.status, resp.headers.get("Content-Type"), resp.read().decode()

    async def test_redirector_xml_points_to_blaze(self):
        status, ctype, xml = await asyncio.to_thread(self._redirect)
        self.assertEqual((status, ctype), (200, "application/xml"))
        self.assertIn("<serverinstanceinfo>", xml)
        self.assertEqual(re.search(r"<port>(\d+)</port>", xml).group(1), str(self.cfg.blaze_port))
        self.assertIn("<hostname>127.0.0.1</hostname>", xml)
        self.assertIn(f"<ip>{0x7F000001}</ip>", xml)
        self.assertIn("<secure>0</secure>", xml)

    async def test_redirector_advertises_cert_hostname_with_tls(self):
        from reanthem.redirector import render_server_instance
        self.cfg.tls_cert = "finto.crt"
        _, _, xml = await asyncio.to_thread(self._redirect)
        self.cfg.tls_cert = ""
        self.assertIn("<hostname>spring18.gosredirector.ea.com</hostname>", xml)
        self.assertIn(f"<ip>{0x7F000001}</ip>", xml)       # IP reale, non quello EA
        self.assertIn("<secure>1</secure>", xml)
        self.assertIn("<ip>167772161</ip>", render_server_instance("x", "10.0.0.1", 1, False))

    async def test_redirector_other_paths_404(self):
        with self.assertRaises(urllib.error.HTTPError) as cm:
            await asyncio.to_thread(self._redirect, "/altro")
        self.assertEqual(cm.exception.code, 404)

    async def test_login_flow(self):
        pre, login, ents, token = await self._calls(
            (Component.UTIL, 0x07, tdf.TdfStruct()),
            (Component.AUTHENTICATION, 0x0A, tdf.TdfStruct().str("AUTH", "token-di-prova")),
            (Component.AUTHENTICATION, 0x1D, tdf.TdfStruct()),
            (Component.AUTHENTICATION, 0x46, tdf.TdfStruct()),
        )
        p = tdf.decode(pre.payload)
        self.assertEqual(p.get("SVER"), "Blaze 15.1.1.7.5")
        self.assertIn(Component.AUTHENTICATION, p.get("CIDS"))
        self.assertIn("nucleusConnectTrusted", p.get("CONF").get("CONF").items)

        sess = tdf.decode(login.payload).get("SESS")
        pid = sess.get("UID")
        self.assertEqual(sess.get("PDTL").get("PID"), pid)
        self.assertEqual(sess.get("PDTL").get("PLAT"), 4)
        self.assertTrue(sess.get("PDTL").get("DSNM").startswith("Freelancer"))
        # profilo iniziale creato al primo login
        self.assertEqual(self.services.profiles.javelins(pid)[0]["kind"], "ranger")
        self.assertEqual(self.services.last_login_by_ip["127.0.0.1"], pid)

        nlst = tdf.decode(ents.payload).get("NLST").items
        self.assertEqual({e.get("GNAM") for e in nlst}, {"Anthem1PC", "Anthem1GEN"})
        self.assertTrue(tdf.decode(token.payload).get("ATOK"))

    async def test_session_notifications_order(self):
        US = Component.USER_SESSIONS
        await self._calls(
            (Component.AUTHENTICATION, 0x0A, tdf.TdfStruct().str("AUTH", "ordine")),
            (Component.UTIL, 0x08, tdf.TdfStruct()),
            (US, 0x14, tdf.TdfStruct()),
        )
        self.assertEqual(self.events, [
            ("notif", US, 0x08), ("reply", Component.AUTHENTICATION, 0x0A),   # flag hardware prima del login
            ("notif", US, 0x05), ("reply", Component.UTIL, 0x08),             # attributo prima di postAuth
            ("notif", US, 0x02),                                               # dati estesi dopo postAuth
            ("reply", US, 0x14), ("notif", US, 0x01),                          # chiave di sessione dopo
        ])
        self.assertTrue(all(n.msg_id == 0 for n in self.notifications))
        hw = tdf.decode(self.notifications[0].payload)
        self.assertEqual(hw.get("PLAT"), 4)
        self.assertEqual(hw.get("CGID")[0], US)
        ext = tdf.decode(self.notifications[2].payload).get("DATA")
        self.assertEqual(ext.get("ULST")[0], US)
        self.assertTrue(ext.get("USER").get("NAME").startswith("Freelancer"))

    async def test_same_token_same_account(self):
        (a,) = await self._calls((Component.AUTHENTICATION, 0x0A, tdf.TdfStruct().str("AUTH", "abc")))
        (b,) = await self._calls((Component.AUTHENTICATION, 0x0A, tdf.TdfStruct().str("AUTH", "abc")))
        self.assertEqual(tdf.decode(a.payload).get("SESS").get("UID"), tdf.decode(b.payload).get("SESS").get("UID"))

    async def test_fetch_client_config_service_urls(self):
        (r,) = await self._calls((Component.UTIL, 0x01, tdf.TdfStruct().str("CFID", "AnthemMainConfig")))
        conf = tdf.decode(r.payload).get("CONF").items
        self.assertEqual(conf["bigs_default_url"], self.cfg.bigs_url)
        self.assertEqual(conf["nucleus_url"], f"{self.cfg.bigs_url}/nucleus")

    async def test_acks_and_ping(self):
        ping, ack, unknown = await self._calls(
            (Component.UTIL, 0x02, tdf.TdfStruct()),
            (Component.USER_SESSIONS, 0x14, tdf.TdfStruct()),
            (0x1234, 0x5678, tdf.TdfStruct()),
        )
        self.assertGreater(tdf.decode(ping.payload).get("TIME"), 1_700_000_000)
        self.assertEqual((ack.msg_type, ack.payload), (MsgType.REPLY, b""))
        self.assertEqual((unknown.payload, unknown.error), (b"", 0))
        self.assertIn("0x1234", self.services.capture.path.read_text(encoding="utf-8"))

    async def test_fire2_ping_frame(self):
        f = get_framing("fire2")
        r, w = await asyncio.open_connection("127.0.0.1", self.cfg.blaze_port)
        w.write(f.build(Packet(0, 0, MsgType.PING, 77)))
        await w.drain()
        data = await asyncio.wait_for(r.read(64), 5)
        w.close()
        await w.wait_closed()
        pkt, _ = f.try_parse(data)
        self.assertEqual((pkt.msg_type, pkt.msg_id), (MsgType.PING_REPLY, 77))


if __name__ == "__main__":
    unittest.main()
