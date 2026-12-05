import unittest

from reanthem.blaze.packet import FRAMINGS, MsgType, Packet


class FramingTests(unittest.TestCase):
    def _roundtrip(self, name, payload_size):
        f = FRAMINGS[name]()
        p = Packet(0x0009, 0x0002, MsgType.REPLY, 7, 0, bytes(range(256)) * (payload_size // 256 + 1))
        p.payload = p.payload[:payload_size]
        data = f.build(p)
        # parsing incrementale: nessun pacchetto finche' non e' completo
        self.assertEqual(f.try_parse(data[:-1]), (None, 0))
        out, used = f.try_parse(data + b"\xAA")
        self.assertEqual(used, len(data))
        self.assertEqual((out.component, out.command, out.msg_type, out.msg_id, out.payload),
                         (p.component, p.command, p.msg_type, p.msg_id, p.payload))

    def test_legacy(self):
        self._roundtrip("legacy", 100)

    def test_legacy_extended_length(self):
        self._roundtrip("legacy", 70000)

    def test_fire2(self):
        self._roundtrip("fire2", 100)

    def test_legacy_fields_layout(self):
        f = FRAMINGS["legacy"]()
        p = Packet(0x0001, 0x0028, MsgType.NOTIFICATION, 0xABCDE, 0x12, b"xy", user_index=3)
        data = f.build(p)
        # byte 8: msg_type<<4 | user_index ; byte 9: options<<4 | msg_num bit 16-19
        self.assertEqual(data[8], (2 << 4) | 3)
        self.assertEqual(data[9], 0x0A)
        self.assertEqual(data[10:12], bytes([0xBC, 0xDE]))
        out, _ = f.try_parse(data)
        self.assertEqual((out.msg_id, out.user_index, out.error), (0xABCDE, 3, 0x12))

    def test_legacy_context(self):
        f = FRAMINGS["legacy"]()
        p = Packet(9, 2, payload=b"abc", ext_header=b"\x01\x02\x03\x04")
        out, used = f.try_parse(f.build(p))
        self.assertEqual((out.ext_header, out.payload, used), (b"\x01\x02\x03\x04", b"abc", 12 + 4 + 3))

    def test_fire2_ping_types(self):
        f = FRAMINGS["fire2"]()
        for mt in (MsgType.PING, MsgType.PING_REPLY):
            out, _ = f.try_parse(f.build(Packet(0, 0, mt, 5)))
            self.assertEqual(out.msg_type, mt)

    def test_reply_keeps_id(self):
        req = Packet(1, 0x28, msg_id=42)
        r = req.reply(b"x", error=5)
        self.assertEqual((r.msg_id, r.msg_type, r.error), (42, MsgType.ERROR_REPLY, 5))


if __name__ == "__main__":
    unittest.main()
