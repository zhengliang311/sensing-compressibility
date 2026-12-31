"""Tier 2 offline commitments, static LamaH inspection and generated-data rehearsal."""
import argparse
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT))

import numpy as np
from scipy import sparse

from sensingcompress.v2 import phase2d_tier2_hydrology_spec as spec
from sensingcompress.v2 import scaling_protocol as sc
from sensingcompress.v2.phase2d_adapter import FrozenStage3BAdapter, _MODELS

REGISTRY_SHA256 = "cd94ff8c949961b12f79d5ce96d2390ce9200990d3810be117edb2c63f2ab977"
STAGE3B_FREEZE_SHA256 = "80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde"
STAGE3B_ARCHIVE_SHA256 = "26388a28c938c82a4a6ffb9af866bcf02bfd8e45a8485b7de642dffb89f2ade2"
TIER2_SPEC_SHA256 = "d870a8ea1e6fe01531ca261609c279197f4ad0905b3b3e1fe7ec6ac7008dea73"
TIER2_DOCUMENT_SHA256 = "2296d49698e04be2b5162d1480dda07c7211849516e3fb6b92b99e89743a34ae"
DOCUMENT = ROOT / "docs/phase2d_tier2_hydrology_preregistration_v1.md"


def check_spec():
    source = spec.loads_strict_json(spec.SPEC_PATH.read_bytes())
    digest = sc.canonical_sha256(source)
    document = sha256(DOCUMENT.read_bytes()).hexdigest()
    if (digest != TIER2_SPEC_SHA256 or document != TIER2_DOCUMENT_SHA256 or source != spec.SPEC
            or source["registry_sha256"] != REGISTRY_SHA256 or source["access"] != "sealed"
            or source["stage3b_freeze_sha256"] != STAGE3B_FREEZE_SHA256
            or source["stage3b_archive_sha256"] != STAGE3B_ARCHIVE_SHA256):
        raise ValueError("Tier 2 specification, document or frozen reference mismatch")
    bindings = spec.check_registry_bindings(ROOT, source)
    return dict(bindings, spec_sha256=digest, document_sha256=document,
                primary_targets=source["level1"]["primary_targets"])


def _synthetic_adapter():
    """Twelve artificial coefficient sets, with no fit, external suite or production override."""
    parts = []
    for metric, layout, eps in product(sc._SERVICES, sc._PLACEMENTS, sc._EPS_RATIOS):
        record = dict(features=["log_n", "log_d_eff", "c_sigma", "missing_rate"],
                      group_effects=[], groups=[], size_field="n_candidates",
                      mean=[0]*4, scale=[1]*4, sigma=.8, fixed_size_slope=None,
                      supported_count_range=[1, 10], risk_budgets=[1, 2, 5, 10])
        models = {}
        for name in sorted(_MODELS):
            beta = [.6, .1, -.2, .1] if name == "path_a" else [.4, 0., 0., 0.]
            models[name] = dict(record, intercept=-eps, beta=beta)
        part = dict(endpoint="first_hit", models=models,
                    predictions=[dict(metric=metric, placement=layout, eps_ratio=eps)])
        parts.append(dict(part, freeze_sha256=sc.canonical_sha256(part)))
    suite = dict(slice_keys=list(sc._SLICE_KEYS), slices=parts)
    digest = sc.canonical_sha256(suite)
    return FrozenStage3BAdapter.from_frozen_suite(dict(suite, freeze_sha256=digest),
                                                 expected_freeze_sha256=digest)


def _synthetic_panel(pid):
    n = 26
    rng = np.random.default_rng(410 + list(spec.PANELS).index(pid))
    ids = np.array([str(1000+i) for i in range(n)])
    coords = rng.uniform([40, -92], [48, -80], (n, 2))
    directed = np.zeros((n, n))
    if spec.PANELS[pid]["routed"]:
        directed[np.arange(n-1), np.arange(1, n)] = rng.uniform(.2, 1., n-1)
    graph = sparse.csr_matrix(directed)
    meta = dict(drainage_area_km2=list(range(1, n+1)), is_dag=True,
                graph="B_basins_intermediate_all/1_attributes/Gauge_hierarchy.csv NEXTDOWNID")
    if pid in spec.USGS:
        meta["huc2"] = [f"{i%4+1:02d}" for i in range(n)]
    days = len(spec.calendar(pid, role="freeze"))
    y = rng.normal(10, 2, size=(days, 1)) + rng.normal(0, 1, size=(days, n))
    return SimpleNamespace(y=y, mask=np.isfinite(y), site_ids=ids, coords=coords,
                           W_phys_directed=graph, W_phys=graph.maximum(graph.T), metadata=meta,
                           domain="hydrology", unit="m^3/s", nonnegative=True)


def _synthetic_records(pid, ids):
    provider = spec.PANELS[pid]["provider"]
    fields = dict(usgs=dict(unit="cfs", parameter="00060", statistic="00003", status="Approved",
                            qualifiers=[]),
                  hubeau=dict(unit="L/s", grandeur_hydro_elab="QmnJ", qualification_obs_elab="Bonne"),
                  lamah=dict(unit="m^3/s", variable="qobs", qceq=0, qcol=0))[provider]
    rng = np.random.default_rng(204 if provider == "usgs" else 204 + list(spec.PANELS).index(pid))
    q = rng.normal(10, 2, (731, 1)) + rng.normal(0, 1, (731, len(ids)))
    q /= spec.SPEC["input_contract"][provider]["factor"]

    for t, day in enumerate(spec.calendar(pid)):
        for i, station in enumerate(ids):
            if i == 0 and t % 5 == 0:
                continue
            row = dict(fields, date=day, station_id=station, value=q[t, i])
            if provider == "lamah" and t % 14 == 0:
                row["qceq"] = 1
            yield row


def _rehearse(directory):
    from sensingcompress.v2 import phase2d_tier2_hydrology_runner as r
    from sensingcompress.v2 import phase2d_tier2_hydrology_custody as c

    if directory.resolve().is_relative_to(ROOT):
        raise ValueError("Synthetic workspace must be external")
    ledger = c.Tier2ReleaseJournal(directory / "release_journal.json")
    release = spec.TIER2_RELEASE_ID
    common = dict(release_id=release, host="fixture", code_ref="synthetic", environment=c.environment(),
                  inputs_ref=sc.canonical_sha256({"fixture": "generated_daily_v1"}),
                  allowed_panels=list(spec.PANELS), allow_conditional_panels=True,
                  expires_at="2027-01-01T00:00:00Z", synthetic=True)

    def moment(i):
        return f"2026-12-31T00:00:0{i}Z"

    ready = ledger.reserve_attempt(dict(common, attempt_id="F", job_id="1", role="freeze",
                                        started_at=moment(0), can_read_outcomes=False),
                                   prior_journal_sha256=None)
    adapter = _synthetic_adapter()
    panels = {}
    for pid in spec.PANELS:
        train = _synthetic_panel(pid)
        state = r._freeze_panel(pid, train, adapter)
        panels[pid] = r._archive_arrays(directory, pid, state)
    frozen = dict(release_id=release, synthetic=True, panels=panels, alias_pairs=[], excluded={})
    c.all_frozen_parents_present(frozen, common)
    manifest = directory / "freeze_manifest.json"
    digest = c.write_json(manifest, frozen)
    receipt = c.write_json(directory / "freeze_receipt.json", dict(synthetic=True, freeze_manifest_sha256=digest))
    links = dict(freeze_manifest_sha256=digest, freeze_receipt_sha256=receipt)
    state = ledger.finalize_attempt("F", status="completed", ended_at=moment(1), freeze_committed_at=moment(1),
                                    all_frozen_parents_present=True, prior_journal_sha256=ready["journal_sha256"],
                                    **links)
    links.update(freeze_journal_sha256=state["journal_sha256"], freeze_attempt_id="F",
                 tier2_freeze_authorization_review_sha256=sc.canonical_sha256({"synthetic": True}))
    snapshots = {p["provider"]: moment(2) for p in spec.PANELS.values()}
    inputs = dict(release_id=release, role="eval", snapshot_utc_by_provider=snapshots, panels={})
    acquisition = dict(links, release_id=release, synthetic=True, authorization_issued_at=moment(1),
                       receipt_version="phase2d_tier2_custodian_acquisition_v1", freeze_committed_at=moment(1),
                       first_custodian_eval_access_at=moment(2), acquisition_completed_at=moment(2),
                       broad_inventory_discovery_performed=False, replacement_stations_added=0,
                       allowed_panels=list(panels), allow_conditional_panels=True,
                       snapshot_utc_by_provider=snapshots, panels={})
    # Bind only generated records. No production grants or external data sources participate.
    generated = {}
    # The three fixture rosters coincide. Bind a single USGS extraction to all three.
    usgs = b"".join(sc._canonical_json(row) + b"\n" for row in _synthetic_records(
        spec.PRIMARY[0], panels[spec.PRIMARY[0]]["station_ids"]))
    for pid, panel in panels.items():
        ids = panel["station_ids"]
        generated[pid] = (usgs if pid in spec.USGS else
                          b"".join(sc._canonical_json(row) + b"\n" for row in _synthetic_records(pid, ids)))
        digest = sha256(generated[pid]).hexdigest()
        dates = spec.PANELS[pid]["eval"]
        inputs["panels"][pid] = dict(station_ids=ids, dates=dates, site_status=dict.fromkeys(ids, "ok"),
                                     product_version=spec.PANELS[pid]["product_version"],
                                     sha256={"observations.jsonl": digest})
        acquisition["panels"][pid] = dict(roster_sha256=sc.canonical_sha256(ids), dates=dates,
                                           observations_sha256=digest, transfer_failure_count=0,
                                           genuine_absence_fraction=0.)
    common["inputs_ref"] = c.write_json(directory / "eval_inputs.json", inputs)
    acquisition["staged_inputs_manifest_sha256"] = common["inputs_ref"]
    anchor = c.write_json(directory / "custodian_acquisition_receipt.json", acquisition)
    links.update(custodian_acquisition_receipt_sha256=anchor, authorization_issued_at=moment(1),
                 first_custodian_eval_access_at=moment(2))
    att = dict(links, release_id=release, eval_attempt_id="E", attested_at=moment(2),
               forecasts_frozen=True, outcomes_sealed_at_freeze=True)
    ready = ledger.reserve_attempt(dict(common, attempt_id="E", job_id="2", role="eval",
                                         started_at=moment(3), first_outcome_access_at=moment(3),
                                         snapshot_utc_by_provider=snapshots,
                                         acquisition_completed_at=moment(2), grant_evidence=dict(issued_at=moment(2)),
                                         pre_score_attestation=att, can_read_outcomes=True, **links),
                                    prior_journal_sha256=state["journal_sha256"])
    frozen = spec.loads_strict_json(manifest.read_bytes())
    observations = spec.project_canonical_usgs_panels(
        map(spec.loads_strict_json, usgs.splitlines()),
        {pid: frozen["panels"][pid]["station_ids"] for pid in spec.USGS},
        site_status_by_panel={pid: inputs["panels"][pid]["site_status"] for pid in spec.USGS},
        snapshot_utc=snapshots["usgs"])
    observations.update({
        pid: spec.normalize_hydrology_observations(
            pid, map(spec.loads_strict_json, generated[pid].splitlines()), panel["station_ids"],
            site_status=inputs["panels"][pid]["site_status"], snapshot_utc=snapshots[spec.PANELS[pid]["provider"]])
        for pid, panel in frozen["panels"].items() if pid not in spec.USGS})
    r._verify_nested_observations(frozen, observations)
    started = ledger.record_scoring_start("E", score_start=moment(4), prior_journal_sha256=ready["journal_sha256"])
    result = r._score(frozen, directory, observations)
    pending = directory / "evaluation.json.tmp"
    digest = c.write_json(pending, dict(result, synthetic=True))
    final = ledger.finalize_attempt("E", status="completed", evaluation_sha256=digest,
                                    ended_at=moment(5), prior_journal_sha256=started["journal_sha256"])
    c.publish_committed_evaluation(directory, ledger.path)
    level = result["level1"]
    rows = escalated = 0
    for reports in result["g3"]["panels"].values():
        for report in reports:
            for method, actions in report["action_counts"].items():
                full = report["full"][method]
                rows += actions["queries"]
                escalated += actions["escalated_declared"]
                if (full["declarations"] != 24 * actions["total_declared"] or full["queries"] != 864
                        or full["successes"] + full["false_feasible"] != full["declarations"]):
                    raise ValueError("Synthetic action reconciliation failed")
    controls = result["directed_mechanism"]["panels"]
    bootstrap = level["equal_parent"]["bootstrap"]
    secondary = sum(t["nominal"] for key in ("nested_sensitivity", "conditional_secondary")
                    for t in level[key].values())
    if (level["nominal"] != 72 or secondary != 108 or len(level["nested_sensitivity"]) != 2 or rows != 3780
            or spec.LAMAH not in level["conditional_secondary"] or controls[spec.PRIMARY[1]] != r.hydro.NO_ROUTING
            or not result["usgs_nested_overlap"]["consistency_verified"]
            or any(len(row["matched_rewired"]) != 25 or row["status"] == r.hydro.NO_MIXING
                   for row in controls.values() if row["routed"])
            or bootstrap["usable"] + bootstrap["unresolved"] != 1000
            or [a["status"] for a in final["attempts"]] != ["completed", "completed"]):
        raise ValueError("Incomplete synthetic run")
    return dict(status="passed", synthetic=True, access="sealed", panels=len(panels),
                primary_targets=level["nominal"], primary_scored=level["equal_parent"]["scored"],
                secondary_targets=secondary, g3_action_rows=rows, escalated_declarations=escalated,
                g3_complete_block_queries=24*rows,
                matched_seeds=25, bootstrap_usable=bootstrap["usable"], bootstrap_unresolved=bootstrap["unresolved"],
                directed_mechanism={k: result["directed_mechanism"][k] for k in r.hydro._endpoint_fields()},
                consistency_verified=result["usgs_nested_overlap"]["consistency_verified"],
                journal=[x["event"] for x in spec.loads_strict_json(ledger.path.read_bytes())["transitions"]])


def run_synthetic_rehearsal():
    check_spec()
    with TemporaryDirectory(prefix="tier2_hydro_") as directory:
        return _rehearse(Path(directory))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check-spec")
    commands.add_parser("check-registry-bindings")
    commands.add_parser("run-synthetic-rehearsal")
    audit = commands.add_parser("check-lamah-clearance")
    audit.add_argument("--out-json", type=Path)
    args = parser.parse_args(argv)
    if args.command == "check-spec":
        report = check_spec()
    elif args.command == "check-registry-bindings":
        report = spec.check_registry_bindings(ROOT)
    elif args.command == "check-lamah-clearance":
        report = spec.audit_lamah_ce_clearance(ROOT)
        if args.out_json:
            args.out_json.parent.mkdir(parents=True, exist_ok=True)
            if args.out_json.exists():
                if spec.loads_strict_json(args.out_json.read_bytes()) != report:
                    raise ValueError("Existing clearance report differs from the static evidence")
            else:
                with args.out_json.open("x", encoding="utf-8") as handle:
                    json.dump(report, handle, indent=2, ensure_ascii=False)
                    handle.write("\n")
    else:
        report = run_synthetic_rehearsal()
    print(json.dumps(report, indent=2, allow_nan=False))
    return report


if __name__ == "__main__":
    main()
