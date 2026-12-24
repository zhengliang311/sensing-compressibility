"""Rehearse L0 to L1, freeze L0/L1 to L2 forecasts, or score one committed suite.

Rehearsal inputs must already contain the L1 outcomes for the committed draws.
For nested L1 panels use fit_prescale_mechanisms with the rehearsal roster when
preparing those inputs. Ordinary draws cannot substitute for novel sentinels.
"""

import argparse
import math
import os
from pathlib import Path
from statistics import fmean
import sys

from threadpoolctl import threadpool_limits

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.v2 import build_stage3b_roster_and_crosswalk as builder
from scripts.v2 import export_stage3b_descriptors as exporter
from scripts.v2.run_phase2c_prescale_diagnostics import _panel_levels
from sensingcompress.v2 import exposure_ledger as ledger, receipts, scaling_protocol as sc


METRICS = ("physical", "equal_site_standardized")
PLACEMENTS = ("P2_phys", "P2_std", "MI")
PANEL_FIELDS = ("panel_id", "level", "parent_group", "provider", "domain", "unit", "variable",
                "window_start", "window_end", "raw_roster_count", "is_l2_derived_thinning")


class _BlindPhase:
    """Python audit hooks are permanent. Install once and scope enforcement to blind work."""

    installed = active = False

    def __call__(self, event, args):
        if self.active and event == "open" and not isinstance(args[0], int):
            if os.path.basename(os.fsdecode(args[0])).casefold() == "val.npz":
                self.opens += 1
                raise AssertionError(f"Blind phase attempted to open val.npz at {args[0]}")

    def __enter__(self):
        if not self.installed:
            sys.addaudithook(self)
            self.installed = True
        self.opens = 0
        self.active = True

    def __exit__(self, exc_type, exc, tb):
        self.active = False
        if self.opens and exc is None:
            raise AssertionError("Blind phase attempted to open val.npz")


_blind = _BlindPhase()


def _verify_blind(roster, descriptors=None):
    builder.verify_roster(roster)
    if roster.get("val_files_opened") != 0:
        raise ValueError("Roster must report val_files_opened == 0")
    if descriptors is not None:
        body = {k: v for k, v in descriptors.items() if k != "export_sha256"}
        if descriptors.get("export_sha256") != sc.canonical_sha256(body):
            raise ValueError("Descriptor export_sha256 commitment mismatch")
        if any(d.get("val_files_opened") != 0 for d in (descriptors, *descriptors["panels"].values())):
            raise ValueError("Descriptors must report val_files_opened == 0")


def _mechanistic_files(paths, allowed, *, training=False):
    results = {}
    for path in paths:
        result = receipts.load(path)
        panel = result.get("panel", result.get("panel_id"))
        curves = result.get("canonical_curves")
        if not panel or not curves:
            raise ValueError(f"Expected a mechanistic panel with canonical_curves in {path}")
        for row in (result, *curves):
            if training and "L2" in _panel_levels(panel, row):
                raise ValueError(f"L2 panel {panel} is forbidden in training")
            if any(row.get(k, panel) != panel for k in ("panel_id", "panel")):
                raise ValueError(f"{panel}: mixed mechanistic panel identities")
        if panel not in allowed or panel in results:
            raise ValueError(f"Unexpected or duplicate mechanistic panel {panel}")
        results[panel] = curves
    return results


def _training(paths, roster, options, manifests, roots, *, rehearsal=False):
    lower = roster["lower_panel_rosters"]
    results = _mechanistic_files(paths, lower, training=True)
    if rehearsal and results.keys() != lower.keys():
        raise ValueError("Expected mechanistic outcomes for every rehearsal training panel")
    rows = []
    for panel, meta in lower.items():
        if panel not in results:
            continue
        if (panel in roster["prior_use_crosswalk"] or meta["level"] not in ("L0", "L1")
                or (rehearsal and meta["level"] != "L0") or meta["is_l2_derived_thinning"]):
            raise ValueError(f"{panel}: invalid training level or L2-derived thinning")
        # The roster builder obtains the complete station list from load_panel,
        # including unsupported sites and every site outside the validation draw.
        identity = {k: meta[k] for k in PANEL_FIELDS}
        identity.update(site_ids=meta["site_ids"], physical_station_ids=meta["site_ids"])
        if not rehearsal:
            train, current, hashes = builder.load_panel(panel, roots, manifests)
            if (any(current.get(k) != meta[k] for k in PANEL_FIELDS)
                    or list(map(str, train.site_ids)) != meta["site_ids"]
                    or hashes.get(f"{panel}/val.npz") != meta["partition_commitment_sha256"]):
                raise ValueError(f"{panel}: training split differs from lower roster")
            del train
        selected = []
        for curve in results[panel]:
            for key, value in identity.items():
                if curve.get(key) is not None and curve[key] != value:
                    raise ValueError(f"{panel}: training {key} disagrees with roster")
            if curve["placement"] in options["placements"]:
                selected.append(dict(curve, **identity))
        _check_curves(panel, selected, options["placements"])
        rows.extend(sc.split_canonical_service_curves(
            selected, panel_meta=meta, metrics=METRICS, eps_ratios=options["eps_ratios"]))
    return rows


def _check_curves(panel, curves, placements):
    expected = {(r, p) for r in range(3) for p in placements}
    if len(curves) != len(expected) or {(c["rotation"], c["placement"]) for c in curves} != expected:
        raise ValueError(f"{panel}: expected one curve per committed rotation and placement")


def _pseudo_target(row):
    # L1 carries the full training network. Only the held sites are response
    # identities on the L2 side of the split. Retain the original descriptor SHA.
    copy = dict(row, rehearsal_original_level="L1", level="L2")
    copy.pop("site_ids", None)
    copy.pop("physical_station_ids", None)
    return copy


def _partition(panel, target, manifests):
    if panel not in manifests:
        raise ValueError(f"{panel}: absent from the supplied manifests")
    commitment = manifests[panel][1].get(f"{panel}/val.npz")
    if not commitment or commitment != target.get("partition_commitment_sha256"):
        raise ValueError(f"{panel}: validation partition commitment differs from roster")
    return commitment


def _target_groups(roster, descriptors, manifests, *, rehearsal=False):
    """Identify the parent groups to omit for ordinary overlapping draws."""
    lower = roster["lower_panel_rosters"]
    excluded, allowlist, ineligible = {}, [], {}
    for panel, data in descriptors["panels"].items():
        target = roster["prior_use_crosswalk"].get(panel)
        if not target or target["level"] != ("L1" if rehearsal else "L2"):
            raise ValueError(f"{panel}: unexpected target panel or level")
        partition = _partition(panel, target, manifests)
        draws = (roster["novel_sentinel_rotations"].get(panel)
                 or roster["sentinel_rotations"][panel])
        held = set()
        for draw, row in zip(draws, data["rotations"], strict=True):
            identity = dict(panel_id=panel, level=target["level"], role=target["role"],
                            window_start=target["window_start"], window_end=target["window_end"],
                            rotation=draw["rotation"], held_site_ids=draw["held_site_ids"],
                            roster_sha256=roster["roster_sha256"], partition_commitment_sha256=partition)
            for key, value in identity.items():
                if row.get(key) != value:
                    raise ValueError(f"{panel}: descriptor {key} differs from roster or manifest")
            held.update(draw["held_site_ids"])

        # Crosswalk conflicts include gauge aliases. Check station identities
        # against every lower roster as well, even if a parent has no fit rows.
        conflicts = {c["prior_panel_id"] for c in target["conflicts"]
                     if c["reason"] == "prior_use" and c["station_id"] in held}
        # Require disjoint physical sites on overlapping dates even if two
        # quantities at the same station would count as distinct labels.
        test = dict(data, held_site_ids=held)
        test.pop("variable", None)
        for name, meta in lower.items():
            try:
                ledger.check_transfer_split_leakage([meta], [test], split="l0l1_to_l2")
            except ValueError as exc:
                if not str(exc).startswith(("Shared physical", "Overlapping evaluation labels")):
                    raise
                conflicts.add(name)
        if conflicts and target["role"] == "incremental_novel_target":
            raise ValueError(f"{panel}: novel sentinels overlap lower panels {sorted(conflicts)}")
        excluded[panel] = {lower[name]["parent_group"] for name in conflicts}
        if not rehearsal:
            record = ledger.stage3c_record(panel, target, manifests[panel][0], data)
            spec = _allow_entry(target)
            try:
                ledger.check_stage3c_dev_eligibility([record], [spec])
            except ValueError as exc:
                ineligible[panel] = str(exc)
            else:
                allowlist.append(spec)
    return excluded, allowlist, ineligible


def _allow_entry(target):
    return {k: target[k] for k in ("panel_id", "window_start", "window_end", "role")}


def _fit(training, targets):
    return sc.export_frozen_predictions_suite(training, targets, split="l0l1_to_l2")


def _write_suite(out, filename, digest_file, suite):
    receipts.write(out / filename, suite)
    (out / digest_file).write_text(suite["freeze_sha256"] + "\n", encoding="ascii")


def _summary(suite, training):
    denominators, forecasts = [], []
    first = suite["slices"][0]
    panels = list(dict.fromkeys(p["panel_id"] for p in first["predictions"]))
    for part in suite["slices"]:
        fold, predictions = part["fold"], part["predictions"]
        key = {k: predictions[0][k] for k in suite["slice_keys"]}
        denominators.append(dict(**key, total=fold["train_total_count"],
                                 estimable=fold["train_estimable_count"],
                                 unestimable=fold["train_unestimable_count"],
                                 zero_hits=len(fold["train_zero_hit_indices"]),
                                 fitted=len(fold["train_indices"])))
        for panel in panels:
            draws = [p["models"] for p in predictions if p["panel_id"] == panel]
            models = {}
            for model in part["models"]:
                log_budget = fmean(d[model]["expected_log_budget"] for d in draws)
                models[model] = dict(mean_achievability=fmean(d[model]["achievability"] for d in draws),
                                     geometric_mean_budget_given_hit=math.exp(log_budget))
            forecasts.append(dict(**key, panel_id=panel, rotations=len(draws), models=models))
    return dict(freeze_sha256=suite["freeze_sha256"], n_models=len(first["models"]),
                n_slices=len(suite["slices"]),
                train_panels=list(dict.fromkeys(r["panel_id"] for r in training)),
                target_panels=panels, training_denominators=denominators, forecasts=forecasts)


def _freeze(args, options):
    roster = receipts.load(args.roster_json)
    descriptors = receipts.load(args.descriptors_json)
    _verify_blind(roster, descriptors)
    manifests = builder.load_manifests(args.manifest)
    training = _training(args.mech_json, roster, options, manifests, args.splits_root)
    excluded, allowlist, ineligible = _target_groups(roster, descriptors, manifests)
    targets = sc.expand_descriptor_targets(descriptors, **options)
    # A suite is scored in its entirety. Keep sealed forecasts independent of
    # both the development suite and the fit that omits overlapping parents.
    groups = {}
    for panel, parents in excluded.items():
        role = roster["prior_use_crosswalk"][panel]["role"]
        label = ("sealed" if panel in ineligible else
                 "retrospective" if parents or role == "retrospective_dev_exposed" else "l2")
        groups.setdefault(label, []).append(panel)

    out = args.out_dir
    out.mkdir(parents=True, exist_ok=True)
    summaries, unfitted = {}, {}
    for label, panels in groups.items():
        omit = set().union(*(excluded[p] for p in panels))
        train = [r for r in training if r["parent_group"] not in omit]
        if not train:
            for panel in panels:
                unfitted[panel] = "No training parent remains after excluding " + ", ".join(sorted(omit))
            continue
        suite = _fit(train, [r for r in targets if r["panel_id"] in panels])
        filename = f"stage3b_frozen_{label}_predictions.json"
        digest_file = ("stage3b_freeze_sha256.txt" if label == "l2"
                       else f"stage3b_{label}_freeze_sha256.txt")
        _write_suite(out, filename, digest_file, suite)
        summaries[label] = dict(_summary(suite, train), file=filename,
                                excluded_parent_groups=sorted(omit))
    if not summaries:
        raise ValueError(f"No disjoint training cohort for targets {unfitted}")
    summary = summaries.pop("l2", {})
    summary.update(roster_sha256=roster["roster_sha256"], export_sha256=descriptors["export_sha256"],
                   val_files_opened=_blind.opens, companions=summaries,
                   excluded_from_development=ineligible, unfitted=unfitted)
    receipts.write(out / "stage3c_dev_allowlist.json",
                   [entry for entry in allowlist if entry["panel_id"] not in unfitted])
    receipts.write(out / "stage3b_freeze_summary.json", summary)


def _adversarial_checks(suite):
    checks = []

    def reject(name, function, *args, **kwargs):
        try:
            function(*args, **kwargs)
        except ValueError as exc:
            checks.append(dict(name=name, passed=True, reason=str(exc)))
        else:
            raise AssertionError(f"Accepted {name}")

    digest = suite["freeze_sha256"]
    predictions = sc.verify_frozen_predictions(suite, expected_freeze_sha256=digest)
    reject("mismatched_expected_freeze_sha256", sc.verify_frozen_predictions, suite,
           expected_freeze_sha256="0" * 64)
    first, *rest = suite["slices"]
    row, *others = first["predictions"]
    for key, value in (("role", "wrong_role"), ("metric", "equal_site_standardized")):
        changed = dict(first, predictions=[dict(row, **{key: value}), *others])
        reject(f"tampered_{key}", sc.verify_frozen_predictions,
               dict(suite, slices=[changed, *rest]), expected_freeze_sha256=digest)
    physical = next(r for r in predictions if r["metric"] == "physical")
    reject("physical_as_standardized", sc.project_service_curve, dict(physical), "equal_site_standardized")
    return checks


def _rehearsal_curves(curves, rotations):
    """Bind ordinary L1 outputs only after matching the entire training design."""
    assignable = (
        "role", "roster_sha256", "partition_commitment_sha256", "descriptor_sha256",
        "panel_id", "variable", "domain", "unit", "level", "dataset", "provider",
        "family", "parent_group", "ladder_id", "window_start", "window_end",
        "window_id", "exposure_status", "embargo_status", "original_embargo_status",
        "raw_roster_count", "is_l2_derived_thinning", "mask_rule_id", "scale_cv", "t_train",
    )
    matched = []
    for curve in curves:
        row = dict(curve)
        descriptor = rotations[row["rotation"]]
        for key, expected in descriptor.items():
            if key == "installation_order":
                expected = expected[row["placement"]]
            # Ordinary L1 diagnostics predate target authorization; populate absent
            # provenance fields from the committed descriptor while still verifying
            # every present value and every training-derived design quantity.
            if key in assignable and row.get(key) is None:
                row[key] = expected
            actual = row.get(key)
            if key == "candidate_site_ids" and actual is not None:
                if len(actual) != len(expected) or len(set(actual)) != len(expected) or set(actual) != set(expected):
                    raise ValueError(f"Rehearsal curve {key} differs from committed rotation")
                row[key] = expected
            elif isinstance(expected, float) and isinstance(actual, (int, float)):
                if not math.isclose(actual, expected, rel_tol=1e-12, abs_tol=1e-12):
                    raise ValueError(f"Rehearsal curve {key} differs from committed rotation")
            elif actual != expected:
                raise ValueError(f"Rehearsal curve {key} differs from committed rotation")
        matched.append(row)
    return matched


def _score(suite, digest, roster, manifests, roots, paths, *, rehearsal=None):
    predictions = sc.verify_frozen_predictions(suite, expected_freeze_sha256=digest)
    if any(p.get("roster_sha256") != roster["roster_sha256"] for p in predictions):
        raise ValueError("Frozen roster_sha256 differs from the supplied roster")
    panels = dict.fromkeys(p["panel_id"] for p in predictions)
    placements = tuple(dict.fromkeys(p["placement"] for p in predictions))
    ratios = tuple(dict.fromkeys(p["eps_ratio"] for p in predictions))
    metadata = {}
    for panel in panels:
        target = roster["prior_use_crosswalk"].get(panel)
        if not target or target["level"] != ("L1" if rehearsal else "L2"):
            raise ValueError(f"{panel}: wrong target panel or level for scoring")
        partition = _partition(panel, target, manifests)
        if rehearsal:
            meta = rehearsal["panels"][panel]
        else:
            train, info, _ = builder.load_panel(panel, roots, manifests)
            meta = builder.panel_metadata(panel, train, info, roster=roster)
            record = ledger.stage3c_record(panel, target, train.metadata, manifests[panel][0])
            ledger.check_stage3c_dev_eligibility([record], [_allow_entry(target)])
            del train
        metadata[panel] = meta, partition

    def identity(row):
        return tuple(row[k] for k in ("panel_id", "rotation", *suite["slice_keys"]))

    results = _mechanistic_files(paths, panels)
    outcomes = {}
    for panel, raw in results.items():
        meta, partition = metadata[panel]
        curves = [r for r in raw if r["placement"] in placements]
        _check_curves(panel, curves, placements)
        if rehearsal:
            curves = _rehearsal_curves(curves, rehearsal["panels"][panel]["rotations"])
        records = sc.build_outcome_records(
            dict(canonical_curves=curves), meta, roster=roster,
            partition_commitment_sha256=partition, metrics=METRICS,
            placements=placements, eps_ratios=ratios)
        for row in records:
            outcomes[identity(row)] = _pseudo_target(row) if rehearsal else row
    if outcomes.keys() != {identity(p) for p in predictions}:
        raise ValueError("Expected one outcome per frozen panel, rotation and service slice")
    ordered = [outcomes[identity(p)] for p in predictions]
    report = sc.score_frozen_predictions_suite(suite, ordered, expected_freeze_sha256=digest)
    return dict(report, roster_sha256=roster["roster_sha256"])


def _rehearse(args, options):
    out = args.out_dir
    with _blind:
        if set(args.train_mech_json).intersection(args.target_mech_json):
            raise ValueError("Concealed outcome files cannot be training inputs")
        manifests = builder.load_manifests(args.manifest)
        roster = builder.build_roster(args.train_panels, args.target_panels, args.splits_root, manifests)
        descriptors = dict(panels={}, val_files_opened=0)
        for panel in args.target_panels:
            descriptors["panels"][panel] = exporter.export_panel(
                *builder.load_panel(panel, args.splits_root, manifests),
                roster=roster, sparse_layers=args.sparse_layers)
        descriptors["export_sha256"] = sc.canonical_sha256(descriptors)
        _verify_blind(roster, descriptors)
        training = _training(args.train_mech_json, roster, options, manifests, args.splits_root,
                             rehearsal=True)
        excluded, _, _ = _target_groups(roster, descriptors, manifests, rehearsal=True)
        omit = set().union(*excluded.values())
        training = [r for r in training if r["parent_group"] not in omit]
        if not training:
            raise ValueError("No disjoint L0 training parents remain for the committed rehearsal draws")
        targets = [_pseudo_target(row) for row in sc.expand_descriptor_targets(descriptors, **options)]
        suite = _fit(training, targets)
        checks = _adversarial_checks(suite)
        out.mkdir(parents=True, exist_ok=True)
        receipts.write(out / "rehearsal_roster.json", roster)
        receipts.write(out / "rehearsal_descriptors.json", descriptors)
        _write_suite(out, "rehearsal_frozen_predictions.json", "rehearsal_freeze_sha256.txt", suite)

    report = _score(suite, suite["freeze_sha256"], roster, manifests, args.splits_root,
                    args.target_mech_json, rehearsal=descriptors)
    report.update(val_files_opened_in_blind_phase=_blind.opens, adversarial_checks=checks,
                  rehearsal_original_level="L1", excluded_parent_groups=sorted(omit),
                  rehearsal_mode={p: roster["prior_use_crosswalk"][p]["role"] for p in args.target_panels})
    receipts.write(out / "rehearsal_scored_report.json", report)


def _csv(text):
    names = tuple(name.strip() for name in text.split(","))
    if not all(names) or len(set(names)) != len(names):
        raise argparse.ArgumentTypeError("Expected distinct, nonempty comma-separated values")
    return names


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    rehearse = commands.add_parser("rehearsal")
    freeze = commands.add_parser("freeze")
    score = commands.add_parser("score")
    for command in (rehearse, freeze, score):
        command.add_argument("--manifest", type=Path, action="append", required=True)
        command.add_argument("--splits-root", type=Path, action="append", required=True)
    for command in (rehearse, freeze):
        command.add_argument("--eps-ratios", type=_csv, default="0.25,0.50")
        command.add_argument("--placements", type=_csv, default="P2_phys,P2_std,MI")
        command.add_argument("--out-dir", type=Path, required=True)
    for command in (freeze, score):
        command.add_argument("--roster-json", type=Path, required=True)
        command.add_argument("--mech-json", type=Path, action="append", required=True)
    for group in ("train", "target"):
        rehearse.add_argument(f"--{group}-mech-json", type=Path, action="append", required=True)
        rehearse.add_argument(f"--{group}-panels", type=_csv, required=True)
    rehearse.add_argument("--sparse-layers", action="store_true")
    rehearse.add_argument("--threads", type=int, default=1)
    freeze.add_argument("--descriptors-json", type=Path, required=True)
    score.add_argument("--frozen-predictions-json", type=Path, required=True)
    score.add_argument("--expected-freeze-sha256", required=True)
    score.add_argument("--out-json", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "score":
        roster = receipts.load(args.roster_json)
        _verify_blind(roster)
        report = _score(receipts.load(args.frozen_predictions_json), args.expected_freeze_sha256,
                        roster, builder.load_manifests(args.manifest), args.splits_root, args.mech_json)
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        receipts.write(args.out_json, report)
        return

    threads = getattr(args, "threads", 1)
    if threads < 1 or not set(args.placements) <= set(PLACEMENTS):
        parser.error("Expected positive threads and placements drawn from P2_phys,P2_std,MI")
    ratios = tuple(map(float, args.eps_ratios))
    if len(set(ratios)) != len(ratios) or not all(math.isfinite(r) and r > 0 for r in ratios):
        parser.error("Expected distinct positive finite epsilon ratios")
    options = dict(metrics=METRICS, placements=args.placements, eps_ratios=ratios)
    with threadpool_limits(limits=threads):
        if args.command == "rehearsal":
            _rehearse(args, options)
        else:
            with _blind:
                _freeze(args, options)


if __name__ == "__main__":
    main()
