import unittest

from common.detection import (
    ERROR, OK, check_all, checksum_check, checksum_encode, encode_all,
    hamming_check, parity2d_check,
)

SAMPLE = b"TEMP=28.5;HUM=65;AIR=42"

# the values from the example packet of the assignment
REFERENCE = {
    "2DPARITY": "11001110010001001011111_00101111",
    "HAMMING": "1C547517EF32570EF9097D5_01010101110100011011001",
    "CHECKSUM": "F43E",
}


def flip(data: bytes, byte_index: int, bit_index: int) -> bytes:
    """Flip one bit (bit 7 = MSB) of one byte."""
    out = bytearray(data)
    out[byte_index] ^= 1 << bit_index
    return bytes(out)


class TestDetection(unittest.TestCase):

    def setUp(self):
        self.control, _ = encode_all(SAMPLE)

    def test_reference_values(self):
        self.assertEqual(self.control, REFERENCE)

    def test_no_error(self):
        results = check_all(SAMPLE, self.control)
        for r in results:
            self.assertEqual(r["status"], OK, r["method"])
        self.assertEqual(results[1]["correction"], "not needed")

    def test_every_single_bit_flip(self):
        for byte_index in range(len(SAMPLE)):
            for bit_index in range(8):
                with self.subTest(byte=byte_index, bit=bit_index):
                    bad = flip(SAMPLE, byte_index, bit_index)
                    parity, hamming, checksum = check_all(bad, self.control)
                    self.assertEqual(parity["status"], ERROR)
                    self.assertEqual(hamming["status"], ERROR)
                    self.assertEqual(checksum["status"], ERROR)
                    self.assertEqual(parity["located"], (byte_index, bit_index))
                    self.assertEqual(hamming["correction"], "corrected")
                    self.assertEqual(hamming["corrected_data"], SAMPLE)
                    self.assertTrue(hamming["verified_after_correction"])

    def test_character_insertion(self):
        middle = len(SAMPLE) // 2
        for pos in [0, middle, len(SAMPLE)]:
            with self.subTest(pos=pos):
                bad = SAMPLE[:pos] + b"X" + SAMPLE[pos:]
                parity, hamming, checksum = check_all(bad, self.control)
                self.assertEqual(parity["status"], ERROR)
                self.assertEqual(hamming["status"], ERROR)
                self.assertEqual(checksum["status"], ERROR)
                self.assertEqual(hamming["correction"], "not possible")

    def test_double_error_same_byte(self):
        bad = flip(flip(SAMPLE, 5, 0), 5, 6)
        result = hamming_check(bad, self.control["HAMMING"])
        self.assertEqual(result["status"], ERROR)
        self.assertEqual(result["correction"], "not possible")
        self.assertIn("double", result["reason"])

    def test_parity_blind_spot_rectangle(self):
        # we flip columns 1 and 6 in rows 0 and 1, so 4 bits that make a rectangle.
        # each row has 2 flips and each column has 2 flips, so all parities stay the same
        # and 2D parity sees nothing. we use rows 0 and 1 because they are the high and
        # low byte of the same 16-bit word, so the checksum still sees the change.
        # with two rows that are both high bytes (like 0 and 2) one change can be +x and
        # the other -x, then they cancel in the sum and the checksum misses it too
        bad = SAMPLE
        for row in [0, 1]:
            for col in [1, 6]:
                bad = flip(bad, row, 7 - col)
        parity, hamming, checksum = check_all(bad, self.control)
        self.assertEqual(parity["status"], OK)
        self.assertEqual(hamming["status"], ERROR)
        self.assertEqual(checksum["status"], ERROR)

    def test_checksum_blind_spot_word_swap(self):
        # addition does not care about the order, so swapping two words keeps the same sum
        bad = SAMPLE[2:4] + SAMPLE[0:2] + SAMPLE[4:]
        self.assertNotEqual(bad, SAMPLE)
        result = checksum_check(bad, self.control["CHECKSUM"])
        self.assertEqual(result["status"], OK)

    def test_odd_length(self):
        data = b"ABC"
        control, _ = checksum_encode(data)
        # words 4142 and 4300 (the padding byte), sum 8442, complement 7BBD
        self.assertEqual(control, "7BBD")
        self.assertEqual(checksum_check(data, control)["status"], OK)

    def test_row_count_mismatch_message(self):
        result = parity2d_check(SAMPLE + b"!", self.control["2DPARITY"])
        self.assertEqual(result["status"], ERROR)
        self.assertIn("row count mismatch", result["reason"])


if __name__ == "__main__":
    unittest.main()
