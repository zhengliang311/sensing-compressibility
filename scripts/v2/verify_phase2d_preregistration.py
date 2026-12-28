"""Offline checks for the positive exposure registry and Australian preregistration."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT))

REGISTRY = ROOT / "configs/phase2d_exposure_registry.json"
REGISTRY_SHA256 = "cd94ff8c949961b12f79d5ce96d2390ce9200990d3810be117edb2c63f2ab977"
DOCUMENT = ROOT / "docs/phase2d_e1_australia_preregistration_v1.md"
SPEC_SHA256 = "d70706bf8bf5b88d505e8725708c2e4485f476656864f5d3e7cdd2de732bbec3"
DOCUMENT_SHA256 = "6a5bf9ab2c31fdab6c7c2d010c9d6ee485e811e62402d6354781d1ad52be1342"


def _block_npz(event, args):
    if event == "open" and isinstance(args[0], (str, bytes, os.PathLike)):
        if os.fsdecode(args[0]).lower().endswith(".npz"):
            raise PermissionError("Phase 2D verification blocks all NPZ access")


def check_e1_spec():
    import numpy as np
    from sensingcompress.v2 import phase2d_e1_harness as e1
    from sensingcompress.v2.phase2d_registry import load_registry, registry_sha256
    from sensingcompress.v2.phase2d_adapter import STAGE3B_FREEZE_SHA256

    spec = json.loads(e1.SPEC_PATH.read_text(encoding="utf-8"))
    digest = e1.sc.canonical_sha256(spec)
    document = DOCUMENT.read_text(encoding="utf-8")
    doc = sha256(document.encode("utf-8")).hexdigest()
    if digest != SPEC_SHA256 or doc != DOCUMENT_SHA256 or spec != e1.SPEC:
        raise ValueError("Preregistration specification or document digest mismatch")
    # Check the NOAA references offline.
    source = spec["source"]
    companions = source["companion_documentation_sha256"]
    if (source["upstream_release"] not in document
            or set(companions) != {"ghcnh-columns.pdf", "ghcnh-source-list.pdf", "ghcn-countries.txt",
                                   "ghcnh-version-updates.pdf"}):
        raise ValueError("GHCNh release or reference list mismatch")
    pins = {"ghcnh_DOCUMENTATION.pdf": source["upstream_documentation_sha256"], **companions}
    for filename, pin in pins.items():
        if not any(filename in line and pin in line for line in document.splitlines()):
            raise ValueError(f"GHCNh documentation digest mismatch for {filename}")
    registry = load_registry(REGISTRY)
    if registry_sha256(registry) != REGISTRY_SHA256:
        raise ValueError("Registry digest mismatch")
    entry, = [row for row in registry["entries"] if row["entry_id"] == "noaa_ghcnh_australia_e1_2022_2024"]
    if (spec["release_id"] != registry["preregistered_release_id"]
            or spec["level1"]["freeze_sha256"] != STAGE3B_FREEZE_SHA256
            or any(entry[k] != spec["source"][k] for k in ("provider", "panel_id", "product_version"))
            or entry["unit"] != {k: v["unit"] for k, v in spec["variables"].items()}
            or entry["exposure_role"] != "STRICT_BLIND_SEALED"
            or [entry["inclusive_date_start"], entry["inclusive_date_end"]] != [x[:10] for x in spec["eval"]]
            or entry["dev_model_provenance"] != dict(train_start=spec["train"][0][:10],
                                                       train_end=spec["train"][1][:10])):
        raise ValueError("E1 registry and design disagree")
    sites = [dict(country="AU", offshore=False, mobile=False, platform="land", longitude=132+i/1000,
                  latitude=-25, station_id=f"ASU{i:08d}", physical_site_id=str(i)) for i in range(300)]
    raw = dict(Station_ID=sites[0]["station_id"], DATE=spec["train"][0],
               sea_level_pressure="1000", temperature="-1", wind_speed="0.0",
               wind_speed_Measurement_Code="C", sea_level_pressure_Quality_Code="1",
               temperature_Quality_Code=None, wind_speed_Quality_Code="")
    for field in ("sea_level_pressure", "temperature", "wind_speed"):
        for attr in spec["raw_to_normalized"]["attributes"]:
            raw.setdefault(f"{field}_{attr}", None)
        raw[f"{field}_Report_Type"] = "FM12"
    report = e1.normalize_ghcnh_v110_row(raw)
    if ((report["country"], report["source"], report["report_type"]) != ("AU", "synoptic", "SYNOP")
            or report["units"] != entry["unit"] or report["qc"] != dict.fromkeys(e1.VARIABLES, "passed")):
        raise ValueError("Synthetic GHCNh crosswalk failed")
    aligned = e1.align_reports(sites, [report])
    stop = e1.training_design(sites, aligned)
    data = np.arange(e1.TRAIN_TICKS)[:, None] % np.array([5, 7, 11])
    plan = e1.training_design(sites, {s["physical_site_id"]: data for s in sites})
    calendar = e1.service_calendar()
    if (aligned["0"][0].tolist() != [1000, -1, 0] or stop["status"] != "infeasible_insufficient_common_sites"
            or plan["eligible_count"] != 300 or len(plan["rotations"]) != 3
            or len(calendar["calibration"]) != 6 or len(calendar["evaluation"]) != 36):
        raise ValueError("Synthetic E1 design failed")
    return dict(status="passed", spec_sha256=digest, document_sha256=doc, access=spec["access"],
                upstream_release=source["upstream_release"], upstream_release_verified=True,
                upstream_documentation_sha256=source["upstream_documentation_sha256"],
                companion_documentation_sha256=companions, synthetic_eligible=plan["eligible_count"],
                synthetic_infeasibility=stop, training_ticks=e1.TRAIN_TICKS, evaluation_ticks=e1.EVAL_TICKS)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check-registry")
    commands.add_parser("check-e1-spec")
    verify = commands.add_parser("verify-adapter")
    verify.add_argument("--frozen-suite-json", type=Path, required=True)
    verify.add_argument("--expected-freeze-sha256", default=argparse.SUPPRESS)
    verify.add_argument("--allow-synthetic-freeze", action="store_true")
    verify.add_argument("--out-json", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "verify-adapter":
        sys.addaudithook(_block_npz)
        from sensingcompress.v2.phase2d_adapter import STAGE3B_FREEZE_SHA256, verify_frozen_suite_parity
        expected = getattr(args, "expected_freeze_sha256", STAGE3B_FREEZE_SHA256)
        is_primary = expected == STAGE3B_FREEZE_SHA256
        if not is_primary and not args.allow_synthetic_freeze:
            raise ValueError("A non-primary freeze requires --allow-synthetic-freeze")
        payload = json.loads(args.frozen_suite_json.read_text(encoding="utf-8"))
        result = verify_frozen_suite_parity(payload, expected_freeze_sha256=expected, tol=1e-10)
        result.update(npz_access="blocked", npz_files_opened=0, is_production_primary_freeze=is_primary)
        with args.out_json.open("x", encoding="utf-8") as output:
            json.dump(result, output, indent=2, allow_nan=False)
    elif args.command == "check-registry":
        from sensingcompress.v2.phase2d_registry import check_registry
        result = check_registry(REGISTRY, expected_registry_sha256=REGISTRY_SHA256)
    else:
        result = check_e1_spec()
    print(json.dumps(result, indent=2, allow_nan=False))
    return result


if __name__ == "__main__":
    main()
