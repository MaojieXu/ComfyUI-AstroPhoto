"""Reserve loopback sockets and discover available TCP ports for test listeners."""

import socket
from contextlib import contextmanager


@contextmanager
def bind_exclusive_loopback_port(requested_listener_port: int):
    """Bind one loopback TCP port exclusively for a test context.

    Args:
        requested_listener_port: Requested port number, or zero to select an ephemeral port.

    Yields:
        The reserved loopback listener port number.
    """
    with socket.socket() as loopback_socket_object:
        loopback_socket_object.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        loopback_socket_object.bind(("127.0.0.1", requested_listener_port))
        loopback_socket_object.listen()
        yield loopback_socket_object.getsockname()[1]


def find_available_loopback_port() -> int:
    """Ask Windows for a candidate. The listener still binds exclusively.

    Returns:
        One currently available loopback TCP port number.
    """
    with bind_exclusive_loopback_port(0) as reserved_port_number:
        return reserved_port_number
