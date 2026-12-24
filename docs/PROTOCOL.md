# J3 serial protocol

The protocol between a Dooya hub's main board and its radio board. It is short ASCII, with no checksum, key or session.
It was worked out from the stock hub's own J3 traffic and then confirmed by driving the radio board from our own
controller. Error-code names follow Dooya's [RS485 document](https://github.com/Paul-McGowan/ConnectorBridge)
for the Connector Bridge, which uses the same
frame family.

Everything here was observed on radio boards with firmware `B34`. Items marked *(inferred)* fit all observations but
have no other confirmation.

## Physical layer

| Item | Value |
| --- | --- |
| Interface | UART, 3.3 V, 115200 baud, 8N1 |
| Header `J3` | 6 pins, 2.0 mm pitch: `SLEEP`, `TX`, `RX`, `+3.3V`, `GND`, `ANT` |
| `TX` / `RX` | Named from the radio board's side: its `TX` is our input |
| `SLEEP` | Not used by the stock hub. Leave it unconnected |

## Frames

```text
to the radio board:    !<ID><command>;<NUL>
from the radio board:  !<ID><data>[,R<xx>];
```

- Commands end with `;` plus one NUL byte (`0x00`). Replies end at `;`.
- `<ID>` is 3 characters: a blind's **radio ID** (`ABC` in the examples), `000` for broadcast, or `BR1` for the radio
  board itself.
- **`,R<xx>` means the motor answered over the air.** `xx` is the signal in hex: `dBm = xx / 2 - 134`. Without it, the
  radio board answered by itself.

### Radio IDs

The radio board assigns the ID when a motor pairs. A motor it already knows always gets its old ID back, even after a
motor factory reset. The ID changes only if the board's entry was deleted. Each board assigns its own, so one motor has
a different ID on every hub.

## Commands

Positions are on the motor's scale: `000` = open, `100` = closed.

| Frame | Meaning | Reply |
| --- | --- | --- |
| `!ABCo;` `!ABCc;` `!ABCs;` | Open, close, stop | Echo with `,R`, then an arrival report |
| `!ABCm070;` | Go to 70 % closed | Echo, then an arrival report |
| `!ABCf1;` | Go to the favorite | Echo, then an arrival report |
| `!ABCoA;` `!ABCcA;` | One small step up or down | Echo |
| `!ABCpEoA;` `!ABCpEcA;` | Start adjusting the top or bottom limit | Echo |
| `!ABCpEoH;` `!ABCpEcH;` | Save the top or bottom limit here | Echo |
| `!ABCpEmH;` | Save the favorite here | Echo |
| `!ABCpZ1002?;` | Read the status | `!ABCpZ1002<32 hex>,R<xx>;` |
| `!ABCpZ0811?;` | Read the model | ASCII as hex, e.g. `444D32354C455553` = `DM25LEUS` |
| `!ABCr?;` | Read position and angle | `!ABCr070b000,R<xx>;` |
| `!ABCpVc?;` | Read the battery voltage | `!ABCpVc00725,R<xx>;` = 7.25 V |
| `!000&;` | Pair a motor in learn mode. Repeat every 3 s | `!<new ID>A,R<xx>;`, or `!000Epf;` while no motor is in learn mode |
| `!ABC$;` | Remove a blind from the board. The stock hub sends it twice | `!ABCA;` then `!ABCEnp;` |
| `!BR1v?;` | Radio board firmware | `!BR1vB34;` |

> [!CAUTION]
> `!000*;` erases the radio board's whole pairing list. The stock hub sends it on a factory reset. Every blind must then
> be paired again. Nothing in this repository sends it.

**Arrival report:** when a motor stops it sends `!ABCr<position>b<angle>,R<xx>;` by itself, only to the hub that sent
the command.

## Status (`pZ1002`)

16 bytes. Example: `0E0064B4000A07330200D70000120B44`

| Byte | Meaning |
| --- | --- |
| `b0` | Flags: `0x04` bottom limit set, `0x08` top limit set, `0x10` moving, `0x40` stopped by an obstacle. `0E` = both limits set, idle |
| `b1` | Detail of the last stop, `00` when normal. Seen: `03` and `04` after an obstacle stop, `06` on a motor with 5 % battery that refused to lift |
| `b2` | Position, 0 = open to 100 = closed. Reads 0 during limit setup |
| `b3` | Angle, 0-180. Rollers report it too |
| `b6`-`b7` | Battery voltage × 256: `0733` = 7.20 V |
| `b10` | Favorite position: `0x80` + percent *(inferred)* |
| `b11` | Angle of the favorite *(inferred)* |
| `b13` | Battery %, as the motor estimates it *(inferred)* |
| `b4`, `b5`, `b8`, `b9`, `b12`, `b14`, `b15` | Unknown |

`b13` was identified by comparing 18 motors. It follows the pack voltage on both battery types and drops steeply at the
low end, as a lithium pack does:

| Pack | Voltage → `b13` |
| --- | --- |
| Roller, 2 cells | 7.14 V → 12, 7.19 V → 16, 8.09 V → 95, 8.16 V → 100 |
| Honeycomb, 3 cells | 10.29 V → 5, 12.25 V → 100 |

## Limit setup

```mermaid
stateDiagram-v2
    [*] --> Normal
    Normal --> Adjusting: pEoA (top) or pEcA (bottom)
    Adjusting --> Adjusting: oA / cA step, or o / c then s
    Adjusting --> Normal: pEoH / pEcH saves here
    Adjusting --> Normal: about 2 min without a command, old limits kept
```

- While adjusting, the limit's flag in `b0` is cleared and **the motor ignores its old limits**.
- The echo of `pEoH` or `pEcH` is the proof of a save. Honeycomb motors keep showing the adjusting flags for up to
  3 minutes afterwards.
- `Enc` replies are normal during limit setup.
- The favorite stays at the same physical spot, so its percentage changes when the limits do.
- A motor after a factory reset has no limits and starts in top-limit setup. It cannot be paired with a second hub until
  both limits are saved.

## Error replies

`E` plus two letters. They come from the radio board.

| Code | Meaning | Notes |
| --- | --- | --- |
| `Enl` | No answer from the motor | Comes after the board's own 2-4 s of tries |
| `Ebz` | Busy | Does **not** mean the command was lost: the echo often follows |
| `Enc` | No limits | Also the normal answer during limit setup |
| `Enp` | Not paired with this board | |
| `Epf` | No motor in learn mode | Answer to `!000&;` |
| `Eor`, `Ecr` | Obstacle while opening, closing | |
| `Epl`, `Eph` | Supply power low, high | |
| `Emh`, `Esh` | Hall sensor fault | |
| `Erf` | Refused | Seen when saving one limit while adjusting the other |
| `Edf` | Pairing table full | 30 according to the RS485 document |
| `Eec` | Undefined | Seen when a save was sent twice within 0.3 s |
