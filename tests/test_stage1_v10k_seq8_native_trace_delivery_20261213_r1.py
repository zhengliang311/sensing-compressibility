"""Synthetic stream only; the real PETSc child and node entry are not executed."""
import ast
import json
import subprocess
import sys
import unittest
from unittest.mock import patch

from scripts.revision import stage1_v10k_seq8_native_trace_delivery_20261213_r1 as trace


FAKE = r'''
import sys
mode = sys.argv[1]
print("S255:RUNTIME "+sys.argv[2], flush=True)
print("[0] 0 Event begin: S255_Delivery_Outer", flush=True)
if mode!="missing":
    print("  [0] 1.15e-05 Event begin: S255_Delivery_Inner", flush=True)
print("S255:WAITING",flush=True)
if sys.stdin.buffer.readline()!=b"both-begins-received\n":
    raise SystemExit(4)
print("  [0] 1.15e-05 Event end: S255_Delivery_"+("Outer" if mode=="cross" else "Inner"),flush=True)
print("[0] "+("1e-06" if mode=="back" else "0.003")+" Event end: S255_Delivery_Outer",flush=True)
print("S255:ACKNOWLEDGED",flush=True)
'''


class SoftwareDelivery(unittest.TestCase):
    def receive(self, mode):
        with subprocess.Popen([sys.executable,"-B","-c",FAKE,mode,json.dumps(trace.RUNTIME)],
                              stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE) as child:
            return trace.observe(child)

    def test_native_child_text_only(self):
        ast.parse(trace.CHILD)
        self.assertIn('petsc4py.init([sys.argv[0], "-log_trace"])', trace.CHILD)
        self.assertNotIn("Log.begin(", trace.CHILD)
        self.assertNotIn("getPerfInfo", trace.CHILD)
        with patch.object(trace,"os",environ={"PETSC_OPTIONS":"-log_view"}):
            self.assertNotIn("PETSC_OPTIONS", trace.environment())

    def test_handshake_ties_and_scientific_notation(self):
        data = self.receive("ok")
        self.assertEqual(data["state"],"NATIVE_TRACE_DELIVERED_SOFTWARE_ONLY")
        self.assertEqual([row["seconds"] for row in data["selected"]],[0.,1.15e-5,1.15e-5,.003])
        self.assertTrue(data["both_begins_received_live"] and data["child_acknowledged"])
        self.assertFalse(data["independent_inertia_verified"] or data["interrupted_delivery_verified"])

    def test_incomplete_begins_cannot_release_child(self):
        data = self.receive("missing")
        self.assertEqual(data["state"],"TRACE_UNCONFIRMED")
        self.assertFalse(data["both_begins_received_live"] or data["child_acknowledged"])

    def test_crossing_and_regressed_times_fail(self):
        for mode in ("cross","back"):
            with self.subTest(mode=mode):
                data = self.receive(mode)
                self.assertEqual(data["state"],"TRACE_UNCONFIRMED")
                self.assertTrue(data["both_begins_received_live"])
                self.assertFalse(data["child_acknowledged"])
