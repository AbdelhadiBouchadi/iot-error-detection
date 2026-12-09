"""Server: the IoT gateway. It receives packets from the sensor, corrupts the data and forwards them to the monitor."""

import argparse
import os
import random
import socket
from datetime import datetime

from common.injection import METHODS, burst_error
from common.protocol import (
    MONITOR_PORT, SENSOR_PORT, build_packet, parse_packet, recv_msg, send_msg, show_bytes,
)

BIND_HOST = "0.0.0.0"
LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
LOG_FILE = os.path.join(LOG_DIR, "server_log.txt")

MODE_KEYS = {"none": "0", "bitflip": "1", "insert": "2", "burst": "3"}
# in cycle mode packet 1 gets no error, packet 2 a bit flip, and so on
CYCLE_ORDER = ["0", "1", "2", "3"]


def open_listener(port: int):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    # so we can restart the server right away without "address already in use"
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind((BIND_HOST, port))
    s.listen(1)
    return s


def write_log(lines: list):
    os.makedirs(LOG_DIR, exist_ok=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n\n")


def ask_method() -> str:
    """Show the injection menu and return the key the user picked."""
    print("  Which error do we inject on this packet?")
    for key, (name, _) in METHODS.items():
        print(f"    {key}. {name}")
    while True:
        try:
            choice = input("  > ").strip()
        except EOFError:
            # no keyboard (input closed), so we just forward the packet clean
            return "0"
        if choice in METHODS:
            return choice
        print("  Please type 0, 1, 2 or 3.")


def pick_method(mode: str, count: int) -> str:
    if mode == "ask":
        return ask_method()
    if mode == "cycle":
        return CYCLE_ORDER[(count - 1) % len(CYCLE_ORDER)]
    return MODE_KEYS[mode]


def caret_line(data: bytes, indexes: list) -> str:
    """A line with ^ under the given byte positions of show_bytes(data)."""
    # a non printable byte is shown as \xNN (4 chars), so we can not just use the index,
    # we compute where each byte really starts on the screen
    columns = [len(show_bytes(data[:i])) for i in sorted(set(indexes))]
    line = [" "] * (max(columns) + 1)
    for c in columns:
        line[c] = "^"
    return "".join(line)


def describe(count: int, sensor_id: str, data: bytes, new_data: bytes, info: dict, control: dict) -> list:
    """Build the text block of one packet. The same block goes to the console and to the log."""
    lines = [
        f"[{datetime.now().strftime('%H:%M:%S')}] Packet #{count} from {sensor_id}",
        f"Injection     : {info['summary']}",
        f"Original data : {show_bytes(data)}  ({len(data)} bytes)",
        f"Sent data     : {show_bytes(new_data)}  ({len(new_data)} bytes)",
    ]

    changes = info["changes"]
    if info["type"] == "Character insertion":
        lines.append(" " * 16 + caret_line(new_data, [changes[0]["index"]]))
    elif changes:
        # for a burst we only mark the bytes that really changed
        changed = [c["index"] for c in changes if c["before_bits"] != c["after_bits"]]
        if changed:
            lines.append(" " * 16 + caret_line(new_data, changed))

    if info["type"] == "Burst error":
        lines.append(f"Burst bits    : {info['start_bit']} to {info['start_bit'] + info['length'] - 1}"
                     f" (L = {info['length']})")
        lines.append(f"Flip pattern  : {info['pattern']}  (1 = flipped, first and last always 1)")

    for c in changes:
        label = f"Byte {c['index']}"
        if "before_bits" in c:
            lines.append(f"{label + ' before':<14}: '{c['before_char']}' {c['before_bits']}")
            lines.append(f"{label + ' after':<14}: '{c['after_char']}' {c['after_bits']}")
        else:
            lines.append(f"{label + ' added':<14}: '{c['after_char']}' {c['after_bits']}")

    lines.append("Control info  : forwarded unchanged")
    for key, value in control.items():
        lines.append(f"  {key:<11} : {value}")
    return lines


def handle_packet(payload: bytes, monitor_conn, count: int, mode: str, rng: random.Random, burst_len):
    """Parse one packet, corrupt the data, show it, log it and forward it to the monitor."""
    sensor_id, data, control = parse_packet(payload)
    print(f"\n[Packet #{count}] received from {sensor_id} ({len(payload)} bytes)")

    key = pick_method(mode, count)
    _, func = METHODS[key]
    if func is burst_error:
        new_data, info = burst_error(data, rng, burst_len)
    else:
        new_data, info = func(data, rng)

    lines = describe(count, sensor_id, data, new_data, info, control)
    print("\n".join("  " + line for line in lines))
    write_log(lines)

    # the server only touches the data, the control info stays exactly like client 1 sent it
    packet = build_packet(sensor_id, new_data, control)
    send_msg(monitor_conn, packet)
    print(f"  Forwarded to the monitor ({len(packet)} bytes).")


def main():
    parser = argparse.ArgumentParser(description="Server: IoT gateway")
    parser.add_argument("--monitor-port", type=int, default=MONITOR_PORT)
    parser.add_argument("--sensor-port", type=int, default=SENSOR_PORT)
    parser.add_argument("--seed", type=int, default=None, help="seed for the error injection")
    parser.add_argument("--mode", choices=["ask", "none", "bitflip", "insert", "burst", "cycle"], default="ask",
                        help="ask = menu for each packet, cycle = none, bitflip, insert, burst in turn")
    parser.add_argument("--burst-len", type=int, default=None,
                        help="fixed burst length in bits (default: random from 3 to 12)")
    args = parser.parse_args()

    if args.burst_len is not None and args.burst_len < 1:
        parser.error("--burst-len must be at least 1")

    # without --seed we still pick a seed and print it, so any run can be repeated later
    seed = args.seed if args.seed is not None else random.randrange(1_000_000)
    rng = random.Random(seed)

    print("=" * 60)
    print("SERVER - IoT GATEWAY")
    print(f"Monitor port: {args.monitor_port}   Sensor port: {args.sensor_port}")
    burst_text = args.burst_len if args.burst_len is not None else "random 3 to 12"
    print(f"Mode: {args.mode}   Seed: {seed}   Burst length: {burst_text}")
    print(f"Log file: {LOG_FILE}")
    print("=" * 60)

    write_log([f"Session started {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
               f"  mode={args.mode}  seed={seed}  burst_len={burst_text}"])

    count = 0
    with open_listener(args.monitor_port) as monitor_srv, open_listener(args.sensor_port) as sensor_srv:
        # the monitor must be there first, if not the first packets would have nowhere to go
        print(f"Waiting for the monitor (Client 2) on port {args.monitor_port}...")
        monitor_conn, monitor_addr = monitor_srv.accept()
        with monitor_conn:
            print(f"Monitor connected from {monitor_addr[0]}:{monitor_addr[1]}")

            print(f"Waiting for the sensor (Client 1) on port {args.sensor_port}...")
            sensor_conn, sensor_addr = sensor_srv.accept()
            with sensor_conn:
                print(f"Sensor connected from {sensor_addr[0]}:{sensor_addr[1]}")

                while True:
                    payload = recv_msg(sensor_conn)
                    if payload is None:
                        print("\nSensor closed the connection.")
                        break
                    count += 1
                    try:
                        handle_packet(payload, monitor_conn, count, args.mode, rng, args.burst_len)
                    except OSError as e:
                        print(f"\nCould not forward to the monitor ({e}). Stopping.")
                        break

            # when the sensor leaves we close the monitor too, so it gets a FIN and exits
            print("Closing the monitor connection.")

    print(f"Gateway stopped. {count} packet(s) forwarded.")


if __name__ == "__main__":
    main()
