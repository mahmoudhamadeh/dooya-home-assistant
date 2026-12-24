#!/usr/bin/env python3
"""Send read-only query frames on one adapter, read replies on another.

  CH340 board pin labelled 'RXD' (= CH340 output) -> J3 RX     (COM6, sends)
  Pico GP5 <- J3 TX                                              (COM4, listens)
  Stock ESP32 held in reset (EN -> GND) so only we drive J3 RX.

  python -I tools/j3_query.py "!BR1v?;" "!ABCpZ1002?;" --log j3-query.txt
Only frames ending in '?;' or the exact link checks below are allowed (no movement, no pairing).
"""
import argparse
import re
import time

import serial

SAFE = re.compile(r"^![0-9A-Z]{3}[ -~]*\?;$")
EXTRA = {"!000~01;"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("frames", nargs="+")
    ap.add_argument("--tx-port", default="COM6")
    ap.add_argument("--rx-port", default="COM4")
    ap.add_argument("--wait", type=float, default=3.0)
    ap.add_argument("--log")
    a = ap.parse_args()
    for f in a.frames:
        if not (SAFE.match(f) or f in EXTRA):
            raise SystemExit(f"refusing non-query frame {f!r}")

    tx = serial.Serial(); tx.port, tx.baudrate, tx.timeout = a.tx_port, 115200, 0.05
    tx.dtr, tx.rts = False, False
    rx = serial.Serial(); rx.port, rx.baudrate, rx.timeout = a.rx_port, 115200, 0.05
    rx.dtr, rx.rts = True, False
    tx.open(); rx.open(); time.sleep(0.3); rx.reset_input_buffer()

    out = []
    for f in a.frames:
        payload = f.encode() + b"\x00"
        tx.write(payload); tx.flush()
        t0, buf = time.time(), b""
        while time.time() - t0 < a.wait:
            buf += rx.read(256)
        replies = [r.decode("ascii", "replace") for r in re.split(rb"(?=!)", buf) if r]
        out.append(f"{time.strftime('%H:%M:%S')}  SENT {f}  ->  {' '.join(replies) or '(no reply)'}")
        print(out[-1], flush=True)
    tx.close(); rx.close()
    if a.log:
        with open(a.log, "a", encoding="utf-8") as fh:
            fh.write("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
