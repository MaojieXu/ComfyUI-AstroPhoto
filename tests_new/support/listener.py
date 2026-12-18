import socket
from contextlib import contextmanager


@contextmanager
def reserve(port: int):
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        sock.bind(("127.0.0.1", port))
        sock.listen()
        yield sock.getsockname()[1]


def available_port() -> int:
    """Ask Windows for a candidate. The listener still binds exclusively."""
    with reserve(0) as port:
        return port
