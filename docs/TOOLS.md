# PC tools

Small Python scripts for looking at the J3 link from a PC. They were used to work out and confirm the
[protocol](PROTOCOL.md). You do not need them to build or run a hub, but they help when testing a different radio board.

## Setup

```bash
pip install -r tools/requirements.txt
```

You need a **3.3 V** USB-serial adapter, or a Raspberry Pi Pico running
[debugprobe](https://github.com/raspberrypi/debugprobe). Never connect a 5 V adapter. On the Controller V5 board, use
`J_DBG`.

## Scripts

| Script | Sends? | Use |
| --- | --- | --- |
| `j3_listen.py` | Never | Log one J3 line, or find its baud rate with `--scan` |
| `j3_dual.py` | Never | Log both lines at once with two adapters, showing commands next to replies |
| `j3_query.py` | Read-only queries | Ask the radio board or a blind for information. Refuses anything that moves or pairs |
| `j3_send.py` | One frame, exactly as typed | Bench tests. Refuses frames containing `*` |

## Listening

Connect the adapter's **RX** and **GND** only:

```bash
python tools/j3_listen.py COM4 --baud 115200 --seconds 60 --out j3-capture.txt
```

On J3 `RX` you see the commands, on J3 `TX` the replies. Adapters based on the CH340 may also need `--no-dtr`.

## Checking another radio board

Power the radio board with 3.3 V, with nothing else connected to its `RX`:

```bash
python tools/j3_send.py COM4 "!BR1v?;"
```

`!BR1vB34;` means it is the same radio firmware this project was validated with. No answer means a different protocol, or
swapped TX and RX.

## Rules

- Only one device may drive J3 `RX`. Disconnect or hold in reset the hub's ESP32 before you send anything.
- Movement, limit and pairing frames act on real blinds. Watch the blind, and keep `!ABCs;` (stop) ready.
- Captures from a stock hub's **network** contain its token. Do not share them. J3 captures contain only radio IDs.
