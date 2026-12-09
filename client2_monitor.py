"""Client 2: the monitoring center. It receives the packets and checks them with the 3 methods."""

import argparse
import socket

from common.detection import check_all
from common.protocol import DEFAULT_HOST, MONITOR_PORT, parse_packet, recv_msg, show_bytes


def print_summary(sensor_id: str, data: bytes, results: list):
    """Final table with one line per method, then the Hamming correction."""
    print(f"\n  Sensor ID     : {sensor_id}")
    print(f"  Received data : {show_bytes(data)}\n")

    headers = ["Error detection method", "Status", "Details"]
    rows = [[r["method"], r["status"], r["reason"]] for r in results]
    # each column is as wide as its longest text, so the table stays aligned
    widths = [max(len(row[i]) for row in rows + [headers]) for i in range(3)]

    def line(cells):
        return "  | " + " | ".join(c.ljust(w) for c, w in zip(cells, widths)) + " |"

    print(line(headers))
    print("  |" + "|".join("-" * (w + 2) for w in widths) + "|")
    for row in rows:
        print(line(row))

    hamming = results[1]
    if hamming["correction"] == "corrected":
        check = "check bits match again" if hamming["verified_after_correction"] else "check bits still differ"
        print(f"\n  Hamming correction: corrected {hamming['correction_detail']} -> "
              f"{show_bytes(hamming['corrected_data'])} ({check})")
    elif hamming["correction"] == "not possible":
        print(f"\n  Hamming correction: not possible ({hamming['correction_detail']})")
    else:
        print("\n  Hamming correction: not needed")


def show_packet(payload: bytes, count: int, brief: bool):
    """Parse one received packet, run the 3 checks and print the result."""
    sensor_id, data, control = parse_packet(payload)

    print(f"\n[Packet #{count}] received ({len(payload)} bytes)")
    print(f"  Sensor ID : {sensor_id}")
    print(f"  Data      : {show_bytes(data)}  ({len(data)} bytes)")
    for key, value in control.items():
        print(f"  {key:<10}: {value}")

    # we recompute every method on the data we got, and compare with the control info
    # that client 1 computed, because the gateway never changes the control info
    results = check_all(data, control)
    if not brief:
        for r in results:
            print(f"\n  [{r['method']}]")
            for step in r["steps"]:
                print("    " + step)

    print_summary(sensor_id, data, results)


def main():
    parser = argparse.ArgumentParser(description="Client 2: monitoring center")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=MONITOR_PORT)
    parser.add_argument("--brief", action="store_true",
                        help="hide the calculation steps, show only the packet and the table")
    args = parser.parse_args()

    print("=" * 60)
    print("CLIENT 2 - MONITORING CENTER")
    print(f"Gateway: {args.host}:{args.port}")
    print("=" * 60)

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.connect((args.host, args.port))
        print(f"Connected to the gateway {args.host}:{args.port}, waiting for packets...")

        count = 0
        while True:
            payload = recv_msg(s)
            if payload is None:
                # the gateway closed, it means the sensor finished
                break
            count += 1
            show_packet(payload, count, args.brief)

    print(f"\nGateway closed the connection. {count} packet(s) received.")


if __name__ == "__main__":
    main()
