import random
import unittest

from common.detection import check_all, encode_all
from common.injection import METHODS, bit_flip, burst_error, char_insertion, no_error
from common.protocol import build_packet, parse_packet

SAMPLE = b"TEMP=28.5;HUM=65;AIR=42"


def changed_bits(a: bytes, b: bytes) -> list:
    """Positions of the bits that differ, bit 0 = MSB of byte 0."""
    out = []
    for i, (x, y) in enumerate(zip(a, b)):
        diff = x ^ y
        for k in range(8):
            if diff & (1 << (7 - k)):
                out.append(i * 8 + k)
    return out


class TestInjection(unittest.TestCase):

    def test_no_error(self):
        new, info = no_error(SAMPLE, random.Random(1))
        self.assertEqual(new, SAMPLE)
        self.assertEqual(info["changes"], [])

    def test_bit_flip_changes_one_bit(self):
        for seed in range(50):
            new, info = bit_flip(SAMPLE, random.Random(seed))
            self.assertEqual(len(new), len(SAMPLE))
            bits = changed_bits(SAMPLE, new)
            self.assertEqual(len(bits), 1)
            # the logged position must be the one that really changed
            self.assertEqual(bits[0], info["byte_index"] * 8 + 7 - info["bit_index"])

    def test_char_insertion(self):
        for seed in range(50):
            new, info = char_insertion(SAMPLE, random.Random(seed))
            self.assertEqual(len(new), len(SAMPLE) + 1)
            i = info["inserted_index"]
            self.assertTrue(0 <= i <= len(SAMPLE))
            self.assertEqual(new[i:i + 1], info["inserted_char"].encode("latin-1"))
            self.assertEqual(new[:i] + new[i + 1:], SAMPLE)

    def check_burst(self, new, info, data, expected_len):
        self.assertEqual(len(new), len(data))
        self.assertEqual(info["length"], expected_len)
        bits = changed_bits(data, new)
        start = info["start_bit"]
        # first and last bits of the window are flipped, so the window is exactly L bits
        self.assertEqual(bits[0], start)
        self.assertEqual(bits[-1], start + expected_len - 1)
        self.assertEqual(bits, info["flipped_bits"])

    def test_burst_fixed_length(self):
        for length in range(1, 13):
            for seed in range(20):
                new, info = burst_error(SAMPLE, random.Random(seed), length)
                self.check_burst(new, info, SAMPLE, length)

    def test_burst_random_length(self):
        for seed in range(100):
            new, info = burst_error(SAMPLE, random.Random(seed))
            self.assertTrue(3 <= info["length"] <= 12)
            self.check_burst(new, info, SAMPLE, info["length"])

    def test_burst_clamped_to_data(self):
        new, info = burst_error(b"A", random.Random(3), 12)
        self.check_burst(new, info, b"A", 8)

    def test_repeatable_with_seed(self):
        for name, func in METHODS.values():
            a = func(SAMPLE, random.Random(42))
            b = func(SAMPLE, random.Random(42))
            self.assertEqual(a, b, name)

    def test_round_trip_never_breaks_parsing(self):
        control, _ = encode_all(SAMPLE)
        rng = random.Random(2024)
        funcs = [f for _, f in METHODS.values()]
        for _ in range(200):
            func = rng.choice(funcs)
            data = SAMPLE
            # we stack a few corruptions so the data gets really messy
            for _ in range(rng.randint(1, 3)):
                data, _ = func(data, rng)
            sensor_id, got_data, got_control = parse_packet(build_packet("SENSOR01", data, control))
            self.assertEqual(sensor_id, "SENSOR01")
            self.assertEqual(got_data, data)
            self.assertEqual(got_control, control)
            # the monitor must be able to run the checks on it without crashing
            check_all(got_data, got_control)

    def test_round_trip_with_separator_bytes(self):
        # a corruption can create | ; : or bytes above 0x7F inside the data
        control, _ = encode_all(SAMPLE)
        for data in [b"TEMP|28.5", b"A;B:C|D", b"\xff\x00|\x7c;", b"|", b""]:
            sensor_id, got_data, got_control = parse_packet(build_packet("SENSOR01", data, control))
            self.assertEqual(got_data, data)
            self.assertEqual(got_control, control)


if __name__ == "__main__":
    unittest.main()
