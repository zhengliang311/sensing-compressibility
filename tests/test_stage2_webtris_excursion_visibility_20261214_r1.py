"""In-memory M25 visibility reports. No remote probe or training data."""
import ast
import json
from pathlib import Path
from unittest import TestCase

from scripts.revision import stage2_webtris_excursion_visibility_20261214_r1 as a

w = a.worker


def installed():
    folder = Path(a.__file__).parent
    return dict(state="NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY",
                members=[dict(name=name, bytes=(folder/name).stat().st_size) for name in a.NAMES],
                first_copy_bytes_compared=True, scientific_execution=False)


def fixture(view):
    q = a.request("node004", view, installed())
    t, n = (1344,749) if view=="train2w_hold2w" else (2688,746)
    sizes = dict(boundary_complete=4000, manifest=4500, graph_complete=11000,
                 train_us=8*t+128, held_us=1344*8+128, graph_ids=20*n+128, boundary_ids=20*n+128,
                 basis=8*n*n+128, center=8*n+128, train_model=8*n*t+128, train_observed=n*t+128,
                 train_volume=8*n*t+128, held_volume=1344*n*8+128, held_model=1344*n*8+128,
                 held_observed=1344*n+128)
    f = dict(q, state=a.STATE, uid=1004, gid=1008, python=str(w.PYTHON), runtime=w.RUNTIME,
             new_sources=[str(w.SNAPSHOT/name) for name in a.NAMES], inputs=w.assets.paths(view),
             input_bytes=sizes, output_absent=True, affinity_cpu_count=8, load1m=7.0,
             captured_epoch=100., mem_available_kib=4096*1024, available_bytes=1000000,
             data_bodies_read=False, scientific_execution=False, capacity_reserved=False)
    del f["installed"]
    return q,json.loads(json.dumps(f))


class M25Visibility(TestCase):
    def test_fold_coverage_and_probe_scope(self):
        tree = ast.parse(a.NODE)
        methods = [node.func.attr for node in ast.walk(tree)
                   if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)]
        self.assertIn("load_modules",methods)
        self.assertFalse(set(methods) & {"load","compute","evaluate","bind","predict"})
        for view, task in (("train2w_hold2w","t8398"),("train4w_hold2w","t8399")):
            q,f = fixture(view)
            self.assertEqual((q["graph_task"],len(f["new_sources"]),len(f["sources"]),len(f["inputs"])),
                             (task,6,4,15))
            self.assertIs(a.check(q,f), f)

    def test_installation_destination_and_resource_mismatch(self):
        q,f = fixture("train2w_hold2w")
        other = installed()
        other["members"].pop()
        for args in (("node007",q["view"],installed()),("node004","full_training",installed()),
                     ("node004",q["view"],other)):
            with self.assertRaises(ValueError):
                a.request(*args)
        for delta in (dict(runtime=dict(w.RUNTIME, numpy="2.1.2")),dict(output_absent=False),
                      dict(load1m=7.1),dict(mem_available_kib=4096*1024-1),
                      dict(data_bodies_read=True),dict(sources={}),dict(new_sources=f["new_sources"][:-1])):
            with self.assertRaises(ValueError):
                a.check(q,dict(f,**delta))

    def test_wrong_fold_path_missing_or_truncated_input(self):
        q,f = fixture("train4w_hold2w")
        sizes = f["input_bytes"].copy()
        del sizes["held_volume"]
        for delta in (dict(inputs=w.assets.paths("train2w_hold2w")),dict(input_bytes=sizes),
                      dict(input_bytes=dict(f["input_bytes"],graph_complete=65537)),
                      dict(input_bytes=dict(f["input_bytes"],train_model=746*2688*8))):
            with self.assertRaisesRegex(ValueError,"input coverage"):
                a.check(q,dict(f,**delta))
