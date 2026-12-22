"""Input joins for the two deployed power prefixes; no signal, errors or prediction arrays."""
import os
import socket

TEXAS, GERMANY = "tamu_load_l0", "simbench_l0"
TASKS = {TEXAS: ("t30932", "t30946"), GERMANY: ("t30949", "t30954")}
SERVICES = {TEXAS: "stage2_three_mature_retained_service_20261112_r1",
            GERMANY: "stage2_simbench_l0_retained_service_20261114_r1"}
SAMPLING = "stage1b_four_saved_sampling_stability_20261103_r1"
GRAPH = "stage1b_tamu_load_training_graph_20261018_r1"


def source_inputs(case, sampling, service):
    """Metadata and physical axes only, plus the original basis and rank sources."""
    if (case not in TASKS or service.NAME != SERVICES[case] or sampling.NAME != SAMPLING
            or service.ROOT != sampling.ROOT or (sampling.SEED_MIN,sampling.RCOND_MIN) != (1e-12,1e-10)):
        raise ValueError("different service or sampling source")
    src = service.source_inputs(case)
    result = {r:src[r] for r in ("sentinel_complete","sentinel_rows","sentinel_ids")}
    result["deployed"] = src["ranking"]
    result["service_complete"] = dict(path=service.specification(case)["complete"],max_bytes=32768)
    if case == GERMANY:
        result.update(sampling.source_inputs(case), service_ids=src["physical_ids"],
                      training_manifest=src["training_manifest"],
                      static_complete=dict(path=str(sampling.OUTPUT/case/"complete.json"),max_bytes=32768))
    else:
        graph = service.ROOT/"data"/(GRAPH+"__full_training")
        ranking = service.ROOT/"data"/(sampling.RANK_NAME+"__tamu_load")
        result.update(service_ids=src["validation_ids"],input_complete=src["input_complete"],
                      graph_complete=dict(path=str(graph/"complete.json"),max_bytes=32768),
                      ranking_complete=dict(path=str(ranking/"complete.json"),max_bytes=32768))
        for role,root,name in (("physical_ids",graph,"node_ids.npy"), ("basis",graph,"node_basis.npy"),
                               ("ranking",ranking,"ranking.npy"), ("ranked_ids",ranking,"ranked_node_ids.npy")):
            matrix = role=="basis"
            result[role] = dict(path=str(root/name),filename=name,shape=[1125,1125] if matrix else [1125],
                                dtype="float64" if matrix else "int64",max_bytes=8*1125*(1125 if matrix else 1)+512)
    return result


def deployment(case, service, partition, report):
    """Bind the service window and fixed partition. Profile independently checks all three view counts."""
    spec = service.specification(case)
    fixed,curve = TASKS[case]
    expected = dict(schema=service.NAME,state=service.STATE,case=case,scheduler_task_id=curve,
                    partition_task=fixed,expected_budgets=spec["budgets"],validation_rows=spec["rows"],
                    same_information_reference=True,training_or_ID_redraw=False,raw_valid_truth_only=True,future_read=False)
    for key in ("N","unit","placement","method","time_basis","candidate_capacity","sentinel_count","fit_task","output"):
        expected[key] = spec[key]
    if case == TEXAS:
        expected.update(validation_interval=[spec["start"],spec["stop"]],original_above_capacity_requests=5)
        required = ("ADOPTED_RANDOM_SENTINEL_TRAINING_IDS_PUBLISHED_ONLY","three_cases")
        p, = [row for row in partition["results"] if row["case"] == case]
        if (p["ranking_task"]!="t11470" or p["original_above_capacity_requests"]!=5
                or partition["future_read"] is not False):
            raise ValueError("wrong Texas ranking or capacity")
        count,grid,artifacts = p["fixed_sentinel_count"],p["original_budgets"],p["artifacts"]
    else:
        expected.update(validation_first_timestamp_us=spec["first_timestamp_us"],
                        validation_last_timestamp_us=spec["last_timestamp_us"],sampling_seconds=spec["sampling_seconds"],
                        all_finite_mask_from_original_boundary_semantics=True,raw_missingness_file_invented=False)
        required = ("ADOPTED_SIMBENCH_RANDOM_SENTINEL_TRAINING_IDS_PUBLISHED_ONLY",case)
        p = partition["summary"]
        if partition["validation_or_future_read"] is not False:
            raise ValueError("wrong SimBench partition scope")
        count,grid,artifacts = p["sentinel_count"],p["budgets"],partition["artifacts"]
    if ((partition["schema"],partition["scheduler_task_id"],partition["state"],partition["case"])
            != (service.IDS_NAME,fixed,*required)
            or (p["case"],p["N"],p["K_op"],count,p["candidate_capacity"],grid)
            != (case,spec["N"],spec["K_op"],spec["sentinel_count"],spec["candidate_capacity"],spec["budgets"])
            or p["baseline_extra_mandatory_physical_ids"]!=[] or p["candidate_relative_order_preserved"] is not True
            or any(report[k]!=v for k,v in expected.items()) or [r["budget"] for r in report["results"]]!=grid):
        raise ValueError("different service, original budget grid or fixed partition")
    return p,artifacts


def texas_point(sources, sampling, graph, rank):
    seed,summary = rank["summary"],graph["summary"]
    if ((graph["schema"],graph["scheduler_task_id"],graph["view"],graph["scale_id"],graph["state"])
            != (GRAPH,"t10578","full_training","tamu_load_N1125","TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY")
            or (summary["physical_node_count"],summary["K_op"],summary["complete_spectrum"],summary["resolved"])
            != (1125,951,True,True) or graph["validation_or_future_read"] is not False
            or (rank["schema"],rank["scheduler_task_id"],rank["state"],rank["case"],rank["view"])
            != (sampling.RANK_NAME,"t11470","FULL_TRAINING_COMPLETE_ROW_RANKING_PUBLISHED_ONLY","tamu_load","full_training")
            or rank["original_graph_task"]!="t10578" or rank["original_graph_complete"]!=sources["graph_complete"]["path"]
            or rank["inputs"]["accepted_full_basis"]!=sources["basis"]["path"]
            or rank["inputs"]["original_node_axis"]!=sources["physical_ids"]["path"]
            or rank["inputs"]["basis_columns"]!=[0,951] or rank["held_or_future_read"] is not False
            or (seed["N"],seed["K_op"],seed["full_column_rank_at_K_op"],seed["complete_permutation"])
            != (1125,951,True,True) or seed["mandatory_nodes"] or seed["reserved_nodes"]):
        raise ValueError("different original Texas graph, basis or ranking")
    return {951:sampling.point_from_singular_values(951,951,seed["minimum_singular_value_at_K_op"],
                seed["maximum_singular_value_at_K_op"],"original_accepted_K_prefix_scalar_reused_no_SVD")}


def simbench_points(sampling, static, seed, grid):
    points = static["sampling_points"]
    if ((static["schema"],static["scheduler_task_id"],static["state"]) !=
            (SAMPLING,"t28572","SAVED_TRAINING_PREFIX_SAMPLING_DIAGNOSTICS_PUBLISHED_ONLY")
            or static["target"]!=sampling.specification(GERMANY)
            or static["original_sources"]!=sampling.source_inputs(GERMANY)
            or static["available_integer_budgets"]!=grid or [p["sensor_count"] for p in points]!=grid
            or any(p["K"]!=81 for p in points) or static["reused_original_K_prefix_scalars"]!=seed):
        raise ValueError("different original SimBench static points")
    return {p["sensor_count"]:p for p in points}


def load_case(case, sampling, service, *, np):
    """Return kwargs for profile(**data, np=np), using the original installed case modules."""
    if socket.gethostname().split(".",1)[0] not in service.NODES or (os.getuid(),os.getgid())!=(1004,1008):
        raise RuntimeError("deployed power inputs require the original compute account and node")
    src = source_inputs(case,sampling,service)
    read = lambda role: service._json(src,role)
    array = lambda role,meta: service._array(src,role,meta["artifacts"])
    report = read("service_complete")
    fixed,artifacts = deployment(case,service,read("sentinel_complete"),report)
    deployed,rows,fixed_ids = (service._array(src,role,artifacts) for role in ("deployed","sentinel_rows","sentinel_ids"))
    if rows.tolist()!=fixed["fixed_sentinel_row_positions"] or fixed_ids.tolist()!=fixed["fixed_sentinel_physical_ids"]:
        raise ValueError("different original fixed test buses")
    if case == TEXAS:
        inp,graph,rank = (read(role) for role in ("input_complete","graph_complete","ranking_complete"))
        spec = service.specification(case)
        if ((inp["schema"],inp["scheduler_task_id"],inp["case"],inp["state"],inp["raw_observed_count"])
                != (spec["input_name"],"t28706",case,spec["input_state"],1125*2208)
                or inp["future_numeric_values_read"] is not False):
            raise ValueError("different Texas validation axis or raw observation count")
        points = texas_point(src,sampling,graph,rank)
        ids,service_ids = array("physical_ids",graph),array("service_ids",inp)
        basis,original = array("basis",graph)[:,:951],array("ranking",rank)
        if not np.array_equal(array("ranked_ids",rank),ids[original]):
            raise ValueError("different ranked Texas physical IDs")
    else:
        train = read("training_manifest")
        if (train["schema"],train["manifest_sha256"])!=(service.BOUNDARY_NAME+"_training_graph_input",service.TRAINING_ID):
            raise ValueError("different SimBench service axis")
        service_ids = array("service_ids",train)
        for role in ("guidance_manifest","guidance_arrays","ranking"):
            service._path(src,role)
        # Original reader validates the four declared members and permutation but does not return bus IDs.
        basis,original,seed = sampling.read_inputs(case,np)
        with np.load(src["guidance_arrays"]["path"],allow_pickle=False) as archive:
            ids = archive["bus_ids"]
        points = simbench_points(sampling,read("static_complete"),seed,report["expected_budgets"])
    return dict(case=case,basis=basis,ids=ids,service_ids=service_ids,original=original,deployed=deployed,
                sentinels=rows,sentinel_ids=fixed_ids,service=report,points=points,sampling=sampling)
