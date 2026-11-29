"""T20 / OF-2: Zustandsfeststellung zu einem OFFENEN Befund, kein Gütemerkmal.

Schliesst die Gegenstelle die Verbindung, erfaehrt die Bridge nichts davon: Ein eingereihter Auftrag
wird trotzdem ausgefuehrt. Echter bridge_server und echte CommandQueue, der Dispatcher ist nachgebildet.
"""
from __future__ import annotations

import json
import socket
import sys
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "blender_addon"))

from blender_chatgpt_bridge.bridge_server import BridgeRequestHandler, LocalHTTPServer
from blender_chatgpt_bridge.command_queue import CommandQueue
from blender_chatgpt_bridge.protocol import PROTOCOL_VERSION

TOKEN = "FANTASIE_python_token_0123456789_abcdefghij"


class _Controller:
    def __init__(self) -> None:
        self.token = TOKEN
        self.queue = CommandQueue()
        self.normal_timeout = 10.0
        self.render_timeout = 10.0
        self.last_error = None

    def audit(self, *_args: object) -> None:
        return


class AbandonedCommandTest(unittest.TestCase):
    def setUp(self) -> None:
        self.controller = _Controller()
        self.server = LocalHTTPServer(("127.0.0.1", 0), BridgeRequestHandler, self.controller)
        self.server.handle_error = lambda *_args: None  # Schreiben auf die geschlossene Verbindung
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.assertNotIn(self.server.server_address[1], (3000, 8765))

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def _send(self, request_id: str) -> socket.socket:
        body = json.dumps({"request_id": request_id, "protocol_version": PROTOCOL_VERSION, "operation": "delete_objects", "args": {"names": ["A"]}}).encode()
        head = (f"POST /v1/commands HTTP/1.1\r\nHost: 127.0.0.1\r\nAuthorization: Bearer {TOKEN}\r\n"
                f"Content-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n").encode()
        client = socket.create_connection(self.server.server_address, timeout=5)
        client.sendall(head + body)
        deadline = time.monotonic() + 5
        while self.controller.queue.depth == 0 and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertEqual(self.controller.queue.depth, 1)
        return client

    def test_t20_connected_client_gets_its_command_executed(self) -> None:
        executed: list[str] = []
        client = self._send("11111111-1111-4111-8111-111111111111")
        self.controller.queue.execute_pending(lambda op, _args: executed.append(op) or {})
        self.assertIn(b"200", client.recv(4096))
        client.close()
        self.assertEqual(executed, ["delete_objects"])

    def test_t20_of2_command_of_a_closed_client_is_still_executed(self) -> None:
        executed: list[str] = []
        client = self._send("22222222-2222-4222-8222-222222222222")
        client.shutdown(socket.SHUT_RDWR)
        client.close()
        time.sleep(0.2)
        self.controller.queue.execute_pending(lambda op, _args: executed.append(op) or {})
        self.assertEqual(executed, ["delete_objects"])


if __name__ == "__main__":
    unittest.main()
