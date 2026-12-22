"""Training-prefix ownership for the deterministic TAMU placement comparison.

The caller supplies separately accepted task identities, original installed
modules and ID-only inputs. This binds the plan, not the actual validation
arrays or fitted values; those joins remain with service.load_case at scoring.
"""
CASE = "tamu_load_l0"
SERVICE = "stage2_three_mature_retained_service_20261112_r1"
PLACEMENT = "stage2_tamu_load_placement_worker_20261213_r1"
PRIMARY, DEGREE, COVERAGE, QR = ("multilayer_informed_primary", "physical_degree",
                                 "electrical_coverage", "physical_only_QR")
BUDGETS = [23, 56, 113, 169, 225, 338, 476, 563, 713, 788, 951]
VIEWS = ["all_network", "fixed_sentinel"]


def _shared_design(service, primary):
    """One fixed fit, retained input, calendar and comparison definition for all rows."""
    spec = service.specification(CASE)
    design = dict(case=CASE, method="sample_lmmse", N=1125, K_op=951, candidate_capacity=1012,
                  sentinel_count=113, budgets=BUDGETS, above_capacity_requests=5,
                  fit_task="t30922", boundary_task="t8507", train_rows=4368, input_task="t28706",
                  unit="MW", center="train_center_mw.npy", scale=None, inverse="identity",
                  model="validation_model_input_centered_mw.npy", truth="validation_load_mw.npy",
                  start="2016-07-01T00:00:00", stop="2016-10-01T00:00:00", step_minutes=60,
                  time_basis="source_unspecified_preserved_calendar_labels", rows=2208, observed_count=2484000)
    if (service.NAME != SERVICE or any(spec[k] != v for k, v in design.items())
            or spec["placement"] != "accepted_stage1_ranking_excluding_fixed_sentinels"):
        raise ValueError("different TAMU service, fit, parameter or retained-input design")
    expected = dict(schema=SERVICE, state="THREE_MATURE_FIXED_RANKING_VALIDATION_SERVICE_PUBLISHED_NOT_SELECTION",
                    case=CASE, scheduler_task_id="t30946", node="node001", fit_task=design["fit_task"],
                    partition_task="t30932", method=design["method"], placement=spec["placement"],
                    unit="MW", N=1125, expected_budgets=BUDGETS, original_above_capacity_requests=5,
                    candidate_capacity=1012, sentinel_count=113, validation_rows=2208,
                    validation_interval=[design["start"], design["stop"]], time_basis=design["time_basis"],
                    raw_valid_truth_only=True, same_information_reference=True, training_or_ID_redraw=False,
                    output=spec["output"], future_read=False)
    if (any(primary.get(k) != v for k, v in expected.items())
            or [r["budget"] for r in primary["results"]] != BUDGETS):
        raise ValueError("different t30946 primary or information set")
    return dict(design, partition_task="t30932", primary_task="t30946", primary_views=VIEWS,
                raw_valid_truth_only=True, same_information_reference=True)


def _axes(worker, partition, axes):
    if (partition["schema"], partition["state"], partition["scheduler_task_id"],
            partition["node"], partition["case"], partition["future_read"]) != (
            "stage2_three_mature_random_sentinel_ids_20261111_r1",
            "ADOPTED_RANDOM_SENTINEL_TRAINING_IDS_PUBLISHED_ONLY", "t30932", "node003", "three_cases", False):
        raise ValueError("different t30932 publication")
    p, = [item for item in partition["results"] if item["case"] == CASE]
    if (p["N"], p["K_op"], p["ranking_task"], p["candidate_capacity"], p["fixed_sentinel_count"],
            p["original_budgets"], p["original_above_capacity_requests"], p["baseline_extra_mandatory_physical_ids"]) != (
            1125, 951, "t11470", 1012, 113, BUDGETS, 5, []):
        raise ValueError("different TAMU fixed partition or budget grid")
    ids, candidates = worker.coverage.topology.bind_axis(p, axes)
    return ids.tolist(), candidates.tolist(), axes["fixed_sentinel_row_positions"].tolist()


def bind_owners(worker, service, complete, record, partition, axes, primary, *, task, node):
    """Return all nominal coordinates, including explicit unavailable QR rows.

    axes: t10578 node_ids and the six t30932 identity arrays, keyed as in
    worker.coverage.topology.bind_axis. primary: t30946 metadata (results
    require only the budget field). No loss values enter the ownership map.
    """
    design = _shared_design(service, primary)
    ids, candidates, fixed = _axes(worker, partition, axes)
    expected = worker.expected(task, node)
    if (worker.NAME != PLACEMENT or any(complete.get(k) != v for k, v in expected.items())
            or complete["budgets"] != BUDGETS or type(complete["physical_qr_available"]) is not bool):
        raise ValueError("different deterministic placement task or grid")
    worker.check_counts(complete)
    names = [PRIMARY, DEGREE, COVERAGE] + ([QR] if complete["physical_qr_available"] else [])
    orders = record["orders"]
    keys = ("schema", "case", "scheduler_task_id", "node", "graph_task", "partition_task",
            "coverage_task", "budgets", "physical_only_QR", "held", "validation_or_future_read")
    if (any(record[k] != complete[k] for k in keys) or record["primary_order_recomputed"] is not False
            or record["physical_node_ids"] != ids or record["candidate_rows"] != candidates
            or record["fixed_sentinel_rows"] != fixed or orders[PRIMARY] != candidates
            or complete["order_names"] != names or set(orders) != set(names)):
        raise ValueError("placement record, primary order, fixed IDs or QR availability differ")
    for order in orders.values():
        if any(type(r) is not int for r in order) or sorted(order) != sorted(candidates):
            raise ValueError("expected a complete permutation of eligible TAMU rows")
    endpoints = [dict(budget=k, last_row=orders[COVERAGE][k-1],
                      last_bus_id=ids[orders[COVERAGE][k-1]]) for k in BUDGETS]
    if endpoints != complete["electrical_prefixes"]:
        raise ValueError("different electrical coverage endpoints")

    ledger, aliases, new = [], {}, []
    for budget in BUDGETS:
        # Ownership never crosses a budget or this single common service design.
        owners = {}
        for name in (PRIMARY, DEGREE, COVERAGE, QR):
            key = f"{CASE}/{name}/k{budget}"
            row = dict(case=CASE, order_name=name, budget=budget, coordinate_key=key)
            if name not in orders:
                row.update(status="unavailable", reason=complete["held"][name], owner_key=None,
                           selected_rows=None, selected_physical_ids=None)
            else:
                selected = orders[name][:budget]
                buses = [ids[r] for r in selected]
                owner = owners.setdefault(tuple(sorted(buses)), key)
                row.update(selected_rows=selected, selected_physical_ids=buses, owner_key=owner)
                if name == PRIMARY:
                    row["status"] = "primary_reuse"
                elif owner != key:
                    row["status"] = "exact_set_alias"
                    aliases[key] = owner
                else:
                    row["status"] = "new_owner_required"
                    new.append(key)
            ledger.append(row)
    controls = (len(names)-1)*len(BUDGETS)
    return dict(design=design, placement_task=task, placement_node=node, ledger=ledger, aliases=aliases,
                new_owner_keys=new, held=dict(complete["held"]), available_control_coordinates=controls,
                paired_points_planned=controls*len(VIEWS))
