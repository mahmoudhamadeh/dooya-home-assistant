# Roadmap

What is planned, grouped by what it touches, and what is still unknown.

## Learn-mode module for the motor

The main planned addition. Pairing always needs someone to press P on the remote or the button on the motor: neither the
stock hub nor the J3 protocol can put a motor in learn mode. A small module inside the motor's end cap would press that
button on command, making pairing fully remote, even after a factory reset.

```mermaid
flowchart LR
    DL[Dooya Local] -->|Thread| T
    subgraph CAP[Motor end cap]
      T[nRF54L15 module] --> Q[MOSFET] --> S1[Learn button S1]
      V[Motor 3.3 V] --> L[3.0 V regulator] --> T
    end
    S1 --> M[Motor goes into learn mode]
    DL -->|then opens the pairing window| H[Hub]
```

| Item | State |
| --- | --- |
| Concept: a MOSFET across the learn button, powered by the motor | Decided |
| Learn button measured | 3.3 V across it |
| Board: 18 mm disc, Murata Type 2NR (nRF54L15), 3.0 V low-power regulator, 32 kHz crystal, SWD pads | Designed (Rev 3.1) |

- [ ] Confirm which side of the button is ground
- [ ] Confirm the motor's 3.3 V stays on in sleep, and its level while running and charging
- [ ] Build one board and test its radio range inside a closed end cap
- [ ] Firmware: sleepy Thread device with one authenticated "learn" command
- [ ] Dooya Local: a **Learn mode** button, pressed automatically by the pairing windows

The design files will be published here once a board has been tested.

## Home Assistant

- [x] One device per blind, with permanent identity
- [x] Two hubs per blind, with routing and failover
- [x] Same-motor check before linking, and a route check for the whole house
- [x] Manual merge of two blinds
- [x] Battery % from the motor, and a "too low to open" alert
- [ ] Do not count the first standby miss right after a Home Assistant restart
- [ ] Offline test for a re-pair that ends in a new radio ID
- [ ] HACS packaging and versioned releases

## Firmware

- [x] Queue, retries, repeat guard, limit setup, pairing, standby polling
- [x] Full 16-byte status sent to Home Assistant
- [ ] Move from the OTA password to encrypted updates with the API key
- [ ] Login for the hub's web page, or off by default
- [ ] Ask for the motor model again when the reply is cut off

## Hardware

- [x] Controller V5 carrier board and enclosure
- [x] Second type of radio board
- [ ] Reports from other Dooya radio boards and motors

## Open questions

| Question | What is known |
| --- | --- |
| What corrupts a motor's limits? | Seen on 3 roller motors. Bursts of commands, unsaved limit setups and read queries did not reproduce it. Suspects: low battery, long idle time, actions from the remote. The alerts now show the time it starts |
| How many hubs and remotes can one motor hold? | A remote and two hubs work together |
| What do `b5`, `b8`, `b9`, `b12`, `b14` and `b15` mean? | See [Protocol](PROTOCOL.md#status-pz1002) |
| What are all the `b1` values? | `03` and `04` after an obstacle stop, `06` on a nearly flat battery |
