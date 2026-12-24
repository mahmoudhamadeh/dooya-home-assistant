# Home Assistant integration

**Dooya Local** (`dooya_local`) turns the hubs' events into one device per blind. One entry covers the whole house,
however many hubs you have.

## Entities per blind

| Entity | Type | Notes |
| --- | --- | --- |
| *(the blind's name)* | Cover | Open, close, stop, set position. 100 = open |
| Favorite | Button | Go to the favorite position |
| Battery | Sensor | The motor's own percentage. Attribute `source` is `motor`, or `voltage estimate` if the hub does not send the full status |
| Controller | Select | **Auto**, or prefer one hub. Only with two or more hubs |
| **Limits and favorite** | | |
| Adjust top limits, Adjust bottom limits | Button | Start limit setup |
| Up step, Down step, Up nudge, Down nudge | Button | Move during limit setup |
| Write limits | Button | Save the limit here |
| Write preferred position | Button | Save the favorite here |
| **Pairing** | | |
| Re-pair this blind | Button | For a blind that stopped answering |
| Pair with another controller | Button | Add a second hub. Only with two or more hubs |
| **Diagnostics** | | |
| Radio ID | Sensor | Every hub's ID for this blind. Attributes: signal, misses, last reply, hub in use, last pairing result |
| RF signal | Sensor | Signal on the hub in use; both hubs in the attributes |
| Battery voltage, Last seen | Sensor | |
| Limits | Sensor | Set, adjusting, or which one is missing |
| Missed replies | Sensor | A running total. Watch whether it grows |

## Alerts per blind

| Alert | Turns on when | Clears when |
| --- | --- | --- |
| Battery too low to open | The motor reports 10 % or less | It reports 15 % or more |
| Stops short | The motor stopped more than 3 % from where it was sent | It reaches a target again |
| Obstacle | The motor stopped on an obstacle | It moves again |
| Power supply | The motor reports low or high supply power | It moves again |
| Motor fault | The motor reports a hall sensor fault | It moves again |

Each hub also has a **Pairing mismatch** alert. It lists blinds Home Assistant knows but the radio board does not.

## The Configure menu

**Settings → Devices & services → Dooya Local → Configure**

### Pair a new blind

Choose a hub, press **P twice** on the blind's remote, then give it a name and area. The wizard then offers to pair the
same blind with your other hub, if you have [two](TWO_CONTROLLERS.md).

- If the motor is already paired with that hub, the wizard says which blind it is and changes nothing.
- A motor without limits, such as one just factory reset, must have them set before a second hub can be added.

### Merge two blinds

For one motor that ended up as two blinds. Choose the blind to keep and the one to merge into it. Home Assistant reads
both and merges only if they are the same motor. If one does not answer, it asks you first. The kept blind keeps its
name, history and Matter tile. Nothing is sent that changes the motors or the radio boards.

## Actions

| Action | Use |
| --- | --- |
| `dooya_local.check_routes` | Reads every blind through each of its hubs and reports whether they are the same motor. Takes 20-45 s. Run it after a pairing session |
| `dooya_local.pair` | Open a pairing window on a hub |
| `dooya_local.add_blind` | Add a blind already paired on the radio board, by its radio ID |
| `dooya_local.link_radio_id` | Attach a radio ID to a blind by hand. **It does not check that it is the same motor**; prefer **Merge two blinds** |
| `dooya_local.unlink_radio_id` | Stop using a hub for a blind, optionally unpairing it there |

`check_routes` returns:

```yaml
blinds:
  Office:
    verdict: same motor
    routes:
      controller 1: ABC
      controller 2: XYZ
```

## Where to see pairing results

Every pairing result is written to the **Logbook** and to the blind's **Activity** card. The latest is also in the
**Radio ID** attributes, as `last_re_pair`.

## Google Home, Apple Home and Homey

The covers are standard Home Assistant shades, so any Matter bridge works. This project uses the
[Home-Assistant-Matter-Hub](https://github.com/riddix/home-assistant-matter-hub) add-on.

- Expose only the **cover** entities. The buttons and sensors would clutter the apps.
- A blind paired with two hubs is still one tile.
- Name and place the blinds in Home Assistant before bridging them.

## Good to know

- **Connected via:** Home Assistant allows one parent per device, so a blind is listed under the hub it uses now. Its
  **Radio ID** shows every hub.
- **Deleting a blind's device** unpairs it from every hub. To recover a blind that stopped answering, use
  **Re-pair this blind** instead.
- Dooya Local stores its data in `/config/.storage/dooya_local.<entry id>`, which is part of a normal Home Assistant
  backup.
