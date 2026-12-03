'''
Custom exceptions for the Dobot API.

DobotError
DobotConnectionError
DobotProtocolError
DobotTimeoutError
DobotAlarmError
...

'''


class DobotError(Exception):
    """Base class for all DobotHub errors."""

class DobotConnectionError(DobotError):
    """Dobot not found or serial connection failed."""

class DobotTimeoutError(DobotError):
    """The Dobot made no progress on its command queue within the timeout (e.g. alarm, stuck command)."""