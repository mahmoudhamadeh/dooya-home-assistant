# Architecture

The stock hub is two boards: a main board with an ESP32 that talks to the app and the cloud, and a radio board that
does all the 433 MHz work. They talk over a short serial link on a header called `J3`. This project replaces only the
main board.

## Components

| Layer | Runs on | Owns |
| --- | --- | --- |
| Motor | In the blind | Its limits, favorite, position, battery level, and which hubs and remotes it accepts |
| Radio board | Stock, unmodified | Everything on the air, and the list of motors paired with it (each has a 3-character **radio ID**) |
| `dooya_j3` firmware | XIAO ESP32-C6 | The J3 line: queue, retries, polling, pairing window. Reports events; creates no blind entities |
| Dooya Local | Home Assistant | One device per blind: state, alerts, routing between hubs, pairing safety |
| Matter bridge | Home Assistant add-on | Publishes the covers to Google Home, Apple Home and Homey |

The firmware stays simple on purpose. A blind reached through two hubs must still be one device, and only Home
Assistant sees both hubs.

## One command, start to finish

```mermaid
sequenceDiagram
    participant U as User
    participant L as Dooya Local
    participant F as Hub firmware
    participant R as Radio board
    participant M as Motor
    U->>L: Set position 30 %
    L->>L: Pick the best hub
    L->>F: move(ABC, 30)
    F->>R: !ABCm070#59; + NUL
    R-)M: 433 MHz
    M--)R: received
    R->>F: !ABCm070,R94#59;
    loop every 5 s while moving
        F->>R: !ABCpZ1002?#59;
        R->>F: status
        F->>L: position update
    end
    M--)R: stopped
    R->>F: !ABCr070b000,R94#59;
    F->>L: arrived at 30 %
```

The motor counts 0 as open and 100 as closed. Home Assistant is the other way round, so 30 % becomes `m070`.

## Identity

A blind has two kinds of ID:

- **uid**: permanent, created when the blind is first paired. Every entity is keyed on it.
- **radio ID**: assigned by each radio board. A blind paired with two hubs has two.

So a second hub, or a re-pair that ends in a new radio ID, never creates a new device, entity or Matter tile.

## Routing and failover

This matters only with [two controllers](TWO_CONTROLLERS.md).

A blind paired with one hub uses that hub. With two, Dooya Local ranks them for every command:

1. online first;
2. then hubs that answered last time;
3. then the hub chosen in the blind's **Controller** setting;
4. then the stronger signal. On **Auto**, the hub in use changes only when another is at least 6 dB stronger.

```mermaid
flowchart TD
    C[Command] --> K[Rank the blind's hubs] --> S[Send through the first]
    S --> Q{Motor answered?}
    Q -->|yes| D[Update the blind]
    Q -->|no, or hub offline| N{Another hub left?}
    N -->|yes| S2[Send through the next] --> Q
    N -->|no| E[Count a missed reply]
```

- "No answer" is the radio board's final `Enl`, after the firmware's own retries. A move, stop or favorite is then sent
  through the next hub.
- A motor sends its arrival report only to the hub that sent the command. Dooya Local therefore keeps one state per
  blind and takes the direction from its own command.
- A hub that is not in use for a blind polls it every 60 minutes instead of 10 (**standby**). That keeps the backup
  proven without doubling the radio traffic.
- A miss counts against the blind only if no other hub heard it in the last 15 minutes.

## Pairing safety

Pressing P on the wrong remote while adding a second hub would make one blind's motor a route of another. So a motor
that joins a blind's pairing window is held until it has been identified.

**How two readings are compared.** One motor gives every hub the same 16-byte status:

- Only readings taken at rest count. A motor that has just paired reports "moving" for a while.
- **Full match:** all bytes equal, except `b3` (angle; ignored), `b6`-`b7` (voltage; within 0.05 V) and `b13`
  (battery %; within 3).
- **Partial match**, when a hub does not send the full status: same position, flags and voltage.
- A different motor model never matches.

**What happens to a new radio ID**, in this order:

| # | Condition | Result |
| --- | --- | --- |
| 1 | It matches this blind (a partial match only if nothing else matches) | Linked. On a re-pair it replaces the old ID |
| 2 | It matches exactly one other blind that has no ID on that hub | Linked to that blind instead, and this blind says so |
| 3 | Re-pair only: this blind is silent and the new ID matches nothing | Takes over this blind |
| 4 | Anything else | Kept as a separate blind, never driven as this one |

Dooya Local links as soon as the readings match, reads both sides again every 15 seconds if they do not, and decides
after 90 seconds at the latest. A motor kept apart can be joined later with
[Merge two blinds](HOME_ASSISTANT.md#merge-two-blinds).
