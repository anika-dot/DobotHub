"""
Dobot Protocol Package.
Build messages to send to the Dobot and parse messages received from the Dobot.
"""

import struct

from .exceptions import DobotProtocolError, DobotTimeoutError
from .parser import parsers


class Message:
    """
    Represents a message to be sent to or received from the Dobot.
    """
    def __init__(self, header, length, id, rw, is_queued, params, direction='in'):
        self.header = header
        self.length = length
        self.id = id
        self.rw = rw
        self.is_queued = is_queued
        self.raw_params = []
        self.params = []

        if direction == 'in':
            self.raw_params = params
            self.params = self.parse_params('in')
        elif direction == 'out':
            self.params = params
            self.raw_params = self.parse_params('out')

    @staticmethod
    def calculate_checksum(payload):
        """
        Calculate the checksum for a given payload.
        """
        r = sum(payload) % 256
        # Calculate the two's complement
        check_byte = (256 - r) % 256
        return check_byte

    @staticmethod
    def verify_checksum(payload, checksum):
        """
        Verify the checksum for a given payload and checksum.
        """
        a = sum(payload) % 256
        is_correct = True if (a + checksum) % 256 == 0 else False
        return is_correct

    @staticmethod
    def parse(message):
        """
        Parse a message received from the Dobot.
        Raises DobotProtocolError on a wrong checksum or params that cannot be parsed.
        """
        bytes = list(message)

        header = bytes[0:2]
        length = bytes[2]
        id = bytes[3]
        control = bytes[4]
        rw = (control & 1) == 1
        is_queued = ((control & 2) >> 1) == 1
        params = bytes[5:-1]
        checksum = bytes[-1]

        if not Message.verify_checksum([id] + [control] + params, checksum):
            raise DobotProtocolError(
                f"Invalid response from the Dobot: wrong checksum (message ID {id}).", message_id=id)
        try:
            return Message(header, length, id, rw, is_queued, params)
        except (struct.error, IndexError, KeyError) as e:   # KeyError: unknown message ID
            raise DobotProtocolError(
                f"Invalid response from the Dobot: cannot parse params of message ID {id} "
                f"({len(params)} bytes: {e}).", message_id=id) from e

    @staticmethod
    def read(serial):
        """
        Read a message from the serial port.
        Raises DobotTimeoutError if no or an incomplete response arrives,
        DobotProtocolError if the header is wrong.
        """
        header = serial.read(2)
        if not header:
            raise DobotTimeoutError("The Dobot did not respond. Check that it is switched on and connected.")
        if header != b'\xaa\xaa':
            raise DobotProtocolError(f"Invalid response from the Dobot: wrong header {header!r}.")
        length = int.from_bytes(serial.read(1), 'little')
        payload = serial.read(length)
        checksum = serial.read(1)
        if len(payload) < length or not checksum:
            raise DobotTimeoutError(
                f"Incomplete response from the Dobot ({len(payload)} of {length} bytes received).")

        return Message.parse(header + bytes([length]) + payload + checksum)

    def parse_params(self, direction):
        """
        Parse the parameters of the message based on its ID and direction.
        """
        message_parsers = parsers[self.id]

        if direction == 'in':
            if message_parsers is None:
                return None

            parser = None
            if self.rw == 0 and self.is_queued == 0:
                parser = message_parsers[0]
            elif self.rw == 1 and self.is_queued == 0:
                # Added. A non-queued setter gets an empty response (protocol), nothing to parse.
                if not self.raw_params:
                    return []
                parser = message_parsers[0]
            elif self.rw == 1 and self.is_queued == 1:
                parser = message_parsers[2]

            if parser is None:
                return []

            return parser(self.raw_params)
        elif direction == 'out':
            if message_parsers is None:
                return []

            parser = None
            if direction == 'out' and self.rw == 1:
                parser = message_parsers[3]

            if parser is None:
                return []

            return parser(self.params)

    def package(self):
        """
        Package the message to be sent to the Dobot.
        """
        self.length = 2 + len(self.raw_params)
        control = int('000000' + str(int(self.is_queued)) + str(int(self.rw)), 2)
        self.checksum = Message.calculate_checksum([self.id] + [control] + self.raw_params)

        result = bytes(self.header + [self.length] + [self.id] + [control] + self.raw_params + [self.checksum])

        return result