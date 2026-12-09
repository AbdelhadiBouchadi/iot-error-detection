"""Server: the IoT gateway. It receives packets from the sensor and forwards them to the monitor."""

import argparse
import socket

from common.protocol import (
    MONITOR_PORT, SENSOR_PORT, build_packet, parse_packet, recv_msg, send_msg, show_bytes,
)

BIND_HOST = "0.0.0.0"


def process_data(data: bytes):
    """Corruption step on the data field. For now it changes nothing."""
    return data, {"type": "No error"}


def open_listener(port: int):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    # so we can restart the server right away without "address already in use"
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind((BIND_HOST, port))
    s.listen(1)
    return s


def handle_packet(payload: bytes, monitor_conn, count: int):
    """Parse one packet, process the data, rebuild it and forward it to the monitor."""
    sensor_id, data, control = parse_packet(payload)

    print(f"\n[Packet #{count}] received ({len(payload)} bytes)")
    print(f"  Sensor ID : {sensor_id}")
    print(f"  Data      : {show_bytes(data)}")
    for key, value in control.items():
        print(f"  {key:<10}: {value}")

    new_data, info = process_data(data)
    print(f"  Injection : {info['type']}")

    # the server only touches the data, the control info stays exactly like client 1 sent it
    packet = build_packet(sensor_id, new_data, control)
    send_msg(monitor_conn, packet)
    print(f"  Forwarded to the monitor: {show_bytes(packet)}")


def main():
    parser = argparse.ArgumentParser(description="Server: IoT gateway")
    parser.add_argument("--monitor-port", type=int, default=MONITOR_PORT)
    parser.add_argument("--sensor-port", type=int, default=SENSOR_PORT)
    args = parser.parse_args()

    print("=" * 60)
    print("SERVER - IoT GATEWAY")
    print(f"Monitor port: {args.monitor_port}   Sensor port: {args.sensor_port}")
    print("=" * 60)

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

                count = 0
                while True:
                    payload = recv_msg(sensor_conn)
                    if payload is None:
                        print("\nSensor closed the connection.")
                        break
                    count += 1
                    try:
                        handle_packet(payload, monitor_conn, count)
                    except OSError as e:
                        print(f"\nCould not forward to the monitor ({e}). Stopping.")
                        break

            # when the sensor leaves we close the monitor too, so it gets a FIN and exits
            print("Closing the monitor connection.")

    print(f"Gateway stopped. {count} packet(s) forwarded.")


if __name__ == "__main__":
    main()
