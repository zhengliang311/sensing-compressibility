"""Focused in-memory fixed-row preparation; no scientific input or remote calls."""

from copy import deepcopy
import json
from pathlib import Path

import pytest

from scripts.revision import prepare_stage1_v10k_remaining_children_binding_20261006 as prepare

ROOT=Path(__file__).resolve().parents[1]


@pytest.fixture
def inputs():
    return (json.loads((ROOT/prepare.CONFIG_REL).read_text(encoding="utf-8")),
        (ROOT/prepare.release_reader.BATCH_REL).read_bytes(),
        json.loads((ROOT/prepare.PILOT_RELEASE_REL).read_text(encoding="utf-8")))


def test_six_first_children_consume_real_settled_pilot_and_retain_csv_order(inputs):
    before=deepcopy(inputs)
    record=prepare.build_bindings(*inputs)
    assert record["ready_for_focused_integration"]==[9,11,13,15,17,19]
    assert record["ordered_sequences"]==list(range(9,21))
    assert record["state"]=="PREPARATION_ONLY" and record["snapshot_installed"] is False
    assert inputs==before
    expected=[(9,[1.0125,1.01875]),(11,[1.025,1.03125]),(13,[0.9,0.9125]),
              (15,[0.8,0.8125]),(17,[0.95,0.9625]),(19,[1.0,1.00625])]
    for sequence,interval in expected:
        target=prepare.target_binding(record,sequence)
        assert target["interval"]==interval
        assert target["state"]=="READY_FOR_FOCUSED_EXECUTION_INTEGRATION"
        assert target["dependency_sequence"] is target["dependency_prefix"] is None
        assert target["pilot_binding"]["original_release_target"]["sequence"]==2
        assert target["pilot_binding"]["accepted_pilot_relationships"]["sequence7_replacement"]["eigenpair_count"]==267
        assert target["scientific_execution_authorized"] is False


def test_even_rows_hold_actual_previous_child_and_shared_boundary_without_acceptance_schema(inputs):
    record=prepare.build_bindings(*inputs)
    for sequence in (10,12,14,16,18,20):
        target=prepare.target_binding(record,sequence)
        required=target["missing_dependency"]
        prior=prepare.target_binding(record,sequence-1)
        assert target["state"]=="HELD_FIRST_CHILD_ACCEPTANCE_AND_SHARED_BOUNDARY"
        assert required["original_prefix"]==prior["prefix"]
        assert required["interval"]==prior["interval"]
        assert required["shared_boundary"]==target["interval"][0]==prior["interval"][1]
        assert required["parent_prefix"]==target["parent_prefix"]==prior["parent_prefix"]
        assert required["acceptance_record"] is required["shared_boundary_record"] is None
        assert required["execution_binding_available"] is False
        assert "shared-boundary review confirms no truncated complete eigenspace block" in required["required_evidence"]
        assert len(required["historical_parent_diagnostics"])==2


@pytest.mark.parametrize("changed",["coordinate","order","role","dependency","settings","source"])
def test_wrong_frozen_target_or_settings_cannot_prepare(changed,inputs):
    config,batch,release=deepcopy(inputs)
    if changed=="coordinate": config["tasks"][0]["interval"]=[1.0,1.01875]
    elif changed=="order": config["tasks"][0],config["tasks"][1]=config["tasks"][1],config["tasks"][0]
    elif changed=="role": config["tasks"][0]["execution_role"]="parallel_v3_sibling"
    elif changed=="dependency": config["tasks"][1]["dependency_sequence"]=8
    elif changed=="settings": config["memory_gib"]=128
    else: batch+=b"\n"
    with pytest.raises(prepare.PreparationError): prepare.build_bindings(config,batch,release)


def test_changed_pilot_acceptance_is_rejected_without_producer_or_array_reads(inputs,monkeypatch):
    release=deepcopy(inputs[2])
    release["pilot_release"]["sequence7_replacement"]["eigenpair_count"]=1
    monkeypatch.setattr(prepare.release_reader,"build_release",lambda *_a,**_k:pytest.fail("accepted producer rebuilt"))
    monkeypatch.setattr(Path,"read_bytes",lambda *_a,**_k:pytest.fail("file read during pure preparation"))
    monkeypatch.setattr(Path,"read_text",lambda *_a,**_k:pytest.fail("file read during pure preparation"))
    with pytest.raises(prepare.release_reader.ReleaseError): prepare.build_bindings(inputs[0],inputs[1],release)


def test_constructor_is_pure_and_copied_output_cannot_mutate_original_assets(inputs,monkeypatch):
    monkeypatch.setattr(prepare.release_reader,"build_release",lambda *_a,**_k:pytest.fail("accepted science rebuilt"))
    monkeypatch.setattr(prepare.release_reader,"verify_evidence_files",lambda *_a,**_k:pytest.fail("accepted result bytes reread"))
    monkeypatch.setattr(Path,"read_bytes",lambda *_a,**_k:pytest.fail("scientific file read"))
    monkeypatch.setattr(Path,"read_text",lambda *_a,**_k:pytest.fail("scientific file read"))
    result=prepare.build_bindings(*inputs)
    assert result["scientific_computation_performed"] is False
    target=prepare.target_binding(result,9)
    target["interval"][0]=0
    assert prepare.target_binding(result,9)["interval"]==[1.0125,1.01875]
    assert inputs[0]["tasks"][0]["interval"]==[1.0125,1.01875]
    assert inputs[2]["target"]["sequence"]==2
    with pytest.raises(prepare.PreparationError): prepare.target_binding(result,6)
