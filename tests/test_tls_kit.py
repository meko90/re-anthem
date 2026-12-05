import importlib.util
import sys
import unittest
from pathlib import Path

try:
    import cryptography  # noqa: F401
    from cryptography import x509
    from cryptography.x509.verification import PolicyBuilder, Store, VerificationError
    HAVE_CRYPTO = True
except ImportError:
    HAVE_CRYPTO = False


def load_kit():
    path = Path(__file__).resolve().parent.parent / "tools" / "tls_kit.py"
    spec = importlib.util.spec_from_file_location("tls_kit", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["tls_kit"] = mod
    spec.loader.exec_module(mod)
    return mod


@unittest.skipUnless(HAVE_CRYPTO, "cryptography non installato")
class TlsKitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kit = load_kit()
        cls.ca_key, cls.ca = cls.kit.create_ca()

    def verify(self, leaf, hostname):
        verifier = PolicyBuilder().store(Store([self.ca])).build_server_verifier(x509.DNSName(hostname))
        return verifier.verify(leaf, [])

    def test_server_cert_valid_for_redirector(self):
        _, leaf = self.kit.create_server(self.ca_key, self.ca)
        chain = self.verify(leaf, "spring18.gosredirector.ea.com")
        self.assertEqual(chain[-1], self.ca)

    def test_ca_cannot_sign_other_sites(self):
        # Simula un furto della chiave CA: un certificato per un altro sito
        # firmato con essa deve essere RIFIUTATO grazie al name constraint.
        old = self.kit.HOSTNAMES
        try:
            self.kit.HOSTNAMES = ["www.banca-esempio.it"]
            _, evil = self.kit.create_server(self.ca_key, self.ca)
        finally:
            self.kit.HOSTNAMES = old
        with self.assertRaises(VerificationError):
            self.verify(evil, "www.banca-esempio.it")


if __name__ == "__main__":
    unittest.main()
