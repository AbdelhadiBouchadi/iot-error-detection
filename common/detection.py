"""The 3 error detection methods: 2D parity, Hamming code (SEC-DED) and Internet checksum."""

from common.protocol import show_bytes

OK = "DATA OK"
ERROR = "ERROR DETECTED"

# same names on both clients, so the console output looks the same everywhere
METHOD_NAMES = {
    "2DPARITY": "2D Parity",
    "HAMMING": "Hamming Code",
    "CHECKSUM": "Internet Checksum",
}


def _ones(value: int) -> int:
    return bin(value).count("1")


def _char(b: int) -> str:
    return show_bytes(bytes([b]))


def _join(numbers) -> str:
    return ",".join(str(n) for n in numbers)


# 2D parity

def _parity_bits(data: bytes):
    """Row parity bits and column parity bits, as two strings of 0 and 1."""
    # even parity: the bit is 1 when the count of 1s is odd, so the total becomes even
    rows = "".join(str(_ones(b) % 2) for b in data)
    # column 0 is the MSB (bit 7), because we read the byte from left to right
    cols = "".join(str(sum((b >> (7 - c)) & 1 for b in data) % 2) for c in range(8))
    return rows, cols


def parity2d_encode(data: bytes):
    """Sender side: build the matrix and return 'rowbits_colbits'."""
    rows, cols = _parity_bits(data)
    steps = [
        "One row per byte, 8 columns (column 0 = bit 7 = MSB), even parity.",
        "  row  char   bits             | row parity",
    ]
    for i, b in enumerate(data):
        steps.append(f"  {i:>3}  {_char(b):<5}  {' '.join(f'{b:08b}')}  | {rows[i]}")
    steps.append(f"  col parity   {' '.join(cols)}")
    steps.append(f"Row bits    : {rows}")
    steps.append(f"Column bits : {cols}")
    steps.append(f"Control     : {rows}_{cols}")
    return f"{rows}_{cols}", steps


def parity2d_check(data: bytes, control: str) -> dict:
    """Receiver side: recompute the matrix and compare with the received bits."""
    calc_rows, calc_cols = _parity_bits(data)
    recv_rows, _, recv_cols = control.partition("_")

    steps = [
        "Matrix of the received data, with our row parity (calc) and the received one (recv).",
        "  row  char   bits             | calc recv",
    ]
    for i, b in enumerate(data):
        # if the data got longer, there is no received bit for the extra rows
        recv = recv_rows[i] if i < len(recv_rows) else "-"
        steps.append(f"  {i:>3}  {_char(b):<5}  {' '.join(f'{b:08b}')}  |  {calc_rows[i]}    {recv}")
    steps.append(f"  calc col     {' '.join(calc_cols)}")
    steps.append(f"  recv col     {' '.join(recv_cols)}")

    located = None
    if len(recv_rows) != len(data):
        # one row bit per byte, so a different count means bytes were added or removed
        status = ERROR
        reason = f"row count mismatch ({len(data)} bytes, {len(recv_rows)} row bits)"
        steps.append(f"We got {len(data)} bytes but {len(recv_rows)} row bits, so the size changed.")
    else:
        bad_rows = [i for i in range(len(data)) if calc_rows[i] != recv_rows[i]]
        bad_cols = [c for c in range(8) if calc_cols[c] != recv_cols[c:c + 1]]
        steps.append(f"Rows that differ    : {_join(bad_rows) or 'none'}")
        steps.append(f"Columns that differ : {_join(bad_cols) or 'none'}")

        if not bad_rows and not bad_cols:
            status, reason = OK, "row and column parity match"
        else:
            status = ERROR
            if len(bad_rows) == 1 and len(bad_cols) == 1:
                # one wrong row and one wrong column cross at exactly one bit, so we know where it is
                row, col = bad_rows[0], bad_cols[0]
                located = (row, 7 - col)
                reason = f"row {row}, column {col}"
                steps.append(f"The error is where they cross: byte {row}, column {col} (bit {7 - col}).")
            else:
                parts = []
                if bad_rows:
                    parts.append("rows " + _join(bad_rows))
                if bad_cols:
                    parts.append("columns " + _join(bad_cols))
                reason = " and ".join(parts)
                steps.append("More than one bit changed, so we cannot say exactly which ones.")

    steps.append(f"Result: {status}")
    return {
        "method": METHOD_NAMES["2DPARITY"],
        "status": status,
        "reason": reason,
        "located": located,
        "steps": steps,
    }


# Hamming code: Hamming(12,8) for each byte, plus one overall parity bit (SEC-DED)

PARITY_POSITIONS = [1, 2, 4, 8]
# the 8 data bits go in the other positions, MSB of the byte first
DATA_POSITIONS = [3, 5, 6, 7, 9, 10, 11, 12]


def _codeword(byte: int) -> list:
    """The 12-bit codeword of one byte. The list index is the position (index 0 is not used)."""
    word = [0] * 13
    for i, pos in enumerate(DATA_POSITIONS):
        word[pos] = (byte >> (7 - i)) & 1
    for p in PARITY_POSITIONS:
        # parity bit p looks at every position that has p in its binary form
        for q in DATA_POSITIONS:
            if q & p:
                word[p] ^= word[q]
    return word


def _check_bits(byte: int) -> list:
    """The 4 check bits [p1, p2, p4, p8] of one byte."""
    word = _codeword(byte)
    return [word[p] for p in PARITY_POSITIONS]


def _bits_to_hex(bits: list) -> str:
    # p1 is the most significant, so 'T' gives 0001 -> "1"
    return f"{bits[0] * 8 + bits[1] * 4 + bits[2] * 2 + bits[3]:X}"


def _hex_to_bits(digit: str) -> list:
    v = int(digit, 16)
    return [(v >> 3) & 1, (v >> 2) & 1, (v >> 1) & 1, v & 1]


def _overall(byte: int, check: list) -> int:
    # the extra bit makes the whole codeword (8 data bits + 4 check bits) even
    return (_ones(byte) + sum(check)) % 2


def _bits_str(bits: list) -> str:
    return "".join(str(b) for b in bits)


def hamming_encode(data: bytes):
    """Sender side: 4 check bits (one hex digit) and one overall bit per byte."""
    hex_digits = ""
    overall_bits = ""
    steps = [
        "Positions 1..12, parity at 1 2 4 8, data at 3 5 6 7 9 10 11 12 (MSB first).",
        "Parity bit p = XOR of the data bits at every position q where q & p != 0.",
    ]

    if data:
        # we show the first byte in full detail once, the others are in the table
        b = data[0]
        word = _codeword(b)
        steps.append(f"Detail for byte 0 '{_char(b)}' = {b:08b}:")
        steps.append("  position : " + " ".join(f"{p:>2}" for p in range(1, 13)))
        steps.append("  type     : " + " ".join(
            f"p{p}" if p in PARITY_POSITIONS else " d" for p in range(1, 13)))
        steps.append("  bit      : " + " ".join(f"{word[p]:>2}" for p in range(1, 13)))
        for p in PARITY_POSITIONS:
            covered = [q for q in DATA_POSITIONS if q & p]
            values = " ^ ".join(str(word[q]) for q in covered)
            steps.append(f"  p{p} = positions {' '.join(str(q) for q in covered):<12} = {values} = {word[p]}")
        check = _check_bits(b)
        steps.append(f"  check bits p1p2p4p8 = {_bits_str(check)} -> hex {_bits_to_hex(check)}, "
                     f"overall = ({_ones(b)} ones + {sum(check)} ones) mod 2 = {_overall(b, check)}")

    steps.append("  byte  char   data bits  p1 p2 p4 p8  hex  overall")
    for i, b in enumerate(data):
        check = _check_bits(b)
        digit = _bits_to_hex(check)
        overall = _overall(b, check)
        hex_digits += digit
        overall_bits += str(overall)
        steps.append(f"  {i:>4}  {_char(b):<5}  {b:08b}    {'  '.join(str(c) for c in check)}    {digit}     {overall}")

    steps.append(f"Hex digits   : {hex_digits}")
    steps.append(f"Overall bits : {overall_bits}")
    steps.append(f"Control      : {hex_digits}_{overall_bits}")
    return f"{hex_digits}_{overall_bits}", steps


def hamming_check(data: bytes, control: str) -> dict:
    """Receiver side: syndrome and overall bit per byte, then correct one bit if we can."""
    recv_hex, _, recv_overall = control.partition("_")
    result = {
        "method": METHOD_NAMES["HAMMING"],
        "correction": "not needed",
        "correction_detail": "",
        "corrected_data": None,
        "verified_after_correction": None,
    }
    steps = []

    well_formed = (all(c in "0123456789abcdefABCDEF" for c in recv_hex)
                   and all(c in "01" for c in recv_overall))
    if len(recv_hex) != len(data) or len(recv_overall) != len(data) or not well_formed:
        # one hex digit per byte, so if the counts are different we can't even pair them,
        # and we don't know where bytes were added, so correction is impossible
        steps.append(f"We got {len(data)} bytes but {len(recv_hex)} hex digits, "
                     "so the length changed. Correction is not possible.")
        steps.append(f"Result: {ERROR}")
        result.update(status=ERROR, reason="length mismatch", steps=steps,
                      correction="not possible", correction_detail="length mismatch")
        return result

    steps.append("syndrome = calc XOR recv, read as p8 p4 p2 p1, so it is the position of the wrong bit.")
    steps.append("  byte  char   recv  calc  syndrome   overall  decision")
    to_fix = []     # (byte index, position) of the single-bit errors
    broken = []     # (byte index, kind) of the errors we can't correct
    for i, b in enumerate(data):
        recv_check = _hex_to_bits(recv_hex[i])
        calc_check = _check_bits(b)
        s = [c ^ r for c, r in zip(calc_check, recv_check)]
        syndrome = s[0] * 1 + s[1] * 2 + s[2] * 4 + s[3] * 8
        # we take the received check bits here and not the new ones, because they are
        # part of the codeword that was sent. this way one flipped data bit always
        # breaks the overall parity, and two flipped bits always keep it
        overall_ok = _overall(b, recv_check) == int(recv_overall[i])

        if syndrome == 0 and overall_ok:
            decision = "no error"
        elif syndrome != 0 and not overall_ok and syndrome in DATA_POSITIONS:
            decision = f"single error at position {syndrome}"
            to_fix.append((i, syndrome))
        elif syndrome != 0 and overall_ok:
            # two flips keep the overall parity even, but the syndrome is not 0
            decision = "double error"
            broken.append((i, "double error"))
        else:
            decision = "multiple errors"
            broken.append((i, "multiple errors"))

        steps.append(f"  {i:>4}  {_char(b):<5}  {_bits_str(recv_check)}  {_bits_str(calc_check)}  "
                     f"{syndrome:04b} = {syndrome:<2}  {'ok' if overall_ok else 'WRONG':<7}  {decision}")

    if not to_fix and not broken:
        steps.append(f"Result: {OK} (syndrome 0 and overall ok for every byte)")
        result.update(status=OK, reason="syndrome 0 for every byte", steps=steps)
        return result

    if broken:
        # if even one byte can't be fixed, the data as a whole can't be trusted
        if len(broken) + len(to_fix) == 1:
            reason = f"{broken[0][1]} in byte {broken[0][0]}"
        else:
            reason = f"errors in {len(broken) + len(to_fix)} bytes"
        detail = ", ".join(f"byte {i} has {kind}" for i, kind in broken)
        steps.append(f"Result: {ERROR}. Correction not possible: {detail}.")
        result.update(status=ERROR, reason=reason, steps=steps,
                      correction="not possible", correction_detail=detail)
        return result

    # only single-bit errors, so we flip each wrong bit back
    fixed = bytearray(data)
    for i, pos in to_fix:
        bit = 7 - DATA_POSITIONS.index(pos)
        fixed[i] ^= 1 << bit
        steps.append(f"Correction: byte {i}, position {pos} is data bit {bit}: "
                     f"{data[i]:08b} -> {fixed[i]:08b} ('{_char(data[i])}' -> '{_char(fixed[i])}')")
    fixed = bytes(fixed)

    # after the fix the check bits we compute must be exactly the received ones
    new_hex = "".join(_bits_to_hex(_check_bits(b)) for b in fixed)
    new_overall = "".join(str(_overall(b, _check_bits(b))) for b in fixed)
    verified = new_hex.upper() == recv_hex.upper() and new_overall == recv_overall
    steps.append(f"Corrected data: {show_bytes(fixed)}")
    steps.append(f"Check again   : {new_hex}_{new_overall} -> "
                 f"{'all check bits match' if verified else 'still different'}")
    steps.append(f"Result: {ERROR}, corrected.")

    reason = "single-bit error" if len(to_fix) == 1 else f"single-bit errors in {len(to_fix)} bytes"
    detail = ", ".join(f"byte {i}, position {pos}" for i, pos in to_fix)
    result.update(status=ERROR, reason=reason, steps=steps, correction="corrected",
                  correction_detail=detail, corrected_data=fixed,
                  verified_after_correction=verified)
    return result


# Internet checksum (RFC 1071 style)

def _words(data: bytes) -> list:
    """Cut the data in 16-bit words, first byte is the high byte."""
    # if the length is odd we add one 0x00 at the end, only for the calculation, it is never sent
    if len(data) % 2:
        data = data + b"\x00"
    return [(data[i] << 8) | data[i + 1] for i in range(0, len(data), 2)]


def _ones_complement_sum(words: list, steps: list) -> int:
    """Add all the words with end-around carry, and write each addition in steps."""
    total = 0
    for w in words:
        new = total + w
        line = f"  {total:04X} + {w:04X} = {new:04X}"
        if new > 0xFFFF:
            # the carry that goes out on the left comes back on the right,
            # this is what makes it a one's complement addition
            new = (new & 0xFFFF) + (new >> 16)
            line += f" -> carry wrap -> {new:04X}"
        steps.append(line)
        total = new
    return total


def checksum_encode(data: bytes):
    """Sender side: one's complement of the one's complement sum, as 4 hex digits."""
    words = _words(data)
    steps = []
    if len(data) % 2:
        steps.append("Odd length, so we pad one 0x00 byte at the end (only for the calculation).")
    steps.append("Words: " + " ".join(f"{w:04X}" for w in words))
    total = _ones_complement_sum(words, steps)
    checksum = ~total & 0xFFFF
    steps.append(f"Sum      : {total:04X}")
    steps.append(f"Checksum : ~{total:04X} = {checksum:04X}")
    return f"{checksum:04X}", steps


def checksum_check(data: bytes, control: str) -> dict:
    """Receiver side: sum of the words plus the checksum must give FFFF."""
    result = {"method": METHOD_NAMES["CHECKSUM"]}
    try:
        recv = int(control, 16)
    except ValueError:
        recv = None
    if recv is None or recv > 0xFFFF:
        result.update(status=ERROR, reason="bad checksum field",
                      steps=[f"Received checksum '{control}' is not 4 hex digits."])
        return result

    words = _words(data)
    steps = []
    if len(data) % 2:
        steps.append("Odd length, so we pad one 0x00 byte at the end (only for the calculation).")
    steps.append("Received words: " + " ".join(f"{w:04X}" for w in words))
    steps.append(f"Plus the received checksum: {recv:04X}")
    # the checksum is the complement of the sum, so sum + checksum gives all ones if nothing changed
    total = _ones_complement_sum(words + [recv], steps)
    steps.append(f"Final sum: {total:04X}, expected FFFF")

    if total == 0xFFFF:
        status, reason = OK, "sum = FFFF"
    else:
        status, reason = ERROR, f"sum = {total:04X}, not FFFF"
    steps.append(f"Result: {status}")
    result.update(status=status, reason=reason, final_sum=total, steps=steps)
    return result


# helpers for the clients

ENCODERS = [("2DPARITY", parity2d_encode), ("HAMMING", hamming_encode), ("CHECKSUM", checksum_encode)]
CHECKERS = [("2DPARITY", parity2d_check), ("HAMMING", hamming_check), ("CHECKSUM", checksum_check)]


def encode_all(data: bytes):
    """Run the 3 sender sides. Returns (control dict, steps for each method)."""
    control = {}
    steps = {}
    for key, encode in ENCODERS:
        control[key], steps[key] = encode(data)
    return control, steps


def check_all(data: bytes, control: dict) -> list:
    """Run the 3 receiver sides and return their results in the same order."""
    # a missing field becomes "", so the check just fails instead of crashing
    return [check(data, control.get(key, "")) for key, check in CHECKERS]
