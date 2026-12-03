"""
Hardware-tests for DobotHub.
Step 6: sliding rail kit.

The Dobot must be mounted on the sliding rail. Run only these tests with:
    pytest --dobot -m rail

The rail is homed at the start (rail moves to its end switch, arm to its home position).
Set RAIL_VERSION to 1 if you use rail kit V2.
"""

import time
import unittest

import pytest

from tests.hardware.base import SAFE_POINT, POSITION_TOLERANCE, HardwareTestCase

RAIL_VERSION = 0          # 0 = rail kit V1, 1 = rail kit V2
RAIL_START = 200.0        # mm, start position for the tests (room in both directions)


@pytest.mark.rail
@pytest.mark.motion
class TestSlidingRail(HardwareTestCase):
    """Sliding rail: enable, speed, absolute/relative moves, jog and combined arm + rail moves."""

    @classmethod
    def setUpClass(cls):
        """Enables and homes the rail, sets a moderate speed."""
        super().setUpClass()
        cls.bot.rail_enable(version=RAIL_VERSION)
        cls.bot.rail_speed(50, 50)
        cls.bot.home()

    @classmethod
    def tearDownClass(cls):
        """Stops a running jog and disables the rail."""
        cls.bot.rail_jog(0)
        cls.bot.rail_disable()

    def setUp(self):
        """Arm to the safe point, rail to the start position."""
        self.go_safe()
        self.bot.rail_move_to(RAIL_START)

    def tearDown(self):
        """Stops the rail jog after each test."""
        self.bot.rail_jog(0)

    def test_rail_is_enabled(self):
        """rail_enabled() reports True after rail_enable()."""
        self.assertTrue(self.bot.rail_enabled())

    def test_rail_speed_is_read_back(self):
        """rail_speed() sets the PTP rail parameters."""
        self.bot.rail_speed(40, 30)
        velocity, acceleration = self.client.get_point_to_point_sliding_rail_params()
        self.bot.rail_speed(50, 50)
        self.assertAlmostEqual(velocity, 40, delta=0.1)
        self.assertAlmostEqual(acceleration, 30, delta=0.1)

    def test_rail_move_to_keeps_arm_pose(self):
        """rail_move_to() reaches the rail position and the arm does not move."""
        arm_before = self.bot.get_pose()[:4]
        self.bot.rail_move_to(RAIL_START + 100)
        self.assertAlmostEqual(self.bot.get_rail_pose(), RAIL_START + 100, delta=POSITION_TOLERANCE)
        self.assertPositionAlmostEqual(self.bot.get_pose()[:4], arm_before)

    def test_rail_move_relative_both_directions(self):
        """rail_move_relative() moves forward and backward by the given distance."""
        self.bot.rail_move_relative(50)
        self.assertAlmostEqual(self.bot.get_rail_pose(), RAIL_START + 50, delta=POSITION_TOLERANCE)
        self.bot.rail_move_relative(-100)
        self.assertAlmostEqual(self.bot.get_rail_pose(), RAIL_START - 50, delta=POSITION_TOLERANCE)

    def test_rail_jog_both_directions(self):
        """rail_jog(+1) increases and rail_jog(-1) decreases the rail position."""
        for direction in (1, -1):
            with self.subTest(direction=direction):
                start = self.bot.get_rail_pose()
                self.bot.rail_jog(direction)
                time.sleep(0.5)
                self.bot.rail_jog(0)
                time.sleep(0.5)    # wait until the rail has decelerated
                moved = self.bot.get_rail_pose() - start
                self.assertGreater(moved * direction, 1.0, f"rail moved {moved:.1f} mm")

    def test_move_with_rail(self):
        """move_with_rail() moves arm and rail to their targets in one command."""
        x, y, z, r = SAFE_POINT
        target = (x + 20, y, z + 10, r)
        self.bot.move_with_rail(*target, RAIL_START + 80)
        self.assertPositionAlmostEqual(self.bot.get_pose()[:4], target)
        self.assertAlmostEqual(self.bot.get_rail_pose(), RAIL_START + 80, delta=POSITION_TOLERANCE)


if __name__ == "__main__":
    unittest.main()
