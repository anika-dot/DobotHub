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
- `exceptions.py`: `DobotTimeoutError`.
- `types.py`: `Position`, `Joints`, `Pose`, `MODE_PTP` and sensor ports `GP1`-`GP5`.
- `dobot.py`: `find_port()` detects the Dobot by USB VID.
- `dobot.py`: high-level API for motion, speed, alarms, gripper, suction cup, laser, conveyor, IR sensor, color sensor, jog and `close()`.
- `client.py`: `close()`, `home()`, `wait_until_done()`, `set_conveyor_speed()` (mm/s to pulses), `get_ir_state()`.
- `dobot.py`: sliding rail kit API: `rail_enable()`, `rail_disable()`, `rail_enabled()`, `get_rail_pose()`, `rail_speed()`, `rail_move_to()`, `rail_move_relative()`, `rail_jog()`, `move_with_rail()`.
- `client.py`: `get_sliding_rail_status()` (ID 3 getter).
- `dobot.py`: `safe_move()` moves up to a safe height, across and down (three linear moves); default height in `Dobot.safe_z` (100 mm). `JUMP_XYZ` only lifts relative to start/target and cannot use a fixed height.
- `tests/hardware/test_hw_06_rail.py` and pytest marker `rail` for the sliding rail kit.

### Changed
- `client.py`: `get_ir_switch()` takes `port` instead of `index` and sends it as payload.
- `dobot.py`: `wait()` raises `DobotTimeoutError` after `wait_timeout` (default 10 s) without progress (queue index, arm or rail position); before, it hung forever on a stuck queue (e.g. alarm). Optional `timeout` parameter.
- `client.py` / `parser.py`: `set_sliding_rail_status()` is queued by default (`version` defaults to 0); ID 3 got a queued response parser, avoids the empty-response bug of non-queued setters.
- Code comments and docstrings translated to English.

### Fixed
- `client.py`: `send()` releases the lock if parsing fails (`with self.lock:`); before, all further calls blocked.
- `dobot.py`: `wait()` raised `DobotTimeoutError` during `home()` although the robot was moving (the Dobot reports no position change while homing, seen on hardware with the rail); new `home_timeout` (120 s) applies until homing is finished.
- `dobot.py`: `wait()` looped forever on an idle queue (compared with `>` against the current index); now queues `wait(0)` as marker and polls until it is reached.
- `parser.py`: getters for IDs 61-63 (laser, suction cup, gripper state) checked `x[1] == 2`, now `== 1`; `get_end_effector_gripper()` reported grip off after `gripper_close()`.
- `parser.py` / `client.py`: ID 135 (`set_extended_motor_velocity()`) sends speed as int32 instead of float, as in the official Dobot DLL (protocol PDF says float); conveyor did not move.
- `dobot.py`: `rail_jog()` uses joint jog mode (1) instead of Cartesian (0); in Cartesian mode the rail did not move and the queued jog blocked the queue, so the next `wait()` hung (verified on hardware).
- `client.py`: `set_sliding_rail_status()` ignored `enable` and `version` and sent an empty payload -> `struct.error`; rail could not be enabled.
- `tests/hardware/test_hw_03_motion.py`: jog test waits until the arm has finished decelerating instead of a fixed 0.3 s (arm kept moving ~1 mm after the stop command).

### Removed
- `tests/test_protocol.py` (empty, replaced by `tests/unit/`).

### Known issues
Found by the test suite, marked as `xfail(strict=True)` until fixed:
- `parser.py`: struct format `'<B' * n` instead of `'<' + 'B' * n` for IDs 20, 130, 131, 133, 137, 153-156 and 243 -> `struct.error` (e.g. `get_alarms()`, `get_io_di()`, `get_color()`).
- `parser.py`: ID 60 packs 4 floats, `set_end_effector_params()` passes 3.
- `parser.py`: ID 89 expects 6 values, `set_point_to_point_sliding_rail_po_command()` passes 3.
- `client.py`: invalid or missing response raises `AttributeError` instead of a `DobotError`.
- `message.py`: response to a non-queued setter is parsed with the getter parser -> `IndexError` on empty response.
- `dobot.py`: default mode of `move_to()` (3 = `JUMP_ANGLE`) and `slide_to()` (4 = `MOVJ_ANGLE`) interpret x, y, z as joint angles (to check).
