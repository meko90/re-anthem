"""Framing dei pacchetti Blaze.

Due generazioni di header, confrontate con implementazioni open source
(vedi docs/RIFERIMENTI.md):

* LEGACY "FireFrame" (12 byte, +2 jumbo, +4/8 contesto) - come in BlazeSDK
  (titoli Frostbite 2/3, es. BF3/BF4). Tutto big-endian:
    0  u16 size            (16 bit bassi della lunghezza payload)
    2  u16 component
    4  u16 command
    6  u16 error_code
    8  u8  [msg_type:4][user_index:4]
    9  u8  [options:4][msg_num bit 16-19]
    10 u16 msg_num bit 0-15
    12 u16 size bit 16-31     solo se options & JUMBO_FRAME
    .. 4/8 byte di contesto   solo se options & HAS_CONTEXT (8 se JUMBO_CONTEXT)

* FIRE2 (16 byte) - come in implementazioni per titoli Blaze SDK 15.x
  (2016+). Verificato dalla community su catture FIFA 17, non su Anthem:
    0  u32 payload_size
    4  u16 metadata_size   (finora sempre 0 nelle catture note)
    6  u16 component
    8  u16 command
    10 u24 msg_num
    13 u8  msg_type << 5
    14 u8  options
    15 u8  reserved
  Il codice di errore NON ha una posizione nota in Fire2.

Anthem (2019, Frostbite) usa con buona probabilita' Fire2, ma va confermato:
`tools/decode_packet.py --framing auto` prova entrambi.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field
from enum import IntEnum


class MsgType(IntEnum):
    REQUEST = 0          # "MESSAGE" nella nomenclatura Blaze
    REPLY = 1
    NOTIFICATION = 2
    ERROR_REPLY = 3
    PING = 4             # solo Fire2
    PING_REPLY = 5       # solo Fire2


@dataclass
class Packet:
    component: int
    command: int
    msg_type: MsgType = MsgType.REQUEST
    msg_id: int = 0
    error: int = 0
    payload: bytes = b""
    ext_header: bytes = field(default=b"", repr=False)   # metadata Fire2 / contesto legacy
    user_index: int = 0
    options: int = 0

    def reply(self, payload: bytes = b"", error: int = 0) -> "Packet":
        return Packet(
            component=self.component,
            command=self.command,
            msg_type=MsgType.ERROR_REPLY if error else MsgType.REPLY,
            msg_id=self.msg_id,
            error=error,
            payload=payload,
            user_index=self.user_index,
        )

    def ping_reply(self) -> "Packet":
        return Packet(self.component, self.command, MsgType.PING_REPLY, self.msg_id)


class Framing:
    """Interfaccia: estrae pacchetti completi da un buffer e li serializza."""
    name = "base"

    def try_parse(self, buf: bytes) -> tuple[Packet | None, int]:
        """Restituisce (pacchetto, byte consumati) o (None, 0) se servono altri dati."""
        raise NotImplementedError

    def build(self, p: Packet) -> bytes:
        raise NotImplementedError


class LegacyFraming(Framing):
    name = "legacy"
    HEADER = struct.Struct(">HHHHBBH")
    JUMBO_FRAME = 0x1
    HAS_CONTEXT = 0x2
    IMMEDIATE = 0x4
    JUMBO_CONTEXT = 0x8

    def try_parse(self, buf):
        if len(buf) < 12:
            return None, 0
        size, comp, cmd, err, b8, b9, num_lo = self.HEADER.unpack_from(buf)
        msg_type, user_index = b8 >> 4, b8 & 0xF
        options = b9 >> 4
        msg_num = ((b9 & 0xF) << 16) | num_lo
        hdr = 12
        if options & self.JUMBO_FRAME:
            if len(buf) < 14:
                return None, 0
            size |= struct.unpack_from(">H", buf, 12)[0] << 16
            hdr = 14
        ctx_len = 0
        if options & self.HAS_CONTEXT:
            ctx_len = 8 if options & self.JUMBO_CONTEXT else 4
        total = hdr + ctx_len + size
        if len(buf) < total:
            return None, 0
        try:
            mt = MsgType(msg_type)
        except ValueError:
            raise ValueError(f"msg_type legacy sconosciuto: {msg_type}") from None
        p = Packet(comp, cmd, mt, msg_num, err, bytes(buf[hdr + ctx_len:total]),
                   bytes(buf[hdr:hdr + ctx_len]), user_index, options)
        return p, total

    def build(self, p):
        n = len(p.payload)
        options = p.options & ~(self.JUMBO_FRAME | self.HAS_CONTEXT | self.JUMBO_CONTEXT)
        if n > 0xFFFF:
            options |= self.JUMBO_FRAME
        if p.ext_header:
            if len(p.ext_header) not in (4, 8):
                raise ValueError("il contesto legacy deve essere di 4 o 8 byte")
            options |= self.HAS_CONTEXT | (self.JUMBO_CONTEXT if len(p.ext_header) == 8 else 0)
        msg_num = p.msg_id & 0xFFFFF
        out = self.HEADER.pack(n & 0xFFFF, p.component, p.command, p.error & 0xFFFF,
                               ((int(p.msg_type) & 0xF) << 4) | (p.user_index & 0xF),
                               ((options & 0xF) << 4) | (msg_num >> 16), msg_num & 0xFFFF)
        if options & self.JUMBO_FRAME:
            out += struct.pack(">H", n >> 16)
        return out + p.ext_header + p.payload


class Fire2Framing(Framing):
    name = "fire2"
    HEADER = struct.Struct(">IHHH")  # + 3 byte msg_num + type/options/reserved

    def try_parse(self, buf):
        if len(buf) < 16:
            return None, 0
        length, meta_len, comp, cmd = self.HEADER.unpack_from(buf)
        msg_num = int.from_bytes(buf[10:13], "big")
        msg_type = buf[13] >> 5
        total = 16 + meta_len + length
        if len(buf) < total:
            return None, 0
        try:
            mt = MsgType(msg_type)
        except ValueError:
            raise ValueError(f"msg_type fire2 sconosciuto: {msg_type}") from None
        p = Packet(comp, cmd, mt, msg_num, 0, bytes(buf[16 + meta_len:total]),
                   bytes(buf[16:16 + meta_len]), 0, buf[14])
        return p, total

    def build(self, p):
        head = self.HEADER.pack(len(p.payload), len(p.ext_header), p.component, p.command)
        head += (p.msg_id & 0xFFFFFF).to_bytes(3, "big")
        head += bytes([(int(p.msg_type) & 0x7) << 5, p.options & 0xFF, 0])
        return head + p.ext_header + p.payload


FRAMINGS: dict[str, type[Framing]] = {"legacy": LegacyFraming, "fire2": Fire2Framing}


def get_framing(name: str) -> Framing:
    try:
        return FRAMINGS[name]()
    except KeyError:
        raise ValueError(f"framing sconosciuto: {name} (validi: {', '.join(FRAMINGS)})") from None
