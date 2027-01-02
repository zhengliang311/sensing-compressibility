"""Summarize Stage 3B descriptors and Stage 3C scores without opening any splits.

Batch 008 reports rotation-mean endpoints. Keep each rotation's full curve too,
since the supported candidate counts can give different grids across rotations.
"""

import argparse
import json
import sys
from pathlib import Path
from statistics import fmean

ROOT = Path(__file__).resolve().parents[2]
if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT))

from sensingcompress.v2 import receipts
from sensingcompress.v2.scaling_protocol import canonical_sha256

DIAGNOSIS = ROOT / "workflow/03_diagnosis"
CUSTODY = DIAGNOSIS / "batch_009_phase2c_stage3c_l2_eval_and_d4_sweep/results"
LEDGER = (DIAGNOSIS / "batch_008_phase2c_stage3b_fixes_and_blind_freeze/results"
          / "stage3b_remote_artifact_sha256.txt")
PLACEMENTS = ("P2_phys", "P2_std", "P2_std__true_std_cv", "MI", "random")
POLICIES = ("pooled_legacy", "option_a_partial_pool", "option_b_regime_envelope")


def _verify_sidecar(path):
    for sidecar in (path.with_suffix(".sha256"), path.with_suffix(".json.sha256")):
        if sidecar.is_file():
            receipts.verify(path, receipts.read(sidecar).split()[0])
            return True
    return False


def _verify_descriptor_ledger(path, ledger, export_sha256):
    file_digests = []
    for line in receipts.read(ledger).splitlines():
        header = line.lstrip("# ")
        if header.startswith("export_sha256:") and header.split(":", 1)[1].strip() != export_sha256:
            raise ValueError(f"Descriptor export_sha256 differs from {ledger}")
        fields = line.split()
        if len(fields) == 2 and fields[1] == "stage3b_l2_descriptors.json":
            file_digests.append(fields[0])
    if len(file_digests) != 1:
        raise ValueError(f"Expected one stage3b_l2_descriptors.json SHA-256 in {ledger}")
    receipts.verify(path, file_digests[0])


def _descriptors(path, remote_ledger_txt=None, expected_export_sha256=None):
    export = receipts.load(path)
    expected = export.pop("export_sha256", None)
    if canonical_sha256(export) != expected:
        raise ValueError(f"Descriptor export_sha256 mismatch for {path}")
    if expected_export_sha256 is not None and expected != expected_export_sha256:
        raise ValueError(f"Descriptor export_sha256 differs from external commitment for {path}")
    if export["val_files_opened"] != 0:
        raise ValueError("Expected train-only descriptors")
    _verify_sidecar(path)
    if remote_ledger_txt is None and expected_export_sha256 is None and LEDGER.is_file():
        remote_ledger_txt = LEDGER
    if remote_ledger_txt is not None:
        _verify_descriptor_ledger(path, remote_ledger_txt, expected)
    return export["panels"]


def _mechanistic(path, custody_dir):
    result = receipts.load(path)
    panel = result["panel"]
    record = (custody_dir or CUSTODY) / f"custody_{panel}.json"
    has_sidecar = _verify_sidecar(path)
    if custody_dir or record.is_file():
        custody = receipts.load(record)
        if custody["panel"] != panel:
            raise ValueError(f"{path}: custody panel mismatch")
        receipts.verify(path, custody["mech_json_sha256"])
    elif not has_sidecar:
        raise ValueError(f"{path}: missing custody receipt or .sha256")
    return result


def _curves(panel, rows, rotations):
    curves = {}
    names = {row["placement"] for row in rows}
    missing = set(PLACEMENTS) - names
    if missing:
        raise ValueError(f"{panel}: missing canonical placements {sorted(missing)}")
    for name in sorted(names):
        draws = sorted((c for c in rows if c["placement"] == name), key=lambda c: c["rotation"])
        if [c["rotation"] for c in draws] != sorted(rotations):
            raise ValueError(f"{panel}: incomplete or duplicate rotations for {name}")
        details = []
        for draw in draws:
            grid = draw["budgets"]
            descriptor = rotations[draw["rotation"]]
            if (draw.get("panel_id", panel) != panel or grid != descriptor.get("budgets", grid)
                    or not grid or grid[0] != 0 or sorted(set(grid)) != grid):
                raise ValueError(f"{panel}: invalid canonical budget grid for {name}")
            for metric in ("physical_errors", "standardized_errors"):
                if len(draw[metric]) != len(grid) or None in draw[metric]:
                    raise ValueError(f"{panel}: incomplete {metric} for {name}")
            details.append({k: draw[k] for k in
                            ("rotation", "budgets", "physical_errors", "standardized_errors")})
        endpoints = {f"{anchor}_{suffix}": round(fmean(c[key][i] for c in draws), 6)
                     for suffix, key in (("phys", "physical_errors"), ("std", "standardized_errors"))
                     for anchor, i in (("b0", 0), ("b_max", -1))}
        curves[name] = dict(**endpoints, by_rotation=details)
    return curves


def summarize(result, descriptor):
    panel = result["panel"]
    rotations = {r["rotation"]: r for r in descriptor["rotations"]}
    if (not rotations or len(rotations) != len(descriptor["rotations"])
            or descriptor.get("panel_id", panel) != panel or descriptor.get("val_files_opened", 0)
            or descriptor.get("n_supported", result["n_supported"]) != result["n_supported"]):
        raise ValueError(f"{panel}: inconsistent training descriptors")
    stats = {}
    for key, precision in (("d_eff", 4), ("c_sigma", 5), ("scale_cv", 5)):
        values = {r[key] for r in rotations.values()}
        if len(values) != 1:
            raise ValueError(f"{panel}: {key} varies by rotation")
        stats[key] = round(values.pop(), precision)

    rewiring = result["matched_rewiring"]
    if rewiring["n_seeds"] != 25 or not (0 < rewiring["empirical_p_value"] <= 1):
        raise ValueError(f"{panel}: expected 25 matched rewiring draws and an empirical p-value")
    q3 = result["q3"]
    # Keep the pooled scalar diagnostics, excluding layout and sensitivity breakdowns.
    policies = {row["method"]: {k: v for k, v in row.items() if not isinstance(v, (list, dict))}
                for row in q3["budget_sufficiency"]
                if row["predictor"] == "mismatched_graph_under_lw" and row["method"] in POLICIES}
    if not policies:
        raise ValueError(f"{panel}: missing mismatched_graph_under_lw results")
    fields = ("unit", "train_rows", "validation_rows", "n_supported", "realized_backend",
              "physical_topology_status", "directed_controls_status")
    rows = result["canonical_curves"]
    return dict(**{k: result[k] for k in fields}, n_canonical_curves=len(rows), **stats,
                K_optw=rewiring["K_optw"], K_phys=rewiring["K_phys"],
                K_phys_only=rewiring["K_phys_only"], matched_rewiring=rewiring,
                q3_status=q3.get("status", "ok"), q3_mismatched_lw=policies,
                curves_summary=_curves(panel, rows, rotations))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mech-json", type=Path, action="append", required=True)
    parser.add_argument("--descriptors-json", type=Path, required=True)
    parser.add_argument("--remote-ledger-txt", type=Path,
                        help="Stage 3B SHA-256 ledger for the descriptor export")
    parser.add_argument("--expected-export-sha256",
                        help="Canonical descriptor SHA-256, checked alongside any explicit ledger")
    parser.add_argument("--custody-dir", type=Path, help="Directory of custody_<panel>.json receipts")
    parser.add_argument("--out-json", type=Path, required=True)
    args = parser.parse_args(argv)
    descriptors = _descriptors(args.descriptors_json, args.remote_ledger_txt, args.expected_export_sha256)
    summary = {}
    for path in args.mech_json:
        result = _mechanistic(path, args.custody_dir)
        panel = result["panel"]
        if panel in summary or panel not in descriptors:
            raise ValueError(f"Duplicate or undescribed panel {panel}")
        summary[panel] = summarize(result, descriptors[panel])
    if args.out_json.resolve() in {p.resolve() for p in [args.descriptors_json, *args.mech_json]}:
        parser.error("Output must differ from the source files")
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
