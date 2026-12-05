"""Decodifica un dump esadecimale di traffico Blaze.

Esempi:
  python tools/decode_packet.py 000c0009000200000000000186...
  python tools/decode_packet.py --file dump.hex --framing auto
  python tools/decode_packet.py --payload-only 9e9d6d0000   (solo TDF, senza header)

Con --framing auto prova tutti i framing e mostra quale produce TDF valido:
e' il modo piu' rapido per capire quale header usa Anthem.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from reanthem.blaze import tdf  # noqa: E402
from reanthem.blaze.components import describe  # noqa: E402
from reanthem.blaze.packet import FRAMINGS  # noqa: E402


def parse_hex(text: str) -> bytes:
    return bytes.fromhex(re.sub(r"[^0-9a-fA-F]", "", text))


def decode_stream(data: bytes, framing_name: str) -> list[dict]:
    framing = FRAMINGS[framing_name]()
    out, pos = [], 0
    while pos < len(data):
        pkt, used = framing.try_parse(data[pos:])
        if pkt is None:
            out.append({"incomplete_tail": data[pos:].hex()})
            break
        try:
            body = tdf.decode(pkt.payload).to_python()
        except Exception as e:
            body = {"decode_error": str(e), "hex": pkt.payload.hex()}
        out.append({"cmd": describe(pkt.component, pkt.command), "type": pkt.msg_type.name,
                    "id": pkt.msg_id, "error": pkt.error, "body": body})
        pos += used
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("hex", nargs="?")
    ap.add_argument("--file")
    ap.add_argument("--framing", default="auto", choices=["auto", *FRAMINGS])
    ap.add_argument("--payload-only", action="store_true")
    a = ap.parse_args()

    text = Path(a.file).read_text() if a.file else (a.hex or sys.stdin.read())
    data = parse_hex(text)

    if a.payload_only:
        print(json.dumps(tdf.decode(data).to_python(), indent=2, ensure_ascii=False))
        return

    names = list(FRAMINGS) if a.framing == "auto" else [a.framing]
    for name in names:
        try:
            result = decode_stream(data, name)
            ok = all("decode_error" not in str(r.get("body", "")) for r in result)
        except Exception as e:
            result, ok = [{"error": str(e)}], False
        print(f"=== framing {name}: {'OK' if ok else 'non valido'} ===")
        print(json.dumps(result, indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
