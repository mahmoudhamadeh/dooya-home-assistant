# Operations and troubleshooting

## Everyday tasks

| Task | How |
| --- | --- |
| Add a blind | Dooya Local → **Configure → Pair a new blind** |
| A blind stopped answering | **Re-pair this blind** on its page, then P twice on its remote. Do **not** delete it |
| Add a second hub to a blind | **Pair with another controller**, then P twice on **that** blind's remote |
| One motor shows as two blinds | **Configure → Merge two blinds** |
| Check all links after pairing | Developer tools → Actions → **Dooya Local: Check routes** |
| Remove a blind | Delete its device. It is unpaired from every hub; the motor keeps its limits |
| Prefer one hub | The blind's **Controller** setting. **Auto** is recommended |
| Charge a blind | Watch **Battery**. At about 10 % a blind may close but refuse to open |

## Troubleshooting

### The hub

| Symptom | Likely cause and fix |
| --- | --- |
| **Radio board firmware** stays empty | TX and RX swapped, `J_3V3` jumper missing, or the radio board not seated or the [wrong way up](HARDWARE.md#fitting-the-radio-board) |
| LED blinks once a second | No Wi-Fi. If the U.FL antenna is not plugged in, `wifi_external_antenna` must be `ALWAYS_OFF` |
| LED blinks double | Wi-Fi works, Home Assistant is not connected |
| Hub online, but no blinds or updates | **Allow the device to perform Home Assistant actions** is off in the ESPHome options |
| **Pairing mismatch** is on | The radio board lost a blind from its list. **Re-pair** the blinds it names |

### Pairing

| Symptom | Likely cause and fix |
| --- | --- |
| "Waiting for blind…", then "Timed out" | The motor was not in learn mode. Press P twice again, close to the blind |
| A blind cannot be paired with a second hub | It has no limits yet. Set both limits first |
| "…is another blind, not this one" | P was pressed on the wrong remote. Nothing is wrong; try again with the right one |
| The new ID was kept as a separate blind | The motor could not be identified in time. Use **Merge two blinds** |

### A blind

| Symptom | Likely cause and fix |
| --- | --- |
| **Stops short**, and it closes but will not open | Flat battery. Charge it |
| **Stops short**, limits are *Set*, and the position flips by about 2 % | Corrupted limits in the motor; see below |
| It runs past its limits | Press **Stop**. If it is not in limit setup, treat it as corrupted limits |
| **Obstacle**, with nothing in the way | Usually a false stop after many quick commands. The next move clears it |
| **Missed replies** keeps growing | Weak signal. Move the hub or add a second one |

**Corrupted limits.** Seen on three roller motors: they refuse part of their travel, or lose their position. Saving new
limits did not help on any motor where it was tried. What fixed all three:

1. Factory-reset the motor (see the blind's manual).
2. Press **Re-pair this blind**, then P twice. The blind keeps its device and history.
3. Set both limits again, then the favorite.
4. Add the second hub again if the blind used one.

The cause is not known yet; see [Open questions](ROADMAP.md#open-questions).

## Logs

| Where | What |
| --- | --- |
| Logbook, or a blind's **Activity** card | Pairing results |
| Settings → System → Logs | Warnings, including why a motor was not linked, with both raw readings |
| `http://<hub name>.local/` | Live hub log with every J3 frame |
| **Last J3 frame** (disabled by default) | The latest frame, for checking a single reply |

## Updating

1. **Back up first**, outside `custom_components`: copy `custom_components/dooya_local`,
   `.storage/dooya_local.*` and your ESPHome folder.
2. **Integration:** replace the folder and restart Home Assistant. A reload is not enough.
3. **Firmware:** replace `my_components/dooya_j3`, then install over Wi-Fi. Update one hub, check it, then the other. The
   blinds stay paired.

## Replacing parts

| Part | Effect |
| --- | --- |
| XIAO | Flash the new one with the same YAML and secrets. The radio board keeps its pairings, but the new XIAO starts with an empty list: run **Add existing blind** (`dooya_local.add_blind`) for each radio ID |
| Radio board | It has its own empty pairing list. Re-pair each blind on that hub, one first to check |

## Security

- The hub's API is encrypted. Updates need the OTA password.
- The hub's **web page has no login**. Anyone on your network can open it and press Pair or Restart. Remove the
  `web_server` block, or add `auth:`, if that matters to you.
- Keep `secrets.yaml` out of any repository.

## Going back to stock

1. Solder the radio board back onto the hub's original main board.
2. Set the hub up again in the vendor app and pair each blind there.

The motors keep their limits.
