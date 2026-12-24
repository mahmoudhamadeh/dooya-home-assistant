#!/usr/bin/env python3
"""Send ONE J3 frame to the radio board and print the replies (bench tool).

Wiring (Pico debugprobe on COM4): GP4 (Pico TX) -> J3 RX, GP5 (Pico RX) <- J3 TX, GND <-> GND.
The stock ESP32 must be held in reset (EN -> GND) so only one device drives J3 RX.

  python -I tools/j3_send.py COM4 "!BR1v?;"            # sends "!BR1v?;" + NUL (measured framing)
  python -I tools/j3_send.py COM4 "!BR1v?;" --no-nul   # same frame without the trailing NUL
  python -I tools/j3_send.py COM4 "!ABCpZ1002?;" --wait 3 --log j3-send.txt

Measured link: 115200 8N1. Commands end ';' + 0x00; replies end ';' (no NUL).
Safety: this tool sends exactly what you give it, once. Movement, limit and pair frames are the
caller's responsibility. It refuses any frame with "*": `!000*;` erases the board's whole pairing list.
"""
import argparse
import re
import time

import serial  # pyserial

FRAME_OK = re.compile(r"^![0-9A-Z]{3}[ -~]{1,48};$")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("port")
    ap.add_argument("frame", help='e.g. "!BR1v?;"')
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--wait", type=float, default=2.0, help="seconds to collect replies")
    ap.add_argument("--no-nul", action="store_true", help="omit the trailing 0x00")
    ap.add_argument("--no-dtr", action="store_true", help="keep DTR low (CH340-style adapters)")
    ap.add_argument("--log")
    a = ap.parse_args()

    if not FRAME_OK.match(a.frame):
        raise SystemExit(f"refusing: {a.frame!r} doesn't look like !XXX...;")
    if "*" in a.frame:
        raise SystemExit("refusing: '*' is the radio board's wipe command (erases every pairing)")
    payload = a.frame.encode("ascii") + (b"" if a.no_nul else b"\x00")

    s = serial.Serial()
    s.port, s.baudrate, s.timeout = a.port, a.baud, 0.05
    s.dtr = not a.no_dtr  # Pico debugprobe forwards UART only while DTR is set
    s.rts = False
    s.open()
    time.sleep(0.2)
    s.reset_input_buffer()

    t0 = time.time()
    s.write(payload)
    s.flush()
    buf = b""
    while time.time() - t0 < a.wait:
        buf += s.read(256)
    s.close()

    lines = [f"{time.strftime('%Y-%m-%d %H:%M:%S')}  SENT {payload!r}  ({payload.hex(' ')})"]
    replies = [r for r in re.split(rb"(?=!)", buf) if r]
    if not replies:
        lines.append("  (no reply)")
    for r in replies:
        lines.append(f"  RECV {r!r}  ({r.hex(' ')})")
    out = "\n".join(lines)
    print(out)
    if a.log:
        with open(a.log, "a", encoding="utf-8") as fh:
            fh.write(out + "\n")


if __name__ == "__main__":
    main()
