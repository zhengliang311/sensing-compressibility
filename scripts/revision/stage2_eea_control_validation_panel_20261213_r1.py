"""EEA deterministic validation adapters; no file I/O, fit, prediction or scoring."""
from copy import copy
from types import SimpleNamespace

import numpy as np
import scipy.sparse as sp


ORDERS = ("physical_degree","spatial_coverage","physical_only_QR")
BUDGETS = (3,7,15,22,29,44,52,73,77,102,103,129)
PATTERN_LIMIT = 4096


def bind_panel(loaded, joined, orders, graph_ids, laplacian):
    """Bind after join acceptance and check_counts(joined, owners).

    Supply the untouched service.load_case('eea_l0') object, daily.bind_orders
    output, and the t7273 graph with its original declaration checked. The
    returned cells use the original evaluate(budget, loaded, context, lam, ...)
    interface. A blocked cell has no prediction inputs.
    """
    b = loaded.binding
    ids,primary,sentinels = b.physical_ids,b.complete_ranking,b.sentinel_rows
    if (b.case!="eea_l0" or b.inverse_transform!="identity" or ids.shape!=(146,)
            or len(np.unique(ids))!=146 or not np.array_equal(graph_ids,ids)
            or not sp.isspmatrix_csr(laplacian) or laplacian.shape!=(146,146)
            or laplacian.dtype!=np.float64 or not np.isfinite(laplacian.data).all()
            or not np.array_equal(np.sort(primary),np.arange(146))
            or sentinels.shape!=(15,) or not np.array_equal(np.sort(primary[131:]),sentinels)
            or orders["multilayer_informed_primary"]!=primary[:131].tolist()
            or joined["physical_ids"]!=ids.tolist() or joined["fixed_sentinel_rows"]!=sentinels.tolist()):
        raise ValueError("training, service, graph or fixed physical axis differs")
    fits = joined["parameters"]
    if (joined["state"]!="EEA_DETERMINISTIC_TRAINING_PARAMETERS_JOINED_ONLY"
            or joined["case"]!=b.case or joined["validation_or_future_read"] is not False
            or [(r["order_name"],r["budget"]) for r in fits]!=[(a,k) for a in ORDERS for k in BUDGETS]
            or len({r["task_id"] for r in fits})!=36):
        raise ValueError("expected the joined 36 distinct training coordinates")
    mask = loaded.mask
    ticks = np.arange(1640995200000000,1672531200000000,3600000000,dtype=np.int64)
    if (mask.shape!=(8760,146) or mask.dtype!=np.bool_ or loaded.timestamps.dtype!=np.int64
            or not np.array_equal(loaded.timestamps,ticks)):
        raise ValueError("expected original 2022 UTC hourly availability")
    counts = np.column_stack([x.reshape(365,24,-1).sum(axis=(1,2),dtype=np.int64)
                              for x in (mask,mask[:,sentinels])])
    if tuple(counts.sum(axis=0))!=(1259446,129892):
        raise ValueError("raw-valid denominators differ from accepted EEA views")
    counts.setflags(write=False)
    cells = {}
    for arm in ORDERS:
        candidates = orders[arm]
        if (joined["candidate_rows"][arm]!=candidates or sorted(candidates)!=sorted(primary[:131].tolist())):
            raise ValueError("control training and validation candidate orders differ")
        # The service slices observed values on the binding; the solver places
        # those values on the graph using the context. Their prefixes must agree.
        ranking = np.concatenate((np.asarray(candidates,dtype=np.int64),primary[131:]))
        ranking.setflags(write=False)
        service = copy(loaded)
        service.binding = copy(b)
        service.binding.complete_ranking = ranking
        context = SimpleNamespace(node_ids=ids,complete_ranking=ranking,laplacian=laplacian,
                                  training_scale_transformed=b.training_scale_transformed,
                                  training_center_transformed=b.training_center_transformed,
                                  inverse_transform=b.inverse_transform)
        for fit in (r for r in fits if r["order_name"]==arm):
            k = fit["budget"]
            observed = mask[:,ranking[:k]]
            # Same whole-window packed masks as core._availability_groups,
            # retaining the empty pattern and preserving over-limit cells.
            groups = len(np.unique(np.packbits(observed,axis=1,bitorder="little"),axis=0))
            eligible = groups<=PATTERN_LIMIT
            cells[arm,k] = SimpleNamespace(order_name=arm,budget=k,calibration_task=fit["task_id"],
                lam=fit["selected_lambda"],selected_rows=ranking[:k],daily_valid_count=counts,
                availability_pattern_count=groups,empty_availability_observation_count=int((~observed.any(axis=1)).sum()),
                eligible=eligible,unavailable_reason=None if eligible else "annual_availability_pattern_limit",
                loaded=service if eligible else None,context=context if eligible else None)
    return cells
