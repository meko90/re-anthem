import unittest

from reanthem.blaze import tdf
from reanthem.blaze.tdf import TdfList, TdfMap, TdfStruct, TdfType, TdfUnion


class TagTests(unittest.TestCase):
    def test_roundtrip(self):
        for tag in ["STIM", "ADDR", "PID", "UID", "A", "CONF"]:
            self.assertEqual(tdf.decode_tag(tdf.encode_tag(tag)), tag)

    def test_known_encoding(self):
        # 'S'=0x33,'T'=0x34,'I'=0x29,'M'=0x2D -> 24 bit big-endian
        self.assertEqual(tdf.encode_tag("STIM"), bytes([0xCF, 0x4A, 0x6D]))


class VarintTests(unittest.TestCase):
    def test_roundtrip(self):
        for v in [0, 1, 63, 64, 127, 128, 8191, 2**31, 2**63 - 1, -1, -64, -100000]:
            r = tdf._Reader(tdf.encode_varint(v))
            self.assertEqual(r.varint(), v, v)
            self.assertTrue(r.eof())

    def test_small_single_byte(self):
        self.assertEqual(tdf.encode_varint(5), b"\x05")
        self.assertEqual(tdf.encode_varint(-5), b"\x45")
        self.assertEqual(tdf.encode_varint(64), b"\x80\x01")


class StructTests(unittest.TestCase):
    def test_full_roundtrip(self):
        inner = TdfStruct().str("HOST", "127.0.0.1").int("PORT", 10041)
        s = (TdfStruct()
             .int("INT", -42)
             .str("STR", "Freelancer")
             .blob("BLOB", b"\x00\x01\xff")
             .struct("STRC", inner)
             .list("LST", TdfList(TdfType.INT, [1, 2, 3]))
             .list("LSTS", TdfList(TdfType.STRUCT, [inner, inner]))
             .map("MAP", TdfMap(TdfType.STRING, TdfType.INT, {"a": 1, "b": 2}))
             .union("ADDR", TdfUnion(0, "VALU", TdfType.STRUCT, inner))
             .union("NONE", TdfUnion())
             .int_list("ILST", [5, 6])
             .float("FLT", 1.5))
        s.fields["OTYP"] = (TdfType.OBJECT_TYPE, (4, 1))
        s.fields["OBID"] = (TdfType.OBJECT_ID, (4, 1, 99))

        out = tdf.decode(tdf.encode(s))
        self.assertEqual(out.to_python(), s.to_python())
        self.assertEqual(out.get("ADDR").value.get("PORT"), 10041)

    def test_truncated_raises(self):
        data = tdf.encode(TdfStruct().str("STR", "hello"))
        with self.assertRaises(tdf.TdfError):
            tdf.decode(data[:-2])


if __name__ == "__main__":
    unittest.main()
