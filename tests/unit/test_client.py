"""
Unit-Tests for client.py with a simulated serial interface (FakeSerial).

Each method is tested for:
- which packet is sent (ID, rw-bit, queued-bit, parameter bytes)
- how the Dobot's response is translated into a return value
"""

import struct
import unittest
from unittest.mock import patch

import pytest

import serial

from DobotHub.client import READ_TIMEOUT, Client
from DobotHub.exceptions import (DobotConnectionError, DobotError, DobotProtocolError,
                                 DobotTimeoutError)
from DobotHub.types import GP2, GP4
from tests.helpers import Frame, FakeSerial, floats, frame, uint64


def B(*values):
    """
    Converts a list of integers (0-255) into a list of bytes (as sent
    by the Dobot). Used for boolean flags and small integers.
    """
    return list(values)

# --- Method, Argument, Expected Packet (Frame)
REQUEST_CASES = [
    # device information
    ("get_device_serial_number", (), Frame(0, False, False, [])),
    ("get_device_name", (), Frame(1, False, False, [])),
    ("set_device_name", ("Dobot",), Frame(1, True, False, list(b"Dobot\x00"))),
    ("get_device_version", (), Frame(2, False, False, [])),
    ("get_device_time", (), Frame(4, False, False, [])),
    ("get_device_id", (), Frame(5, False, False, [])),
    # sliding rail
    ("get_sliding_rail_status", (), Frame(3, False, False, [])),
    ("set_sliding_rail_status", (True,), Frame(3, True, True, B(1, 0))),
    ("set_sliding_rail_status", (False, 1), Frame(3, True, True, B(0, 1))),
    ("get_sliding_rail_pose", (), Frame(13, False, False, [])),
    ("set_sliding_rail_jog_params", (50, 60), Frame(74, True, True, floats(50, 60))),
    ("set_point_to_point_sliding_rail_params", (50, 60), Frame(85, True, True, floats(50, 60))),
    ("set_point_to_point_sliding_rail_command", (1, 200, 0, 50, 0, 100),
     Frame(86, True, True, list(struct.pack("<Bfffff", 1, 200, 0, 50, 0, 100)))),
    # pose
    ("get_pose", (), Frame(10, False, False, [])),
    ("reset_pose", (1, 10.0, 20.0), Frame(11, True, False, list(struct.pack("<Bff", 1, 10, 20)))),
    # alarm
    ("get_alarms_state", (), Frame(20, False, False, [])),
    ("clear_alarms_state", (), Frame(20, True, False, [])),
    # homing
    ("get_homing_paramaters", (), Frame(30, False, False, [])),
    ("set_homing_parameters", (200, 0, 50, 0), Frame(30, True, True, floats(200, 0, 50, 0))),
    ("set_homing_command", (0,), Frame(31, True, True, floats(0))),
    ("home", (), Frame(31, True, True, floats(0))),
    # end effector parameters
    ("get_end_effector_gripper", (), Frame(63, False, False, [])),
    ("set_end_effector_gripper", (True, True), Frame(63, True, True, B(1, 1))),
    ("set_end_effector_gripper", (True, False), Frame(63, True, True, B(1, 0))),
    ("set_end_effector_suction_cup", (True, True), Frame(62, True, True, B(1, 1))),
    ("set_end_effector_laser", (True, False), Frame(61, True, True, B(1, 0))),
    # jog
    ("set_jog_common_params", (50, 50), Frame(72, True, True, floats(50, 50))),
    ("set_jog_command", (0, 1), Frame(73, True, True, B(0, 1))),
    ("set_jog_joint_params", ([1, 2, 3, 4], [5, 6, 7, 8]), Frame(70, True, True, floats(1, 2, 3, 4, 5, 6, 7, 8))),
    # PTP
    ("set_point_to_point_joint_params", ([100] * 4, [100] * 4), Frame(80, True, True, floats(*[100] * 8))),
    ("set_point_to_point_coordinate_params", (100, 100, 100, 100), Frame(81, True, True, floats(100, 100, 100, 100))),
    ("set_point_to_point_jump_params", (10, 10), Frame(82, True, True, floats(10, 10))),
    ("set_point_to_point_common_params", (50, 60), Frame(83, True, True, floats(50, 60))),
    ("set_point_to_point_command", (1, 200, 0, 50, 0),
     Frame(84, True, True, list(struct.pack("<Bffff", 1, 200, 0, 50, 0)))),
    ("set_point_to_point_command", (1, 200, 0, 50, 0, False),
     Frame(84, True, False, list(struct.pack("<Bffff", 1, 200, 0, 50, 0)))),
    ("set_point_to_point_jump2_params", (5, 5, 5), Frame(87, True, True, floats(5, 5, 5))),
    # CP
    ("set_continous_trajectory_params", (50, 50, 50), Frame(90, True, True, list(struct.pack("<fffB", 50, 50, 50, 0)))),
    ("set_continous_trajectory_real_time_params", (50, 50, 10),
     Frame(90, True, True, list(struct.pack("<fffB", 50, 50, 10, 1)))),
    ("set_continous_trajectory_command", (1, 200, 0, 50, 50),
     Frame(91, True, True, list(struct.pack("<Bffff", 1, 200, 0, 50, 50)))),
    # ARC
    ("set_arc_command", ([1, 2, 3, 4], [5, 6, 7, 8]), Frame(101, True, True, floats(1, 2, 3, 4, 5, 6, 7, 8))),
    # Wait / Trigger
    ("wait", (500,), Frame(110, True, True, list(struct.pack("<L", 500)))),
    ("set_trigger_command", (1, 0, 2, 1000), Frame(120, True, True, list(struct.pack("<BBBH", 1, 0, 2, 1000)))),
    # IO / Peripherie
    ("set_io_do", (2, 1), Frame(131, True, True, B(2, 1))),
    ("set_extended_motor_velocity", (0, True, 1000), Frame(135, True, True, list(struct.pack("<BBi", 0, 1, 1000)))),
    ("set_color_sensor", (0, 1, 1, 1), Frame(137, True, True, B(1, 1, 1))),
    ("get_color_sensor", (GP2,), Frame(137, False, False, B(GP2, 1, 1))),      # port, 1, version
    ("get_color_sensor", (GP2, 0), Frame(137, False, False, B(GP2, 1, 0))),
    ("set_ir_switch", (0, 1, GP4, 1), Frame(138, True, True, B(1, GP4, 1))),
    ("get_ir_switch", (GP4,), Frame(138, False, False, B(GP4))),
    ("get_io_di", (), Frame(133, False, False, [])),
    ("get_io_di", (5,), Frame(133, False, False, B(5, 0))),                     # address, level
    ("set_io_multiplexing", (5, 3, False), Frame(130, True, False, B(5, 3))),
    # queue control
    ("start_queue", (), Frame(240, True, False, [])),
    ("stop_queue", (), Frame(241, True, False, [])),
    ("stop_queue", (True,), Frame(242, True, False, [])),
    ("stop_queue_download", (), Frame(244, True, False, [])),
    ("clear_queue", (), Frame(245, True, False, [])),
    ("get_current_queue_index", (), Frame(246, True, False, [])),
]


class ClientTestCase(unittest.TestCase):
    """
    Base class for Client tests. Sets up a FakeSerial and a Client instance.
    """

    def setUp(self):
        self.fake = FakeSerial()
        patcher = patch("DobotHub.client.serial.Serial", return_value=self.fake)
        self.serial_cls = patcher.start()
        self.addCleanup(patcher.stop)
        self.client = Client("COM_TEST")


class TestConnection(ClientTestCase):
    """
    Tests for the connection functionality of the Client.
    """
    def test_opens_port_with_dobot_settings(self):
        """
        Checks that the Client opens the serial port with the correct settings for the Dobot.
        """
        kwargs = self.serial_cls.call_args.kwargs
        self.assertEqual(kwargs["port"], "COM_TEST")
        self.assertEqual(kwargs["baudrate"], 115200)
        self.assertEqual(kwargs["timeout"], READ_TIMEOUT)   # read never blocks forever

    def test_connected_and_close(self):
        """
        Tests that the Client reports being connected and can be closed.
        """
        self.assertTrue(self.client.connected())
        self.client.close()
        self.assertFalse(self.client.connected())

    def test_close_twice_is_safe(self):
        """
        Tests that calling close() on the Client twice does not raise an exception.
        """
        self.client.close()
        self.client.close()


class TestRequests(ClientTestCase):
    """
    Tests that Client methods send the expected frames to the Dobot.
    """
    def test_methods_send_expected_frames(self):
        """
        For each method in REQUEST_CASES, calls the method with the given arguments
        and checks that the last request sent matches the expected Frame.
        """
        for name, args, expected in REQUEST_CASES:
            with self.subTest(method=name, args=args):
                # for each case, create a fresh Client to avoid interference from previous calls
                # a parsing error in the (empty) Fake response should not affect other cases
                self.setUp()
                try:
                    getattr(self.client, name)(*args)
                except DobotProtocolError:
                    pass   # Here, only the sent request is checked, not the (empty) response.
                self.assertEqual(len(self.fake.requests), 1, "exactly one packet expected")
                self.assertEqual(self.fake.last, expected)

    def test_raw_frame_of_get_pose(self):
        """
        Tests that get_pose() sends the correct raw frame to the Dobot.
        """
        self.fake.responses[10] = floats(*[0] * 8)
        self.client.get_pose()
        self.assertEqual(self.fake.written, bytes([0xAA, 0xAA, 0x02, 0x0A, 0x00, 0xF6]))

    def test_send_holds_lock_only_during_call(self):
        """
        Tests that the Client's lock is held only during the send() call and is released afterwards.
        """
        self.fake.responses[246] = uint64(1)
        self.client.get_current_queue_index()
        self.assertFalse(self.client.lock.locked())


class TestResponses(ClientTestCase):
    """
    Tests that Client methods correctly interpret the responses from the Dobot.
    """
    def test_get_device_name(self):
        """
        Tests that get_device_name() returns the correct device name.
        """
        self.fake.responses[1] = list(b"Dobot")
        self.assertEqual(self.client.get_device_name(), "Dobot")

    def test_get_pose(self):
        """
        Tests that get_pose() returns the correct pose.
        """
        pose = (200.0, 0.0, 50.0, 0.0, 0.0, 45.0, 45.0, 0.0)
        self.fake.responses[10] = floats(*pose)
        self.assertEqual(self.client.get_pose(), pose)

    def test_get_device_version(self):
        """
        Tests that get_device_version() returns the correct device version.
        """
        self.fake.responses[2] = [3, 7, 0]
        self.assertEqual(self.client.get_device_version(), [3, 7, 0])

    def test_queued_command_returns_queue_index(self):
        """
        Tests that queued commands return the correct queue index.
        """
        self.fake.queue_index = 17
        self.assertEqual(self.client.set_point_to_point_command(1, 200, 0, 50, 0), 17)
        self.assertEqual(self.client.wait(0), 18)

    def test_get_current_queue_index(self):
        """
        Tests that get_current_queue_index() returns the correct queue index.
        """
        self.fake.responses[246] = uint64(99)
        self.assertEqual(self.client.get_current_queue_index(), 99)

    def test_get_ir_state(self):
        """
        Tests that get_ir_state() returns the correct state of the IR sensor.
        """
        self.fake.responses[138] = [1]
        self.assertTrue(self.client.get_ir_state(GP4))
        self.fake.responses[138] = [0]
        self.assertFalse(self.client.get_ir_state(GP4))

    def test_get_homing_parameters(self):
        """
        Tests that get_homing_parameters() returns the correct homing parameters.
        """
        self.fake.responses[30] = floats(200, 0, 50, 0)
        self.assertEqual(self.client.get_homing_paramaters(), (200, 0, 50, 0))

    def test_get_alarms_state(self):
        """
        Tests that get_alarms_state() returns the 16-byte alarm response as one int bitmask.
        """
        self.fake.responses[20] = [0] * 16
        self.assertEqual(self.client.get_alarms_state(), 0)
        self.fake.responses[20] = [0, 0, 0x02] + [0] * 13      # bit 17 = alarm code 0x11
        self.assertEqual(self.client.get_alarms_state(), 1 << 17)

    def test_get_color_sensor(self):
        """
        Tests that get_color_sensor() returns (r, g, b).
        """
        self.fake.responses[137] = [10, 20, 30]
        self.assertEqual(self.client.get_color_sensor(GP2), (10, 20, 30))

    def test_get_io_di(self):
        """
        Tests that get_io_di() returns (address, level).
        """
        self.fake.responses[133] = [4, 1]
        self.assertEqual(self.client.get_io_di(), (4, 1))
        self.assertEqual(self.client.get_io_di(4), (4, 1))

    def test_get_sliding_rail_status(self):
        """
        Tests that get_sliding_rail_status() returns the enabled flag.
        """
        self.fake.responses[3] = [1]
        self.assertEqual(self.client.get_sliding_rail_status(), 1)

    def test_set_sliding_rail_status_returns_queue_index(self):
        """
        Tests that set_sliding_rail_status() is queued and returns the queue index.
        """
        self.fake.queue_index = 5
        self.assertEqual(self.client.set_sliding_rail_status(True), 5)

    def test_get_sliding_rail_pose(self):
        """
        Tests that get_sliding_rail_pose() returns the rail position in mm.
        """
        self.fake.responses[13] = floats(150.5)
        self.assertEqual(self.client.get_sliding_rail_pose(), 150.5)


class TestConveyorConversion(ClientTestCase):
    """
    Tests the conversion from mm/s to pulses for the conveyor speed.
    """
    def test_mm_per_second_to_pulses(self):
        """
        Tests that set_conveyor_speed() correctly converts mm/s to pulses and calls set_extended_motor
        """
        with patch.object(self.client, "set_extended_motor_velocity") as motor:
            self.client.set_conveyor_speed(50)
        pulses = round(50 * (360.0 / 1.8 * 10.0 * 16.0) / (3.1415926535898 * 36.0))
        motor.assert_called_once()
        index, enable, value, queue = motor.call_args.args
        self.assertEqual((index, enable, queue), (0, True, True))
        self.assertIsInstance(value, int)          # sent as int32
        self.assertEqual(value, pulses)

    def test_negative_speed_reverses(self):
        """
        Tests that set_conveyor_speed() correctly handles negative speeds by reversing the direction.
        """
        with patch.object(self.client, "set_extended_motor_velocity") as motor:
            self.client.set_conveyor_speed(-50, index=1)
        self.assertLess(motor.call_args.args[2], 0)
        self.assertEqual(motor.call_args.args[0], 1)

    def test_zero_speed_stops(self):
        """
        Tests that set_conveyor_speed() correctly handles zero speed by stopping the motor.
        """
        with patch.object(self.client, "set_extended_motor_velocity") as motor:
            self.client.set_conveyor_speed(0)
        self.assertEqual(motor.call_args.args[2], 0)


class TestWaitUntilDone(ClientTestCase):
    """
    Tests the wait_until_done() method of the Client.
    """
    @patch("DobotHub.client.sleep")
    def test_waits_until_target_index_reached(self, sleep):
        """
        Tests that wait_until_done() waits until the target queue index is reached.
        """
        with patch.object(self.client, "get_current_queue_index", side_effect=[3, 4, 5]) as idx:
            self.client.wait_until_done(5)
        self.assertEqual(idx.call_count, 3)


class TestErrors(ClientTestCase):
    """
    Tests that connection and response problems raise the matching DobotError.
    """
    def test_port_cannot_be_opened(self):
        """
        A SerialException when opening the port becomes a DobotConnectionError with the port.
        """
        self.serial_cls.side_effect = serial.SerialException("access denied")
        with self.assertRaises(DobotConnectionError) as ctx:
            Client("COM99")
        self.assertEqual(ctx.exception.port, "COM99")
        self.assertIn("COM99", str(ctx.exception))
        self.assertIsInstance(ctx.exception.__cause__, serial.SerialException)

    def test_send_on_closed_connection(self):
        """
        Sending after close() raises DobotConnectionError and sends nothing.
        """
        self.client.close()
        with self.assertRaises(DobotConnectionError):
            self.client.get_pose()
        self.assertEqual(self.fake.requests, [])

    def test_connection_lost_while_sending(self):
        """
        A SerialException during write (e.g. USB unplugged) becomes a DobotConnectionError.
        """
        with patch.object(self.fake, "write", side_effect=serial.SerialException("device gone")):
            with self.assertRaises(DobotConnectionError):
                self.client.get_pose()
        self.assertFalse(self.client.lock.locked())

    def test_lock_released_on_error(self):
        """
        The lock is released even if parsing the response fails.
        """
        self.fake.responses[10] = floats(1, 2, 3)   # Pose too short -> DobotProtocolError in send()
        with self.assertRaises(DobotProtocolError) as ctx:
            self.client.get_pose()
        self.assertEqual(ctx.exception.message_id, 10)
        self.assertFalse(self.client.lock.locked())

    def test_invalid_response_raises_dobot_error(self):
        """
        A response with a wrong header raises a DobotProtocolError (a DobotError).
        """
        self.fake.auto_respond = False
        self.fake.queue(b"\x00\x00\x00")
        with self.assertRaises(DobotProtocolError):
            self.client.get_pose()

    def test_timeout_raises_dobot_error(self):
        """
        A missing response (timeout) raises a DobotTimeoutError (a DobotError).
        """
        self.fake.auto_respond = False
        with self.assertRaises(DobotTimeoutError) as ctx:
            self.client.get_pose()
        self.assertIsInstance(ctx.exception, DobotError)

    def test_response_with_other_message_id(self):
        """
        A response to another message ID raises a DobotProtocolError.
        """
        self.fake.auto_respond = False
        self.fake.queue(frame(246, uint64(1), rw=True))     # answer to get_current_queue_index
        with self.assertRaises(DobotProtocolError) as ctx:
            self.client.get_device_time()                   # ID 4
        self.assertIn("expected 4", str(ctx.exception))


class TestFixedParsers(ClientTestCase):
    """
    Commands that failed before the parser fixes (IDs 32, 60, 155, 156, non-queued setters).
    """

    def test_set_end_effector_params(self):
        """
        set_end_effector_params() sends the three offsets as floats.
        """
        self.client.set_end_effector_params(1.0, 2.0, 3.0)
        self.assertEqual(self.fake.last, Frame(60, True, False, floats(1, 2, 3)))

    def test_set_wifi_gateway_and_dns(self):
        """
        set_wifi_gateway() and set_wifi_dns() send the 4 address bytes.
        """
        self.client.set_wifi_gateway(0, 192, 168, 1, 1)
        self.assertEqual(self.fake.last, Frame(155, True, False, [192, 168, 1, 1]))
        self.client.set_wifi_dns(0, 8, 8, 8, 8)
        self.assertEqual(self.fake.last, Frame(156, True, False, [8, 8, 8, 8]))

    def test_non_queued_setter_with_empty_response(self):
        """
        A non-queued setter with an empty response returns [] instead of failing.
        """
        self.assertEqual(self.client.set_handheld_teaching_mode(1), [])

    def test_get_auto_leveling(self):
        """
        get_auto_leveling() returns the single float result.
        """
        self.fake.responses[32] = floats(0.5)
        self.assertEqual(self.client.get_auto_leveling(), 0.5)


class TestKnownBugs(ClientTestCase):
    """
    Tests for known bugs in the Client implementation.
    """

    @pytest.mark.xfail(strict=True, raises=struct.error,
                       reason="Parser ID 89 expects 6 values (Bfffff), method passes 3")
    def test_set_point_to_point_sliding_rail_po_command(self):
        """
        set_point_to_point_sliding_rail_po_command() can be sent.
        """
        self.client.set_point_to_point_sliding_rail_po_command(50, 1, 1)


if __name__ == "__main__":
    unittest.main()
