# DobotHub
DobotHub standardization of python library for usage of Dobot Magician and additional components.

## ✨ Features
- Serial communication with the Dobot Magician based on the Communication Protocol V1.1.5
- Automatic port detection (`find_port()`)
- Motion: homing, absolute and relative point-to-point moves (joint or straight-line), safe moves (up, across at a safe height, down), path following, jog, speed settings
- End effectors: gripper, suction cup, laser
- Peripherals: conveyor belt (speed in mm/s, move by distance), IR sensor (light barrier), color sensor
- Digital inputs: configure an EIO pin as input and read its level (`io_di_enable()`, `get_io_di()`)
- Sliding rail kit: enable/disable, read position, speed, absolute/relative moves, jog, combined arm + rail moves
- Alarm handling (`get_alarms()`, `get_alarm_codes()`, `clear_alarms()`, `check_alarms()`)
- Error handling: every error is a `DobotError` with a clear message (connection, timeout, invalid response, alarm, position not reached, invalid argument)
- `wait()` raises `DobotAlarmError` on an alarm and `DobotTimeoutError` after 10 s without progress instead of hanging
- Test suite with unit tests (no hardware) and hardware tests

## 🏗️ Project structure
```
DobotHub/
├── src/DobotHub/
│   ├── dobot.py        # user-facing API (Dobot class, find_port)
│   ├── client.py       # one method per protocol command
│   ├── message.py      # packet framing and checksum
│   ├── parser.py       # byte <-> Python conversion per message ID
│   ├── types.py        # Position, Joints, Pose, MODE_PTP, sensor ports
│   └── exceptions.py   # DobotError and its subclasses (connection, timeout, protocol, alarm, value)
├── tests/
│   ├── unit/           # tests without hardware
│   └── hardware/       # tests with a connected Dobot (--dobot)
├── CHANGELOG.md        # documented changes
└── pyproject.toml
```

## 📦 Getting started
### 🚀 Prerequisites
- Python >= 3.10
- [pyserial](https://pypi.org/project/pyserial/) >= 3.5 (installed automatically)
- Dobot Magician with USB cable; on Windows the USB serial driver of the Dobot must be installed
- Optional for development: `pytest`, `ruff` (`pip install -e ".[dev]"`)

### 🔌 Hardware setup
- Connect the Dobot via USB. `Dobot()` detects the port automatically (`find_port()`, by USB vendor ID);
  pass it explicitly if several devices are connected or detection fails, e.g. `Dobot("COM5")`.
- Default sensor ports used by the API (`types.py`):

| Accessory | Port / index |
|---|---|
| IR sensor (light barrier) | `GP4` |
| Color sensor | `GP2` |
| Conveyor belt | stepper 1 (`index=0`) |
| Sliding rail kit | rail port on the base; enable with `rail_enable()` (`version=0` for kit V1, `1` for V2) |

If `get_color()` returns `(1, 0, 0)` for every color, even without an object, check that the color sensor is plugged
into the socket labelled GP2 on the Dobot. The sensor LED is also on in the wrong socket.

## 📖 Usage
### 1. Install the repository
Install the package directly from GitHub using `pip`:

```bash
pip install git+https://github.com/anika-dot/DobotHub.git
```

### 2. Import the package
After installation, you can import the required modules in your Python script:

```python
import DobotHub
```

### 3. Use the package
You can now use the functions and classes provided by the repository:

```python
from DobotHub import dobot
```

### Moving the arm
All move functions take Cartesian coordinates: `x, y, z` in mm, `r` (end effector rotation) in degrees.
`move_*` uses joint interpolation (fast, slightly curved path), `slide_*` moves on a straight line.

```python
from DobotHub.dobot import Dobot

bot = Dobot()                          # port detected automatically
bot.move_to(250, 0, 50, 0)             # absolute, joint interpolation
bot.slide_to(250, 0, 20, 0)            # absolute, straight line (e.g. lowering onto an object)
bot.move_to_relative(0, 0, 30, 0)      # 30 mm up from the current position
bot.slide_to_relative(20, 0, 0, 0)     # 20 mm in x on a straight line
```
`move_to(..., mode=MODE_PTP.<mode>)` accepts any other PTP mode from `DobotHub.types`, e.g. `JUMP_XYZ`.

### Error handling
All errors raised by DobotHub are subclasses of `DobotError` (`DobotHub.exceptions`):

| Exception | Raised when | Extra attribute |
|---|---|---|
| `DobotConnectionError` | no Dobot found, port cannot be opened, connection closed or lost | `port` |
| `DobotTimeoutError` | the Dobot does not respond within 2 s, the response is incomplete, or `wait()` sees no progress | |
| `DobotProtocolError` | invalid response (wrong header, checksum, length or message ID) | `message_id` |
| `DobotAlarmError` | an alarm is active during a command with `wait=True`, or in `wait()` / `check_alarms()` (codes also via `get_alarm_codes()`) | `alarms` (bitmask) |
| `DobotPositionError` | `follow_path()` / `follow_path_relative()` with `wait=True`: the arm stops more than `path_tolerance` (2 mm) away from the end point without an alarm | `expected`, `actual` (x, y, z) |
| `DobotValueError` | invalid argument, checked before anything is sent: coordinates that are not numbers, unknown `mode`, port or jog axis, `speed()` outside 1-100, invalid path points (also a `ValueError`) | |

```python
from DobotHub.dobot import Dobot
from DobotHub.exceptions import DobotAlarmError, DobotConnectionError, DobotError

try:
    bot = Dobot("COM8")
except DobotConnectionError as e:
    print(e)                     # Cannot open port COM8. Check the port and ...
    raise SystemExit

try:
    bot.move_to(500, 0, 50, 0)   # unreachable
except DobotAlarmError as e:
    print(e)                     # ... (alarm codes: 0x11). Reset them with clear_alarms().
    bot.clear_alarms()
```

### Example: safe move
```python
from DobotHub.dobot import Dobot

bot = Dobot("COM5")
bot.safe_move(250, 50, 20, 0)              # up to 100 mm, across, down to z = 20
bot.safe_move(200, 0, 30, 0, safe_z=80)    # custom travel height for this move
bot.safe_z = 120                           # change the default travel height
```
All three parts are linear moves (`MOVL_XYZ`). The travel height must be reachable at the start and target
position, otherwise `DobotAlarmError` is raised. Each part is only sent after the previous one succeeded, so the arm
never lowers after a failed horizontal move. With `wait=False`, only the last part (down) is not waited for.

### Waiting and timeout
Commands with `wait=True` block until the Dobot has finished them. If neither the queue nor the arm/rail
position changes for `bot.wait_timeout` seconds (default 10 s), `wait()` raises `DobotTimeoutError`,
e.g. if the arm is blocked. On an alarm, e.g. an unreachable target, it stops the arm, discards all queued commands
and raises `DobotAlarmError`. Until `clear_alarms()` is called, no further command is executed (not even `conveyor_stop()`).
`Dobot()` clears old alarms when connecting. `clear_alarms()` also stops the arm and discards all queued commands,
so send them again afterwards. Long moves do not time out as long as the arm or rail moves.
The Dobot reports no position change while homing, so `bot.home_timeout` (default 120 s) applies there.
```python
from DobotHub.exceptions import DobotAlarmError, DobotTimeoutError

bot.wait_timeout = 20                      # change the default
try:
    bot.safe_move(250, 50, 20, 0)
except DobotAlarmError as e:
    print(e)                               # shows the alarm codes
    bot.clear_alarms()
except DobotTimeoutError as e:
    print(e)
```

### Example: sliding rail kit
```python
from DobotHub.dobot import Dobot

bot = Dobot("COM5")
bot.rail_enable()                          # version=1 for rail kit V2
bot.rail_speed(80, 80)                     # mm/s, mm/s²
bot.home()                                 # also homes the rail while it is enabled

bot.rail_move_to(300)                      # rail to 300 mm, arm keeps its pose
bot.rail_move_relative(-50)                # 50 mm backwards
print(bot.get_rail_pose())                 # -> 250.0

bot.move_with_rail(200, 0, 50, 0, 400)     # arm to (x, y, z, r) and rail to 400 mm together

bot.rail_jog(1)                            # jog forward (-1 = backward)
bot.rail_jog(0)                            # stop

bot.rail_disable()
bot.close()
```

### Example: color sensor
```python
from DobotHub.dobot import Dobot

bot = Dobot()
bot.color_enable()                         # sensor on GP2 (default)
print(bot.get_color())                     # (r, g, b), e.g. (1, 0, 0) = red, (0, 0, 0) = no color detected
bot.color_enable(enable=False)
```

### Example: digital input
The pins of the extension ports have EIO numbers 1-20 (see the I/O table in the Dobot Magician user guide).
```python
from DobotHub.dobot import Dobot

bot = Dobot()
bot.io_di_enable(14)                       # configure EIO 14 as digital input (once)
print(bot.get_io_di(14))                   # True = high, False = low
```

### Without installation
If you don't want to install the package, you can also directly clone it:
```bash
git clone https://github.com/anika-dot/DobotHub.git
```

## 📡 Communication with the Dobot
### Communication protocol
The base of the communication with the Dobot is the Communication Protocol (https://www.alcom.no/wp-content/uploads/2019/11/Dobot-Communication-Protocol-V1.1.5-1.pdf). It contains a list of all commands the Dobot understands. 

### parser.py
The parser.py file translates between raw bytes to python values. It contains a dictionary with all the relevant translations. The dictionary is based on the communication protocol

### message.py
The message.py file builds a structure, that the Dobot can understand the command. It contains functions to send an receive messages from and to the Dobot. It is used by the client file and retreives the information from the parser file.

### client.py
In the client.py file the basic Dobot functions are defined in readable and understandable python language.

### dobot.py
In these files the functions we use in the final script are defined. A function can contain several different basic functions from client.py

## 🌿 Branches
| Branch | Content |
|---|---|
| `main` | library without tests |
| `testing` | `main` plus the folder `tests/` |
| feature branches | new code, created from `main`, deleted after the merge |

```bash
git checkout main
git pull
git checkout -b my-feature             # 1. change code, README and CHANGELOG, commit

git checkout testing
git merge my-feature                   # 2. add tests, run pytest, commit only tests here

# 3. pull request: my-feature -> main

git checkout main
git pull
git checkout testing
git merge main                         # 4. keep testing up to date
```
Fix bugs found while testing on the feature branch and merge it into `testing` again.
Never merge `testing` into `main`, this would bring the tests back.

## 💡 How to add a new function
New user-facing functions go into the `Dobot` class in `dobot.py`. They combine one or more
low-level methods from `client.py`.

**1. Check if the client method exists.** Search `client.py` for the protocol command you need
(see the communication protocol for the message ID). If it exists, go to step 3.

**2. If not, add the protocol command** (only needed for commands not yet implemented):
- `parser.py`: add an entry for the message ID. The list holds four parsers:
  `[getter response, setter response, queued setter response, setter request]` (use `None` if not needed).
- `client.py`: add a method that builds and sends the `Message`

**3. Add the function to `dobot.py`** in the matching section (e.g. `# ----- Laser -----`).
Give it a short English docstring. Commands that are queued on the Dobot should offer a
`wait=True` parameter and call `self.wait()`

**4. Write tests.**
- Unit test in `tests/unit/test_dobot.py` (mocked client, no hardware)
- If the function talks to the robot: hardware test in `tests/hardware/` with a matching marker.
- Run `pytest` – all tests must pass.

**5. Update the documentation.** Add the function to the *Features* list above (if user-facing)
and log the change in [CHANGELOG.md](CHANGELOG.md) under `## [Unreleased]`

## 🐛 Testing
Tests are written as `unittest.TestCase` classes and run with pytest.

```bash
pip install -e ".[dev]"        # or: uv pip install -e ".[dev]"
pytest                         # unit tests only, no Dobot needed
pytest --dobot                 # also run hardware tests (Dobot connected)
pytest --dobot --port COM5     # set the port (default: env DOBOT_PORT, else auto-detect)
pytest --dobot -m "hardware and not motion"   # hardware tests without arm movement
pytest --dobot -m gripper      # only tests for the mounted tool / accessory
```

| Folder | Content | Dobot needed |
|---|---|---|
| `tests/unit/` | parser, message, client (simulated serial port), Dobot API (mocked client), exceptions | no |
| `tests/hardware/` | 01 info (read only) → 02 params → 03 motion → 04 effectors → 05 peripherals → 06 sliding rail | yes |

Markers: `hardware`, `motion`, `gripper`, `suction`, `laser`, `conveyor`, `ir`, `color`, `rail`, `io` (changes the configuration of the EIO pin `DI_ADDRESS`).
Safe positions for the motion tests are defined in `tests/hardware/base.py` (`SAFE_POINT`) – adapt them to your setup.
Known bugs are marked with `xfail(strict=True)`: once a bug is fixed, the test reports `XPASS` and the marker can be removed.
The list of known issues is kept in [CHANGELOG.md](CHANGELOG.md).

## 📜 License 
DobotHub based on [dobot-python](https://github.com/AlexGustafsson/dobot-python)
from Alex Gustafsson (MIT-License). DobotHub itself is also licensed under the MIT License; see [LICENSE](LICENSE).