"""New V3 delivery contracts on synthetic features and an in-memory destination."""
from contextlib import contextmanager, redirect_stdout
import io
import json
import os
from pathlib import PurePosixPath
import socket
import sys
import unittest
from unittest.mock import patch

from tests.test_sensing_v3_fold_worker_20261213_r1 import setup_fold
import sensing_v3_operational_bundle_20261213_r1 as delivery


class Delivery(unittest.TestCase):
    def setUp(self):
        self.packet, *_ = setup_fold("operational", "EPA")
        for case, task in delivery.TASKS.items():
            self.packet["cases"][case]["task_id"] = task
        self.files = {}
        self.roots = set()

    def receive(self, wire, sizes):
        files = self.files
        roots = self.roots

        class MemoryPath(PurePosixPath):
            def exists(self):
                return self in roots or self in files

            def mkdir(self):
                if self.exists():
                    raise FileExistsError
                roots.add(self)

            @contextmanager
            def open(self, mode):
                if self.exists() or self.parent not in roots or mode not in ("x", "xb"):
                    raise AssertionError("nonexclusive install")
                with (io.BytesIO() if mode == "xb" else io.StringIO()) as f:
                    yield f
                    files[self] = f.getvalue()

            def read_bytes(self):
                return files[self]

        output = io.StringIO()
        with patch("pathlib.Path", MemoryPath), patch.object(socket, "gethostname", return_value="zndx"), \
             patch.object(os, "getuid", create=True, return_value=1004), \
             patch.object(os, "getgid", create=True, return_value=1008), \
             patch.object(sys, "argv", ["-", json.dumps(sizes)]), \
             patch.object(sys, "stdin", io.TextIOWrapper(io.BytesIO(wire))), redirect_stdout(output):
            exec(delivery.INSTALL, {})
        return json.loads(output.getvalue())

    def test_exact_first_copy(self):
        wire, inventory = delivery.pack(self.packet)
        sizes = [item["bytes"] for item in inventory]
        self.assertGreater(sum(sizes), 65536)
        self.assertLessEqual(len(wire), 65536)
        result = self.receive(wire, sizes)
        self.assertEqual(result["members"], inventory)
        self.assertFalse(result["scientific_execution"])
        root = delivery.worker.SNAPSHOT
        for name in delivery.NAMES[:-1]:
            base = "scripts/revision" if name.endswith(".py") else "configs"
            self.assertEqual(self.files[root/name], (delivery.LOCAL/base/name).read_bytes())
        self.assertEqual(json.loads(self.files[root/delivery.NAMES[-1]]), self.packet)
        with self.assertRaisesRegex(RuntimeError, "already present"):
            self.receive(wire, sizes)
        print("synthetic packet total bytes:", sum(sizes), "wire bytes:", len(wire))

    def test_reject_prewrite(self):
        wire, members = delivery.pack(self.packet)
        sizes = [item["bytes"] for item in members]
        for body, lengths in [(b"a"*65537,sizes), (wire,sizes[:-1]), (wire,[sizes[0]+1]+sizes[1:])]:
            with self.assertRaises(ValueError):
                self.receive(body, lengths)
        self.assertFalse(self.roots)
        self.assertFalse(self.files)
        self.packet["cases"]["epa_88101_L1"]["task_id"] = "t99999"
        with self.assertRaisesRegex(ValueError, "identity"):
            delivery.pack(self.packet)
