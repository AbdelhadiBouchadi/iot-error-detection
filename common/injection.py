"""The 4 things the gateway can do to the data: no error, bit flip, character insertion, burst error."""

import random
import string

from common.protocol import show_bytes

INSERT_CHARS = string.ascii_letters + string.digits
BURST_MIN = 3
BURST_MAX = 12


def _byte_change(index: int, before: int, after: int) -> dict:
    """Before and after of one byte, as char and as 8 bits, for the log."""
    return {
        "index": index,
        "before_char": show_bytes(bytes([before])),
        "before_bits": f"{before:08b}",
        "after_char": show_bytes(bytes([after])),
        "after_bits": f"{after:08b}",
    }


def no_error(data: bytes, rng: random.Random):
    """Give the data back as it is."""
    info = {"type": "No error", "summary": "No error", "changes": []}
    return data, info


def bit_flip(data: bytes, rng: random.Random):
    """Flip one random bit somewhere in the data."""
    if not data:
        return data, {"type": "Bit flip", "summary": "Bit flip (data is empty, nothing to flip)", "changes": []}

    byte_index = rng.randrange(len(data))
    # bit 7 is the MSB, the one on the left when we write the byte
    bit_index = rng.randrange(8)
    out = bytearray(data)
    out[byte_index] ^= 1 << bit_index

    info = {
        "type": "Bit flip",
        "summary": f"Bit flip (byte {byte_index}, bit {bit_index})",
        "byte_index": byte_index,
        "bit_index": bit_index,
        "changes": [_byte_change(byte_index, data[byte_index], out[byte_index])],
    }
    return bytes(out), info


def char_insertion(data: bytes, rng: random.Random):
    """Insert one random letter or digit at a random position."""
    # position len(data) is allowed too, it means we add the char at the end
    index = rng.randint(0, len(data))
    char = rng.choice(INSERT_CHARS)
    out = data[:index] + char.encode("latin-1") + data[index:]

    info = {
        "type": "Character insertion",
        "summary": f"Character insertion ('{char}' at index {index})",
        "inserted_index": index,
        "inserted_char": char,
        # the inserted byte has no "before", so we only keep its value after
        "changes": [{
            "index": index,
            "after_char": char,
            "after_bits": f"{ord(char):08b}",
        }],
    }
    return out, info


def burst_error(data: bytes, rng: random.Random, length=None):
    """Corrupt a run of L consecutive bits, first and last bits always flipped."""
    total_bits = len(data) * 8
    if total_bits == 0:
        return data, {"type": "Burst error", "summary": "Burst error (data is empty, nothing to corrupt)",
                      "changes": []}

    if length is None:
        length = rng.randint(BURST_MIN, BURST_MAX)
    # the burst can not be longer than the data itself
    length = max(1, min(length, total_bits))

    # we count bits from the start of the data, bit 0 is the MSB of byte 0,
    # and we pick the start so the whole burst fits inside the data
    start = rng.randint(0, total_bits - length)

    # this is the textbook burst: the two ends are wrong for sure,
    # and each bit in the middle may be wrong or not (half chance)
    pattern = []
    for j in range(length):
        if j == 0 or j == length - 1:
            pattern.append(1)
        else:
            pattern.append(1 if rng.random() < 0.5 else 0)

    out = bytearray(data)
    for j, flip in enumerate(pattern):
        if flip:
            pos = start + j
            out[pos // 8] ^= 1 << (7 - pos % 8)

    first_byte = start // 8
    last_byte = (start + length - 1) // 8
    changes = [_byte_change(i, data[i], out[i]) for i in range(first_byte, last_byte + 1)]

    info = {
        "type": "Burst error",
        "summary": f"Burst error (start bit {start}, length {length}, bytes {first_byte} to {last_byte})",
        "start_bit": start,
        "length": length,
        "first_byte": first_byte,
        "last_byte": last_byte,
        "pattern": "".join(str(p) for p in pattern),
        "flipped_bits": [start + j for j, p in enumerate(pattern) if p],
        "changes": changes,
    }
    return bytes(out), info


# the keys are the choices of the server menu
METHODS = {
    "0": ("No error", no_error),
    "1": ("Bit flip", bit_flip),
    "2": ("Character insertion", char_insertion),
    "3": ("Burst error", burst_error),
}
