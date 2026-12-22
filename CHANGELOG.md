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
- `dobot.py`: `get_alarm_codes()` returns the active alarm codes as a list (e.g. `[0x11, 0x40]`).
- `dobot.py`: `Dobot()` without port detects it with `find_port()`.
- `dobot.py`: `io_di_enable(address)` and `get_io_di(address)` configure and read a digital input (EIO 1-20); invalid address -> `DobotValueError`, response for another address -> `DobotProtocolError`.
- Pytest marker `io` for hardware tests that change the configuration of an EIO pin.
- `client.py`: `get_io_di(address)` sends the EIO address (as the Dobot DLL; the protocol PDF says empty payload).
- `exceptions.py`: `DobotPositionError` (attributes `expected`, `actual`) when the arm stops away from the expected position without an alarm.
- `dobot.py`: `follow_path()` and `follow_path_relative()` check the end position with `wait=True` and raise `DobotPositionError` if the arm is more than `path_tolerance` (2 mm) away; before, an unfinished path went unnoticed (see Known issues).
- `tests/unit/test_exceptions.py`: default messages, inheritance and attributes of the exceptions.
- `dobot.py`: sliding rail kit API: `rail_enable()`, `rail_disable()`, `rail_enabled()`, `get_rail_pose()`, `rail_speed()`, `rail_move_to()`, `rail_move_relative()`, `rail_jog()`, `move_with_rail()`.
- `client.py`: `get_sliding_rail_status()` (ID 3 getter).
- `dobot.py`: `safe_move()` moves up to a safe height, across and down (three linear moves); default height in `Dobot.safe_z` (100 mm). `JUMP_XYZ` only lifts relative to start/target and cannot use a fixed height.
- `tests/hardware/test_hw_06_rail.py` and pytest marker `rail` for the sliding rail kit.
- README: color sensor example and hint for the wrong socket (`get_color()` always returns `(1, 0, 0)`).

### Changed
- `dobot.py`: arguments are checked before anything is sent; invalid values raise `DobotValueError` (coordinates and offsets not numbers, `mode` not a `MODE_PTP` value, sensor port not GP1/GP2/GP4/GP5, `speed()` outside (0, 100], path points not (x, y, z), conveyor `index` not 0/1, rail `version` not 0/1, negative `delay` or `timeout`). Before, they failed later with `struct.error`, `TypeError` or were sent to the Dobot.
- `CLAUDE.md` / README: workflow with tests on the branch `testing` only (new section *Branches*).
- `client.py`: `get_ir_switch()` takes `port` instead of `index` and sends it as payload.
- `dobot.py`: `wait()` raises `DobotTimeoutError` after `wait_timeout` (default 10 s) without progress (queue index, arm or rail position); before, it hung forever on a stuck queue (e.g. alarm). Optional `timeout` parameter.
- `client.py` / `parser.py`: `set_sliding_rail_status()` is queued by default (`version` defaults to 0); ID 3 got a queued response parser, avoids the empty-response bug of non-queued setters.
- Code comments and docstrings translated to English.
- `client.py`: serial port opened with a 2 s read timeout (`READ_TIMEOUT`); before, a missing response blocked forever.
- `client.py`: opening the port, sending on a closed connection and a lost connection raise `DobotConnectionError` instead of `serial.SerialException`.
- `client.py`: `send()` raises `DobotProtocolError` if the response has another message ID than the request.
- `message.py`: `read()` / `parse()` raise `DobotTimeoutError` (no or incomplete response) and `DobotProtocolError` (wrong header, checksum, length or unknown ID) instead of returning `None` or raising `struct.error` / `IndexError`.
- `dobot.py`: `jog()` with an unknown axis raises `DobotValueError` instead of `KeyError`.
- `dobot.py`: `conveyor_distance()` with speed <= 0 raises `DobotValueError` (before: `ZeroDivisionError` or belt running the wrong way).
- `dobot.py`: `find_port()` error message explains what to check.
- `dobot.py`: `move_to_relative()` uses `MOVJ_XYZ_INC` (joint interpolation) instead of `MOVL_INC`, so all `move_*` are joint moves and all `slide_*` straight-line moves.
- `dobot.py`: `get_alarms()` docstring: returns an int bitmask, not a list.
- `tests/hardware/test_hw_03_motion.py`: tests for the default mode of `move_to()`, the straight path of `slide_to()` and the mm offset of `slide_to_relative()`.
- `client.py` / `dobot.py` / `tests/hardware/test_hw_02_params.py`: removed the "does not work" TODOs and `xfail` markers of the jog parameter setters (IDs 70-72); set and read back verified on hardware.
- `dobot.py`: `wait()` (and every command with `wait=True`) raises `DobotAlarmError` as soon as an alarm is active; before, only a timeout after 10 s or no error at all if the Dobot skipped the command. While homing, alarms are checked at the end.
- `dobot.py`: on an alarm, `wait()` stops and empties the queue before raising `DobotAlarmError`; the Dobot only skips the failed command and would run the remaining ones. Commands run again after `clear_alarms()`.
- `dobot.py`: `safe_move()` sends its three parts one by one and checks for alarms after each, so the arm never lowers after a failed horizontal move; `wait=False` only skips waiting for the last part.
- `dobot.py`: `close()` clears an active alarm first, otherwise belt, gripper and suction cup would not be switched off.
- `dobot.py`: `Dobot()` clears old alarms when connecting, before it starts the queue; with an active alarm the queue does not start and no command is executed (verified on hardware).
- `dobot.py`: `clear_alarms()` also stops, empties and restarts the queue, so it stops a running motion and discards queued commands; otherwise the next motion after an alarm never finished (seen on hardware).
- `tests/hardware/test_hw_03_motion.py`: test that an unreachable target raises `DobotAlarmError`.

### Fixed
- `client.py`: `clear_alarms_state()` uses ID 20 with rw=1 (as pydobotplus does) instead of ID 21 from the protocol PDF; with ID 21, alarm 0x11 stayed active after `clear_alarms()` on hardware.
- `client.py` / `dobot.py`: `get_color_sensor()` sends port and version (as pydobotplus does; the protocol PDF says empty payload) and takes `port` instead of `index`, `get_color()` got a `port` parameter.
- `parser.py`: struct format `'<B' * n` -> `'<' + 'B' * n` for IDs 130, 131, 133, 137, 153-156 and 243; before, `get_color()`, `get_io_di()`, `get_io_do()` etc. failed with `DobotProtocolError` and the setters with `struct.error`.
- `parser.py`: ID 20 (`get_alarms()`) returns the 16 alarm bytes as one int bitmask; before, format `'<B' * 16` -> `struct.error`.
- `dobot.py`: `move_to()` default mode was 3 (`JUMP_ANGLE`) and `slide_to()` used 4 (`MOVJ_ANGLE`), so x, y, z were taken as joint angles; now `MOVJ_XYZ` and `MOVL_XYZ` (mm).
- `dobot.py`: `slide_to_relative()` used 6 (`MOVJ_INC`, joint increments in degrees); now `MOVL_INC` (offset in mm on a straight line).
- `client.py`: invalid or missing response raised `AttributeError` (`'NoneType' has no attribute 'params'`); now a `DobotError`.
- `client.py`: `send()` releases the lock if parsing fails (`with self.lock:`); before, all further calls blocked.
- `dobot.py`: `wait()` raised `DobotTimeoutError` during `home()` although the robot was moving (the Dobot reports no position change while homing, seen on hardware with the rail); new `home_timeout` (120 s) applies until homing is finished.
- `dobot.py`: `wait()` looped forever on an idle queue (compared with `>` against the current index); now queues `wait(0)` as marker and polls until it is reached.
- `parser.py`: getters for IDs 61-63 (laser, suction cup, gripper state) checked `x[1] == 2`, now `== 1`; `get_end_effector_gripper()` reported grip off after `gripper_close()`.
- `parser.py` / `client.py`: ID 135 (`set_extended_motor_velocity()`) sends speed as int32 instead of float, as in the official Dobot DLL (protocol PDF says float); conveyor did not move.
- `dobot.py`: `rail_jog()` uses joint jog mode (1) instead of Cartesian (0); in Cartesian mode the rail did not move and the queued jog blocked the queue, so the next `wait()` hung (verified on hardware).
- `client.py`: `set_sliding_rail_status()` ignored `enable` and `version` and sent an empty payload -> `struct.error`; rail could not be enabled.
- `tests/hardware/test_hw_03_motion.py`: jog test waits until the arm has finished decelerating instead of a fixed 0.3 s (arm kept moving ~1 mm after the stop command).
- `parser.py`: ID 60 (`set_end_effector_params()`) packs 3 floats instead of 4 -> `struct.error` before.
- `client.py`: `set_wifi_gateway()` and `set_wifi_dns()` no longer take `use_dhcp`; the protocol only sends the 4 address bytes -> `struct.error` before.
- `message.py`: empty response to a non-queued setter (rw=1, queued=0) returns `[]` instead of being parsed with the getter parser -> `DobotProtocolError` before, e.g. on `set_end_effector_params()` and `set_handheld_teaching_mode()`.
- `parser.py`: ID 32 (`get_auto_leveling()`) reads one float (AutoLevelingResult, protocol table 40) instead of `(uint8, float)`.

### Removed
- `tests/`: moved to the branch `testing`, no longer part of `main`.
- `tests/test_protocol.py` (empty, replaced by `tests/unit/`).

### Known issues
- `dobot.py`: `follow_path_relative()` did not reach the end of the path (no alarm, no error) in one hardware session, until the Dobot was switched off and on; seen after an aborted rail test without a rail, cause unknown. `follow_path()` uses the same commands and may be affected too. Both now raise `DobotPositionError` in this case.

Found by the test suite, marked as `xfail(strict=True)` until fixed:
- `parser.py`: ID 89 expects 6 values, `set_point_to_point_sliding_rail_po_command()` passes 3.