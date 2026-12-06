"""Re-Anthem - anonimizza un file di cattura prima di condividerlo.

  python tools/sanitize_capture.py captures/session-XXXX.jsonl
  -> captures/session-XXXX.anon.jsonl

Le catture registrano tutto cio' che il client invia, compresi token di
accesso, email, nomi dei personaggi e indirizzi IP. Questo strumento:
  - sostituisce i valori dei campi sensibili (token, email, chiavi di sessione,
    nomi) con segnaposto stabili: lo stesso valore -> lo stesso segnaposto,
    cosi' la sequenza resta analizzabile;
  - rimuove header HTTP di autenticazione e cookie;
  - sostituisce indirizzi IP ed email ovunque compaiano nel testo;
  - elimina il dump esadecimale grezzo (payload_hex/hex), che conterrebbe gli
    stessi dati in chiaro. Con --tieni-hex lo conserva SOLO se il record non
    contiene campi sensibili.

Controlla comunque il risultato prima di pubblicarlo.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

SENSITIVE_TAGS = {"AUTH", "TOKN", "MAIL", "SKEY", "KEY", "ATOK", "PNAM", "DSNM", "NAME", "PASS", "EXID"}
SENSITIVE_JSON_KEYS = {"access_token", "id_token", "refresh_token", "token", "code", "password", "email",
                       "name", "lancername", "personaname", "displayname", "client_secret"}
SENSITIVE_HEADERS = {"authorization", "cookie", "set-cookie", "x-admin-token", "x-auth-token"}
IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
KEEP_IPS = {"127.0.0.1", "0.0.0.0"}


class Anonymizer:
    def __init__(self):
        self.map: dict[str, str] = {}
        self.found_sensitive = False

    def placeholder(self, kind: str, value) -> str:
        key = f"{kind}:{value}"
        if key not in self.map:
            digest = hashlib.sha256(key.encode()).hexdigest()[:8]
            self.map[key] = f"<{kind}-{digest}>"
        self.found_sensitive = True
        return self.map[key]

    def text(self, s: str) -> str:
        s = EMAIL.sub(lambda m: self.placeholder("email", m.group(0)), s)
        return IPV4.sub(lambda m: m.group(0) if m.group(0) in KEEP_IPS else self.placeholder("ip", m.group(0)), s)

    def walk(self, obj, sensitive_keys: set[str]):
        if isinstance(obj, dict):
            out = {}
            for k, v in obj.items():
                if k in sensitive_keys or k.lower() in sensitive_keys:
                    out[k] = self.placeholder(k.lower(), json.dumps(v, sort_keys=True))
                else:
                    out[k] = self.walk(v, sensitive_keys)
            return out
        if isinstance(obj, list):
            return [self.walk(x, sensitive_keys) for x in obj]
        if isinstance(obj, str):
            return self.text(obj)
        return obj

    def record(self, rec: dict, keep_hex: bool) -> dict:
        self.found_sensitive = False
        rec = dict(rec)
        if "peer" in rec:
            rec["peer"] = self.text(str(rec["peer"]))
        kind = rec.get("kind")
        if kind == "blaze":
            if rec.get("decoded") is not None:
                rec["decoded"] = self.walk(rec["decoded"], SENSITIVE_TAGS)
        elif kind == "http":
            headers = rec.get("headers") or {}
            rec["headers"] = {k: (self.placeholder("header", v) if k.lower() in SENSITIVE_HEADERS else self.text(str(v)))
                              for k, v in headers.items()}
            body = rec.get("body") or ""
            try:
                rec["body"] = json.dumps(self.walk(json.loads(body), SENSITIVE_JSON_KEYS), ensure_ascii=False)
            except (json.JSONDecodeError, TypeError):
                rec["body"] = self.text(body)
            for f in ("path", "host"):
                if rec.get(f):
                    rec[f] = self.text(str(rec[f]))
        for hex_field in ("payload_hex", "hex"):
            if hex_field in rec and not (keep_hex and not self.found_sensitive and kind == "blaze"):
                rec[hex_field] = "<rimosso>"
        return rec


def sanitize_file(src: Path, dst: Path, keep_hex: bool = False) -> int:
    anon = Anonymizer()
    count = 0
    with src.open(encoding="utf-8") as fin, dst.open("w", encoding="utf-8") as fout:
        for line in fin:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue          # righe corrotte: scartate, non copiate in chiaro
            fout.write(json.dumps(anon.record(rec, keep_hex), ensure_ascii=False) + "\n")
            count += 1
    return count


def main() -> None:
    ap = argparse.ArgumentParser(description="Anonimizza una cattura Re-Anthem")
    ap.add_argument("cattura")
    ap.add_argument("-o", "--output")
    ap.add_argument("--tieni-hex", action="store_true",
                    help="conserva il dump esadecimale dei record Blaze senza campi sensibili")
    a = ap.parse_args()
    src = Path(a.cattura)
    if not src.exists():
        sys.exit(f"file non trovato: {src}")
    dst = Path(a.output) if a.output else src.with_suffix(".anon.jsonl")
    n = sanitize_file(src, dst, a.tieni_hex)
    print(f"{n} record anonimizzati -> {dst}\nControlla il file prima di condividerlo.")


if __name__ == "__main__":
    main()
