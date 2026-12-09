"""Offline statistics: how often each detection method catches each kind of error."""

import argparse
import random

from common.detection import CHECKERS, METHOD_NAMES, OK, encode_all
from common.injection import bit_flip, burst_error, char_insertion, no_error
from common.protocol import show_bytes

SAMPLE_DATA = b"TEMP=28.5;HUM=65;AIR=42"
KEYS = [key for key, _ in CHECKERS]
CHECK = dict(CHECKERS)
MAX_EXAMPLES = 3


def fixed_burst(length):
    """A burst injection with a fixed length, same signature as the other injections."""
    def inject(data, rng):
        return burst_error(data, rng, length)
    return inject


def run_trials(inject, trials, rng, control, keys=KEYS):
    """Corrupt the clean data many times and count what each method says."""
    stats = {"trials": trials, "corrected": 0, "miscorrected": 0, "detected_only": 0, "missed_by_all": 0}
    for key in keys:
        stats[key] = 0
    examples = {key: [] for key in keys}

    for _ in range(trials):
        data, info = inject(SAMPLE_DATA, rng)
        # the control is always the one of the clean data, like the server leaves it untouched
        results = {key: CHECK[key](data, control[key]) for key in keys}
        changed = data != SAMPLE_DATA

        for key in keys:
            if results[key]["status"] != OK:
                stats[key] += 1
            elif changed and len(examples[key]) < MAX_EXAMPLES:
                # the data changed but this method said OK, so we keep it to explain later
                examples[key].append(info)

        ham = results.get("HAMMING")
        if ham is not None and ham["correction"] == "corrected":
            # Hamming thinks it fixed it, but we only count it if we really got the original back
            if ham["corrected_data"] == SAMPLE_DATA:
                stats["corrected"] += 1
            else:
                stats["miscorrected"] += 1
        elif ham is not None and ham["status"] != OK:
            stats["detected_only"] += 1

        if changed and all(r["status"] == OK for r in results.values()):
            stats["missed_by_all"] += 1

    return stats, examples


def frac(n, total):
    return f"{n} / {total}"


def rate(n, total):
    return f"{n} / {total} ({100 * n / total:5.1f}%)"


def print_table(headers, rows):
    """Plain aligned table, first column on the left and the others on the right."""
    widths = [max(len(str(r[i])) for r in [headers] + rows) for i in range(len(headers))]

    def line(cells):
        parts = [str(cells[0]).ljust(widths[0])]
        parts += [str(c).rjust(w) for c, w in zip(cells[1:], widths[1:])]
        return " | ".join(parts)

    print(line(headers))
    print("-+-".join("-" * w for w in widths))
    for r in rows:
        print(line(r))


def print_examples(name, stats, examples):
    print(f"\n{name}:")
    for key in KEYS:
        missed = stats["trials"] - stats[key]
        if missed == 0:
            print(f"  {METHOD_NAMES[key]}: never missed")
            continue
        times = "time" if missed == 1 else "times"
        print(f"  {METHOD_NAMES[key]}: missed {missed} {times}, for example:")
        for info in examples[key]:
            line = f"    {info['summary']}"
            if "pattern" in info:
                line += f", pattern {info['pattern']}"
            print(line)
            for ch in info["changes"]:
                if "before_bits" in ch:
                    print(f"      byte {ch['index']:>2}: {ch['before_bits']} -> {ch['after_bits']}"
                          f"   '{ch['before_char']}' -> '{ch['after_char']}'")


def main():
    parser = argparse.ArgumentParser(description="Offline detection statistics, no network")
    parser.add_argument("--trials", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--burst-len", type=int, default=None,
                        help="fixed burst length for the main table (default: random from 3 to 12)")
    parser.add_argument("--csv", default=None, metavar="PATH", help="also save the numbers in a csv file")
    args = parser.parse_args()

    if args.trials < 1:
        parser.error("--trials must be at least 1")
    if args.burst_len is not None and args.burst_len < 1:
        parser.error("--burst-len must be at least 1")

    # one random object for the whole run, so the same seed always gives the same numbers
    rng = random.Random(args.seed)
    # we compute the control only once, on the clean data, exactly like client 1 does
    control, _ = encode_all(SAMPLE_DATA)
    n = args.trials

    burst_text = args.burst_len if args.burst_len is not None else "random 3 to 12"
    print("=" * 60)
    print("OFFLINE EXPERIMENT - DETECTION RATES")
    print(f"Data: {show_bytes(SAMPLE_DATA)} ({len(SAMPLE_DATA)} bytes)")
    print(f"Trials per row: {n}   Seed: {args.seed}   Burst length: {burst_text}")
    print("=" * 60)

    injections = [
        ("No error", no_error),
        ("Bit flip", bit_flip),
        ("Char insertion", char_insertion),
        ("Burst error", fixed_burst(args.burst_len)),
    ]
    all_stats = []
    for name, inject in injections:
        stats, examples = run_trials(inject, n, rng, control)
        all_stats.append((name, stats, examples))

    print("\nDetected / trials (for 'No error' any detection would be a false alarm)\n")
    print_table(
        ["Injection", "2D Parity", "Hamming det.", "Hamming corr.", "Checksum"],
        [[f"{name} ({n})", frac(s["2DPARITY"], n), frac(s["HAMMING"], n), frac(s["corrected"], n),
          frac(s["CHECKSUM"], n)] for name, s, _ in all_stats],
    )

    print("\nHamming details and misses\n")
    print_table(
        ["Injection", "Corrected ok", "Miscorrected", "Detected only", "Missed by all 3"],
        [[name, s["corrected"], s["miscorrected"], s["detected_only"], s["missed_by_all"]]
         for name, s, _ in all_stats],
    )

    print("\nMissed cases (data changed but the method said DATA OK), up to 3 examples each")
    # no error is skipped here, because there is nothing to miss
    for name, stats, examples in all_stats[1:]:
        print_examples(name, stats, examples)

    # here we fix the burst length to see where 2D parity and the checksum start to fail.
    # we skip Hamming in this part because its check is the slowest and we don't show it here
    print("\nBurst error with a fixed length\n")
    burst_rows = []
    for length in range(2, 17):
        stats, _ = run_trials(fixed_burst(length), n, rng, control, ["2DPARITY", "CHECKSUM"])
        burst_rows.append((f"Burst L={length}", stats))
    print_table(
        ["Burst length", "2D Parity", "Checksum"],
        [[name.split("=")[1], rate(s["2DPARITY"], n), rate(s["CHECKSUM"], n)] for name, s in burst_rows],
    )

    if args.csv:
        rows = [(name, s) for name, s, _ in all_stats] + burst_rows
        with open(args.csv, "w", encoding="utf-8") as f:
            f.write("injection,trials,parity2d_detected,hamming_detected,hamming_corrected,"
                    "hamming_miscorrected,hamming_detected_only,checksum_detected,missed_by_all\n")
            for name, s in rows:
                # the burst length rows have no Hamming numbers, so those cells stay empty
                if "HAMMING" in s:
                    ham = f"{s['HAMMING']},{s['corrected']},{s['miscorrected']},{s['detected_only']}"
                    missed = s["missed_by_all"]
                else:
                    ham, missed = ",,,", ""
                f.write(f"{name},{s['trials']},{s['2DPARITY']},{ham},{s['CHECKSUM']},{missed}\n")
        print(f"\nNumbers saved in {args.csv}")


if __name__ == "__main__":
    main()
