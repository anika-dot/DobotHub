# Project description
DobotHub: Python library to control the Dobot Magician and its accessories
(gripper, suction cup, laser, conveyor belt, sliding rail, IR sensor, color sensor) via USB/serial.
Based on dobot-python by Alex Gustafsson (MIT). Python >= 3.10, dependency: pyserial.
Protocol reference: Dobot Communication Protocol V1.1.5 (link in README).

## Architecture
- parser.py: byte <-> Python conversion per message ID 
- message.py: packet framing (header, length, control byte, checksum).
- client.py: one method per protocol command (low level).
- dobot.py: user-facing API, combines client methods.
- exceptions.py: DobotError and its subclasses.
- New command: parser entry -> client method -> (optional) dobot.py function -> tests (branch `testing`).
- Changes to code taken over from dobot-python are marked with "Added." in the docstring.

# Commands
- Setup: `uv pip install -e ".[dev]"`
- Unit tests (no hardware, only on branch `testing`): `pytest`
- Hardware tests (only on branch `testing`): `pytest --dobot [--port=COMx] [-m <marker>]`

# Code style
- Functions and classes need a docstring (english, short, 1-2 lines per description).
- Docstrings, comments, test messages, README and CHANGELOG always in English.

# Testing
- The tests exist only on the branch `testing` (folder tests/), not on `main`. Never add tests/ to `main` or a feature branch.
- To test a change: merge the feature branch into `testing`, add or update the tests there and run `pytest` (see Git).
- Framework: pytest, tests written as `unittest.TestCase` classes.
- Every new or changed function gets a unit test in tests/unit/ (FakeSerial / mocked Client).
- Functions that talk to the robot also get a hardware test in tests/hardware/ (with a matching marker).
- Known bugs: test with `@pytest.mark.xfail(strict=True, reason=...)`; remove the marker once fixed.
- Run `pytest` on `testing` before a change is merged into `main`; all tests must pass or xfail.
  If the change is not on `testing` yet, say that it is untested.
- NEVER run `pytest --dobot` yourself: the arm moves. Ask the user to run it.

# Documentation
- README must stay in sync with the library. Update when relevant:
  - Features: new user-facing function in dobot.py
  - Usage: example for new or changed dobot.py functions
  - Hardware setup / Prerequisites: new accessory, port or dependency
  - Project structure: new file or folder
  - Testing: new markers, options or test folders (only in the README on `testing`; on `main` the section just links there)
- Log every change in CHANGELOG.md under `## [Unreleased]`
  (categories: Added / Changed / Fixed / Removed), one line per change:
  `- dobot.py: conveyor_distance() moves belt by mm (host-side timing)`
  Mention the reason when it is not obvious (e.g. "Fixed: ... struct.error on get_alarms()").
- Open bugs are listed under `### Known issues` in CHANGELOG.md. When fixing one: move it to
  `### Fixed` and remove the matching xfail marker in the tests (on `testing`).

# Git
- `main`: library without tests. `testing`: `main` plus tests/. Both are permanent.
- New code: create a feature branch from `main`, change code, README and CHANGELOG there.
- Workflow: feature branch -> merge into `testing`, test -> pull request of the feature branch into `main` -> merge `main` into `testing`.
- Code fixes found while testing go into the feature branch, then merge it into `testing` again. On `testing`, commit only tests
  and the README section Testing.
- NEVER merge `testing` into `main` or a feature branch (it would bring tests/ back).
- Do not commit or push without being asked.