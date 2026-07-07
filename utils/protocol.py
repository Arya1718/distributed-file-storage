import json
import struct
import socket


def send_message(sock, msg_dict):
    payload = json.dumps(msg_dict).encode("utf-8")
    header = struct.pack("!I", len(payload))
    try:
        sock.sendall(header + payload)
    except Exception as e:
        raise ConnectionError(f"Failed to send message: {e}")


def recv_message(sock):
    header = b""
    while len(header) < 4:
        chunk = sock.recv(4 - len(header))
        if not chunk:
            raise ConnectionError("Connection closed by peer")
        header += chunk
    length = struct.unpack("!I", header)[0]
    if length > 104857600:
        raise ValueError(f"Message too large: {length} bytes")
    data = b""
    while len(data) < length:
        chunk = sock.recv(length - len(data))
        if not chunk:
            raise ConnectionError("Connection closed during message receive")
        data += chunk
    return json.loads(data.decode("utf-8"))


def create_socket(host, port, connect=True):
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    sock.settimeout(30)
    if connect:
        sock.connect((host, port))
    return sock
