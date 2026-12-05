r"""Re-Anthem - kit certificati TLS.

Crea:
  data/certs/reanthem-ca.crt / .key   autorita' di certificazione locale
  data/certs/server.crt / .key        certificato per spring18.gosredirector.ea.com
                                       (firmato dalla CA; server.crt contiene la catena)

SICUREZZA: la CA ha un NAME CONSTRAINT che le permette di firmare SOLO
`spring18.gosredirector.ea.com`, `localhost` e 127.0.0.1. Anche se qualcuno
rubasse la sua chiave, non potrebbe usarla per falsificare altri siti
(banche, email...) sui PC che la installano. Validita' breve: 1 anno.

Uso:
  python tools/tls_kit.py crea            # CA (se manca) + certificato server
  python tools/tls_kit.py crea --config   # ...e attiva TLS in config.json
  python tools/tls_kit.py info            # mostra cosa c'e'

Poi, per provare se Anthem si fida dell'archivio di Windows:
  powershell -ExecutionPolicy Bypass -File tools\ca.ps1 -Installa
Richiede:  pip install cryptography
"""
from __future__ import annotations

import argparse
import datetime as dt
import ipaddress
import json
import sys
from pathlib import Path

try:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
except ImportError:
    sys.exit("Installa prima: pip install cryptography")

ROOT = Path(__file__).resolve().parent.parent
CERTS = ROOT / "data" / "certs"
CA_NAME = "Re-Anthem Local CA"
HOSTNAMES = ["spring18.gosredirector.ea.com", "localhost"]
IPS = ["127.0.0.1"]


def _now():
    return dt.datetime.now(dt.timezone.utc)


def _write_key(path: Path, key) -> None:
    path.write_bytes(key.private_bytes(serialization.Encoding.PEM,
                                       serialization.PrivateFormat.TraditionalOpenSSL,
                                       serialization.NoEncryption()))


def _pem(cert) -> bytes:
    return cert.public_bytes(serialization.Encoding.PEM)


def create_ca(days: int = 365):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, CA_NAME),
                      x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Re-Anthem")])
    constraints = x509.NameConstraints(
        permitted_subtrees=[x509.DNSName(h) for h in HOSTNAMES]
        + [x509.IPAddress(ipaddress.ip_network(f"{ip}/32")) for ip in IPS],
        excluded_subtrees=None)
    cert = (x509.CertificateBuilder()
            .subject_name(name).issuer_name(name)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(_now() - dt.timedelta(minutes=5))
            .not_valid_after(_now() + dt.timedelta(days=days))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=True, crl_sign=True,
                                         content_commitment=False, key_encipherment=False,
                                         data_encipherment=False, key_agreement=False,
                                         encipher_only=False, decipher_only=False), critical=True)
            .add_extension(constraints, critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
            .sign(key, hashes.SHA256()))
    return key, cert


def create_server(ca_key, ca_cert, days: int = 365):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, HOSTNAMES[0])])
    san = x509.SubjectAlternativeName([x509.DNSName(h) for h in HOSTNAMES]
                                      + [x509.IPAddress(ipaddress.ip_address(ip)) for ip in IPS])
    cert = (x509.CertificateBuilder()
            .subject_name(name).issuer_name(ca_cert.subject)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(_now() - dt.timedelta(minutes=5))
            .not_valid_after(_now() + dt.timedelta(days=days))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.KeyUsage(digital_signature=True, key_encipherment=True,
                                         content_commitment=False, data_encipherment=False,
                                         key_agreement=False, key_cert_sign=False, crl_sign=False,
                                         encipher_only=False, decipher_only=False), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .add_extension(san, critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),
                           critical=False)
            .sign(ca_key, hashes.SHA256()))
    return key, cert


def cmd_create(update_config: bool, new_ca: bool) -> None:
    CERTS.mkdir(parents=True, exist_ok=True)
    ca_crt, ca_key_path = CERTS / "reanthem-ca.crt", CERTS / "reanthem-ca.key"
    if ca_crt.exists() and ca_key_path.exists() and not new_ca:
        ca_cert = x509.load_pem_x509_certificate(ca_crt.read_bytes())
        ca_key = serialization.load_pem_private_key(ca_key_path.read_bytes(), password=None)
        print(f"CA esistente riutilizzata: {ca_crt}")
    else:
        ca_key, ca_cert = create_ca()
        _write_key(ca_key_path, ca_key)
        ca_crt.write_bytes(_pem(ca_cert))
        print(f"CA creata: {ca_crt}")

    key, cert = create_server(ca_key, ca_cert)
    _write_key(CERTS / "server.key", key)
    (CERTS / "server.crt").write_bytes(_pem(cert) + _pem(ca_cert))   # catena completa
    print(f"Certificato server creato: {CERTS / 'server.crt'} (valido per {', '.join(HOSTNAMES + IPS)})")

    if update_config:
        cfg_path = ROOT / "config.json"
        cfg = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.exists() else {}
        cfg["tls_cert"] = "data/certs/server.crt"
        cfg["tls_key"] = "data/certs/server.key"
        cfg_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
        print(f"TLS attivato in {cfg_path}")


def cmd_info() -> None:
    for f in ("reanthem-ca.crt", "server.crt"):
        p = CERTS / f
        if not p.exists():
            print(f"{f}: assente")
            continue
        c = x509.load_pem_x509_certificate(p.read_bytes())
        fp = c.fingerprint(hashes.SHA1()).hex().upper()
        print(f"{f}: {c.subject.rfc4514_string()}  scade {c.not_valid_after_utc:%Y-%m-%d}  SHA1 {fp}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Re-Anthem - certificati TLS")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("crea", help="crea CA (se manca) e certificato server")
    c.add_argument("--config", action="store_true", help="attiva TLS in config.json")
    c.add_argument("--nuova-ca", action="store_true", help="rigenera anche la CA")
    sub.add_parser("info", help="mostra i certificati presenti")
    a = ap.parse_args()
    if a.cmd == "crea":
        cmd_create(a.config, a.nuova_ca)
    else:
        cmd_info()


if __name__ == "__main__":
    main()
