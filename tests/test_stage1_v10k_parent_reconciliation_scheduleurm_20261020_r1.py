"""First new direct-context/binding/adapter cases; no old suite or real science."""
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/revision"))
import stage1_v10k_parent_reconciliation_scheduleurm_20261020_r1 as worker
import stage1_v10k_postpilot_parent_comparison_20261007 as comparison


def binding():
    return json.loads((ROOT / "configs/stage1_v10k_parent_reconciliation_scheduleurm_20261020_r1.json").read_text())


class NewFixedDirectParent(unittest.TestCase):
    def test_only_real_cpu_scheduleurm_context_can_proceed(self):
        env = dict(SCHEDULEURM_TASK_ID="t99999", SCHEDULEURM_LAUNCH_TOKEN="actual-token")
        self.assertEqual(worker.validate_context("node003", 1004, 1008, env, 192, 2000000), ("node003", "t99999"))
        for host, altered, memory in (("zndx", env, 2000000), ("node003", {}, 2000000), ("node003", env, 1000)):
            with self.assertRaises(RuntimeError):
                worker.validate_context(host, 1004, 1008, altered, 192, memory)

    def test_new_manifest_is_fixed_to_seq2_4_and_never_lower_npz(self):
        manifest = binding()
        for sequence in (2, 4):
            target = worker.validate_binding(manifest, sequence, comparison)
            self.assertEqual(set(target["files"]), worker.ROLES)
            self.assertNotIn("lower_npz", target["files"])
        with self.assertRaises(RuntimeError):
            worker.validate_binding(manifest, 6, comparison)
        changed = copy.deepcopy(manifest)
        changed["targets"]["2"]["files"]["upper_npz"]["path"] = "/a/different/parent.npz"
        with self.assertRaisesRegex(RuntimeError, "path/size"):
            worker.validate_binding(changed, 2, comparison)

    def test_new_adapter_preserves_original_two_parent_scalar_math(self):
        for sequence in (2, 4):
            target = binding()["targets"][str(sequence)]
            parent, interval, boundary, lower, nl, upper, nu, run, job = comparison.TARGETS[sequence]
            review = target["settled_lower_comparison"]
            lv = comparison.np.linspace(interval[0] + 1e-5, review["left_max"], nl)
            uv = comparison.np.linspace(review["right_min"], interval[1] - 1e-5, nu)
            pv = comparison.np.concatenate([lv, uv])
            common = dict(comparison.IDENTITY, parseval_total_energy=comparison.PARSEVAL_TOTAL)
            low = dict(common, status="complete", interval=[interval[0], boundary], n_eigenpairs=nl,
                tol=1e-9, max_relative_residual_allowed=1e-7, eigenvalue_min=float(lv[0]),
                eigenvalue_max=float(lv[-1]), modal_energy_sum=float(nl))
            up = dict(common, status="complete", interval=[boundary, interval[1]], n_eigenpairs=nu,
                tol=1e-9, max_relative_residual_allowed=1e-7, eigenvalue_min=float(uv[0]),
                eigenvalue_max=float(uv[-1]), modal_energy_sum=float(nu), relative_residual_max=1e-9,
                captured_energy_fraction=nu/comparison.PARSEVAL_TOTAL)
            old = dict(common, interval=interval, n_eigenpairs=nl+nu, eigenvalue_min=float(pv[0]),
                eigenvalue_max=float(pv[-1]), modal_energy_sum=float(nl+nu))
            publication = dict(sequence=sequence, prefix=upper, run_id=run, slurm_job_id=job,
                interval=[boundary, interval[1]], state="COMPLETED", json_published_last=True, tol=1e-9,
                residual_gate=1e-7, canonical={"json": target["files"]["upper_summary"]["path"],
                "npz": target["files"]["upper_npz"]["path"]}, sha256={"json": target["files"]["upper_summary"]["sha256"],
                "npz": target["files"]["upper_npz"]["sha256"]}, validation={k:up[k] for k in
                ("n_eigenpairs", "eigenvalue_min", "eigenvalue_max", "relative_residual_max", "captured_energy_fraction")})
            wire = {target["files"][role]["path"]: json.dumps(value).encode() for role, value in
                    (("lower_summary", low), ("upper_summary", up), ("parent_summary", old), ("upper_publication", publication))}
            wire[target["files"]["parent_npz"]["path"]] = b"parent"
            wire[target["files"]["upper_npz"]["path"]] = b"upper"
            read_paths, fields = [], []
            def read(record):
                read_paths.append(record["path"])
                return wire[record["path"]]
            class Archive:
                def __init__(self, values, count): self.values, self.count = values, count
                def __enter__(self): return self
                def __exit__(self, *args): pass
                def __getitem__(self, key):
                    fields.append(key)
                    if key == "eigenvalues": return self.values
                    if key == "modal_energy": return comparison.np.ones(self.count)
                    raise AssertionError("old residuals or other arrays must not be loaded")
            def load(stream, *, allow_pickle):
                self.assertFalse(allow_pickle)
                return Archive(pv, nl+nu) if stream.getvalue() == b"parent" else Archive(uv, nu)
            with patch.object(comparison.np, "load", load):
                result = worker.compare_sequence(sequence, target, comparison, read=read)
            self.assertEqual(set(read_paths), {record["path"] for record in target["files"].values()})
            self.assertEqual(fields, ["eigenvalues", "modal_energy"] * 2)
            self.assertEqual(result["child_count"], nl+nu)
            self.assertEqual(result["spectral_match_max_abs"], 0)
            self.assertEqual(result["modal_match_max_abs"], 0)
            self.assertEqual(result["total_modal_energy_difference"], 0)


if __name__ == "__main__":
    unittest.main()
