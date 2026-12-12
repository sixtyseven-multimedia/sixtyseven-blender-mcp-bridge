"""Wire boundaries, replay and privacy regression checks."""
import hashlib
from pathlib import Path
import sys
import unittest
from uuid import uuid4

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"blender_addon"))
from blender_chatgpt_bridge.validation import validate_operation_args, validate_request_envelope
from blender_chatgpt_bridge.command_queue import CommandQueue
from blender_chatgpt_bridge.protocol import BridgeError, PROTOCOL_VERSION
from blender_chatgpt_bridge.svg_preflight import MAX_BYTES, preflight


class H10(unittest.TestCase):
    def test_svg(self):
        for args in ({}, {"path":"svg/a.svg","svg_content":"<svg/>"},{"svg_content":"\ud800"},
                     {"svg_content":"a\0b"},{"svg_content":"a\x01b"},{"svg_content":"é"*262144+"x"}):
            with self.assertRaises(BridgeError):
                validate_operation_args("import_svg",dict(name="Art",**args))
        for size in (MAX_BYTES-1,MAX_BYTES):
            args=dict(name="Art",svg_content="x"*size)
            result=validate_request_envelope(dict(request_id=str(uuid4()),protocol_version=PROTOCOL_VERSION,
                                          operation="import_svg",args=args))
            self.assertEqual(len(result[-1]["svg_content"]),size)

    def test_preflight_guards(self):
        for payload in ("<script/>",'<image href="external"/>',"<style/>","<foreignObject/>",
                        '<use href="#self" id="self"/>',"<!DOCTYPE svg>","<!ENTITY x 'test'>"):
            svg='<svg xmlns="http://www.w3.org/2000/svg" width="10mm" height="10mm">'+payload+'</svg>'
            with self.assertRaises(BridgeError):
                preflight(svg.encode())

    def test_replay(self):
        queue=CommandQueue()
        args=dict(name="Art",svg_content="<svg/>",operation_id="req",expected_session_id=queue.session_id)
        def submit():
            return queue.submit(str(uuid4()),"import_svg",args,True,operation_id="req",
                                expected_session_id=queue.session_id)
        job=submit()
        queue.execute_pending(lambda op,a: {"source_sha256":hashlib.sha256(a["svg_content"].encode()).hexdigest()})
        self.assertIs(submit(),job)
        self.assertNotIn("svg_content",job.args)
        self.assertNotIn("<svg",str(queue.operation_status(operation_id="req")))
        args["svg_content"]="<svg />"
        with self.assertRaises(BridgeError):
            submit()

    def test_ranges(self):
        for field,lo,hi in (("temperature_k",1000,40000),("exposure_ev",-10,10),
                            ("cycles_max_bounces",0,1024),("spread_deg",0,180)):
            for n in (lo,hi):
                validate_operation_args("update_light",{"name":"Light",field:n})
            for n in (lo-1,hi+1):
                with self.assertRaises(BridgeError):
                    validate_operation_args("update_light",{"name":"Light",field:n})
