"""Shared things for the 3 programs: ports, framing, packet format, display helpers."""

import struct

SENSOR_PORT = 5000
MONITOR_PORT = 5001
DEFAULT_HOST = "127.0.0.1"

# latin-1 and not utf-8, because after a bit flip we can get bytes above 127
# and in latin-1 every byte from 0 to 255 is one valid character
ENCODING = "latin-1"

# the control field is always written in this order
CONTROL_ORDER = ["2DPARITY", "HAMMING", "CHECKSUM"]


def send_msg(sock, payload: bytes):
    """Send one message: 4 bytes of length, then the payload."""
    # we send the length first (4 bytes) so the other side knows how much to read,
    # because TCP can cut our message or glue two messages together
    sock.sendall(struct.pack("!I", len(payload)) + payload)


def recv_exact(sock, n: int):
    """Read exactly n bytes, or return None if the other side closed."""
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            # empty recv means the peer closed the connection
            return None
        buf += chunk
    return buf


def recv_msg(sock):
    """Read one framed message and return its payload, or None on close."""
    header = recv_exact(sock, 4)
    if header is None:
        return None
    (length,) = struct.unpack("!I", header)
    if length == 0:
        return b""
    return recv_exact(sock, length)


def build_packet(sensor_id: str, data: bytes, control: dict) -> bytes:
    """Build SENSOR_ID|DATA|CONTROL as bytes."""
    keys = [k for k in CONTROL_ORDER if k in control]
    # if one day there is an extra key we keep it, just after the known ones
    keys += [k for k in control if k not in CONTROL_ORDER]
    control_str = ";".join(f"{k}:{control[k]}" for k in keys)
    return sensor_id.encode(ENCODING) + b"|" + data + b"|" + control_str.encode(ENCODING)


def parse_packet(payload: bytes):
    """Split a packet into (sensor_id, data, control dict)."""
    text = payload.decode(ENCODING)
    # the sensor id never has a "|" so the first one is the end of the id,
    # and the control field never has a "|" so the last one is the start of it.
    # this way the data in the middle can contain anything, even after corruption
    sensor_id, rest = text.split("|", 1)
    data, control_str = rest.rsplit("|", 1)

    control = {}
    for part in control_str.split(";"):
        if not part:
            continue
        key, _, value = part.partition(":")
        control[key] = value
    return sensor_id, data.encode(ENCODING), control


def show_bytes(data: bytes) -> str:
    """Printable ASCII as is, any other byte as \\xNN."""
    out = []
    for b in data:
        if 32 <= b <= 126:
            out.append(chr(b))
        else:
            out.append(f"\\x{b:02X}")
    return "".join(out)


def to_bits(data: bytes) -> str:
    """Each byte as 8 bits, separated by spaces."""
    return " ".join(f"{b:08b}" for b in data)
