# IoT error detection over TCP

This is my project for CPE309 Data Communications. I simulate a small IoT network with three Python programs that talk over TCP:

- `client1_sensor.py` is the sensor node. It builds a reading like `TEMP=28.5;HUM=65;AIR=42`, computes the control info of the 3 detection methods and sends one packet to the gateway.
- `server_gateway.py` is the gateway. It receives the packet, corrupts only the DATA field (or not), writes what it did in a log, and forwards the packet to the monitor. The control info stays exactly like the sensor sent it.
- `client2_monitor.py` is the monitoring center. It computes the 3 methods again on the data it received, compares with the control info and prints a result table.

My scenario:

- Error injection on the server: **bit flip**, **character insertion**, **burst error**, and also a **no error** option.
- Error detection on both clients: **2D parity**, **Hamming code** (Hamming(12,8) per byte with one extra overall bit, so it can correct one bit and detect two), **Internet checksum**.

Every program prints its calculation steps, so you can follow what happens on each side.

## Requirements

- Python 3.8 or newer. No external packages, only the standard library.
- Wireshark with Npcap, installed with the loopback adapter option, so it can capture traffic on `127.0.0.1`. In Wireshark I pick the "Adapter for loopback traffic capture" interface and use the filter `tcp.port == 5000 || tcp.port == 5001`.

## How to run

I use three PowerShell terminals, all in the project folder. The order matters: **server first, then Client 2, then Client 1**, because the gateway waits for the monitor before it accepts the sensor.

```powershell
# terminal 1: the gateway, it listens on 5001 (monitor) and 5000 (sensor)
python server_gateway.py

# terminal 2: the monitor
python client2_monitor.py

# terminal 3: the sensor
python client1_sensor.py
```

By default the server asks me for each packet which error to inject, and the sensor shows a menu (sample reading, random reading, or type my own). `q` on the sensor closes everything cleanly.

Useful flags:

| Program | Flag | What it does |
|---|---|---|
| server | `--mode ask/none/bitflip/insert/burst/cycle` | `ask` shows the menu for each packet, `cycle` goes through none, bit flip, insertion, burst in turn |
| server | `--seed N` | same seed gives the same errors again (without it the server picks one and prints it) |
| server | `--burst-len L` | fixed burst length in bits (default random from 3 to 12) |
| client 1 | `--auto N` | send the sample reading N times without the menu, then quit |
| client 1 | `--seed N` | seed for the random readings |
| client 1, client 2 | `--brief` | hide the calculation steps, only the packet and the result |
| clients | `--host IP` | gateway address if it is not on the same machine (default `127.0.0.1`) |

For example, this shows the 4 cases one after the other, and I can repeat it with the same seed:

```powershell
python server_gateway.py --mode cycle --seed 7
python client2_monitor.py
python client1_sensor.py --auto 4
```

The server writes what it injected in `logs/server_log.txt`.

## Packet format and framing

One packet looks like this:

```
SENSOR01|TEMP=28.5;HUM=65;AIR=42|2DPARITY:11001110010001001011111_00101111;HAMMING:1C547517EF32570EF9097D5_01010101110100011011001;CHECKSUM:F43E
```

- `2DPARITY`: one even parity bit per byte (row bits), then `_`, then the 8 column bits.
- `HAMMING`: one hex digit per byte (the check bits p1 p2 p4 p8), then `_`, then one overall parity bit per byte.
- `CHECKSUM`: the 16-bit Internet checksum in hex.

TCP is a stream, it doesn't keep my message boundaries. So before each packet I send its length in 4 bytes (big-endian), and the receiver reads exactly 4 bytes, then exactly that many bytes. The text is encoded in latin-1 and not UTF-8, because after a bit flip a byte can go above 127, and in latin-1 every byte value is still one valid character.

Both connections stay open for the whole session, so in Wireshark I see exactly two TCP connections, one handshake each, and the FIN packets at the end.

## Tests and statistics

```powershell
python -m unittest
```

The tests check the 3 methods against the reference packet above and check the injection functions.

`experiment.py` doesn't use the network. It corrupts the sample data many times with each injection and counts how often each method catches it, so I have real detection rates for the report and not only single live runs:

```powershell
python experiment.py --trials 1000
python experiment.py --trials 1000 --seed 1 --burst-len 8 --csv results.csv
```

It prints the main table (detected / trials for each method, and how many times Hamming really corrected the data), the Hamming details (corrected, miscorrected, detected only), a few examples of the cases each method missed, and a last table with the burst detection rate for each fixed length from 2 to 16 bits.

## Folder layout

```
client1_sensor.py        sensor node (Client 1)
server_gateway.py        gateway, error injection and log
client2_monitor.py       monitoring center (Client 2)
experiment.py            offline detection statistics
common/protocol.py       ports, framing, packet build and parse, byte display
common/detection.py      2D parity, Hamming, Internet checksum (sender and receiver sides)
common/injection.py      no error, bit flip, character insertion, burst error
tests/                   unittest files
logs/                    server log (not in git)
captures/                my Wireshark captures
```
