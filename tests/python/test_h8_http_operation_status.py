"""Exercise status access outside the timer through the authenticated HTTP path."""
import json
import sys
import threading
import time
import unittest
from pathlib import Path
from urllib.request import Request, urlopen
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "blender_addon"))

from blender_chatgpt_bridge.bridge_server import BridgeRequestHandler, LocalHTTPServer
from blender_chatgpt_bridge.command_queue import CommandQueue

TOKEN = "FANTASIE_h8_status_isolation_0123456789_abcdef"


class Controller:
    token = TOKEN
    render_timeout = normal_timeout = 4
    last_error = None

    def __init__(self):
        self.queue = CommandQueue()

    def audit(self, *_args):
        pass


class HttpStatusTests(unittest.TestCase):
    def test_status_while_queue_dispatch_is_blocked(self):
        controller = Controller()
        with LocalHTTPServer(("127.0.0.1", 0), BridgeRequestHandler, controller) as server:
            loop = threading.Thread(target=server.serve_forever, daemon=True)
            loop.start()
            ready, release = threading.Event(), threading.Event()

            def send(operation, args, request_id=None):
                envelope = {"request_id": request_id or str(uuid4()), "protocol_version": "1.2.0",
                            "operation": operation, "args": args}
                request = Request(f"http://127.0.0.1:{server.server_port}/v1/commands",
                                  data=json.dumps(envelope).encode(), headers={"Authorization": f"Bearer {TOKEN}"})
                with urlopen(request, timeout=2) as res:
                    return json.load(res)["result"]

            def dispatch(*_args):
                ready.set()
                if not release.wait(5):
                    raise AssertionError("Test dispatch did not stop")
                return {"finished": True}

            request_id = str(uuid4())
            controller.queue.submit(request_id, "get_scene_summary", {}, False)
            probe = {"request_id": request_id}
            runner = threading.Thread(target=controller.queue.execute_pending, args=(dispatch,), daemon=True)
            try:
                self.assertEqual(send("get_operation_status", probe)["state"], "queued")
                runner.start()
                self.assertTrue(ready.wait(2))
                started = time.monotonic()
                during = send("get_operation_status", probe)
                self.assertEqual((during["state"], during["recovery"]), ("running", "pending"))
                self.assertLess(time.monotonic() - started, 2)
                self.assertTrue(runner.is_alive())
                release.set()
                runner.join(2)
                result = send("get_operation_status", probe)
                self.assertEqual((result["state"], result["recovery"]), ("succeeded", "not_needed"))
                self.assertEqual(result["result"], {"finished": True})
            finally:
                release.set()
                if runner.ident is not None:
                    runner.join(2)
                server.shutdown()
                loop.join(2)
