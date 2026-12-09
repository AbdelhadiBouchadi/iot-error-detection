"""Client 1: the IoT sensor node. It builds a reading and sends it to the gateway."""

import argparse
import random
import socket

from common.detection import METHOD_NAMES, encode_all
from common.protocol import (
    DEFAULT_HOST, ENCODING, SENSOR_PORT, build_packet, send_msg, show_bytes,
)

SAMPLE_DATA = "TEMP=28.5;HUM=65;AIR=42"


def random_reading(rng: random.Random) -> str:
    """Make a random but realistic sensor reading."""
    temp = rng.uniform(15.0, 40.0)
    hum = rng.randint(20, 95)
    air = rng.randint(0, 150)
    pres = rng.uniform(980.0, 1040.0)
    return f"TEMP={temp:.1f};HUM={hum};AIR={air};PRES={pres:.1f}"


def typed_reading() -> str:
    """Ask the user for each value and build the reading."""
    print("Type each value (leave it empty to skip it):")
    fields = []
    for name in ["TEMP", "HUM", "AIR", "PRES"]:
        value = input(f"  {name} = ").strip()
        if value:
            fields.append(f"{name}={value}")
    return ";".join(fields)


def send_reading(sock, sensor_id: str, text: str, count: int, brief: bool):
    """Compute the control info, build the packet for one reading, print it and send it."""
    # errors="replace" so a strange typed character becomes "?" and not a crash
    data = text.encode(ENCODING, errors="replace")
    control, steps = encode_all(data)
    packet = build_packet(sensor_id, data, control)

    print(f"\n[Packet #{count}]")
    if not brief:
        # we show how each control value was computed, so the receiver side can be compared
        print(f"  Data: {show_bytes(data)}  ({len(data)} bytes)")
        for key, lines in steps.items():
            print(f"\n  [{METHOD_NAMES[key]}]")
            for line in lines:
                print("    " + line)
        print()
    print(f"  Sensor ID : {sensor_id}")
    print(f"  Data      : {show_bytes(data)}  ({len(data)} bytes)")
    for key, value in control.items():
        print(f"  {key:<10}: {value}")
    print(f"  Packet    : {show_bytes(packet)}")
    print(f"  Length    : {len(packet)} bytes (+ 4 bytes of length prefix)")

    send_msg(sock, packet)
    print("  Sent to the gateway.")


def menu() -> str:
    print("\nWhat do you want to send?")
    print("  1. sample reading (" + SAMPLE_DATA + ")")
    print("  2. random reading")
    print("  3. type my own values")
    print("  q. quit")
    return input("> ").strip().lower()


def main():
    parser = argparse.ArgumentParser(description="Client 1: IoT sensor node")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=SENSOR_PORT)
    parser.add_argument("--sensor-id", default="SENSOR01")
    parser.add_argument("--seed", type=int, default=None, help="seed for the random readings")
    parser.add_argument("--auto", type=int, default=0, metavar="N",
                        help="send the sample reading N times without the menu, then quit")
    parser.add_argument("--brief", action="store_true",
                        help="hide the calculation steps, show only the packet")
    args = parser.parse_args()

    rng = random.Random(args.seed)

    print("=" * 60)
    print("CLIENT 1 - IoT SENSOR NODE")
    print(f"Gateway: {args.host}:{args.port}   Sensor ID: {args.sensor_id}")
    print("=" * 60)

    # one connection for the whole session, so Wireshark shows only one handshake
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.connect((args.host, args.port))
        print(f"Connected to the gateway {args.host}:{args.port}")

        count = 0
        if args.auto > 0:
            for _ in range(args.auto):
                count += 1
                send_reading(s, args.sensor_id, SAMPLE_DATA, count, args.brief)
        else:
            while True:
                choice = menu()
                if choice == "1":
                    text = SAMPLE_DATA
                elif choice == "2":
                    text = random_reading(rng)
                elif choice == "3":
                    text = typed_reading()
                    if not text:
                        print("Nothing typed, nothing sent.")
                        continue
                elif choice == "q":
                    break
                else:
                    print("Unknown choice.")
                    continue
                count += 1
                send_reading(s, args.sensor_id, text, count, args.brief)

        # shutdown sends our FIN, so the server sees the end and can close the monitor side too
        s.shutdown(socket.SHUT_WR)

    print(f"\nConnection closed. {count} packet(s) sent.")


if __name__ == "__main__":
    main()
