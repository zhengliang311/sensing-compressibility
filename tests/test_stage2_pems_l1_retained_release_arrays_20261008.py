"""New retained-release contracts using only tiny synthetic in-memory arrays."""

from dataclasses import replace

import numpy as np
import pytest

from scripts.revision import stage2_pems_l1_retained_release_arrays_20261008 as release


def case():
    nodes = 1000 + 3 * np.arange(935, dtype=np.int64)
    ranking = np.array([934, 1] + [i for i in range(935) if i not in (934, 1)], dtype=np.int64)
    ticks = np.array([101, 111], dtype=np.int64)
    coordinates = release.FrozenReleaseCoordinates(nodes, ranking, 2, ranking[:2].copy(), ticks)
    raw = np.full((2, 935), np.nan, dtype=np.float64)
    mask = np.zeros((2, 935), dtype=np.bool_)
    raw[:, [934, 1]] = [[5.0, np.nan], [0.0, 8.0]]
    mask[:, [934, 1]] = [[True, False], [True, True]]
    partition = release.FullFuturePartition(nodes.copy(), ticks.copy(), raw, mask)
    return coordinates, partition


@pytest.fixture
def compute(monkeypatch):
    events = []
    monkeypatch.setattr(release.retained, "assert_compute_context", lambda: events.append("guard") or "node004")
    monkeypatch.setattr(release, "_load_numpy", lambda: events.append("numpy") or np)
    return events


def test_fixed_prefix_order_and_missingness(compute):
    coordinates, partition = case()
    result = release.extract_retained_arrays(coordinates, partition)
    assert compute == ["guard", "numpy"]
    assert result.k == 2
    np.testing.assert_array_equal(result.selected_node_indices, [934, 1])
    np.testing.assert_array_equal(result.timestamps_us, [101, 111])
    np.testing.assert_array_equal(result.selected_flow, [[5.0, np.nan], [0.0, 8.0]])
    np.testing.assert_array_equal(result.selected_observation_mask, [[True, False], [True, True]])


def test_unselected_realizations_do_not_affect_output(compute):
    coordinates, partition = case()
    first = release.extract_retained_arrays(coordinates, partition)
    changed_raw = partition.target_flow.copy()
    changed_mask = partition.observation_mask.copy()
    unselected = np.setdiff1d(np.arange(935), coordinates.selected_node_indices)
    changed_raw[:, unselected] = np.inf
    changed_mask[:, unselected] = True
    second = release.extract_retained_arrays(coordinates, replace(partition, target_flow=changed_raw, observation_mask=changed_mask))
    np.testing.assert_array_equal(first.selected_flow, second.selected_flow)
    np.testing.assert_array_equal(first.selected_observation_mask, second.selected_observation_mask)


def test_value_checks_and_array_copies_only_touch_retained_flow(compute, monkeypatch):
    coordinates, partition = case()
    original_isfinite, original_isnan, original_array = np.isfinite, np.isnan, np.array
    inspected = []

    def finite(values):
        inspected.append(("finite", values.shape))
        assert values.shape == (2, 2)
        return original_isfinite(values)

    def isnan(values):
        inspected.append(("isnan", values.shape))
        assert values.shape == (2, 2)
        return original_isnan(values)

    def array(values, *args, **kwargs):
        assert values is not partition.target_flow and values is not partition.observation_mask
        return original_array(values, *args, **kwargs)

    monkeypatch.setattr(np, "isfinite", finite)
    monkeypatch.setattr(np, "isnan", isnan)
    monkeypatch.setattr(np, "array", array)
    release.extract_retained_arrays(coordinates, partition)
    assert inspected == [("finite", (2, 2)), ("isnan", (2, 2))]


def test_outputs_are_independent_contiguous_readonly_without_mutation(compute):
    coordinates, partition = case()
    before_raw, before_mask = partition.target_flow.copy(), partition.observation_mask.copy()
    result = release.extract_retained_arrays(coordinates, partition)
    pairs = (
        (result.selected_node_indices, coordinates.selected_node_indices),
        (result.timestamps_us, partition.timestamps_us),
        (result.selected_flow, partition.target_flow),
        (result.selected_observation_mask, partition.observation_mask),
    )
    for output, original in pairs:
        assert output.flags.c_contiguous and not output.flags.writeable
        assert not np.shares_memory(output, original)
        with pytest.raises(ValueError):
            output.flat[0] = 0
    np.testing.assert_array_equal(partition.target_flow, before_raw)
    np.testing.assert_array_equal(partition.observation_mask, before_mask)
    np.testing.assert_array_equal(coordinates.selected_node_indices, [934, 1])
    np.testing.assert_array_equal(coordinates.expected_timestamps_us, [101, 111])


def test_guard_denial_precedes_numpy_and_any_input_inspection(monkeypatch):
    def denied():
        raise RuntimeError("outside Slurm allocation")

    def forbidden():
        raise AssertionError("NumPy loaded before guard")

    monkeypatch.setattr(release.retained, "assert_compute_context", denied)
    monkeypatch.setattr(release, "_load_numpy", forbidden)
    with pytest.raises(RuntimeError, match="outside Slurm"):
        release.extract_retained_arrays(object(), object())


@pytest.mark.parametrize("fault", [
    "node_dtype", "duplicate_nodes", "wrong_source_order", "node_axis", "ranking_dtype",
    "ranking_not_permutation", "prefix_order", "prefix_dtype", "k_bool", "ticks_dtype",
    "ticks_mismatch", "empty_time", "flow_dtype", "flow_axis", "mask_dtype", "mask_axis",
])
def test_wrong_metadata_or_array_axes_hold_before_retained_value_access(compute, monkeypatch, fault):
    coordinates, partition = case()
    if fault == "node_dtype":
        coordinates = replace(coordinates, node_ids=coordinates.node_ids.astype(np.int32))
    elif fault == "duplicate_nodes":
        nodes = coordinates.node_ids.copy()
        nodes[1] = nodes[0]
        coordinates = replace(coordinates, node_ids=nodes)
        partition = replace(partition, node_ids=nodes.copy())
    elif fault == "wrong_source_order":
        partition = replace(partition, node_ids=partition.node_ids[::-1].copy())
    elif fault == "node_axis":
        partition = replace(partition, node_ids=partition.node_ids[:-1])
    elif fault == "ranking_dtype":
        coordinates = replace(coordinates, complete_ranking=coordinates.complete_ranking.astype(np.int32))
    elif fault == "ranking_not_permutation":
        ranking = coordinates.complete_ranking.copy()
        ranking[-1] = ranking[-2]
        coordinates = replace(coordinates, complete_ranking=ranking)
    elif fault == "prefix_order":
        coordinates = replace(coordinates, selected_node_indices=coordinates.selected_node_indices[::-1].copy())
    elif fault == "prefix_dtype":
        coordinates = replace(coordinates, selected_node_indices=coordinates.selected_node_indices.astype(np.int32))
    elif fault == "k_bool":
        coordinates = replace(coordinates, k=True)
    elif fault == "ticks_dtype":
        partition = replace(partition, timestamps_us=partition.timestamps_us.astype(np.float64))
    elif fault == "ticks_mismatch":
        partition = replace(partition, timestamps_us=partition.timestamps_us + 1)
    elif fault == "empty_time":
        coordinates = replace(coordinates, expected_timestamps_us=np.empty(0, dtype=np.int64))
        partition = replace(partition, timestamps_us=np.empty(0, dtype=np.int64))
    elif fault == "flow_dtype":
        partition = replace(partition, target_flow=partition.target_flow.astype(np.float32))
    elif fault == "flow_axis":
        partition = replace(partition, target_flow=partition.target_flow[:, :-1])
    elif fault == "mask_dtype":
        partition = replace(partition, observation_mask=partition.observation_mask.astype(np.int64))
    elif fault == "mask_axis":
        partition = replace(partition, observation_mask=partition.observation_mask[:1])
    monkeypatch.setattr(np, "isfinite", lambda *_: pytest.fail("metadata failure read retained values"))
    with pytest.raises(release.RetainedReleaseError):
        release.extract_retained_arrays(coordinates, partition)


@pytest.mark.parametrize("fault", ["observed_negative", "observed_nonfinite", "absent_not_nan"])
def test_malformed_retained_observations_hold(compute, fault):
    coordinates, partition = case()
    raw = partition.target_flow.copy()
    if fault == "observed_negative":
        raw[0, 934] = -1.0
    elif fault == "observed_nonfinite":
        raw[0, 934] = np.inf
    else:
        raw[0, 1] = 2.0
    with pytest.raises(release.RetainedReleaseError, match="present retained flow"):
        release.extract_retained_arrays(coordinates, replace(partition, target_flow=raw))


def test_constructors_hold_references_without_inspection():
    value = object()
    coordinates = release.FrozenReleaseCoordinates(value, value, value, value, value)
    partition = release.FullFuturePartition(value, value, value, value)
    assert coordinates.node_ids is value and coordinates.expected_timestamps_us is value
    assert partition.target_flow is value and partition.observation_mask is value
