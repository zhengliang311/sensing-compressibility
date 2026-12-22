"""New handoff, byte limits and identities only. No sessions or queue access."""
import json
from pathlib import Path
import shlex
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from scripts.revision import submit_stage2_epa_scenario_stored_once_20261213_r1 as c
from tests.test_stage2_epa_scenario_stored_20261213_r1 import panel


def originals(case):
    old = c.original
    node, task = "node004", "t99995"
    report, detail, nominal, joined, sources = panel(case)
    report.update(old.w.expected(case,task,node), elapsed_seconds=1., peak_rss_kib=40960,
                  detail_bytes=len(json.dumps(detail, separators=(",",":")).encode())+1)
    where = f"{old.BASE}_originals/{case}/complete.json"
    receipt = dict(old.descriptor(case,node),task_id=task,state=c.c.original.SUBMITTED,
                   result_sync=False,scientific_acceptance=False)
    copy = dict(state="SCENARIO_FIRST_COPY_PENDING_ACCEPTANCE", task_id=task,case=case,node=node,
                join_task=report["join_task"],original=where,original_bytes=len(json.dumps(report).encode()),
                original_exit_code=0,original_exit_token_matches=True,first_copy_bytes_compared=True,
                scientific_acceptance=False)
    files = {old.path(case,"receipt"):receipt, old.path(case,"first_copy"):copy,
             old.path(case,"collect.disposition"):dict(copy), where:report}
    return files, detail, nominal, joined, sources


class StoredEntry(TestCase):
    def test_bind_node_job_arguments_and_both_sizes(self):
        wire,members = c.pack()
        self.assertEqual([m["name"] for m in json.loads(wire)], [c.w.NAME+".py"])
        for case in c.original.w.JOINS:
            files, *_ = originals(case)
            with patch.object(c,"read",side_effect=files.__getitem__):
                bound = c.source(case)
            item = c.descriptor(bound)
            ready = c.prior.retained.prepared
            q = c.admission.request(bound, ready(members), ready(c.original.pack()[1]))
            self.assertEqual(item["allowed_nodes"], ["node004"])
            self.assertEqual(item["output"], q["output"])
            self.assertEqual((item["cpu_cores"], item["ram_mb"], item["no_auto_requeue"]), (1,4096,True))
            self.assertEqual(shlex.split(item["cmd"])[-11:],
                             ["--case",case,"--source-task","t99995","--node","node004",
                              "--summary-bytes",str(q["original_bytes"]),"--detail-bytes",str(q["detail_bytes"]),"--write"])
            args = c.arguments(item)
            self.assertEqual(args[args.index("--ram-resource-family")+1],item["signature"])
            want = c.w.expected(case,"t99996","node004","t99995",q["original_bytes"],q["detail_bytes"])
            report = dict(want, elapsed_seconds=2., peak_rss_kib=50000, tied_groups=160)
            c.check_summary(report,want)
            with self.assertRaises(ValueError):
                c.check_summary(dict(report,source_task="t99993"),want)
            with self.assertRaises(ValueError):
                c.w.expected(case,"t99995","node004","t99995",q["original_bytes"],q["detail_bytes"])

    def test_binding_break_stops_before_installation(self):
        case = c.original.w.dist.L1
        files, *_ = originals(case)
        files[c.original.path(case,"collect.disposition")]["original_exit_code"] = 1
        with patch.object(c,"read",side_effect=files.__getitem__), patch.object(c,"save") as save, \
                patch.object(c.access,"KeyObservationSession") as client:
            with self.assertRaises(ValueError):
                c.install(case)
            save.assert_not_called()
            client.assert_not_called()

    def test_in_memory_file_boundary_for_stored_l2(self):
        w = c.original.w
        case = w.dist.L2
        files, detail, nominal, joined, sources = originals(case)
        first = files[c.original.path(case,"first_copy")]
        report = files[first["original"]]
        base = w.OUTPUT/case
        root = w.ROOT/"mock"
        binding, batches, parts = {}, {"accepted":"yes"}, [{"id":i} for i in range(2)]
        data = {w.INPUTS:binding, w.BATCHES:batches, base/"complete.json":report,
                base/"empirical.json":detail, root/"nominal_owner_join.json":nominal,
                root/"complete.json":joined, root/"source_bindings.json":dict(accepted_batches=batches,original_sources=parts)}
        io = SimpleNamespace(read_json=lambda p,n:data[p])
        sizes = [first["original_bytes"], report["detail_bytes"]]
        with patch.object(Path,"stat", side_effect=[SimpleNamespace(st_size=x) for x in sizes]), \
                patch.object(w.records,"layout",return_value=(root,parts)), \
                patch.object(w.records,"_sources",return_value=iter(sources)):
            result = c.w.check_files(case,first["task_id"],first["node"],*sizes,w,object(),io)
        self.assertEqual((result["checked_owners"],result["tied_groups"]), (7798,160))
