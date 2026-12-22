"""Join the deployed German and M25 prefixes to their original validation masks.

No submission, publication or recomputation of graphs, rankings or service scores.
The calling worker supplies the original mask-study and service modules.
"""
TASKS = {"eea_l0": ("t28938", "t30944", 1850),
         "webtris_l0": ("t28939", "t30945", 559)}


def source_inputs(case, study, service):
    if case not in TASKS:
        raise ValueError("only the two observed-mask cases")
    sources = study.source_inputs(case)
    scores = service.source_inputs(case)
    for key, role in (("raw_mask", "mask"), ("validation_ids", "validation_ids"),
                      ("timestamps", "timestamps"), ("input_complete", "input_complete")):
        if sources[key]["path"] != scores[role]["path"]:
            raise ValueError("different time or site axis sources")
    for role in ("sentinel_complete", "sentinel_rows", "sentinel_ids"):
        sources[role] = scores[role]
    sources["deployed"] = scores["ranking"]
    sources["study_complete"] = dict(path=str(study.OUTPUT / case / "complete.json"), max_bytes=32768)
    sources["service_complete"] = dict(path=str(service.OUTPUT / case / "complete.json"), max_bytes=65536)
    sources["patterns"] = dict(path=str(study.OUTPUT / case / "patterns.json"), max_bytes=32 * 1024**2)
    return sources


def match(case, study, service, previous, partition, result, detail):
    old_task, new_task, n_patterns = TASKS[case]
    spec = service.specification(case)
    grid = spec["budgets"]
    if (previous["schema"] != study.NAME or previous["case"] != case
            or previous["state"] != "FIXED_ACTUAL_MASK_SAMPLING_STABILITY_ONLY"
            or previous["scheduler_task_id"] != old_task or previous["target"] != study.specification(case)
            or previous["available_original_budgets"] != grid
            or previous["server_only_pattern_details"] != "patterns.json"
            or previous["unique_count_sufficient_patterns"] != n_patterns
            or detail["case"] != case or detail["schema"] != study.NAME
            or len(detail["patterns"]) != n_patterns):
        raise ValueError("unmatched previous sampling evidence")
    if (partition["schema"], partition["scheduler_task_id"], partition["state"]) != (
            service.IDS_NAME, "t30932", "ADOPTED_RANDOM_SENTINEL_TRAINING_IDS_PUBLISHED_ONLY"):
        raise ValueError("unmatched sentinel partition")
    selected = [p for p in partition["results"] if p["case"] == case]
    if len(selected) != 1:
        raise ValueError("missing or duplicate partition")
    selected = selected[0]
    if (selected["original_budgets"] != grid or selected["baseline_extra_mandatory_physical_ids"] != []
            or selected["N"] != spec["N"] or selected["fixed_sentinel_count"] != spec["sentinel_count"]
            or selected["candidate_capacity"] != spec["candidate_capacity"]):
        raise ValueError("different fixed candidates")
    expected = dict(case=case, schema=service.NAME, state=service.STATE, scheduler_task_id=new_task,
                    partition_task="t30932", method="sample_lmmse", fit_task=spec["fit_task"],
                    placement="accepted_stage1_ranking_excluding_fixed_sentinels",
                    expected_budgets=grid, validation_interval=[spec["start"], spec["stop"]],
                    raw_valid_truth_only=True, future_read=False)
    for key in ("output", "N", "time_basis", "sentinel_count", "candidate_capacity", "unit"):
        expected[key] = spec[key]
    if (any(result[key] != value for key, value in expected.items())
            or result["validation_rows"] != spec["rows"] or [r["budget"] for r in result["results"]] != grid):
        raise ValueError("different service case, window, method or grid")
    return selected


def load_case(case, study, service, *, np):
    """Read the original training basis, ordering and observation mask on a compute node only."""
    service._compute_node()
    sources = source_inputs(case, study, service)
    previous, partition, result, detail = (service._json(sources, key) for key in
                                          ("study_complete", "sentinel_complete", "service_complete", "patterns"))
    selected = match(case, study, service, previous, partition, result, detail)
    input_math, sampling = study.load_math(case)
    if (sampling.SEED_MIN, sampling.RCOND_MIN) != (1e-12, 1e-10):
        raise ValueError("sampling thresholds differ")
    basis, original, mask, ticks, points, _ = study.read_inputs(case, input_math, sampling, np=np)
    # read_inputs verifies the validation physical IDs, original training axis and calendar.
    ids = np.load(sources["validation_ids"]["path"], mmap_mode="r", allow_pickle=False)
    order, sentinels, sentinel_ids = (service._array(sources, role, selected["artifacts"])
                                       for role in ("deployed", "sentinel_rows", "sentinel_ids"))
    if (sentinels.tolist() != selected["fixed_sentinel_row_positions"]
            or sentinel_ids.tolist() != selected["fixed_sentinel_physical_ids"]
            or not np.array_equal(ids[sentinels], sentinel_ids)
            or len(ticks) != result["validation_rows"]):
        raise ValueError("fixed physical IDs or validation axis differ")
    return dict(basis=basis, original=original, deployed=order, sentinels=sentinels, mask=mask,
                service_rows=result["results"], points=points, patterns=detail["patterns"], sampling=sampling)
