"""Client 2: the monitoring center. It receives the packets forwarded by the gateway."""

import argparse
import socket

from common.protocol import DEFAULT_HOST, MONITOR_PORT, parse_packet, recv_msg, show_bytes


def show_packet(payload: bytes, count: int):
    """Parse one received packet and print its fields."""
    sensor_id, data, control = parse_packet(payload)

    print(f"\n[Packet #{count}] received ({len(payload)} bytes)")
    print(f"  Sensor ID : {sensor_id}")
    print(f"  Data      : {show_bytes(data)}  ({len(data)} bytes)")
    for key, value in control.items():
        print(f"  {key:<10}: {value}")


def main():
    parser = argparse.ArgumentParser(description="Client 2: monitoring center")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=MONITOR_PORT)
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
            show_packet(payload, count)

    print(f"\nGateway closed the connection. {count} packet(s) received.")


if __name__ == "__main__":
    main()
