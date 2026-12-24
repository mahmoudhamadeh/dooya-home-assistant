# Validation

Everything below was tested on real hardware unless it says otherwise. Dates are 2026.

**Installed system:** 18 blinds (16 rollers, 2 honeycombs), each paired with both hubs, one hub with each radio board.

## Protocol

| Test | Result |
| --- | --- |
| Listening on both J3 lines of a stock hub | 115200 8N1; every command ends with a NUL byte, replies do not |
| Checksum | None: 0 of 6,346 commands from the stock hub carry one |
| Signal formula | `R / 2 - 134` matched 15 of 15 readings taken at the same second |
| First frame from our own controller | Answered at once. No handshake or key |
| Limits and favorite from our own controller | Top, bottom and favorite saved and checked by travel |
| Pairing from our own controller | A motor in learn mode joined within 6 s |
| Honeycomb motor | Same commands as the rollers |
| Second type of radio board | Same firmware reply, same behaviour |
| Battery byte `b13` | Follows the pack voltage across all 18 motors |

## Hub and integration

| Test | Result |
| --- | --- |
| Burn test, 22 scenarios | Double and fivefold presses, reversing and new targets while moving, stop while idle: all correct |
| Bursts of commands 0.3 s apart | 2 false obstacle stops in 7 rounds. Cleared by the next move |
| Limit setup left without saving | The motor leaves it by itself after about 2 min 5 s and keeps its old limits |
| Limits from Home Assistant | Moved and restored to within 1-2 % on a roller; confirmed on a honeycomb |
| Re-pair | Same radio ID, device and history, also after a motor factory reset |
| Blind unusable on the stock hub | Corrupted limits. Fixed by factory reset, re-pair and new limits |
| Honeycomb at 5 % battery | Refused four commands to open. Opened normally after charging |

## Two hubs

| Test | Result |
| --- | --- |
| One motor on two hubs | Works on rollers and honeycombs. Either hub can move it |
| Hub in use unplugged | The command went through the other hub in about 1 s |
| Motor out of the hub's reach (hub in a metal box) | The command went through the other hub after about 5 s |
| P pressed on the wrong remote | Not linked to the wrong blind |
| Two nearly identical blinds | Told apart by their status, where pairing order alone would have crossed them |
| Slow motor after pairing | Answered after about a minute. The check now waits up to 90 s |
| **Check routes** on the installation | All blinds paired with two hubs: `same motor` |

## Radio

| Change | Effect |
| --- | --- |
| 433 MHz whip instead of a 10 cm wire | 6-12 dB better on the nearer blinds |
| 17 cm counterpoise wire on `TP_CP` | 3-6 dB better. Optional |
| Hub moved to a central place | Farthest blind from about -85 to -55 dBm |
| External Wi-Fi antenna, with the move | 14 and 23 dB better on the two hubs |
| Farthest blind at -88 dBm | No missed replies |

## Not tested

- A re-pair that ends in a **new** radio ID (after deleting a blind from the board, or replacing a motor). The code
  handles it, and the offline tests do not cover it.
- Motors other than DM25LEUS and WM24LEUZ, and radio board firmware other than `B34`.
- More than two hubs.

## Automated tests

[`tests/test_pairing_logic.py`](../tests/test_pairing_logic.py) runs the integration's real `hub.py` against a small
stand-in for Home Assistant and replays event sequences taken from real pairings. It needs only Python 3.12:

```bash
python tests/test_pairing_logic.py
```

| Area | Checks |
| --- | --- |
| Pairing safety: right remote, wrong remote, unknown motor, slow motor, silent motor | 10 |
| Merging two blinds: same motor, different motors, no answer, conflict | 4 |
| Battery: motor percentage, low alert, clearing, readings while moving | 4 |
| Limits required before a second hub | 2 |

The stand-in is strict where Home Assistant is: it fails if a timer would run outside the event loop. GitHub runs these
tests and a full ESPHome compile of both hub configurations on every push.
