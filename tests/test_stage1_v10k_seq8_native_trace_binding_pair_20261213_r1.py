"""Static source and in-memory report fixtures only. No PETSc or session."""
import ast
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts/revision"))
import observe_stage1_v10k_seq8_native_trace_binding_pair_once_20261213_r1 as run


def wrapper(**changes):
    item = dict(schema=run.NAME, node="node003", uid=1004, gid=1008, child_exit=0, stderr="",
                state="NATIVE_TRACE_DELIVERED_SOFTWARE_ONLY", problem=None, stderr_truncated=False,
                observed_runtime=dict(run.RUNTIME), both_begins_received_live=True, child_acknowledged=True,
                default_counts_requested=False, matrix_constructed=False, solver_executed=False,
                independent_inertia_verified=False, interrupted_delivery_verified=False, scientific_acceptance=False,
                selected=[{"line":name} for _, name in run.probe.ORDER], stdout_bytes_read=800)
    item.update(changes)
    return dict(directory="/tmp/"+run.PREFIX+"fixture", mem_available_kib=5000000, exit=0,
                stderr="", truncated=False, stdout=json.dumps(item))


class BindingPair(unittest.TestCase):
    def test_distinct_source_same_protocol_and_two_strict_paths(self):
        body = Path(run.prior.WORKER).read_text(encoding="utf-8")
        new = run.paired_source(body)
        tree = ast.parse(new)
        child, = [ast.literal_eval(a.value) for a in tree.body if isinstance(a, ast.Assign)
                  and isinstance(a.targets[0], ast.Name) and a.targets[0].id == "CHILD"]
        ast.parse(child)
        self.assertEqual(child.split('print("S255:RUNTIME')[1], run.probe.CHILD.split('print("S255:RUNTIME')[1])
        self.assertEqual(new.split("def environment():")[1], body.split("def environment():")[1])
        self.assertIn("binding=PETSc.__file__,", child)
        self.assertIn('pathlib.Path(json.loads(sys.argv[1])["binding"]).resolve(strict=True)', child)
        self.assertIn('pathlib.Path(PETSc.__file__).resolve(strict=True)', child)
        self.assertEqual(new.count(run.CANONICAL), 2)
        self.assertIn('NAME = "'+run.NAME+'"', new)
        self.assertNotEqual(run.STEM, run.prior.STEM)
        self.assertIn(run.PREFIX, run.SOURCE)
        with self.assertRaises(ValueError):
            run.paired_source(new)

    def test_no_either_path_fallback(self):
        self.assertFalse(run.qualify(wrapper())["physical_file_identity_verified"])
        for key, value in (("binding", run.CANONICAL), ("import_realpath", run.RUNTIME["binding"]),
                           ("extension_realpath", run.RUNTIME["binding"]), ("mapped", [])):
            with self.subTest(key=key), self.assertRaises(ValueError):
                run.qualify(wrapper(observed_runtime=dict(run.RUNTIME, **{key:value})))
        with self.assertRaises(ValueError):
            run.qualify(wrapper(observed_runtime=run.probe.RUNTIME))

    def test_matching_names_do_not_establish_live_delivery(self):
        for diff in (dict(child_exit=-9), dict(both_begins_received_live=False),
                     dict(child_acknowledged=False), dict(selected=[]), dict(schema=run.probe.NAME)):
            with self.subTest(diff=diff), self.assertRaises(ValueError):
                run.qualify(wrapper(**diff))
        with self.assertRaises(ValueError):
            run.qualify(dict(wrapper(), directory="/tmp/s255_native_trace_old"))
