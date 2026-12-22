"""Pure training-only SimBench L0 controls. The published primary order stays fixed."""
from pathlib import PurePosixPath

import numpy as np


ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
BOUNDARY = 'stage2_simbench_power_l0_boundary_v1'
PARTITION = 'stage2_simbench_l0_random_sentinel_ids_20261112_r1'
CASE = 'simbench_l0'
N, K, CAPACITY, SENTINELS = 1942, 81, 1747, 195
BUDGETS = (39, 41, 61, 81, 97, 101, 122, 162, 194, 243, 291, 324, 388, 583, 971, 1359)
SIZES = dict(candidate_row_positions=CAPACITY, candidate_physical_ids=CAPACITY,
             fixed_sentinel_row_positions=SENTINELS, fixed_sentinel_physical_ids=SENTINELS,
             constrained_ranking_rows=N, constrained_ranked_physical_ids=N)
HOLD_QR = ('HOLD_K_CUTS_COMPLETE_EIGENSPACE', 'HOLD_CANDIDATE_BASIS_RANK')


def source_inputs():
    """Existing training-only paths. No voltages, score files or cached network pickle."""
    training = ROOT / 'data' / BOUNDARY / 'training_graph_input'
    partition = ROOT / 'data' / PARTITION / CASE
    snapshots = ROOT / 'code_snapshots'
    eu = 'stage2_eea_webtris_training_placement_ids_20261115_r1'
    epa = 'stage2_epa_training_placement_ids_20261114_r1'
    files = dict(training=training/'manifest.json', bus_ids=training/'bus_ids.npy',
                 weights=training/'physical_topology.npz', partition=partition/'complete.json',
                 europe_source=snapshots/eu/(eu+'.py'), epa_source=snapshots/epa/(epa+'.py'),
                 rank_source=snapshots/'stage1b_full_training_complete_ranking_20261020_r1'/
                             'stage2_stage1_guided_complete_ranking.py')
    files.update({name: partition/(name+'.npy') for name in SIZES})
    return {key: dict(path=path.as_posix(), max_bytes=8*1024**2 if key == 'weights' else 65536)
            for key, path in files.items()}


def bind(training, partition, arrays, weights):
    meta = training['physical_topology']
    ids = arrays['bus_ids']
    if (training['schema'] != BOUNDARY+'_training_graph_input'
            or training['scale_id'] != 'simbench_power_L0' or training['retained_bus_count'] != N
            or training['preprocessing']['source_signal'] != 'bus_voltage_magnitude_pu'
            or training['preprocessing']['fit_partition'] != 'training_only'
            or training['split']['training']['half_open_rows'] != [0, 21082]
            or training['artifacts']['bus_ids.npy']['shape'] != [N]
            or training['artifacts']['bus_ids.npy']['dtype'] != '<i8'
            or ids.shape != (N,) or ids.dtype != np.int64 or np.any(np.diff(ids) <= 0)):
        raise ValueError('original all-training bus axis differs')
    if (meta['path'] != 'training_graph_input/physical_topology.npz'
            or meta['shape'] != [N, N] or meta['nnz'] != 17402
            or weights.shape != (N, N) or weights.dtype != np.float64
            or np.count_nonzero(weights) != meta['nnz'] or not np.isfinite(weights).all()
            or np.any(weights < 0.) or np.any(weights.diagonal() != 0.)
            or np.max(np.abs(weights - weights.T)) > 1e-12):
        raise ValueError('training affinity differs')
    p = partition['summary']
    if ((partition['schema'], partition['scheduler_task_id'], partition['node'], partition['case'],
         partition['state']) != (PARTITION, 't30949', 'node003', CASE,
                                'ADOPTED_SIMBENCH_RANDOM_SENTINEL_TRAINING_IDS_PUBLISHED_ONLY')
            or partition['validation_or_future_read'] is not False
            or (p['N'], p['K_op'], p['sentinel_count'], p['candidate_capacity']) != (N, K, SENTINELS, CAPACITY)
            or p['budgets'] != list(BUDGETS) or p['baseline_extra_mandatory_physical_ids'] != []
            or p['seed_sequence'] != [20261112, 104, 0] or p['draws'] != 1
            or p['candidate_relative_order_preserved'] is not True):
        raise ValueError('t30949 fixed population or budget differs')
    for name, size in SIZES.items():
        if (partition['artifacts'][name+'.npy'] != dict(shape=[size], dtype='int64')
                or arrays[name].shape != (size,) or arrays[name].dtype != np.int64):
            raise ValueError('t30949 identity array declaration differs: '+name)
    order = arrays['constrained_ranking_rows']
    candidates, sentinels = arrays['candidate_row_positions'], arrays['fixed_sentinel_row_positions']
    if (not np.array_equal(np.sort(order), np.arange(N))
            or not np.array_equal(order[:CAPACITY], candidates)
            or not np.array_equal(np.sort(order[CAPACITY:]), sentinels)
            or not np.array_equal(ids[order], arrays['constrained_ranked_physical_ids'])
            or not np.array_equal(ids[candidates], arrays['candidate_physical_ids'])
            or not np.array_equal(ids[sentinels], arrays['fixed_sentinel_physical_ids'])
            or sentinels.tolist() != p['fixed_sentinel_row_positions']
            or ids[sentinels].tolist() != p['fixed_sentinel_physical_ids']):
        raise ValueError('fixed bus IDs or constrained primary order differ')
    return candidates


def make_orders(training, partition, arrays, weights, europe, epa, core):
    """Use installed europe.complete_physical_order and (epa, core) = europe.modules().

    The sparse affinity is supplied as a dense matrix, not a path metric.
    Each prefix of an available order is taken at the same original 16 budgets.
    """
    candidates = bind(training, partition, arrays, weights)
    ascending = np.sort(candidates)
    degree = np.count_nonzero(weights > 0., axis=1)  # full graph, including fixed test buses
    orders = dict(multilayer_informed_primary=candidates.tolist(),
                  physical_degree=ascending[np.lexsort((ascending, -degree[ascending]))].tolist())
    held = dict(electrical_coverage='ORIGINAL_LINES_TRANSFORMERS_AND_MAPPING_UNBOUND',
                uniform_random='PLACEMENT_SEED_RULE_NOT_BOUND')
    physical, status, values, basis = europe.complete_physical_order(weights, candidates, K, epa, core, np)
    if status['fixed_K'] != K:
        raise ValueError('physical comparator changed K')
    if physical is None:
        if status['state'] not in HOLD_QR:
            raise ValueError('unresolved physical order without original reason')
        held['physical_only_QR'] = status['state']
    else:
        if (status['state'] != 'FIXED_K_PHYSICAL_ORDER_CREATED' or K not in status['complete_block_ends']
                or physical.dtype != np.int64 or not np.array_equal(np.sort(physical), ascending)):
            raise ValueError('physical comparator changed the population or block')
        orders['physical_only_QR'] = physical.tolist()
    return orders, status, held, values, basis
