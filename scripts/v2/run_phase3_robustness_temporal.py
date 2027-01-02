"""Offline temporal robustness on the frozen Stage 3A roster.

Supply an NPZ with site_ids, dates_eval_ns (interval starts in the registry
clock), Y_eval_raw and mask_eval. Use the full authorized grid, with NaN for
missing readings. PeMS ends at 15:55 Pacific standard time on May 10, since
later readings fall on May 11 UTC.
"""
import argparse
from hashlib import sha256
from pathlib import Path
import sys

import numpy as np

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from sensingcompress.v2 import phase3_tier3_webtris_custody as custody
from sensingcompress.v2.scaling_protocol import _canonical_json


ROLE = "V2_SEALED_WITH_LEGACY_V1_OVERLAP"
PANELS = {
    "webtris": ("webtris_m25_L0", "webtris_major_motorways_L1", "webtris_all_active_L2"),
    "pems": ("pems_d4_fwy101_L0", "pems_d4_all_mainline_L1"),
    "epa": ("epa_ca_L0", "epa_west_us_L1", "epa_us_L2"),
    "eea": ("eea_germany_L0", "eea_west_central_eu_L1", "eea_europe_L2"),
    "tamu_and_simbench": ("tamu_load_N1125", "tamu_voltage_N2000", "tamu_voltage_N10000",
                          "simbench_L0", "simbench_L1", "simbench_L2"),
}


def robustness_entry(entry_id):
    entry = custody.load_registry_entry(entry_id)
    if entry["exposure_role"] != ROLE or entry["approved_purpose"] != "robustness_only":
        raise ValueError(f"{entry_id} is not authorized for robustness_only")
    return entry


def _calendar(entry, family):
    step = custody.CADENCE_MINUTES[family]
    days = 7 if family in ("webtris", "pems") else 30
    first = np.datetime64(entry["inclusive_date_start"], "m")
    stop = np.datetime64(entry["inclusive_date_end"], "m") + np.timedelta64(1, "D")
    dates = np.arange(first, stop, np.timedelta64(step, "m"))
    # The WebTRIS overlap window is entirely GMT. For PeMS intersect the
    # provider calendar with the UTC calendar before opening any readings.
    offset = entry["constraints"].get("utc_offset_hours", 0)
    permitted = dates[dates - np.timedelta64(offset, "h") < stop]
    width = days * 1440 // step
    count, remainder = divmod(len(dates), width)
    blocks = {f"block_{i+1}": slice(i*width, (i+1)*width) for i in range(count)}
    if remainder:
        blocks["partial"] = slice(count*width, len(dates))
    calendar = dict(inclusive_date_start=entry["inclusive_date_start"],
                    inclusive_date_end=entry["inclusive_date_end"], time_convention=entry["time_convention"],
                    cadence_minutes=step, block_days=days, complete_blocks=count, partial_slots=remainder,
                    last_authorized_interval_start=str(permitted[-1]),
                    excluded_utc_boundary_slots=len(dates) - len(permitted))
    return permitted.astype("datetime64[ns]").view(np.int64), blocks, calendar


def _read_eval(path, dates, station_ids, identity):
    with np.load(path, allow_pickle=False) as src:
        if not np.array_equal(src["dates_eval_ns"], dates):
            raise ValueError("Expected the exact authorized robustness_only calendar")
        if not np.array_equal(src["site_ids"].astype(str), station_ids):
            raise ValueError("Later-window roster differs from the frozen training order")
        for key, expected in identity.items():
            if key in src and src[key].item() != expected:
                raise ValueError(f"Later-window {key} mismatch")
        y, mask = src["Y_eval_raw"], src["mask_eval"]
        if (y.shape != (len(dates), len(station_ids)) or mask.dtype != bool
                or not np.array_equal(mask, np.isfinite(y)) or np.isinf(y).any()):
            raise ValueError("Invalid later-window matrix or observation mask")
        if identity["quantity"] in ("vehicle_count", "total_flow") and (y < 0).any():
            raise ValueError("Negative traffic count")
        return y.astype(float, copy=False)


def run(dev_root, panel, registry_entry_id, eval_npz, out_dir):
    entry = robustness_entry(registry_entry_id)
    if panel not in PANELS[entry["provider"]]:
        raise ValueError("Stage 3A panel outside the authorized robustness_only cohort")
    train = custody.load_train(Path(dev_root), panel, entry)
    family = panel.split("_", 1)[0]
    if family in ("tamu", "simbench"):
        variable = ("voltage_vm_pu" if family == "simbench" else
                    "load_mw" if panel == "tamu_load_N1125" else "voltage_pu")
        quantity = f"{family}_{variable}"
        unit = entry["unit"][quantity]
    else:
        variable = quantity = entry["quantity"]
        unit = entry["unit"]
    if train.metadata["variable"] != variable or unit != train.unit:
        raise ValueError("Training product or unit differs from the robustness_only registry")
    identity = dict(panel_id=panel, registry_entry_id=registry_entry_id, quantity=quantity, unit=train.unit)
    dates, blocks, calendar = _calendar(entry, family)
    state = custody.fit_panel(train, panel)
    del train
    for key in ("laplacian", "placement"):
        del state[key]
    y = _read_eval(eval_npz, dates, state["station_ids"], identity)
    # Preserve a seven-day denominator for PeMS without reading the excluded hours.
    if excluded := calendar["excluded_utc_boundary_slots"]:
        y = np.pad(y, ((0, excluded), (0, 0)), constant_values=np.nan)
    scores = custody.evaluate_panel(state, y, blocks)
    result = dict(scores, **identity, calendar=calendar, dev_model_provenance=entry["dev_model_provenance"],
                  evidence_tier="robustness_only_legacy_v1_overlap", strict_confirmation_eligible=False,
                  registry_exposure_role=ROLE)
    payload = _canonical_json(result)
    output = Path(out_dir) / f"robustness_{panel}_{registry_entry_id}.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    for path, data in ((output, payload), (output.with_suffix(".sha256"), (sha256(payload).hexdigest()+"\n").encode())):
        pending = path.with_suffix(path.suffix + ".tmp")
        pending.write_bytes(data)
        pending.replace(path)
    return output


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--registry-entry-id", required=True)
    parser.add_argument("--panel", required=True)
    for name in ("dev-root", "eval-npz", "out-dir"):
        parser.add_argument("--" + name, type=Path, required=True)
    return run(**vars(parser.parse_args(argv)))


if __name__ == "__main__":
    print(main())
