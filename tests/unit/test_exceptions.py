"""Unit tests for exceptions.py: default messages, inheritance and extra attributes."""

import unittest

from DobotHub.exceptions import (DobotAlarmError, DobotConnectionError, DobotError,
                                 DobotPositionError, DobotProtocolError, DobotTimeoutError,
                                 DobotValueError)

ALL = (DobotError, DobotConnectionError, DobotTimeoutError, DobotProtocolError,
       DobotAlarmError, DobotPositionError, DobotValueError)


class TestExceptions(unittest.TestCase):
    """DobotHub exception classes."""

    def test_all_are_dobot_errors(self):
        """Every exception can be caught with `except DobotError`."""
        for cls in ALL:
            with self.subTest(cls=cls.__name__):
                self.assertTrue(issubclass(cls, DobotError))

    def test_default_message(self):
        """Without a message, str() is the class default message."""
        for cls in ALL:
            with self.subTest(cls=cls.__name__):
                self.assertEqual(str(cls()), cls.default_message)
                self.assertTrue(cls.default_message.endswith("."))

    def test_default_messages_are_distinct(self):
        """Every class has its own default message."""
        self.assertEqual(len({cls.default_message for cls in ALL}), len(ALL))

    def test_custom_message(self):
        """A given message replaces the default message."""
        self.assertEqual(str(DobotTimeoutError("No response after 2 s.")), "No response after 2 s.")

    def test_extra_attributes(self):
        """port, message_id, alarms, expected and actual are stored; they default to None."""
        self.assertEqual(DobotConnectionError(port="COM8").port, "COM8")
        self.assertEqual(DobotProtocolError(message_id=10).message_id, 10)
        self.assertEqual(DobotAlarmError(alarms=0x20000).alarms, 0x20000)
        self.assertIsNone(DobotConnectionError().port)
        self.assertIsNone(DobotProtocolError().message_id)
        self.assertIsNone(DobotAlarmError().alarms)
        error = DobotPositionError(expected=(1, 2, 3), actual=(4, 5, 6))
        self.assertEqual((error.expected, error.actual), ((1, 2, 3), (4, 5, 6)))
        self.assertIsNone(DobotPositionError().expected)
        self.assertIsNone(DobotPositionError().actual)

    def test_value_error_is_also_builtin_value_error(self):
        """DobotValueError can also be caught as ValueError."""
        with self.assertRaises(ValueError):
            raise DobotValueError()


if __name__ == "__main__":
    unittest.main()
