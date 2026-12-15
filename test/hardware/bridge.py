"""Keeps the face board's port open so commands run instantly, one at a time.

    python3 -u -m test.hardware.bridge            # leave running
    python3 -m test.hardware.bridge HAND:FIST     # send one command
    python3 -m test.hardware.bridge quit          # stop it
"""

import json
import socket
import sys
import time

from robot.config import ROOT, Config

from .face_test import read_until_status

SOCKET = str(ROOT / "test/logs/bridge.sock")


def serve():
    import os

    import serial

    port = serial.Serial()
    port.port, port.baudrate, port.timeout = Config.from_env().face_port, 115200, 0.1
    port.dtr = port.rts = False
    port.open()
    start = time.monotonic()
    while "hand controller connected" not in port.readline().decode(errors="replace"):
        if time.monotonic() - start > 40:
            print("warning: hand has not joined")
            break
    if os.path.exists(SOCKET):
        os.remove(SOCKET)
    server = socket.socket(socket.AF_UNIX)
    server.bind(SOCKET)
    server.listen()
    print("ready")
    while True:
        client, _ = server.accept()
        with client:
            command = client.recv(100).decode()
            if command == "quit":  # lets go of the port
                client.sendall(b"bye")
                break
            port.reset_input_buffer()
            port.write((json.dumps({"command": command}) + "\n").encode())
            lines = read_until_status(port, 6)
            status = next((l for l in lines if l.startswith('{"status"')), "NO REPLY")
            client.sendall(status.encode())


def send(command):
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(10)
        client.connect(SOCKET)
        client.sendall(command.encode())
        print(command, "->", client.recv(200).decode())


if __name__ == "__main__":
    send(sys.argv[1]) if len(sys.argv) > 1 else serve()
