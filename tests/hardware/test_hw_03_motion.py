"""
Hardware-tests for DobotHub.
Step 3: motion. The arm moves.

WARNING: The arm moves! Keep the workspace clear.
The points to be reached are defined in tests/hardware/base.py (SAFE_POINT, SAFE_POINT_2)
and must be adapted to your own setup.

Run:  pytest --dobot tests/hardware/test_hw_03_motion.py
Without motion:  pytest --dobot -m "not motion"

"""

import time
import unittest
from concurrent.futures import ThreadPoolExecutor

import pytest

from DobotHub.exceptions import DobotAlarmError
from DobotHub.types import MODE_PTP
from tests.hardware.base import POSITION_TOLERANCE, SAFE_POINT, SAFE_POINT_2, HardwareTestCase

pytestmark = pytest.mark.motion


class MotionTestCase(HardwareTestCase):
    """Base class: clears alarms once and starts every test at SAFE_POINT."""

    @classmethod
    def setUpClass(cls):
        """Connects and clears alarms that would block motion."""
        super().setUpClass()
        cls.bot.clear_alarms()

    def setUp(self):
        """Moves to the safe start position."""
        self.go_safe()

    def position(self):
        """Returns the current Cartesian position (x, y, z, r)."""
        return self.bot.get_pose_named().position


class TestHome(MotionTestCase):
    """Homing."""

    def test_home_reaches_homing_position(self):
        """home() moves to the position stored in the homing parameters."""
        self.bot.home()
        expected = self.client.get_homing_paramaters()
        self.assertPositionAlmostEqual(self.position(), expected)


class TestMoveTo(MotionTestCase):
    """Absolute point-to-point motion."""

    def test_move_to_movj_xyz(self):
        """MOVJ_XYZ reaches the target point."""
        self.bot.move_to(*SAFE_POINT_2, mode=MODE_PTP.MOVJ_XYZ)
        self.assertPositionAlmostEqual(self.position(), SAFE_POINT_2)

    def test_move_to_movl_xyz(self):
        """MOVL_XYZ (linear) reaches the target point."""
        self.bot.move_to(*SAFE_POINT_2, mode=MODE_PTP.MOVL_XYZ)
        self.assertPositionAlmostEqual(self.position(), SAFE_POINT_2)

    def test_move_to_jump_xyz(self):
        """JUMP_XYZ reaches the target point."""
        self.bot.move_to(*SAFE_POINT_2, mode=MODE_PTP.JUMP_XYZ)
        self.assertPositionAlmostEqual(self.position(), SAFE_POINT_2)

    def test_move_to_without_wait_then_wait(self):
        """move_to(wait=False) followed by wait() reaches the target point."""
        self.bot.move_to(*SAFE_POINT_2, mode=MODE_PTP.MOVJ_XYZ, wait=False)
        self.bot.wait()
        self.assertPositionAlmostEqual(self.position(), SAFE_POINT_2)

    def test_move_to_default_mode(self):
        """move_to() without mode interprets x, y, z as mm (MOVJ_XYZ) and reaches the point."""
        self.bot.move_to(*SAFE_POINT_2)
        self.assertPositionAlmostEqual(self.position(), SAFE_POINT_2)

    def test_slide_to_on_straight_line(self):
        """slide_to() reaches the target and stays on the straight line from start to target."""
        start = self.position()
        self.bot.slide_to(*SAFE_POINT_2, wait=False)
        samples = self.sample_until(SAFE_POINT_2)
        self.assertPositionAlmostEqual(self.position(), SAFE_POINT_2)
        for p in samples:
            self.assertLess(distance_to_line(p[:3], start[:3], SAFE_POINT_2[:3]), POSITION_TOLERANCE,
                            f"({p.x:.1f}, {p.y:.1f}, {p.z:.1f}) is off the straight line")

    def sample_until(self, target, timeout=10.0):
        """Records positions every 50 ms until target is reached, then waits for the queue."""
        samples = []
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            p = self.position()
            samples.append(p)
            if all(abs(a - e) < POSITION_TOLERANCE for a, e in zip(p[:3], target[:3])):
                break
            time.sleep(0.05)
        self.bot.wait()
        return samples


def distance_to_line(p, a, b):
    """Distance in mm of point p from the line through a and b (3D)."""
    ab = [bi - ai for ai, bi in zip(a, b)]
    ap = [pi - ai for ai, pi in zip(a, p)]
    cross = (ab[1] * ap[2] - ab[2] * ap[1], ab[2] * ap[0] - ab[0] * ap[2], ab[0] * ap[1] - ab[1] * ap[0])
    return sum(c * c for c in cross) ** 0.5 / sum(c * c for c in ab) ** 0.5


class TestSafeMove(MotionTestCase):
    """safe_move(): up, horizontal at safe height, down."""

    SAFE_Z = 100.0   # must be reachable above SAFE_POINT and SAFE_POINT_2

    def test_reaches_target(self):
        """safe_move() ends at the target point."""
        self.bot.safe_move(*SAFE_POINT_2, safe_z=self.SAFE_Z)
        self.assertPositionAlmostEqual(self.position(), SAFE_POINT_2)

    def test_travels_at_safe_height(self):
        """While away from start and target (x, y), the arm stays at the safe height."""
        start, target = SAFE_POINT, SAFE_POINT_2
        samples = []
        with ThreadPoolExecutor(max_workers=1) as pool:     # safe_move() blocks, so run it in a thread
            move = pool.submit(self.bot.safe_move, *target, safe_z=self.SAFE_Z)
            while not move.done():
                samples.append(self.position())
                time.sleep(0.05)
            move.result()                                   # raises errors of safe_move()

        def away(p, point):
            """True if p is more than 2 mm from point in x/y."""
            return abs(p.x - point[0]) > 2 or abs(p.y - point[1]) > 2

        travel = [p for p in samples if away(p, start) and away(p, target)]
        self.assertTrue(travel, "no samples recorded during the horizontal move")
        for p in travel:
            self.assertAlmostEqual(p.z, self.SAFE_Z, delta=POSITION_TOLERANCE,
                                   msg=f"z = {p.z:.1f} at x = {p.x:.1f}, y = {p.y:.1f}")


class TestRelativeMotion(MotionTestCase):
    """Relative point-to-point motion: offsets in mm from the current position."""

    def test_move_to_relative(self):
        """move_to_relative() moves by the given Cartesian offset (MOVJ_XYZ_INC)."""
        start = self.position()
        self.bot.move_to_relative(0, 0, 10, 0)
        self.assertPositionAlmostEqual(self.position(), (start.x, start.y, start.z + 10, start.r))

    def test_slide_to_relative(self):
        """slide_to_relative() moves by the given Cartesian offset in mm (MOVL_INC), not in degrees."""
        start = self.position()
        self.bot.slide_to_relative(10, 0, 0, 0)
        self.assertPositionAlmostEqual(self.position(), (start.x + 10, start.y, start.z, start.r))


class TestPath(MotionTestCase):
    """Continuous path following."""

    def test_follow_path(self):
        """follow_path() ends at the last point of an absolute path (not the start point)."""
        x, y, z, _ = SAFE_POINT
        path = [(x + 20, y, z), (x + 20, y + 20, z), (x, y + 20, z), (x + 10, y + 10, z)]
        self.bot.follow_path(path)          # raises DobotPositionError if the end is not reached
        self.assertPositionAlmostEqual(self.position()[:3], path[-1])

    def test_follow_path_relative(self):
        """follow_path_relative() ends at the sum of all offsets."""
        start = self.position()
        self.bot.follow_path_relative([(10, 0, 0), (0, 10, 0)])
        end = self.position()
        self.assertPositionAlmostEqual(end[:3], (start.x + 10, start.y + 10, start.z))


class TestAlarm(MotionTestCase):
    """Alarms during motion."""

    UNREACHABLE = (500.0, 0.0, 50.0, 0.0)   # the reach of the arm is 320 mm

    def tearDown(self):
        """Clears the alarm, so the next test can move."""
        self.bot.clear_alarms()

    def test_unreachable_target_raises_alarm(self):
        """move_to() an unreachable point raises DobotAlarmError; clear_alarms() resets it and the arm moves again."""
        with self.assertRaises(DobotAlarmError) as ctx:
            self.bot.move_to(*self.UNREACHABLE)
        self.assertTrue(ctx.exception.alarms)

        self.bot.clear_alarms()
        self.assertEqual(self.bot.get_alarm_codes(), [], "clear_alarms() did not clear the alarm")
        self.go_safe()

    def test_safe_move_does_not_lower_after_alarm(self):
        """If the target of safe_move() is unreachable, the arm stays at the safe height."""
        with self.assertRaises(DobotAlarmError):
            self.bot.safe_move(500.0, 0.0, 20.0, 0.0, safe_z=100.0)
        time.sleep(1.0)                      # a remaining command would lower the arm now
        self.assertAlmostEqual(self.position().z, 100.0, delta=POSITION_TOLERANCE)


class TestJog(MotionTestCase):
    """Jog motion."""

    def wait_until_still(self, timeout=3.0, interval=0.1, tolerance=0.05):
        """Polls z until it stops changing (arm finished decelerating); fails on timeout."""
        last = self.position().z
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            time.sleep(interval)
            current = self.position().z
            if abs(current - last) < tolerance:
                return current
            last = current
        self.fail(f"Arm still moving {timeout} s after jog stop")

    def test_jog_z_up_and_stop(self):
        """Jogging z upwards raises the arm, direction 0 stops it."""
        start = self.position()
        self.bot.jog("z", 1)
        time.sleep(0.5)
        self.bot.jog("z", 0)
        after_stop = self.wait_until_still()  # arm decelerates, does not stop instantly
        self.assertGreater(after_stop, start.z + 1)

        time.sleep(0.5)                      # after stop, nothing should move anymore
        self.assertAlmostEqual(self.position().z, after_stop, delta=0.5)


if __name__ == "__main__":
    unittest.main()
