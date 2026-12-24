#!/usr/bin/env python3
"""Passive J3 UART listener. READ-ONLY: it never transmits.

Wire ONE J3 line to the listener's RX pin (Pico debugprobe: GP5) plus GND.
Do not connect the listener's TX pin.

  python -I tools/j3_listen.py COM4 --scan
      Try common baud rates, report which one decodes clean "!XXX...;" frames.
  python -I tools/j3_listen.py COM4 --baud 9600 --seconds 60 --out j3-capture.txt
      Log every frame as hex + text. Bytes after ';' and before the next '!'
      stay attached to the frame, which shows the unknown trailing byte.
"""
import argparse
import re
import time

import serial  # pyserial (installed with esptool)

BAUDS = [9600, 19200, 38400, 57600, 115200, 4800, 2400, 230400]
FRAME = re.compile(rb"![0-9A-Z]{3}[ -~]{0,48};\x00?")


DTR = True  # debugprobe (Pico) only forwards UART data while DTR is set; use --no-dtr on CH340-style adapters


def open_port(port, baud):
    s = serial.Serial()
    s.port, s.baudrate, s.timeout = port, baud, 0.2
    s.dtr = DTR  # Pico debugprobe: required. CH340 programmers: pass --no-dtr (DTR drives reset/boot)
    s.rts = False
    s.open()
    return s


def scan(port, secs):
    best = (None, -1)
    for baud in BAUDS:
        with open_port(port, baud) as s:
            s.reset_input_buffer()
            buf, t = b"", time.time()
            while time.time() - t < secs:
                buf += s.read(256)
        n = len(FRAME.findall(buf))
        print(f"{baud:>7} baud: {len(buf):5} bytes, {n:3} clean frames  sample={buf[:50]!r}")
        if n > best[1]:
            best = (baud, n)
    print("best:", best if best[1] > 0 else "none - check wiring/GND or try the other J3 line")


def listen(port, baud, secs, out):
    fh = open(out, "a", encoding="utf-8") if out else None
    cur, t_start = b"", time.time()

    def emit(frame, t):
        stamp = time.strftime("%H:%M:%S", time.localtime(t)) + f".{int(t * 1000) % 1000:03d}"
        line = f"{stamp}  {frame.hex(' ')}  {frame!r}"
        print(line)
        if fh:
            fh.write(line + "\n")
            fh.flush()  # write through, so stopping early never loses lines

    with open_port(port, baud) as s:
        t0 = time.time()
        while secs <= 0 or time.time() - t0 < secs:
            data = s.read(256)
            now = time.time()
            for i in range(len(data)):
                c = data[i:i + 1]
                if c == b"!" and cur:
                    emit(cur, t_start)
                    cur = b""
                if not cur:
                    t_start = now
                cur += c
    if cur:
        emit(cur, t_start)
    if fh:
        fh.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("port")
    ap.add_argument("--scan", action="store_true")
    ap.add_argument("--scan-seconds", type=float, default=4.0)
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--seconds", type=float, default=60.0, help="0 = run until Ctrl+C")
    ap.add_argument("--out")
    ap.add_argument("--no-dtr", action="store_true", help="keep DTR low (CH340-style adapters wired to reset/boot)")
    a = ap.parse_args()
    global DTR
    DTR = not a.no_dtr
    if a.scan:
        scan(a.port, a.scan_seconds)
    else:
        listen(a.port, a.baud, a.seconds, a.out)


if __name__ == "__main__":
    main()
