#!/usr/bin/env python3
"""Passive two-way J3 capture. READ-ONLY: never transmits.

  Pico debugprobe GP5  <- J3 TX  (radio -> hub replies)    DTR on
  CH340 board 'TXD' pin <- J3 RX (hub -> radio commands)   DTR off
  (the CH340 board labels are from the ESP's side: its 'TXD' pin is the CH340 input)

  python -I tools/j3_dual.py --seconds 900 --out j3-capture.txt
Lines:  HH:MM:SS.mmm  HUB>  !XXX...;      (command)
        HH:MM:SS.mmm  <RF   !XXX...,Rnn;  (reply)
"""
import argparse
import threading
import time

import serial

lock = threading.Lock()


def reader(port, dtr, tag, secs, fh, stop):
    s = serial.Serial()
    s.port, s.baudrate, s.timeout = port, 115200, 0.1
    s.dtr, s.rts = dtr, False
    s.open()
    cur, t_start, t0 = b"", 0.0, time.time()

    def emit(frame, t):
        stamp = time.strftime("%H:%M:%S", time.localtime(t)) + f".{int(t * 1000) % 1000:03d}"
        text = frame.rstrip(b"\x00").decode("ascii", "replace")
        line = f"{stamp}  {tag}  {text}"
        with lock:
            print(line, flush=True)
            fh.write(line + "\n")
            fh.flush()

    while not stop.is_set() and (secs <= 0 or time.time() - t0 < secs):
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
            if c == b";":  # emit as soon as the frame ends; a trailing NUL is dropped
                emit(cur, t_start)
                cur = b""
            elif c == b"\x00" and not cur.strip(b"\x00"):
                cur = b""
    if cur.strip(b"\x00"):
        emit(cur, t_start)
    s.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rx-port", default="COM4", help="Pico on J3 TX (replies)")
    ap.add_argument("--cmd-port", default="COM6", help="CH340 on J3 RX (commands)")
    ap.add_argument("--seconds", type=float, default=900)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    stop = threading.Event()
    with open(a.out, "a", encoding="utf-8") as fh:
        fh.write(f"# capture start {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        ts = [threading.Thread(target=reader, args=(a.cmd_port, False, "HUB>", a.seconds, fh, stop)),
              threading.Thread(target=reader, args=(a.rx_port, True, "<RF ", a.seconds, fh, stop))]
        for t in ts:
            t.start()
        try:
            for t in ts:
                t.join()
        except KeyboardInterrupt:
            stop.set()


if __name__ == "__main__":
    main()
