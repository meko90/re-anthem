"""Codec TDF (Tag Data Format) di Blaze.

TDF e' il formato binario con cui i client Blaze/Frostbite serializzano
richieste e risposte. Ogni campo e':  TAG (3 byte) + TIPO (1 byte) + VALORE.

- TAG: 4 caratteri ASCII maiuscoli, ognuno ridotto a 6 bit (c - 0x20) e
  impacchettati in 24 bit big-endian.
- Interi: varint "Blaze": primo byte = [cont][segno][6 bit], poi [cont][7 bit].

La numerazione dei tipi segue quella documentata dagli emulatori della
community per i titoli Frostbite. VA VERIFICATA sulle catture di Anthem:
se un tipo non torna, correggi `TdfType` e i test.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Any


class TdfType(IntEnum):
    INT = 0x0
    STRING = 0x1
    BLOB = 0x2
    STRUCT = 0x3
    LIST = 0x4
    MAP = 0x5
    UNION = 0x6
    # 0x7: "varint list" in alcune implementazioni, "VARIABLE" (tipo dinamico)
    # in BlazeSDK. Qui e' trattato come lista di varint: DA VERIFICARE su Anthem.
    INT_LIST = 0x7
    OBJECT_TYPE = 0x8   # 2 varint (component, type) - nei vecchi titoli "pair"
    OBJECT_ID = 0x9     # 3 varint - nei vecchi titoli "triple"
    FLOAT = 0xA
    TIME_VALUE = 0xB    # varint (microsecondi) - non usato da Anthem
    GENERIC = 0xC       # usato da Anthem (confermato); layout interno non ancora noto


UNION_UNSET = 0x7F


class TdfError(ValueError):
    pass


# --------------------------------------------------------------------------- #
# Valori tipizzati
# --------------------------------------------------------------------------- #
@dataclass
class TdfList:
    elem_type: TdfType
    items: list = field(default_factory=list)


@dataclass
class TdfMap:
    key_type: TdfType
    value_type: TdfType
    items: dict = field(default_factory=dict)


@dataclass
class TdfUnion:
    member: int = UNION_UNSET
    tag: str | None = None
    value_type: TdfType | None = None
    value: Any = None


@dataclass
class TdfStruct:
    """Struttura ordinata: tag -> (tipo, valore)."""
    fields: dict[str, tuple[TdfType, Any]] = field(default_factory=dict)

    # helper fluenti per costruire risposte in modo leggibile
    def int(self, tag: str, v: int) -> "TdfStruct":
        self.fields[tag] = (TdfType.INT, int(v)); return self

    def str(self, tag: str, v: str) -> "TdfStruct":
        self.fields[tag] = (TdfType.STRING, v); return self

    def blob(self, tag: str, v: bytes) -> "TdfStruct":
        self.fields[tag] = (TdfType.BLOB, bytes(v)); return self

    def struct(self, tag: str, v: "TdfStruct") -> "TdfStruct":
        self.fields[tag] = (TdfType.STRUCT, v); return self

    def list(self, tag: str, v: TdfList) -> "TdfStruct":
        self.fields[tag] = (TdfType.LIST, v); return self

    def map(self, tag: str, v: TdfMap) -> "TdfStruct":
        self.fields[tag] = (TdfType.MAP, v); return self

    def union(self, tag: str, v: TdfUnion) -> "TdfStruct":
        self.fields[tag] = (TdfType.UNION, v); return self

    def int_list(self, tag: str, v: list[int]) -> "TdfStruct":
        self.fields[tag] = (TdfType.INT_LIST, list(v)); return self

    def float(self, tag: str, v: float) -> "TdfStruct":
        self.fields[tag] = (TdfType.FLOAT, float(v)); return self

    def get(self, tag: str, default: Any = None) -> Any:
        f = self.fields.get(tag)
        return default if f is None else f[1]

    def to_python(self) -> dict:
        return {k: _to_py(t, v) for k, (t, v) in self.fields.items()}


def _to_py(t: TdfType, v: Any) -> Any:
    if isinstance(v, TdfStruct):
        return v.to_python()
    if isinstance(v, TdfList):
        return [_to_py(v.elem_type, x) for x in v.items]
    if isinstance(v, TdfMap):
        return {str(_to_py(v.key_type, k)): _to_py(v.value_type, x) for k, x in v.items.items()}
    if isinstance(v, TdfUnion):
        if v.member == UNION_UNSET:
            return None
        return {"member": v.member, v.tag: _to_py(v.value_type, v.value)}
    if isinstance(v, bytes):
        return v.hex()
    if isinstance(v, tuple):
        return list(v)
    return v


# --------------------------------------------------------------------------- #
# Primitive
# --------------------------------------------------------------------------- #
def encode_tag(tag: str) -> bytes:
    tag = tag.upper().ljust(4)[:4]
    n = 0
    for ch in tag:
        c = ord(ch)
        if c < 0x20 or c > 0x5F:
            raise TdfError(f"carattere non valido nel tag: {tag!r}")
        n = (n << 6) | ((c - 0x20) & 0x3F)
    return n.to_bytes(3, "big")


def decode_tag(data: bytes) -> str:
    n = int.from_bytes(data[:3], "big")
    chars = []
    for shift in (18, 12, 6, 0):
        v = (n >> shift) & 0x3F
        if v:
            chars.append(chr(v + 0x20))
    return "".join(chars)


def encode_varint(value: int) -> bytes:
    neg = value < 0
    value = -value if neg else value
    first = value & 0x3F
    if neg:
        first |= 0x40
    value >>= 6
    out = bytearray()
    if value:
        first |= 0x80
    out.append(first)
    while value:
        b = value & 0x7F
        value >>= 7
        if value:
            b |= 0x80
        out.append(b)
    return bytes(out)


class _Reader:
    def __init__(self, data: bytes, pos: int = 0):
        self.data = data
        self.pos = pos

    def eof(self) -> bool:
        return self.pos >= len(self.data)

    def byte(self) -> int:
        if self.pos >= len(self.data):
            raise TdfError("fine dati inattesa")
        b = self.data[self.pos]
        self.pos += 1
        return b

    def take(self, n: int) -> bytes:
        if self.pos + n > len(self.data):
            raise TdfError("fine dati inattesa")
        b = self.data[self.pos:self.pos + n]
        self.pos += n
        return b

    def varint(self) -> int:
        b = self.byte()
        neg = bool(b & 0x40)
        value = b & 0x3F
        shift = 6
        while b & 0x80:
            b = self.byte()
            value |= (b & 0x7F) << shift
            shift += 7
        return -value if neg else value


# --------------------------------------------------------------------------- #
# Encoder
# --------------------------------------------------------------------------- #
def _enc_value(t: TdfType, v: Any, out: bytearray) -> None:
    if t in (TdfType.INT, TdfType.TIME_VALUE):
        out += encode_varint(int(v))
    elif t == TdfType.STRING:
        raw = v.encode("utf-8") + b"\x00"
        out += encode_varint(len(raw)) + raw
    elif t == TdfType.BLOB:
        out += encode_varint(len(v)) + bytes(v)
    elif t == TdfType.STRUCT:
        _enc_struct_body(v, out)
        out.append(0x00)
    elif t == TdfType.LIST:
        out.append(int(v.elem_type))
        out += encode_varint(len(v.items))
        for item in v.items:
            _enc_value(v.elem_type, item, out)
    elif t == TdfType.MAP:
        out.append(int(v.key_type))
        out.append(int(v.value_type))
        out += encode_varint(len(v.items))
        for k, item in v.items.items():
            _enc_value(v.key_type, k, out)
            _enc_value(v.value_type, item, out)
    elif t == TdfType.UNION:
        out.append(v.member & 0xFF)
        if v.member != UNION_UNSET:
            out += encode_tag(v.tag)
            out.append(int(v.value_type))
            _enc_value(v.value_type, v.value, out)
    elif t == TdfType.INT_LIST:
        out += encode_varint(len(v))
        for x in v:
            out += encode_varint(int(x))
    elif t == TdfType.OBJECT_TYPE:
        a, b = v
        out += encode_varint(a) + encode_varint(b)
    elif t == TdfType.OBJECT_ID:
        a, b, c = v
        out += encode_varint(a) + encode_varint(b) + encode_varint(c)
    elif t == TdfType.FLOAT:
        out += struct.pack(">f", v)
    else:
        raise TdfError(f"tipo non supportato: {t}")


def _enc_struct_body(s: TdfStruct, out: bytearray) -> None:
    for tag, (t, v) in s.fields.items():
        out += encode_tag(tag)
        out.append(int(t))
        _enc_value(t, v, out)


def encode(s: TdfStruct) -> bytes:
    """Codifica il payload di un pacchetto (struct radice senza terminatore)."""
    out = bytearray()
    _enc_struct_body(s, out)
    return bytes(out)


# --------------------------------------------------------------------------- #
# Decoder
# --------------------------------------------------------------------------- #
def _dec_value(t: int, r: _Reader) -> Any:
    try:
        t = TdfType(t)
    except ValueError:
        raise TdfError(f"tipo TDF sconosciuto 0x{t:02X} a offset {r.pos - 1}") from None
    if t in (TdfType.INT, TdfType.TIME_VALUE):
        return r.varint()
    if t == TdfType.GENERIC:
        raise TdfError(f"tipo Generic (0xC) a offset {r.pos - 1}: formato da ricavare dalle catture")
    if t == TdfType.STRING:
        n = r.varint()
        raw = r.take(n)
        return raw.rstrip(b"\x00").decode("utf-8", errors="replace")
    if t == TdfType.BLOB:
        return r.take(r.varint())
    if t == TdfType.STRUCT:
        return _dec_struct(r, terminated=True)
    if t == TdfType.LIST:
        et = TdfType(r.byte())
        n = r.varint()
        return TdfList(et, [_dec_value(et, r) for _ in range(n)])
    if t == TdfType.MAP:
        kt, vt = TdfType(r.byte()), TdfType(r.byte())
        n = r.varint()
        items = {}
        for _ in range(n):
            k = _dec_value(kt, r)
            items[k if not isinstance(k, (TdfStruct, list)) else repr(k)] = _dec_value(vt, r)
        return TdfMap(kt, vt, items)
    if t == TdfType.UNION:
        member = r.byte()
        if member == UNION_UNSET:
            return TdfUnion()
        tag = decode_tag(r.take(3))
        vt = TdfType(r.byte())
        return TdfUnion(member, tag, vt, _dec_value(vt, r))
    if t == TdfType.INT_LIST:
        return [r.varint() for _ in range(r.varint())]
    if t == TdfType.OBJECT_TYPE:
        return (r.varint(), r.varint())
    if t == TdfType.OBJECT_ID:
        return (r.varint(), r.varint(), r.varint())
    if t == TdfType.FLOAT:
        return struct.unpack(">f", r.take(4))[0]
    raise TdfError(f"tipo non gestito: {t}")


def _dec_struct(r: _Reader, terminated: bool) -> TdfStruct:
    s = TdfStruct()
    while not r.eof():
        if terminated and r.data[r.pos] == 0x00:
            r.pos += 1
            return s
        tag = decode_tag(r.take(3))
        t = r.byte()
        s.fields[tag] = (TdfType(t) if t in TdfType._value2member_map_ else t, _dec_value(t, r))
    if terminated:
        raise TdfError("struct non terminata")
    return s


def decode(data: bytes) -> TdfStruct:
    """Decodifica il payload di un pacchetto (struct radice)."""
    return _dec_struct(_Reader(data), terminated=False)
