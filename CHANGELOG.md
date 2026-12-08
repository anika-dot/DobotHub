# Changelog
All notable changes to DobotHub are documented in this file.
Format based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- Test suite (pytest, `unittest.TestCase` style): unit tests in `tests/unit/` (no hardware) and hardware tests in `tests/hardware/` (run with `--dobot`).
- `tests/conftest.py`: options `--dobot` and `--port`, hardware tests are skipped by default.
- `tests/helpers.py`: `FakeSerial` and frame helpers to test the protocol without a Dobot.
- Pytest markers for hardware tests: `hardware`, `motion`, `gripper`, `suction`, `laser`, `conveyor`, `ir`, `color`.
- `CLAUDE.md` with project, code style, testing and documentation rules.
- `CHANGELOG.md` (this file).
- README: features, project structure, prerequisites, hardware setup and testing sections.
- `exceptions.py`: `DobotError` and `DobotConnectionError`.
- `types.py`: `Position`, `Joints`, `Pose`, `MODE_PTP` and sensor ports `GP1`-`GP5`.
- `dobot.py`: `find_port()` detects the Dobot by USB VID.
- `dobot.py`: high-level API for motion, speed, alarms, gripper, suction cup, laser, conveyor, IR sensor, color sensor, jog and `close()`.
- `client.py`: `close()`, `home()`, `wait_until_done()`, `set_conveyor_speed()` (mm/s to pulses), `get_ir_state()`.
- `exceptions.py`: `DobotTimeoutError`, `DobotProtocolError`, `DobotAlarmError`, `DobotValueError` (also a `ValueError`); every exception has a `default_message`, some store `port`, `message_id` or `alarms`.
- `dobot.py`: `check_alarms()` raises `DobotAlarmError` with the active alarm codes.
- `tests/unit/test_exceptions.py`: default messages, inheritance and attributes of the exceptions.

### Changed
- `client.py`: `get_ir_switch()` takes `port` instead of `index` and sends it as payload.
- Code comments and docstrings translated to English.
- `client.py`: serial port opened with a 2 s read timeout (`READ_TIMEOUT`); before, a missing response blocked forever.
- `client.py`: opening the port, sending on a closed connection and a lost connection raise `DobotConnectionError` instead of `serial.SerialException`.
- `client.py`: `send()` raises `DobotProtocolError` if the response has another message ID than the request.
- `message.py`: `read()` / `parse()` raise `DobotTimeoutError` (no or incomplete response) and `DobotProtocolError` (wrong header, checksum, length or unknown ID) instead of returning `None` or raising `struct.error` / `IndexError`.
- `dobot.py`: `jog()` with an unknown axis raises `DobotValueError` instead of `KeyError`.
- `dobot.py`: `conveyor_distance()` with speed <= 0 raises `DobotValueError` (before: `ZeroDivisionError` or belt running the wrong way).
- `dobot.py`: `find_port()` error message explains what to check.

### Fixed
- `parser.py`: ID 20 (`get_alarms()`) returns the 16 alarm bytes as one int bitmask; before, format `'<B' * 16` -> `struct.error`.
- `client.py`: invalid or missing response raised `AttributeError` (`'NoneType' has no attribute 'params'`); now a `DobotError`.
- `client.py`: `send()` releases the lock if parsing fails (`with self.lock:`); before, all further calls blocked.
- `dobot.py`: `wait()` looped forever on an idle queue (compared with `>` against the current index); now queues `wait(0)` as marker and polls until it is reached.
- `parser.py`: getters for IDs 61-63 (laser, suction cup, gripper state) checked `x[1] == 2`, now `== 1`; `get_end_effector_gripper()` reported grip off after `gripper_close()`.
- `parser.py` / `client.py`: ID 135 (`set_extended_motor_velocity()`) sends speed as int32 instead of float, as in the official Dobot DLL (protocol PDF says float); conveyor did not move.
- `tests/hardware/test_hw_03_motion.py`: jog test waits until the arm has finished decelerating instead of a fixed 0.3 s (arm kept moving ~1 mm after the stop command).

### Removed
- `tests/test_protocol.py` (empty, replaced by `tests/unit/`).

### Known issues
Found by the test suite, marked as `xfail(strict=True)` until fixed:
- `parser.py`: struct format `'<B' * n` instead of `'<' + 'B' * n` for IDs 130, 131, 133, 137, 153-156 and 243 -> `DobotProtocolError` when reading (e.g. `get_io_di()`, `get_color()`), `struct.error` when sending.
- `parser.py`: ID 60 packs 4 floats, `set_end_effector_params()` passes 3.
- `parser.py`: ID 89 expects 6 values, `set_point_to_point_sliding_rail_po_command()` passes 3.
- `message.py`: response to a non-queued setter is parsed with the getter parser -> `DobotProtocolError` on empty response.
- `dobot.py`: default mode of `move_to()` (3 = `JUMP_ANGLE`) and `slide_to()` (4 = `MOVJ_ANGLE`) interpret x, y, z as joint angles (to check).
