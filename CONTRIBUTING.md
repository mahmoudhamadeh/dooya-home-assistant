# Contributing

Reports from other Dooya hubs, radio boards and motors are the most useful contribution. Please include:

- The radio board's label and its reply to `!BR1v?;` (the **Radio board firmware** sensor).
- The motor model (shown on the blind's device page).
- For a problem: the hub's log around it (`http://<hub name>.local/`), and any **Stops short** or **Obstacle**
  attributes.

Never post a flash dump or a network capture of a stock hub: they contain its cloud certificate and token. Remove your
`secrets.yaml` values and Wi-Fi name from logs.

Code changes:

- Keep the firmware's safety rules (see [Firmware](docs/FIRMWARE.md#safety-rules)).
- Run `python tests/test_pairing_logic.py`, and add a case for any change to the pairing, merge or battery rules.
- Say how you checked the change on real hardware.
