import importlib
import io
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
scope = importlib.import_module("reconcile_stage1_l5_seq17_late_ack_once_20261020_r3")


class LateAcknowledgementContracts(unittest.TestCase):
    def item(self):
        return dict(command="original fixed command", signature="fixed-coordinate", cpu_cores=2,
                    ram_mib=8192, allowed_nodes=["node001", "node003"], argv=["not-executed"])

    def test_retained_repr_ack_requires_exact_id_and_resources(self):
        item = self.item()
        result = dict(uncertain=True, stdout=repr("submitted t12239  cpu=2 ram=8192MB vram=0MB\n"), stderr=repr(""))
        self.assertIn("t12239", scope.timeout_ack(result, "t12239", item))
        with self.assertRaises(RuntimeError):
            scope.timeout_ack(result, "t12241", item)
        with self.assertRaises(RuntimeError):
            scope.timeout_ack(result, "t12239", dict(item, ram_mib=1024))

    def test_queue_binding_rejects_a_different_cwd_or_resource(self):
        item = self.item()
        row = dict(id="t12239", status="queued", project="sensing-compressibility",
            cmd=item["command"], cwd="/fixed/root", signature=item["signature"], cpu_cores=2,
            cpu_declared_cores=2, ram_mb=8192, est_vram_mb=0, max_auto_retry=0,
            allowed_nodes=item["allowed_nodes"], allowed_nodes_submitted=item["allowed_nodes"],
            protect_from_auto_eviction=True, skip_launch_staging=True, env_spec="none",
            result_dir=None, local_result_dir=None)
        self.assertEqual(scope.bind_record(row, item, "t12239", "/fixed/root")["id"], "t12239")
        for changed in (dict(row, cwd="/wrong/root"), dict(row, cpu_cores=1)):
            with self.assertRaises(RuntimeError):
                scope.bind_record(changed, item, "t12239", "/fixed/root")

    def test_cli_timeout_uses_files_and_bounded_wait_without_pipe_recovery(self):
        waits, killed, streams = [], [], {}

        class Sink(io.StringIO):
            def close(self):
                pass

        def fake_open(path, mode, **kwargs):
            if mode == "x":
                streams[str(path)] = Sink()
                return streams[str(path)]
            self.assertEqual(mode, "rb")
            return io.BytesIO(streams[str(path)].getvalue().encode("utf-8"))

        class Process:
            def wait(self, timeout):
                waits.append(timeout)
                if len(waits) == 1:
                    raise subprocess.TimeoutExpired("not-executed", timeout)
                return 1

            def kill(self):
                killed.append(True)

        def fake_popen(argv, **kwargs):
            self.assertNotEqual(kwargs["stdout"], subprocess.PIPE)
            self.assertNotEqual(kwargs["stderr"], subprocess.PIPE)
            kwargs["stdout"].write("submitted t19999  cpu=2 ram=8192MB vram=0MB\n")
            kwargs["stdout"].flush()
            return Process()

        with patch.object(Path, "open", fake_open), patch.object(scope.subprocess, "Popen", side_effect=fake_popen):
            reply = scope.invoke_cli(self.item(), "one")
        self.assertTrue(reply["uncertain"])
        self.assertTrue(reply["output_within_bound"])
        self.assertEqual(waits, [60, 5])
        self.assertEqual(killed, [True])


if __name__ == "__main__":
    unittest.main()
