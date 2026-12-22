"""Metadata-only fixtures. Never execute the node probe or a pilot."""
import ast
import base64
from copy import deepcopy
import json
from pathlib import PurePosixPath
from unittest import TestCase

from scripts.revision import stage2_epa_placement_fault_pilot_admission_20261213_r1 as a


def fixture():
    # An in-memory mock of the later review decision, not a release or a saved package.
    candidate = json.loads((a.LOCAL / a.BINDING).read_bytes())
    spec = dict(candidate["worker_spec"], state="REVIEWED_TWO_PILOT_INPUTS", production_ready=True)
    wire, members = a.pack(spec)
    installed = dict(state="NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY", members=members,
                     first_copy_bytes_compared=True, scientific_execution=False)
    return candidate, spec, wire, installed


def visibility(query, candidate):
    base = candidate["service_snapshot"] + "/scripts/revision/"
    modules = dict(query["modules"], files=base+"stage2_epa_88101_service_file_binding_20261109_r1.py",
                   scoring=base+"stage2_epa_guideline_scoring_20261109_r1.py",
                   kernel=base+"stage2_train_only_sample_lmmse_validation.py")
    return dict(state="EPA_PLACEMENT_FAULT_VISIBILITY_ONLY", node=query["node"], case=query["case"],
                uid=1004, gid=1008, python=str(a.pilot.PYTHON), runtime=dict(a.RUNTIME), modules=modules,
                old_code=dict(query["old_code"]), input_bytes={k:v["max_bytes"] for k,v in query["inputs"].items()},
                output=query["output"], output_absent=True, mem_available_kib=4096*1024, affinity_cpu_count=4,
                load1m=3.0, captured_epoch=12345.0, data_bodies_read=False,
                scientific_execution=False, capacity_reserved=False)


class PilotAdmission(TestCase):
    def test_only_the_three_installation_members_and_approved_spec(self):
        candidate, spec, wire, installed = fixture()
        self.assertLessEqual(len(wire), 65536)
        payload = json.loads(wire)
        bodies = [base64.b64decode(x["body_b64"], validate=True) for x in payload]
        self.assertEqual([r["name"] for r in payload], list(a.NAMES))
        self.assertEqual([len(x) for x in bodies], [r["bytes"] for r in installed["members"]])
        self.assertEqual(json.loads(bodies[1]), spec)
        for i in (0,2):
            self.assertEqual(bodies[i], (a.LOCAL/candidate["proposed_members"][i]["local"]).read_bytes())
        self.assertFalse(candidate["worker_spec"]["production_ready"])
        with self.assertRaises(ValueError):
            a.pack(candidate["worker_spec"])
        changed = deepcopy(spec)
        changed["cases"]["L2__full_training"]["training"]["fit"] = "t28712"
        with self.assertRaisesRegex(ValueError, "reviewed candidate"):
            a.pack(changed)

    def test_distinct_cases_and_real_zero_length_initializers(self):
        candidate, spec, _, installed = fixture()
        for case, suffix in zip(a.pilot.CASES, ("blocks/base/model_sse.npy", "batches/k0094_p000/model_sse.npy")):
            q = a.request("node002", case, spec, installed)
            self.assertEqual(len(q["inputs"]), 44)
            self.assertTrue(q["inputs"]["primary_fault.model_sse"]["path"].endswith(suffix))
            self.assertEqual(len(q["old_code"]), 15)
            zero = [PurePosixPath(p).name for p,n in q["old_code"].items() if n == 0]
            self.assertEqual(zero, ["__init__.py"]*2)
            facts = visibility(q,candidate)
            self.assertIs(a.check(q,facts),facts)
            facts["old_code"][next(p for p,n in q["old_code"].items() if not n)] = 42
            with self.assertRaisesRegex(ValueError,"modules"):
                a.check(q,facts)

    def test_wrong_node_case_or_installation(self):
        _, spec, _, installed = fixture()
        for node, case in (("node007",a.pilot.CASES[0]),("node003","k0094_p000")):
            with self.assertRaises(ValueError):
                a.request(node,case,spec,installed)
        installed["members"].pop()
        with self.assertRaisesRegex(ValueError, "installation"):
            a.request("node006",a.pilot.CASES[1],spec,installed)

    def test_reject_swaps_bad_capacity_and_missing_data(self):
        candidate, spec, _, installed = fixture()
        q = a.request("node001", a.pilot.CASES[0], spec, installed)
        observed = visibility(q,candidate)
        wrong = dict(observed["modules"], kernel=observed["modules"]["files"])
        for update in (dict(node="node002"),dict(uid=0),dict(case=a.pilot.CASES[1]),dict(output_absent=False),
                       dict(python="/usr/bin/python"),dict(modules=wrong),dict(load1m=3.01),
                       dict(mem_available_kib=4096*1024-1),dict(input_bytes={}),
                       dict(input_bytes=dict(observed["input_bytes"],raw_truth=0)),dict(data_bodies_read=True)):
            with self.assertRaises(ValueError):
                a.check(q,dict(observed,**update))
        observed["input_bytes"]["primary_fault.model_sse"] += 1
        with self.assertRaisesRegex(ValueError, "primary_fault.model_sse"):
            a.check(q,observed)

    def test_node_code_limits_reads_to_installation_metadata_and_meminfo(self):
        tree = ast.parse(a.NODE, feature_version=(3,10))
        calls = [x for x in ast.walk(tree) if isinstance(x,ast.Call)]
        attributes = {x.func.attr for x in calls if isinstance(x.func,ast.Attribute)}
        self.assertFalse(attributes & {"load","load_case","pair_pilot","evaluate","publish","write_text","open"})
        reads = [ast.unparse(x.func.value) for x in calls if isinstance(x.func,ast.Attribute)
                 and x.func.attr in ("read_text","read_bytes")]
        self.assertCountEqual(reads,["snapshot / name","P('/proc/meminfo')"])
        self.assertCountEqual([ast.unparse(x.args[0]) for x in calls
                               if isinstance(x.func, ast.Name) and x.func.id=="metadata"],
                              ["'SOURCE_READY.json'","config"])
