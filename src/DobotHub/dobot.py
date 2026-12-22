'''
Dobot API with core functionality for the Dobot Magician robot.
Everything that needs to be sent to the robot is done through this API.

robot.move_to(...)
robot.safe_move(...)
robot.get_pose()
robot.home()

robot.gripper(...)
robot.suction(...)
robot.conveyor(...)
robot.rail_move_to(...)

robot.get_ir()
robot.get_color()

robot.set_io(...)
robot.get_io(...)

robot.get_alarms()
...

'''

from math import isfinite
from numbers import Real
from time import sleep, time
from serial.tools import list_ports

from .client import Client
from .exceptions import (DobotAlarmError, DobotConnectionError, DobotPositionError,
                         DobotProtocolError, DobotTimeoutError, DobotValueError)
from .types import Pose, Position, Joints, MODE_PTP, GP1, GP2, GP4, GP5



def find_port():
    """
    Return the first serial port that looks like a Dobot (USB VID 4292/6790).
    Raises DobotConnectionError if no Dobot is found.
    """
    for p in list_ports.comports():
        if p.vid in (4292, 6790):
            return p.device
    raise DobotConnectionError(
        "No Dobot found. Check the USB cable and that the Dobot is switched on, "
        "or pass the port explicitly, e.g. Dobot('COM5').")


def _distance(a, b):
    """Added. Euclidean distance between two points of equal length."""
    return sum((p - q) ** 2 for p, q in zip(a, b)) ** 0.5


# ----- Input validation (Added) -----
# Invalid arguments raise DobotValueError before anything is sent to the Dobot.
_PORTS = {GP1: "GP1", GP2: "GP2", GP4: "GP4", GP5: "GP5"}


def _number(name, value):
    """Added. Return value if it is a finite real number (not bool), else raise DobotValueError."""
    if isinstance(value, bool) or not isinstance(value, Real) or not isfinite(value):
        raise DobotValueError(f"Invalid {name} {value!r}: must be a number.")
    return value


def _numbers(**values):
    """Added. Check several numbers given as name=value."""
    for name, value in values.items():
        _number(name, value)


def _positive(name, value, maximum=None):
    """Added. Return value if it is a number > 0 (and <= maximum), else raise DobotValueError."""
    _number(name, value)
    if value <= 0 or (maximum is not None and value > maximum):
        limit = f"between 0 and {maximum}" if maximum is not None else "greater than 0"
        raise DobotValueError(f"Invalid {name} {value!r}: must be {limit}.")
    return value


def _choice(name, value, allowed):
    """Added. Return value if it is one of allowed (bool is not accepted), else raise DobotValueError."""
    if isinstance(value, bool) or value not in allowed:
        raise DobotValueError(f"Invalid {name} {value!r}: use one of {', '.join(map(str, allowed))}.")
    return value


def _mode(mode):
    """Added. Return mode if it is a MODE_PTP value (0-9), else raise DobotValueError."""
    return _choice("mode", mode, [int(m) for m in MODE_PTP])


def _port(port):
    """Added. Return port if it is a sensor port (GP1, GP2, GP4, GP5), else raise DobotValueError."""
    if isinstance(port, bool) or port not in _PORTS:
        raise DobotValueError(f"Invalid port {port!r}: use GP1, GP2, GP4 or GP5 from DobotHub.types.")
    return port


def _path(path, absolute):
    """Added. Check that path is a list of (x, y, z) points with numbers."""
    try:
        points = list(path)
    except TypeError:
        raise DobotValueError(f"Invalid path {path!r}: must be a list of (x, y, z) points.") from None
    for i, point in enumerate(points):
        if isinstance(point, (str, bytes)) or not hasattr(point, "__len__") or len(point) < 3:
            raise DobotValueError(f"Invalid path point {i}: {point!r}, expected (x, y, z).")
        names = ("x", "y", "z") if absolute else ("dx", "dy", "dz")
        for name, value in zip(names, point[:3]):
            _number(f"{name} of path point {i}", value)
    return points


def _check_eio(address):
    """Added. Return address if it is a valid EIO address (1-20), else raise DobotValueError."""
    if not isinstance(address, int) or isinstance(address, bool) or not 1 <= address <= 20:
        raise DobotValueError(f"Invalid EIO address {address!r}: use an integer from 1 to 20.")
    return address


class Dobot:
    """
    Dobot API with core functionality for the Dobot Magician robot.
    """
    def __init__(self, port=None):
        # Connect to the Dobot on the given port; without a port, find_port() detects it.
        self.client = Client(port or find_port())
        self.safe_z = 100.0     # Added. default travel height in mm for safe_move()
        self.wait_timeout = 10.0  # Added. wait() raises after this many seconds without progress
        self.home_timeout = 120.0  # Added. same, while homing (the Dobot reports no motion then)
        self.path_tolerance = 2.0  # Added. max. distance in mm between path end point and final position
        self._home_index = 0    # Added. queue index of the last homing command
        self._rail_on = False   # Added. rail position is only polled while the rail is enabled

        self.clear_alarms()     # also stops, empties and restarts the queue

        self.client.set_point_to_point_jump_params(10, 10)
        self.client.set_point_to_point_joint_params([100, 100, 100, 100], [100, 100, 100, 100]) # Geändert von 50 auf 100
        self.client.set_point_to_point_coordinate_params(100, 100, 100, 100) # Geändert von 50 auf 100
        self.client.set_point_to_point_common_params(100, 100) # Geändert von 50 auf 100
        self.client.set_point_to_point_jump2_params(5, 5, 5)

        self.client.set_jog_joint_params([50, 50, 50, 50], [50, 50, 50, 50])
        self.client.set_jog_coordinate_params([50, 50, 50, 50], [50, 50, 50, 50])
        self.client.set_jog_common_params(50, 50)

        self.client.set_continous_trajectory_params(50, 50, 50)

    def connected(self):
        """
        Returns True if the Dobot is connected.
        """
        return self.client.connected()

# ----- Get Pose -----
    def get_pose(self):
        """
        Returns the current pose of the Dobot as a tuple (x, y, z, r, joint1, joint2, joint3, joint4).
        """
        return self.client.get_pose()

    def get_pose_named(self):
        """
        Returns the current pose of the Dobot as a Pose object with named attributes.
        """
        v = self.client.get_pose()
        return Pose(Position(*v[:4]), Joints(*v[4:8]))

# ----- Homing -----
    def home(self, wait=True):
        """
        Move the Dobot to the home position.
        Added. wait() allows self.home_timeout seconds until homing is finished.
        """
        self._home_index = self.client.set_homing_command(0)
        if wait:
            self.wait()

    def set_home(self, x, y, z, r=0):
        """
        Set the given position as the home position.
        """
        _numbers(x=x, y=y, z=z, r=r)
        self.client.set_homing_parameters(x, y, z, r)
    
# ----- Movement -----
    # move_* = joint interpolation (fast, curved path), slide_* = linear (straight line).
    # x, y, z in mm, r = end effector rotation in degrees.
    def move_to(self, x, y, z, r, mode=MODE_PTP.MOVJ_XYZ, wait=True):
        """
        Move to the absolute position (x, y, z, r) with joint interpolation (fast, curved path).
        mode: any MODE_PTP value for special cases.
        """
        _numbers(x=x, y=y, z=z, r=r)
        self.client.set_point_to_point_command(_mode(mode), x, y, z, r)
        if wait:
            self.wait()

    def slide_to(self, x, y, z, r, wait=True):
        """
        Move to the absolute position (x, y, z, r) on a straight line.
        """
        _numbers(x=x, y=y, z=z, r=r)
        self.client.set_point_to_point_command(MODE_PTP.MOVL_XYZ, x, y, z, r)
        if wait:
            self.wait()

    def move_to_relative(self, x, y, z, r, wait=True):
        """
        Move by the offset (x, y, z, r) from the current position with joint interpolation.
        """
        _numbers(x=x, y=y, z=z, r=r)
        self.client.set_point_to_point_command(MODE_PTP.MOVJ_XYZ_INC, x, y, z, r)
        if wait:
            self.wait()

    def slide_to_relative(self, x, y, z, r, wait=True):
        """
        Move by the offset (x, y, z, r) from the current position on a straight line.
        """
        _numbers(x=x, y=y, z=z, r=r)
        self.client.set_point_to_point_command(MODE_PTP.MOVL_INC, x, y, z, r)
        if wait:
            self.wait()

    def safe_move(self, x, y, z, r, safe_z=None, wait=True):
        """
        Added. Move vertically up to a safe height, horizontally to (x, y, r), then down to z.
        safe_z defaults to self.safe_z; the travel height is never below the start or target z.
        Each part is only sent after the previous one succeeded, so the arm never lowers after an
        alarm. Therefore wait=False only skips waiting for the last part (down).
        """
        _numbers(x=x, y=y, z=z, r=r)
        if safe_z is not None:
            _number("safe_z", safe_z)
        self.wait()                                   # current pose must be final
        x0, y0, z0, r0 = self.client.get_pose()[:4]
        height = max(self.safe_z if safe_z is None else safe_z, z0, z)
        line = MODE_PTP.MOVL_XYZ                      # linear moves keep z constant
        self.client.set_point_to_point_command(line, x0, y0, height, r0)
        self.wait()                                   # raises DobotAlarmError -> next part is not sent
        self.client.set_point_to_point_command(line, x, y, height, r)
        self.wait()
        self.client.set_point_to_point_command(line, x, y, z, r)
        if wait:
            self.wait()

# ----- Waiting -----
    def wait(self, queue_index=None, timeout=None):
        """
        Block until all queued commands (incl. queue_index) are finished.
        Raises DobotAlarmError as soon as an alarm is active (while homing: only at the end); the
        queue is then stopped and emptied, and commands only run again after clear_alarms().
        Raises DobotTimeoutError if queue index and arm/rail position do not change for
        timeout seconds. Default: self.wait_timeout, or self.home_timeout
        while homing, because the reported position does not change then.
        """
        marker = self.client.wait(0)          # no-op at the end of the queue
        last_state = None
        while True:
            index = self.client.get_current_queue_index()
            homing = index < self._home_index
            if not homing:
                self._stop_on_alarm()         # also before returning: the Dobot skips a failed command
            if index >= marker:
                return
            state = (index, self._motion_state())
            if state != last_state:           # progress -> restart the timeout
                last_state = state
                limit = timeout
                if limit is None:
                    limit = self.home_timeout if homing else self.wait_timeout
                deadline = time() + limit
            elif time() > deadline:
                self._stop_on_alarm()         # not checked yet while homing
                raise DobotTimeoutError(
                    f"No progress for {limit} s (queue index {index}, waiting for {marker}), "
                    "no alarm active. Check that the arm is not blocked.")
            sleep(0.1)

    def _stop_on_alarm(self):
        """
        Added. Like check_alarms(), but stops the arm and discards all queued commands before raising.
        """
        try:
            self.check_alarms()
        except DobotAlarmError:
            self.client.stop_queue(True)
            self.client.clear_queue()
            raise

    def _motion_state(self):
        """
        Added. Arm pose (and rail position if enabled), rounded to 0.1, to detect motion.
        """
        state = tuple(round(v, 1) for v in self.client.get_pose())
        if self._rail_on:
            state += (round(self.client.get_sliding_rail_pose(), 1),)
        return state

# ----- Path Following -----
    def follow_path(self, path, wait=True):
        """
        Move according to the given path, which is a list of points [(x1, y1, z1), (x2, y2, z2), ...].
        The points are absolute coordinates.
        Added. With wait=True, raises DobotPositionError if the arm stops away from the last point.
        """
        path = _path(path, absolute=True)
        self.client.stop_queue()
        queue_index = None
        for point in path:
            queue_index = self.client.set_continous_trajectory_command(1, point[0], point[1], point[2], 50)
        self.client.start_queue()
        if wait:
            self.wait(queue_index)
            if path:
                self._check_end_position(tuple(path[-1][:3]))

    def follow_path_relative(self, path, wait=True):
        """
        Move according to the given path, which is a list of points [(dx1, dy1, dz1), (dx2, dy2, dz2), ...].
        The points are relative coordinates.
        Added. With wait=True, raises DobotPositionError if the arm stops away from start + all offsets
        (start = position when called, so earlier motions must be finished).
        """
        path = _path(path, absolute=False)
        start = tuple(self.client.get_pose()[:3]) if wait else None
        self.client.stop_queue()
        queue_index = None
        for point in path:
            queue_index = self.client.set_continous_trajectory_command(0,  point[0], point[1], point[2], 50)
        self.client.start_queue()
        if wait:
            self.wait(queue_index)
            target = tuple(s + sum(p[i] for p in path) for i, s in enumerate(start))
            self._check_end_position(target)

    def _check_end_position(self, target, poll=0.1, still_polls=5):
        """
        Added. Wait until the arm is at target (x, y, z) or stands still, else raise DobotPositionError.
        The pose is polled because the queue index of a CP path can finish before the arm arrives.
        """
        last = position = None
        still = 0
        for _ in range(max(1, int(self.wait_timeout / poll))):
            position = tuple(self.client.get_pose()[:3])
            if _distance(position, target) <= self.path_tolerance:
                return
            still = still + 1 if last is not None and _distance(position, last) < 0.1 else 0
            if still >= still_polls:          # standing still for still_polls * poll seconds
                break
            last = position
            sleep(poll)
        self._stop_on_alarm()                 # an alarm is the better explanation
        raise DobotPositionError(
            "The path did not reach its end point: expected "
            f"({', '.join(f'{v:.1f}' for v in target)}), arm is at "
            f"({', '.join(f'{v:.1f}' for v in position)}) without an alarm. "
            "Check that the arm is not blocked; if it happens again, restart the Dobot.",
            expected=target, actual=position)

# ----- Speed -----
    def speed(self, velocity=100, acceleration=100):
        """
        Set the movement speed and acceleration.
        velocity, acceleration: ratio in percent (common) and mm/s, mm/s² (coordinate)
        Added. Raises DobotValueError unless both are numbers in (0, 100].
        """
        _positive("velocity", velocity, 100)
        _positive("acceleration", acceleration, 100)
        self.client.set_point_to_point_common_params(velocity, acceleration)
        self.client.set_point_to_point_coordinate_params(velocity, velocity, acceleration, acceleration)

# ----- Alarms -----
    def get_alarms(self):
        """
        Returns the active alarms as an int bitmask (bit n set = alarm code n active).
        """
        return self.client.get_alarms_state()

    def get_alarm_codes(self):
        """
        Returns the active alarm codes as a list, e.g. [0x11, 0x40]; empty if no alarm.
        """
        alarms = self.get_alarms()
        return [bit for bit in range(alarms.bit_length()) if alarms >> bit & 1]

    def check_alarms(self):
        """
        Raise DobotAlarmError if the Dobot has active alarms.
        """
        codes = self.get_alarm_codes()
        if codes:
            raise DobotAlarmError(
                f"The Dobot is in an alarm state (alarm codes: {', '.join(hex(c) for c in codes)}). "
                "Reset them with clear_alarms().", alarms=sum(1 << c for c in codes))

    def clear_alarms(self):
        """
        Clear all active alarms. Stops a running motion and discards all queued commands.
        """
        # Without stopping and emptying the queue, the next motion after an alarm never finishes.
        self.client.stop_queue(True)
        self.client.clear_queue()
        self.client.clear_alarms_state()   # before start_queue(): with an active alarm the queue does not start
        self.client.start_queue()
        self._home_index = 0               # a queued homing command was discarded

# ----- Gripper -----
    def gripper_open(self, wait=True, delay=500):
        """
        Open the gripper.
        """
        self.client.set_end_effector_gripper(True, False)
        self._effector_wait(wait, delay)

    def gripper_close(self, wait=True, delay=500):
        """
        Close the gripper.
        """
        self.client.set_end_effector_gripper(True, True)
        self._effector_wait(wait, delay)

    def gripper_idle(self, wait=True):
        """
        Switch off the gripper pump (gripper becomes loose).
        """
        self.client.set_end_effector_gripper(False, False)
        if wait:
            self.wait()

# ----- Suction Cup -----
    def suction_on(self, wait=True, delay=500):
        """
        Switch on the suction cup (grabs the object)."""
        self.client.set_end_effector_suction_cup(True, True)
        self._effector_wait(wait, delay)

    def suction_off(self, wait=True, delay=500):
        """
        Switch off the suction cup (releases the object)."""
        self.client.set_end_effector_suction_cup(False, False)
        self._effector_wait(wait, delay)

    def _effector_wait(self, wait, delay):
        """
        Wait for the pneumatic effectors to finish their action. Queue a pause so the next movement waits for it.
        """
        if isinstance(delay, bool) or not isinstance(delay, int) or delay < 0:
            raise DobotValueError(f"Invalid delay {delay!r}: must be an integer >= 0 (ms).")
        if delay > 0:
            self.client.wait(delay)
        if wait:
            self.wait()

# ----- Conveyor belt -----
    def conveyor(self, speed, index=0):
        """
        Run the conveyor belt at the given speed in mm/s (negative = reverse).
        """
        _number("conveyor speed", speed)
        self.client.set_conveyor_speed(speed, _choice("index", index, (0, 1)))

    def conveyor_stop(self, index=0):
        """
        Stop the conveyor belt.
        """
        self.client.set_conveyor_speed(0, _choice("index", index, (0, 1)))

    def conveyor_distance(self, distance, speed=50, index=0):
        """
        Move the belt by a distance in mm. Blocks until done (host-side timing).
        Raises DobotValueError if speed is not positive (before: ZeroDivisionError).
        """
        _number("distance", distance)
        _number("conveyor speed", speed)
        if speed <= 0:
            raise DobotValueError(
                f"Invalid conveyor speed {speed}: must be > 0 mm/s (use a negative distance to reverse).")
        self.conveyor(speed if distance >= 0 else -speed, index)
        sleep(abs(distance) / speed)
        self.conveyor_stop(index)

# ----- Sliding rail -----
    def rail_enable(self, enable=True, version=0, wait=True):
        """
        Added. Enable or disable the sliding rail. version: 0 = rail kit V1, 1 = rail kit V2.
        While enabled, home() also homes the rail.
        """
        _choice("version", version, (0, 1))
        self.client.set_sliding_rail_status(enable, version)
        self._rail_on = bool(enable)
        if wait:
            self.wait()

    def rail_disable(self, wait=True):
        """
        Added. Disable the sliding rail.
        """
        self.rail_enable(False, wait=wait)

    def rail_enabled(self):
        """
        Added. Returns True if the sliding rail is enabled.
        """
        return bool(self.client.get_sliding_rail_status())

    def get_rail_pose(self):
        """
        Added. Returns the current position of the sliding rail in mm.
        """
        return self.client.get_sliding_rail_pose()

    def rail_speed(self, velocity=100, acceleration=100):
        """
        Added. Set rail velocity (mm/s) and acceleration (mm/s²) for rail moves and rail jog.
        """
        _positive("rail velocity", velocity)
        _positive("rail acceleration", acceleration)
        self.client.set_point_to_point_sliding_rail_params(velocity, acceleration)
        self.client.set_sliding_rail_jog_params(velocity, acceleration)

    def rail_move_to(self, position, wait=True):
        """
        Added. Move the rail to the absolute position in mm; the arm keeps its pose.
        Waits for queued commands first, so the current arm pose is final.
        """
        _number("rail position", position)
        self.wait()
        self._rail_only(position, wait)

    def rail_move_relative(self, distance, wait=True):
        """
        Added. Move the rail by distance in mm (negative = backwards); the arm keeps its pose.
        """
        _number("rail distance", distance)
        self.wait()
        self._rail_only(self.get_rail_pose() + distance, wait)

    def _rail_only(self, position, wait):
        """
        Added. Move only the rail by repeating the current arm pose in a PTP-with-rail command.
        """
        x, y, z, r = self.client.get_pose()[:4]
        self.move_with_rail(x, y, z, r, position, mode=MODE_PTP.MOVJ_XYZ, wait=wait)

    def move_with_rail(self, x, y, z, r, rail, mode=MODE_PTP.MOVJ_XYZ, wait=True):
        """
        Added. Move arm to (x, y, z, r) and rail to position rail (mm) in one PTP command.
        """
        _numbers(x=x, y=y, z=z, r=r, rail=rail)
        self.client.set_point_to_point_sliding_rail_command(_mode(mode), x, y, z, r, rail)
        if wait:
            self.wait()

    _RAIL_JOG = (10, 0, 9)   # direction -1, 0, +1 -> jog command L-, idle, L+
    def rail_jog(self, direction):
        """
        Added. Jog the rail continuously. direction: +1 (forward), -1 (backward) or 0 to stop.
        Uses joint jog mode (1): in Cartesian mode (0) the rail does not move and the queue blocks.
        """
        _number("direction", direction)
        cmd = self._RAIL_JOG[(direction > 0) - (direction < 0) + 1]
        self.client.set_jog_command(1, cmd)

# ----- IR sensor (light barrier) -----
    def ir_enable(self, port=GP4, enable=True):
        """
        Enable or disable the IR sensor (light barrier) on the given port.
        """
        self.client.set_ir_switch(0, int(enable), _port(port), 1)  # version 1 = sensor V2

    def get_ir(self, port=GP4):
        """
        Returns True if the IR sensor (light barrier) on the given port detects an object.
        """
        return self.client.get_ir_state(_port(port))

    def wait_for_object(self, port=GP4, timeout=None):
        """
        Block until the light barrier detects an object. Returns False on timeout.
        """
        _port(port)
        if timeout is not None and _number("timeout", timeout) < 0:
            raise DobotValueError(f"Invalid timeout {timeout!r}: must be >= 0 s or None.")
        start = time()
        while not self.get_ir(port):
            if timeout is not None and time() - start > timeout:
                return False
            sleep(0.05)
        return True

# ----- Color sensor -----
    def color_enable(self, port=GP2, enable=True):
        """
        Enable or disable the color sensor on the given port."""
        self.client.set_color_sensor(0, int(enable), _port(port), 1)

    def get_color(self, port=GP2):
        """
        Returns (r, g, b) as detected by the color sensor on the given port, e.g. (1, 0, 0) = red.
        """
        return self.client.get_color_sensor(_port(port))

# ----- I/O -----
    IO_DI = 3    # IOFunctionDI in set_io_multiplexing()

    def io_di_enable(self, address):
        """
        Added. Configure EIO address (1-20) as digital input; needed once before get_io_di().
        """
        self.client.set_io_multiplexing(_check_eio(address), self.IO_DI, queue=False)

    def get_io_di(self, address):
        """
        Added. Returns True if the digital input on EIO address (1-20) is high.
        """
        result = self.client.get_io_di(_check_eio(address))
        if result[0] != address:
            raise DobotProtocolError(
                f"Invalid response from the Dobot: digital input of EIO {result[0]}, expected {address}.",
                message_id=133)
        return result[1] == 1

# ----- Jog -----
    _JOG = {'x': (1, 2), 'y': (3, 4), 'z': (5, 6), 'r': (7, 8)}
    def jog(self, axis, direction):
        """
        Perform a jog movement along the specified axis.
        direction: +1, -1, or 0 to stop.
        Raises DobotValueError for an unknown axis (before: KeyError).
        """
        if axis not in self._JOG:
            raise DobotValueError(f"Unknown jog axis {axis!r}: use 'x', 'y', 'z' or 'r'.")
        _number("direction", direction)
        pos, neg = self._JOG[axis]
        cmd = pos if direction > 0 else neg if direction < 0 else 0
        self.client.set_jog_command(0, cmd)

# ----- Laser -----
    def laser(self, on=True, wait=True):
        """
        Switch the laser on or off.
        """
        self.client.set_end_effector_laser(True, on)
        if wait:
            self.wait()

# ----- Shutdown -----
    def close(self):
        """
        Stop all motion and close the connection to the Dobot.
        """
        if self.get_alarms():
            self.clear_alarms()     # after an alarm the queue is stopped, the commands below would not run
        self.conveyor_stop()
        self.client.set_end_effector_gripper(False, False)
        self.client.set_end_effector_suction_cup(False, False)
        self.client.close()
