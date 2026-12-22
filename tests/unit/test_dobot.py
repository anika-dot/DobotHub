"""
Unit tests for dobot.py (high-level API).

The Client is fully replaced by a MagicMock. The tests check whether the API calls the right
Client methods with the right arguments. `sleep` is patched so the tests do not wait.
"""

import itertools
import unittest
from types import SimpleNamespace
from unittest.mock import call, patch

from DobotHub.dobot import Dobot, find_port
from DobotHub.exceptions import (DobotAlarmError, DobotConnectionError, DobotError,
                                 DobotPositionError, DobotProtocolError, DobotTimeoutError,
                                 DobotValueError)
from DobotHub.types import GP2, GP4, MODE_PTP, Joints, Pose, Position


class DobotTestCase(unittest.TestCase):
    """Base class: Dobot with a mocked Client and patched sleep."""

    def setUp(self):
        """Creates a Dobot with a mocked Client and resets the calls made by __init__."""
        client_patcher = patch("DobotHub.dobot.Client")
        self.client_cls = client_patcher.start()
        self.addCleanup(client_patcher.stop)

        sleep_patcher = patch("DobotHub.dobot.sleep")
        self.sleep = sleep_patcher.start()
        self.addCleanup(sleep_patcher.stop)

        self.bot = Dobot("COM_TEST")
        self.client = self.bot.client
        self.client.reset_mock()          # do not count calls from __init__
        self.client.get_alarms_state.return_value = 0


class WaitPatchedTestCase(DobotTestCase):
    """Base class that additionally replaces Dobot.wait() with a mock."""

    def setUp(self):
        """Patches Dobot.wait() so it can be checked whether it was called."""
        super().setUp()
        wait_patcher = patch.object(Dobot, "wait")
        self.wait = wait_patcher.start()
        self.addCleanup(wait_patcher.stop)


class TestInit(unittest.TestCase):
    """Dobot constructor."""

    @patch("DobotHub.dobot.Client")
    def test_opens_client_on_port(self, client_cls):
        """The Client is created with the given port."""
        Dobot("COM7")
        client_cls.assert_called_once_with("COM7")

    @patch("DobotHub.dobot.find_port", return_value="COM9")
    @patch("DobotHub.dobot.Client")
    def test_without_port_uses_find_port(self, client_cls, find):
        """Without a port, the port detected by find_port() is used."""
        Dobot()
        find.assert_called_once_with()
        client_cls.assert_called_once_with("COM9")

    @patch("DobotHub.dobot.find_port")
    @patch("DobotHub.dobot.Client")
    def test_with_port_skips_find_port(self, client_cls, find):
        """With a port, find_port() is not called."""
        Dobot("COM7")
        find.assert_not_called()

    @patch("DobotHub.dobot.list_ports.comports", return_value=[])
    @patch("DobotHub.dobot.Client")
    def test_without_port_and_no_dobot_raises(self, client_cls, _):
        """Without a port and without a connected Dobot, DobotConnectionError is raised."""
        with self.assertRaises(DobotConnectionError):
            Dobot()
        client_cls.assert_not_called()

    @patch("DobotHub.dobot.Client")
    def test_resets_and_starts_queue_first(self, client_cls):
        """The queue is stopped and cleared, then alarms are cleared before the queue is started."""
        Dobot("COM7")
        calls = client_cls.return_value.method_calls
        self.assertEqual(calls[:4], [call.stop_queue(True), call.clear_queue(),
                                     call.clear_alarms_state(), call.start_queue()])

    @patch("DobotHub.dobot.Client")
    def test_clears_old_alarms(self, client_cls):
        """Alarms from before the connection are cleared."""
        Dobot("COM7")
        client_cls.return_value.clear_alarms_state.assert_called_once_with()

    @patch("DobotHub.dobot.Client")
    def test_sets_default_motion_params(self, client_cls):
        """Default PTP and CP motion parameters are set."""
        Dobot("COM7")
        c = client_cls.return_value
        c.set_point_to_point_common_params.assert_called_once_with(100, 100)
        c.set_point_to_point_jump_params.assert_called_once_with(10, 10)
        c.set_continous_trajectory_params.assert_called_once_with(50, 50, 50)


class TestFindPort(unittest.TestCase):
    """Automatic port detection."""

    @patch("DobotHub.dobot.list_ports.comports")
    def test_finds_dobot_by_vid(self, comports):
        """The port with USB VID 4292 is returned."""
        comports.return_value = [
            SimpleNamespace(vid=1234, device="COM1"),
            SimpleNamespace(vid=4292, device="COM5"),
        ]
        self.assertEqual(find_port(), "COM5")

    @patch("DobotHub.dobot.list_ports.comports")
    def test_second_vid(self, comports):
        """The port with USB VID 6790 is returned."""
        comports.return_value = [SimpleNamespace(vid=6790, device="COM9")]
        self.assertEqual(find_port(), "COM9")

    @patch("DobotHub.dobot.list_ports.comports", return_value=[SimpleNamespace(vid=None, device="COM1")])
    def test_raises_if_no_dobot(self, _):
        """DobotConnectionError is raised if no Dobot is found."""
        with self.assertRaises(DobotConnectionError):
            find_port()

    def test_connection_error_is_dobot_error(self):
        """DobotConnectionError is a subclass of DobotError."""
        self.assertTrue(issubclass(DobotConnectionError, DobotError))


class TestPose(DobotTestCase):
    """Pose and connection status."""

    def test_get_pose_passes_through(self):
        """get_pose() returns the raw Client value."""
        self.client.get_pose.return_value = (1, 2, 3, 4, 5, 6, 7, 8)
        self.assertEqual(self.bot.get_pose(), (1, 2, 3, 4, 5, 6, 7, 8))

    def test_get_pose_named(self):
        """get_pose_named() maps the values to Position and Joints."""
        self.client.get_pose.return_value = (200, 0, 50, 10, 1, 45, 30, 9)
        pose = self.bot.get_pose_named()
        self.assertEqual(pose, Pose(Position(200, 0, 50, 10), Joints(1, 45, 30, 9)))
        self.assertEqual(pose.position.z, 50)
        self.assertEqual(pose.joints.j2, 45)

    def test_connected(self):
        """connected() returns the Client state."""
        self.client.connected.return_value = True
        self.assertTrue(self.bot.connected())


class TestWait(DobotTestCase):
    """Waiting for queued commands."""

    def test_waits_until_marker_reached(self):
        """wait() queues a zero wait and polls until its index is reached."""
        self.client.wait.return_value = 11
        self.client.get_current_queue_index.side_effect = [10, 10, 11]
        self.bot.wait()
        self.client.wait.assert_called_once_with(0)
        self.assertEqual(self.client.get_current_queue_index.call_count, 3)
        self.assertEqual(self.sleep.call_count, 2)

    def test_returns_when_queue_already_done(self):
        """wait() returns at once if the Dobot is already at the marker (idle queue)."""
        self.client.wait.return_value = 7
        self.client.get_current_queue_index.return_value = 7
        self.bot.wait()
        self.assertEqual(self.client.get_current_queue_index.call_count, 1)
        self.sleep.assert_not_called()

    def test_waits_for_given_index(self):
        """wait(index) also waits for the marker queued after that index."""
        self.client.wait.return_value = 6
        self.client.get_current_queue_index.side_effect = [3, 4, 5, 6]
        self.bot.wait(5)
        self.assertEqual(self.client.get_current_queue_index.call_count, 4)


class TestWaitTimeout(DobotTestCase):
    """wait() raises DobotTimeoutError after timeout seconds without progress."""

    def setUp(self):
        """Fake clock that advances 6 s per call; queue stuck at index 3, marker 5."""
        super().setUp()
        time_patcher = patch("DobotHub.dobot.time", side_effect=itertools.count(0, 6))
        time_patcher.start()
        self.addCleanup(time_patcher.stop)
        self.client.wait.return_value = 5
        self.client.get_current_queue_index.return_value = 3
        self.client.get_pose.return_value = (200, 0, 50, 0, 0, 0, 0, 0)

    def test_default_timeout_is_10_s(self):
        """The default timeout is 10 s."""
        self.assertEqual(self.bot.wait_timeout, 10.0)

    def test_raises_without_progress(self):
        """Neither queue index nor pose changes -> DobotTimeoutError (a DobotError)."""
        with self.assertRaises(DobotTimeoutError) as ctx:
            self.bot.wait()
        self.assertIsInstance(ctx.exception, DobotError)
        self.assertIn("waiting for 5", str(ctx.exception))

    def test_moving_arm_resets_timeout(self):
        """A changing pose counts as progress, even if the queue index stays the same."""
        self.client.get_current_queue_index.side_effect = [3, 3, 3, 3, 5]
        self.client.get_pose.side_effect = [(200 + i, 0, 50, 0, 0, 0, 0, 0) for i in range(4)]
        self.bot.wait()                                  # 24 s in total, but no 10 s standstill

    def test_queue_progress_resets_timeout(self):
        """A rising queue index counts as progress."""
        self.client.get_current_queue_index.side_effect = [1, 2, 3, 4, 5]
        self.bot.wait()

    def test_custom_timeout(self):
        """wait(timeout=...) overrides the default; a long timeout does not raise here."""
        self.client.get_current_queue_index.side_effect = [3, 3, 3, 5]
        self.bot.wait(timeout=100)
        self.client.get_current_queue_index.side_effect = None
        with self.assertRaises(DobotTimeoutError):
            self.bot.wait(timeout=1)

    def test_rail_position_polled_only_when_enabled(self):
        """The rail position is part of the progress check only while the rail is enabled."""
        self.client.get_current_queue_index.side_effect = [3, 5]
        self.bot.wait()
        self.client.get_sliding_rail_pose.assert_not_called()

        self.bot.rail_enable(wait=False)
        self.client.get_sliding_rail_pose.return_value = 100.0
        self.client.get_current_queue_index.side_effect = [3, 5]
        self.bot.wait()
        self.client.get_sliding_rail_pose.assert_called()

    def test_moving_rail_resets_timeout(self):
        """A moving rail counts as progress while the arm stands still."""
        self.bot.rail_enable(wait=False)
        self.client.get_current_queue_index.side_effect = [3, 3, 3, 3, 5]
        self.client.get_sliding_rail_pose.side_effect = [100.0, 120.0, 140.0, 160.0]
        self.bot.wait()

    def test_homing_without_reported_motion(self):
        """Homing longer than wait_timeout with a constant pose does not raise."""
        self.client.set_homing_command.return_value = 4
        self.client.get_current_queue_index.side_effect = [3] * 10 + [5]   # about 54 s
        self.bot.home()

    def test_stuck_homing_raises_after_home_timeout(self):
        """Homing that never finishes raises after home_timeout."""
        self.client.set_homing_command.return_value = 4
        with self.assertRaises(DobotTimeoutError) as ctx:
            self.bot.home()
        self.assertIn("120.0 s", str(ctx.exception))

    def test_normal_timeout_after_homing(self):
        """Once homing is finished, wait_timeout applies again."""
        self.client.set_homing_command.return_value = 3       # already finished (index 3)
        with self.assertRaises(DobotTimeoutError) as ctx:
            self.bot.home()
        self.assertIn("10.0 s", str(ctx.exception))


class TestWaitAlarms(DobotTestCase):
    """wait() raises DobotAlarmError if an alarm is active."""

    ALARM = 1 << 0x11

    def setUp(self):
        """Queue marker 5, constant pose."""
        super().setUp()
        self.client.wait.return_value = 5
        self.client.get_pose.return_value = (200, 0, 50, 0, 0, 0, 0, 0)

    def test_alarm_while_waiting(self):
        """An alarm during a command raises at once, without waiting for the timeout."""
        self.client.get_current_queue_index.return_value = 3
        self.client.get_alarms_state.side_effect = [0, self.ALARM]
        with self.assertRaises(DobotAlarmError) as ctx:
            self.bot.wait()
        self.assertEqual(ctx.exception.alarms, self.ALARM)
        self.assertEqual(self.sleep.call_count, 1)

    def test_alarm_stops_and_empties_queue(self):
        """On an alarm the queue is stopped and emptied, but not started again."""
        self.client.get_current_queue_index.return_value = 3
        self.client.get_alarms_state.return_value = self.ALARM
        with self.assertRaises(DobotAlarmError):
            self.bot.wait()
        self.assertEqual(self.client.method_calls[-2:], [call.stop_queue(True), call.clear_queue()])
        self.client.start_queue.assert_not_called()

    def test_queue_not_stopped_without_alarm(self):
        """Without an alarm, wait() does not touch the queue."""
        self.client.get_current_queue_index.return_value = 5
        self.bot.wait()
        self.client.stop_queue.assert_not_called()
        self.client.clear_queue.assert_not_called()

    def test_alarm_when_queue_is_done(self):
        """A command skipped because of an alarm is reported, although the queue is finished."""
        self.client.get_current_queue_index.return_value = 5
        self.client.get_alarms_state.return_value = self.ALARM
        with self.assertRaises(DobotAlarmError):
            self.bot.wait()

    def test_move_to_reports_alarm(self):
        """move_to() with wait=True passes the alarm on."""
        self.client.get_current_queue_index.return_value = 5
        self.client.get_alarms_state.return_value = self.ALARM
        with self.assertRaises(DobotAlarmError):
            self.bot.move_to(500, 0, 50, 0)

    def test_homing_checks_alarms_only_at_the_end(self):
        """While homing, alarms are not checked; after homing they are."""
        self.client.set_homing_command.return_value = 4
        self.client.get_current_queue_index.side_effect = [3, 3, 5]
        self.bot.home()
        self.client.get_alarms_state.assert_called_once_with()

        self.client.get_current_queue_index.side_effect = [3, 5]
        self.client.get_alarms_state.return_value = self.ALARM
        with self.assertRaises(DobotAlarmError):
            self.bot.home()

    def test_stuck_homing_with_alarm(self):
        """If homing gets stuck with an active alarm, the alarm is raised instead of the timeout."""
        self.client.set_homing_command.return_value = 4
        self.client.get_current_queue_index.return_value = 3
        self.client.get_alarms_state.return_value = self.ALARM
        with patch("DobotHub.dobot.time", side_effect=itertools.count(0, 60)):
            with self.assertRaises(DobotAlarmError):
                self.bot.home()


class TestMotion(WaitPatchedTestCase):
    """Homing, point-to-point motion, paths and jog."""

    def test_home(self):
        """home() sends the homing command and waits."""
        self.bot.home()
        self.client.set_homing_command.assert_called_once_with(0)
        self.wait.assert_called_once()

    def test_home_without_wait(self):
        """home(wait=False) does not wait."""
        self.bot.home(wait=False)
        self.wait.assert_not_called()

    def test_set_home(self):
        """set_home() sets the homing parameters with r=0 by default."""
        self.bot.set_home(200, 0, 50)
        self.client.set_homing_parameters.assert_called_once_with(200, 0, 50, 0)

    def test_move_to_passes_mode(self):
        """move_to() passes the given PTP mode to the Client."""
        self.bot.move_to(200, 0, 50, 0, mode=MODE_PTP.MOVL_XYZ)
        self.client.set_point_to_point_command.assert_called_once_with(MODE_PTP.MOVL_XYZ, 200, 0, 50, 0)
        self.wait.assert_called_once()

    def test_move_to_without_wait(self):
        """move_to(wait=False) does not wait."""
        self.bot.move_to(200, 0, 50, 0, wait=False)
        self.wait.assert_not_called()

    def test_cartesian_modes(self):
        """move_* use joint interpolation, slide_* linear moves; all take x, y, z in mm."""
        cases = [
            ("move_to", MODE_PTP.MOVJ_XYZ),               # default, before: 3 = JUMP_ANGLE
            ("slide_to", MODE_PTP.MOVL_XYZ),              # before: 4 = MOVJ_ANGLE
            ("move_to_relative", MODE_PTP.MOVJ_XYZ_INC),  # before: 7 = MOVL_INC
            ("slide_to_relative", MODE_PTP.MOVL_INC),     # before: 6 = MOVJ_INC (joint degrees)
        ]
        for name, mode in cases:
            with self.subTest(method=name):
                self.client.reset_mock()
                self.wait.reset_mock()
                getattr(self.bot, name)(200, 10, 50, 5)
                self.client.set_point_to_point_command.assert_called_once_with(mode, 200, 10, 50, 5)
                self.wait.assert_called_once()

    def test_relative_without_wait(self):
        """move_to_relative() and slide_to_relative() with wait=False do not wait."""
        self.bot.move_to_relative(0, 0, 10, 0, wait=False)
        self.bot.slide_to_relative(5, 0, 0, 0, wait=False)
        self.wait.assert_not_called()

    def test_speed(self):
        """speed() sets the PTP common and coordinate parameters."""
        self.bot.speed(30, 40)
        self.client.set_point_to_point_common_params.assert_called_once_with(30, 40)
        self.client.set_point_to_point_coordinate_params.assert_called_once_with(30, 30, 40, 40)

    def test_follow_path(self):
        """follow_path() queues one CP command per point and waits for the last one."""
        self.client.set_continous_trajectory_command.side_effect = [11, 12, 13]
        path = [(200, 0, 50), (210, 0, 50), (210, 10, 50)]
        self.client.get_pose.return_value = (210, 10, 50, 0, 0, 0, 0, 0)
        self.bot.follow_path(path)

        self.client.stop_queue.assert_called_once_with()
        self.assertEqual(self.client.set_continous_trajectory_command.call_args_list,
                         [call(1, x, y, z, 50) for x, y, z in path])
        self.client.start_queue.assert_called_once_with()
        self.wait.assert_called_once_with(13)    # waits for the last point

    def test_follow_path_relative(self):
        """follow_path_relative() uses CP mode 0 (relative)."""
        self.bot.follow_path_relative([(10, 0, 0)], wait=False)
        self.client.set_continous_trajectory_command.assert_called_once_with(0, 10, 0, 0, 50)
        self.wait.assert_not_called()
        self.client.get_pose.assert_not_called()      # no end check without wait


class TestPathEndCheck(WaitPatchedTestCase):
    """follow_path() / follow_path_relative() check that the arm reached the end point."""

    PATH = [(200, 0, 50), (220, 0, 50), (220, 20, 50)]

    def pose(self, x, y, z):
        """Returns a get_pose() result for the given position."""
        return (x, y, z, 0, 0, 0, 0, 0)

    def test_end_reached(self):
        """No error if the arm is at the last point (within path_tolerance)."""
        self.client.get_pose.return_value = self.pose(221, 20.5, 50)
        self.bot.follow_path(self.PATH)

    def test_end_reached_after_arm_still_moving(self):
        """The pose is polled until the arm arrives (queue index can finish earlier)."""
        self.client.get_pose.side_effect = [self.pose(220, 5, 50), self.pose(220, 12, 50),
                                            self.pose(220, 20, 50)]
        self.bot.follow_path(self.PATH)
        self.assertEqual(self.client.get_pose.call_count, 3)

    def test_end_not_reached_raises(self):
        """Arm stands still away from the end point -> DobotPositionError with expected/actual."""
        self.client.get_pose.return_value = self.pose(220, 0, 50)
        with self.assertRaises(DobotPositionError) as ctx:
            self.bot.follow_path(self.PATH)
        self.assertEqual(ctx.exception.expected, (220, 20, 50))
        self.assertEqual(ctx.exception.actual, (220, 0, 50))
        self.assertIn("(220.0, 20.0, 50.0)", str(ctx.exception))

    def test_alarm_wins_over_position_error(self):
        """If an alarm is active, DobotAlarmError is raised instead of DobotPositionError."""
        self.client.get_pose.return_value = self.pose(220, 0, 50)
        self.client.get_alarms_state.return_value = 1 << 0x11
        with self.assertRaises(DobotAlarmError):
            self.bot.follow_path(self.PATH)

    def test_tolerance_is_configurable(self):
        """A larger path_tolerance accepts a larger distance."""
        self.client.get_pose.return_value = self.pose(220, 15, 50)
        self.bot.path_tolerance = 6.0
        self.bot.follow_path(self.PATH)

    def test_no_check_without_wait(self):
        """wait=False skips the end check."""
        self.bot.follow_path(self.PATH, wait=False)
        self.client.get_pose.assert_not_called()

    def test_relative_target_is_start_plus_offsets(self):
        """follow_path_relative() expects start + sum of all offsets."""
        self.client.get_pose.side_effect = itertools.repeat(self.pose(200, 0, 50))   # arm does not move
        with self.assertRaises(DobotPositionError) as ctx:
            self.bot.follow_path_relative([(10, 0, 0), (0, 10, 5)])
        self.assertEqual(ctx.exception.expected, (210, 10, 55))

    def test_relative_end_reached(self):
        """follow_path_relative() passes if the arm is at start + offsets."""
        self.client.get_pose.side_effect = [self.pose(200, 0, 50), self.pose(210, 10, 50)]
        self.bot.follow_path_relative([(10, 0, 0), (0, 10, 0)])

    def test_jog_mapping(self):
        """jog() maps axis and direction to the correct jog command."""
        cases = {("x", 1): 1, ("x", -1): 2, ("y", 1): 3, ("y", -1): 4,
                 ("z", 1): 5, ("z", -1): 6, ("r", 1): 7, ("r", -1): 8, ("x", 0): 0}
        for (axis, direction), cmd in cases.items():
            with self.subTest(axis=axis, direction=direction):
                self.client.reset_mock()
                self.bot.jog(axis, direction)
                self.client.set_jog_command.assert_called_once_with(0, cmd)

    def test_jog_invalid_axis(self):
        """jog() with an unknown axis raises DobotValueError (also a ValueError) and sends nothing."""
        with self.assertRaises(DobotValueError) as ctx:
            self.bot.jog("a", 1)
        self.assertIsInstance(ctx.exception, ValueError)
        self.assertIn("'a'", str(ctx.exception))
        self.client.set_jog_command.assert_not_called()


class TestSafeMove(WaitPatchedTestCase):
    """safe_move(): up, horizontal at safe height, down."""

    def setUp(self):
        """Current arm pose (200, 0, 30, 0)."""
        super().setUp()
        self.client.get_pose.return_value = (200, 0, 30, 0, 0, 0, 0, 0)

    def ptp_calls(self):
        """Returns the PTP commands sent to the Client."""
        return self.client.set_point_to_point_command.call_args_list

    def test_default_safe_height(self):
        """safe_move() lifts to self.safe_z, moves horizontally, then lowers; all linear."""
        self.bot.safe_move(250, 50, 20, 10)
        line = MODE_PTP.MOVL_XYZ
        self.assertEqual(self.ptp_calls(), [
            call(line, 200, 0, 100.0, 0),     # up at the start position, r unchanged
            call(line, 250, 50, 100.0, 10),   # horizontal at safe height, rotates r
            call(line, 250, 50, 20, 10),      # down to the target
        ])
        self.assertEqual(self.wait.call_count, 4)   # before reading the pose and after each part

    def test_custom_safe_height(self):
        """safe_z overrides the default travel height."""
        self.bot.safe_move(250, 50, 20, 0, safe_z=80)
        self.assertEqual([c.args[3] for c in self.ptp_calls()], [80, 80, 20])

    def test_safe_z_attribute(self):
        """Changing bot.safe_z changes the default travel height."""
        self.bot.safe_z = 120
        self.bot.safe_move(250, 50, 20, 0)
        self.assertEqual(self.ptp_calls()[1].args[3], 120)

    def test_height_not_below_start_or_target(self):
        """The travel height is at least the start z and the target z."""
        self.client.get_pose.return_value = (200, 0, 130, 0, 0, 0, 0, 0)
        self.bot.safe_move(250, 50, 20, 0)
        self.assertEqual(self.ptp_calls()[1].args[3], 130)
        self.client.set_point_to_point_command.reset_mock()
        self.bot.safe_move(250, 50, 140, 0)
        self.assertEqual(self.ptp_calls()[1].args[3], 140)

    def test_without_wait(self):
        """safe_move(wait=False) does not wait for the last part (down)."""
        self.bot.safe_move(250, 50, 20, 0, wait=False)
        self.assertEqual(self.wait.call_count, 3)

    def test_alarm_stops_before_lowering(self):
        """If the horizontal part raises an alarm, the part down to the target is not sent."""
        self.wait.side_effect = [None, None, DobotAlarmError()]   # start, up, across
        with self.assertRaises(DobotAlarmError):
            self.bot.safe_move(500, 0, 20, 0)
        self.assertEqual([c.args[3] for c in self.ptp_calls()], [100.0, 100.0])


class TestAlarms(DobotTestCase):
    """Alarm handling."""

    def test_get_alarms(self):
        """get_alarms() returns the Client alarm state."""
        self.client.get_alarms_state.return_value = 0
        self.assertEqual(self.bot.get_alarms(), 0)

    def test_clear_alarms(self):
        """clear_alarms() stops and empties the queue, clears the alarms and only then starts the queue."""
        self.bot.clear_alarms()
        self.assertEqual(self.client.method_calls, [call.stop_queue(True), call.clear_queue(),
                                                    call.clear_alarms_state(), call.start_queue()])

    def test_clear_alarms_discards_homing(self):
        """After clear_alarms(), a discarded homing command no longer extends the timeout."""
        self.client.set_homing_command.return_value = 50
        self.bot.home(wait=False)
        self.bot.clear_alarms()
        self.assertEqual(self.bot._home_index, 0)

    def test_get_alarm_codes(self):
        """get_alarm_codes() returns the set bits of the bitmask as a sorted list."""
        cases = {0: [], 1: [0], (1 << 0x11) | (1 << 0x40): [0x11, 0x40], 1 << 127: [127]}
        for bitmask, codes in cases.items():
            with self.subTest(bitmask=hex(bitmask)):
                self.client.get_alarms_state.return_value = bitmask
                self.assertEqual(self.bot.get_alarm_codes(), codes)

    def test_check_alarms_without_alarm(self):
        """check_alarms() does nothing if no alarm is active."""
        self.client.get_alarms_state.return_value = 0
        self.bot.check_alarms()

    def test_check_alarms_raises(self):
        """check_alarms() raises DobotAlarmError with the bitmask and the active alarm codes."""
        self.client.get_alarms_state.return_value = (1 << 0x11) | (1 << 0x40)
        with self.assertRaises(DobotAlarmError) as ctx:
            self.bot.check_alarms()
        self.assertEqual(ctx.exception.alarms, (1 << 0x11) | (1 << 0x40))
        self.assertIn("0x11, 0x40", str(ctx.exception))


class TestEffectors(WaitPatchedTestCase):
    """Gripper, suction cup and laser."""

    def test_gripper_open(self):
        """gripper_open() opens, queues a 500 ms pause and waits."""
        self.bot.gripper_open()
        self.client.set_end_effector_gripper.assert_called_once_with(True, False)
        self.client.wait.assert_called_once_with(500)
        self.wait.assert_called_once()

    def test_gripper_close(self):
        """gripper_close() closes and queues the given pause."""
        self.bot.gripper_close(delay=200)
        self.client.set_end_effector_gripper.assert_called_once_with(True, True)
        self.client.wait.assert_called_once_with(200)

    def test_gripper_without_delay_and_wait(self):
        """delay=0 and wait=False queue no pause and do not wait."""
        self.bot.gripper_open(wait=False, delay=0)
        self.client.wait.assert_not_called()
        self.wait.assert_not_called()

    def test_gripper_idle(self):
        """gripper_idle() switches the gripper control off."""
        self.bot.gripper_idle()
        self.client.set_end_effector_gripper.assert_called_once_with(False, False)

    def test_suction_on_off(self):
        """suction_on() and suction_off() switch the suction cup."""
        self.bot.suction_on()
        self.client.set_end_effector_suction_cup.assert_called_with(True, True)
        self.bot.suction_off()
        self.client.set_end_effector_suction_cup.assert_called_with(False, False)

    def test_laser(self):
        """laser() switches the laser on and off."""
        self.bot.laser(True)
        self.client.set_end_effector_laser.assert_called_with(True, True)
        self.bot.laser(False, wait=False)
        self.client.set_end_effector_laser.assert_called_with(True, False)


class TestConveyor(DobotTestCase):
    """Conveyor belt."""

    def test_conveyor(self):
        """conveyor() sets the speed on stepper index 0."""
        self.bot.conveyor(50)
        self.client.set_conveyor_speed.assert_called_once_with(50, 0)

    def test_conveyor_stop(self):
        """conveyor_stop() sets speed 0."""
        self.bot.conveyor_stop(index=1)
        self.client.set_conveyor_speed.assert_called_once_with(0, 1)

    def test_conveyor_distance_forward(self):
        """conveyor_distance() runs for distance / speed seconds and stops."""
        self.bot.conveyor_distance(100, speed=50)
        self.assertEqual(self.client.set_conveyor_speed.call_args_list, [call(50, 0), call(0, 0)])
        self.sleep.assert_called_once_with(2.0)

    def test_conveyor_distance_backward(self):
        """A negative distance runs the belt backwards."""
        self.bot.conveyor_distance(-25, speed=50)
        self.assertEqual(self.client.set_conveyor_speed.call_args_list, [call(-50, 0), call(0, 0)])
        self.sleep.assert_called_once_with(0.5)

    def test_conveyor_distance_invalid_speed(self):
        """conveyor_distance() with speed <= 0 raises DobotValueError and does not start the belt."""
        for speed in (0, -10):
            with self.subTest(speed=speed):
                with self.assertRaises(DobotValueError):
                    self.bot.conveyor_distance(100, speed=speed)
        self.client.set_conveyor_speed.assert_not_called()


class TestSlidingRail(WaitPatchedTestCase):
    """Sliding rail kit."""

    def test_rail_enable(self):
        """rail_enable() enables the rail kit V1 and waits."""
        self.bot.rail_enable()
        self.client.set_sliding_rail_status.assert_called_once_with(True, 0)
        self.wait.assert_called_once()

    def test_rail_enable_version_without_wait(self):
        """rail_enable(version=1, wait=False) passes the version and does not wait."""
        self.bot.rail_enable(version=1, wait=False)
        self.client.set_sliding_rail_status.assert_called_once_with(True, 1)
        self.wait.assert_not_called()

    def test_rail_disable(self):
        """rail_disable() disables the rail."""
        self.bot.rail_disable()
        self.client.set_sliding_rail_status.assert_called_once_with(False, 0)

    def test_rail_enabled(self):
        """rail_enabled() converts the status byte to bool."""
        self.client.get_sliding_rail_status.return_value = 1
        self.assertIs(self.bot.rail_enabled(), True)
        self.client.get_sliding_rail_status.return_value = 0
        self.assertIs(self.bot.rail_enabled(), False)

    def test_get_rail_pose(self):
        """get_rail_pose() returns the Client rail position."""
        self.client.get_sliding_rail_pose.return_value = 250.0
        self.assertEqual(self.bot.get_rail_pose(), 250.0)

    def test_rail_speed(self):
        """rail_speed() sets the PTP and jog parameters of the rail."""
        self.bot.rail_speed(80, 40)
        self.client.set_point_to_point_sliding_rail_params.assert_called_once_with(80, 40)
        self.client.set_sliding_rail_jog_params.assert_called_once_with(80, 40)

    def test_rail_move_to_keeps_arm_pose(self):
        """rail_move_to() repeats the current arm pose and sets the rail position."""
        self.client.get_pose.return_value = (200, 10, 50, 5, 0, 0, 0, 0)
        self.bot.rail_move_to(300)
        self.client.set_point_to_point_sliding_rail_command.assert_called_once_with(
            MODE_PTP.MOVJ_XYZ, 200, 10, 50, 5, 300)
        self.assertEqual(self.wait.call_count, 2)   # before reading the pose and after the move

    def test_rail_move_to_without_wait(self):
        """rail_move_to(wait=False) only waits for the queue before reading the pose."""
        self.client.get_pose.return_value = (200, 0, 50, 0, 0, 0, 0, 0)
        self.bot.rail_move_to(300, wait=False)
        self.wait.assert_called_once()

    def test_rail_move_relative_both_directions(self):
        """rail_move_relative() adds the distance to the current rail position."""
        self.client.get_pose.return_value = (200, 0, 50, 0, 0, 0, 0, 0)
        self.client.get_sliding_rail_pose.return_value = 100.0
        for distance, target in ((50, 150.0), (-30, 70.0)):
            with self.subTest(distance=distance):
                self.client.set_point_to_point_sliding_rail_command.reset_mock()
                self.bot.rail_move_relative(distance)
                self.client.set_point_to_point_sliding_rail_command.assert_called_once_with(
                    MODE_PTP.MOVJ_XYZ, 200, 0, 50, 0, target)

    def test_move_with_rail(self):
        """move_with_rail() sends arm and rail target in one command and waits."""
        self.bot.move_with_rail(200, 0, 50, 0, 400)
        self.client.set_point_to_point_sliding_rail_command.assert_called_once_with(
            MODE_PTP.MOVJ_XYZ, 200, 0, 50, 0, 400)
        self.wait.assert_called_once()

    def test_move_with_rail_mode_without_wait(self):
        """move_with_rail() passes the PTP mode; wait=False does not wait."""
        self.bot.move_with_rail(200, 0, 50, 0, 400, mode=MODE_PTP.MOVL_XYZ, wait=False)
        self.client.set_point_to_point_sliding_rail_command.assert_called_once_with(
            MODE_PTP.MOVL_XYZ, 200, 0, 50, 0, 400)
        self.wait.assert_not_called()

    def test_rail_jog_mapping(self):
        """rail_jog() uses joint jog mode (1) and maps the direction to L+ (9), L- (10) or idle (0)."""
        for direction, cmd in ((1, 9), (-1, 10), (0, 0), (5, 9), (-0.5, 10)):
            with self.subTest(direction=direction):
                self.client.reset_mock()
                self.bot.rail_jog(direction)
                self.client.set_jog_command.assert_called_once_with(1, cmd)


class TestSensors(DobotTestCase):
    """IR sensor and color sensor."""

    def test_ir_enable(self):
        """ir_enable() enables the IR sensor on GP4."""
        self.bot.ir_enable()
        self.client.set_ir_switch.assert_called_once_with(0, 1, GP4, 1)

    def test_ir_disable(self):
        """ir_enable(enable=False) disables the IR sensor."""
        self.bot.ir_enable(enable=False)
        self.client.set_ir_switch.assert_called_once_with(0, 0, GP4, 1)

    def test_get_ir(self):
        """get_ir() reads the IR state on GP4."""
        self.client.get_ir_state.return_value = True
        self.assertTrue(self.bot.get_ir())
        self.client.get_ir_state.assert_called_once_with(GP4)

    def test_wait_for_object_detects(self):
        """wait_for_object() returns True as soon as an object is detected."""
        self.client.get_ir_state.side_effect = [False, False, True]
        self.assertTrue(self.bot.wait_for_object())
        self.assertEqual(self.sleep.call_count, 2)

    @patch("DobotHub.dobot.time")
    def test_wait_for_object_timeout(self, time):
        """wait_for_object() returns False after the timeout."""
        time.side_effect = [0.0, 0.5, 1.5]        # start, 1st check, 2nd check (> timeout)
        self.client.get_ir_state.return_value = False
        self.assertFalse(self.bot.wait_for_object(timeout=1.0))

    def test_color_enable(self):
        """color_enable() enables the color sensor on GP2."""
        self.bot.color_enable()
        self.client.set_color_sensor.assert_called_once_with(0, 1, GP2, 1)

    def test_get_color(self):
        """get_color() reads the given port (default GP2) and returns the Client color value."""
        self.client.get_color_sensor.return_value = (1, 0, 0)
        self.assertEqual(self.bot.get_color(), (1, 0, 0))
        self.client.get_color_sensor.assert_called_once_with(GP2)
        self.bot.get_color(GP4)
        self.client.get_color_sensor.assert_called_with(GP4)


class TestDigitalInput(DobotTestCase):
    """Digital inputs (EIO)."""

    def test_io_di_enable(self):
        """io_di_enable() sets the EIO multiplexing to digital input (3), not queued."""
        self.bot.io_di_enable(14)
        self.client.set_io_multiplexing.assert_called_once_with(14, 3, queue=False)

    def test_get_io_di(self):
        """get_io_di() sends the address and returns the level as bool."""
        self.client.get_io_di.return_value = (14, 1)
        self.assertTrue(self.bot.get_io_di(14))
        self.client.get_io_di.assert_called_once_with(14)
        self.client.get_io_di.return_value = (14, 0)
        self.assertFalse(self.bot.get_io_di(14))

    def test_get_io_di_wrong_address_in_response(self):
        """A response for another address raises DobotProtocolError."""
        self.client.get_io_di.return_value = (0, 1)
        with self.assertRaises(DobotProtocolError) as ctx:
            self.bot.get_io_di(14)
        self.assertEqual(ctx.exception.message_id, 133)

    def test_invalid_address(self):
        """Addresses outside 1-20 or not int raise DobotValueError and send nothing."""
        for address in (0, 21, -1, 1.5, "3", None, True):
            with self.subTest(address=address):
                with self.assertRaises(DobotValueError):
                    self.bot.get_io_di(address)
                with self.assertRaises(DobotValueError):
                    self.bot.io_di_enable(address)
        self.client.get_io_di.assert_not_called()
        self.client.set_io_multiplexing.assert_not_called()


class TestInputValidation(DobotTestCase):
    """Invalid arguments raise DobotValueError before anything is sent to the Dobot."""

    BAD_NUMBERS = ("1", None, True, float("nan"), float("inf"), [1])

    def assertRejected(self, func, *args, **kwargs):
        """func(*args, **kwargs) raises DobotValueError (also a ValueError) and sends nothing."""
        self.client.reset_mock()
        with self.assertRaises(DobotValueError) as ctx:
            func(*args, **kwargs)
        self.assertIsInstance(ctx.exception, ValueError)
        sent = [c for c in self.client.method_calls if not c[0].startswith("get_")]
        self.assertEqual(sent, [], f"commands sent despite invalid argument: {sent}")
        return ctx.exception

    def test_coordinates_must_be_numbers(self):
        """move_to, slide_to, the relative moves, safe_move and set_home reject non-numbers."""
        funcs = (self.bot.move_to, self.bot.slide_to, self.bot.move_to_relative,
                 self.bot.slide_to_relative, self.bot.safe_move, self.bot.set_home)
        for func in funcs:
            for bad in self.BAD_NUMBERS:
                with self.subTest(func=func.__name__, value=bad):
                    error = self.assertRejected(func, 200, bad, 50, 0)
                    self.assertIn("y", str(error))

    def test_valid_numbers_are_accepted(self):
        """int and float are accepted."""
        self.bot.move_to(200, 0.5, 50, 0, wait=False)
        self.client.set_point_to_point_command.assert_called_once_with(MODE_PTP.MOVJ_XYZ, 200, 0.5, 50, 0)

    def test_safe_z_must_be_number(self):
        """safe_move() rejects a safe_z that is not a number."""
        self.assertRejected(self.bot.safe_move, 200, 0, 50, 0, safe_z="high")

    def test_mode_must_be_mode_ptp(self):
        """move_to() and move_with_rail() reject modes outside MODE_PTP (0-9)."""
        for bad in (-1, 10, "MOVJ", None, True):
            with self.subTest(mode=bad):
                self.assertRejected(self.bot.move_to, 200, 0, 50, 0, mode=bad)
                self.assertRejected(self.bot.move_with_rail, 200, 0, 50, 0, 100, mode=bad)
        self.bot.move_to(200, 0, 50, 0, mode=9, wait=False)    # plain int of a MODE_PTP value is fine

    def test_speed_range(self):
        """speed() accepts (0, 100] and rejects everything else."""
        for bad in (0, -10, 101, "50", None):
            with self.subTest(value=bad):
                self.assertRejected(self.bot.speed, bad, 50)
                self.assertRejected(self.bot.speed, 50, bad)
        self.bot.speed(100, 0.5)

    def test_rail_arguments(self):
        """Rail functions reject invalid version, speed, position, distance and direction."""
        self.assertRejected(self.bot.rail_enable, version=2)
        self.assertRejected(self.bot.rail_speed, 0, 50)
        self.assertRejected(self.bot.rail_speed, 50, -1)
        self.assertRejected(self.bot.rail_move_to, "300")
        self.assertRejected(self.bot.rail_move_relative, None)
        self.assertRejected(self.bot.move_with_rail, 200, 0, 50, 0, "rail")
        self.assertRejected(self.bot.rail_jog, "+")

    def test_sensor_ports(self):
        """IR and color functions reject ports other than GP1, GP2, GP4, GP5."""
        for bad in (4, -1, "GP4", None, True):
            with self.subTest(port=bad):
                self.assertRejected(self.bot.ir_enable, bad)
                self.assertRejected(self.bot.get_ir, bad)
                self.assertRejected(self.bot.wait_for_object, bad)
                self.assertRejected(self.bot.color_enable, bad)
                self.assertRejected(self.bot.get_color, bad)
        error = self.assertRejected(self.bot.get_ir, 7)
        self.assertIn("GP1, GP2, GP4 or GP5", str(error))

    def test_wait_for_object_timeout(self):
        """wait_for_object() rejects a negative or non-number timeout."""
        self.assertRejected(self.bot.wait_for_object, timeout=-1)
        self.assertRejected(self.bot.wait_for_object, timeout="5")

    def test_conveyor_arguments(self):
        """Conveyor functions reject invalid speed, distance and index."""
        self.assertRejected(self.bot.conveyor, "fast")
        self.assertRejected(self.bot.conveyor, 30, index=2)
        self.assertRejected(self.bot.conveyor_stop, index=-1)
        self.assertRejected(self.bot.conveyor_distance, "10")
        self.assertRejected(self.bot.conveyor_distance, 10, speed=None)

    def test_effector_delay(self):
        """Gripper and suction cup reject a negative or non-integer delay."""
        for func in (self.bot.gripper_open, self.bot.gripper_close, self.bot.suction_on, self.bot.suction_off):
            for bad in (-1, 0.5, "500", True):
                with self.subTest(func=func.__name__, delay=bad):
                    with self.assertRaises(DobotValueError):
                        func(delay=bad)

    def test_jog_direction(self):
        """jog() rejects a direction that is not a number."""
        self.assertRejected(self.bot.jog, "x", "+")

    def test_path_points(self):
        """follow_path() and follow_path_relative() reject invalid paths before stopping the queue."""
        bad_paths = (None, 5, [(200, 0)], [(200, 0, "50")], ["abc"], [(200, 0, 50), None])
        for func in (self.bot.follow_path, self.bot.follow_path_relative):
            for bad in bad_paths:
                with self.subTest(func=func.__name__, path=bad):
                    self.assertRejected(func, bad, wait=False)
        error = self.assertRejected(self.bot.follow_path, [(200, 0, 50), (210, None, 50)], wait=False)
        self.assertIn("path point 1", str(error))

    def test_path_accepts_tuples_and_lists(self):
        """Points may be tuples or lists; a generator is accepted as path."""
        self.bot.follow_path(((p, 0, 50) for p in (200, 210)), wait=False)
        self.bot.follow_path([[200, 0, 50, 0]], wait=False)       # extra values (r) are ignored
        self.assertEqual(self.client.set_continous_trajectory_command.call_count, 3)


class TestClose(DobotTestCase):
    """Shutdown."""

    def test_close_after_alarm_restarts_queue_first(self):
        """With an active alarm, the queue is restarted first, so belt and tools are switched off."""
        self.client.get_alarms_state.return_value = 1 << 0x11
        self.bot.close()
        names = [c[0] for c in self.client.method_calls]
        self.assertLess(names.index("start_queue"), names.index("set_conveyor_speed"))

    def test_close_without_alarm_keeps_queue(self):
        """Without an alarm, close() does not discard queued commands."""
        self.bot.close()
        self.client.clear_queue.assert_not_called()

    def test_close_stops_everything(self):
        """close() stops conveyor and effectors and closes the connection last."""
        self.bot.close()
        self.client.set_conveyor_speed.assert_called_once_with(0, 0)
        self.client.set_end_effector_gripper.assert_called_once_with(False, False)
        self.client.set_end_effector_suction_cup.assert_called_once_with(False, False)
        self.client.close.assert_called_once_with()
        # the connection is closed last
        self.assertEqual(self.client.method_calls[-1], call.close())


if __name__ == "__main__":
    unittest.main()
