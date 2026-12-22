'''
Custom exceptions for the Dobot API.

DobotError              base class, catch it to handle every DobotHub error
DobotConnectionError    no Dobot found, port cannot be opened or connection lost
DobotTimeoutError       Dobot does not respond or does not finish in time
DobotProtocolError      invalid response (header, checksum, length, message ID)
DobotAlarmError         Dobot is in an alarm state
DobotPositionError      arm did not reach the expected end position (no alarm)
DobotValueError         invalid argument passed to a Dobot function (also a ValueError)

Every exception has a default message; the place that raises it can pass a more specific one.
'''


class DobotError(Exception):
    """Base class for all DobotHub errors."""
    default_message = "Unknown Dobot error."

    def __init__(self, message=None):
        super().__init__(message or self.default_message)


class DobotConnectionError(DobotError):
    """Dobot not found, serial port cannot be opened or connection lost."""
    default_message = ("No connection to the Dobot. Check the USB cable, the port and that no "
                       "other program (e.g. DobotStudio) is using it.")

    def __init__(self, message=None, port=None):
        self.port = port
        super().__init__(message)


class DobotTimeoutError(DobotError):
    """Dobot does not respond, or a command does not finish in time."""
    default_message = ("The Dobot did not respond or finish the command in time. "
                       "Check that it is switched on and connected.")


class DobotProtocolError(DobotError):
    """Response from the Dobot is invalid (wrong header, checksum, length or message ID)."""
    default_message = "Invalid response from the Dobot (wrong header, checksum or length)."

    def __init__(self, message=None, message_id=None):
        self.message_id = message_id
        super().__init__(message)


class DobotAlarmError(DobotError):
    """Dobot is in an alarm state; alarms holds the alarm bitmask."""
    default_message = ("The Dobot is in an alarm state. Check the alarms with get_alarms() "
                       "and reset them with clear_alarms().")

    def __init__(self, message=None, alarms=None):
        self.alarms = alarms
        super().__init__(message)


class DobotPositionError(DobotError):
    """Arm stopped away from the expected position; expected and actual are (x, y, z) in mm."""
    default_message = ("The Dobot did not reach the expected position. "
                       "Check that the arm is not blocked and restart the Dobot if it happens again.")

    def __init__(self, message=None, expected=None, actual=None):
        self.expected = expected
        self.actual = actual
        super().__init__(message)


class DobotValueError(DobotError, ValueError):
    """Invalid argument passed to a Dobot function. Can also be caught as ValueError."""
    default_message = "Invalid argument passed to a Dobot function."
