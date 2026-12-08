import unittest
from app.services.pcsc_uid import uid_candidates, match_legacy_uid


class TestPcscUid(unittest.TestCase):
    def test_formats(self):
        values = uid_candidates("01 02 03 04")
        self.assertEqual(values["hex"], "01020304")
        self.assertEqual(values["decimal_big_endian"], "16909060")
        self.assertEqual(values["decimal_little_endian"], "67305985")

    def test_matches_existing_decimal(self):
        self.assertEqual(match_legacy_uid("01020304", {"67305985"}), ("decimal_little_endian", "67305985"))

    def test_ambiguous_refused(self):
        with self.assertRaises(ValueError):
            match_legacy_uid("01020304", {"16909060", "67305985"})

    def test_invalid_hex(self):
        with self.assertRaises(ValueError):
            uid_candidates("not-a-uid")


if __name__ == "__main__":
    unittest.main()
