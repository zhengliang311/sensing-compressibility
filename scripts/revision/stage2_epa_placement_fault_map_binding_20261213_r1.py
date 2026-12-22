"""Local, per-case handoff from accepted EPA placement pilots to the map worker.

Read existing small records only. No scheduler query, publication or admission.
"""
import math

from scripts.revision import prepare_submit_stage2_epa_service_bounds_once_20261213_r1 as joint
from scripts.revision import submit_stage2_epa_placement_fault_check_once_20261213_r1 as check
from scripts.revision import stage2_epa_placement_fault_expansion_inputs_20261213_r1 as inputs


PASS = "PASS_PLACEMENT_FAULT_PILOT_ONLY"


def _decision(case, role, task):
    path = f"{check.pilot.BASE}.{case}.{role}_acceptance.json"
    record = check.read(path)
    expected = dict(case=case,pilot_task_id=inputs.CASES[case]["pilot"],verification_task_id=task,
                    pilot_original=f"{check.pilot.BASE}_originals/{case}/complete.json",
                    verification_original=f"{check.BASE}_originals/{case}/complete.json")
    if record.get(role)!=PASS or any(record.get(k)!=v for k,v in expected.items()):
        raise ValueError("separate accepted pilot decision required: "+role)
    return dict(expected,**{role:PASS})


def _checked(case, original, receipt, path):
    """Consume the stored verifier's successful receipt and settled first-copy record."""
    task = receipt["task_id"]
    if receipt!=dict(check.descriptor(original),state=check.c.original.SUBMITTED,task_id=task,
                     result_sync=False,scientific_acceptance=False):
        raise ValueError("verification receipt or original request differs")
    copy = check.read(check.path(case,"first_copy"))
    if (copy!=check.read(check.path(case,"collect.disposition")) or not 0<copy["original_bytes"]<=32768
            or copy!=dict(state="STORED_CHECK_FIRST_COPY_PENDING_ACCEPTANCE",task_id=task,
                          pilot_task_id=original["task_id"],node=original["node"],case=case,original=path,
                          original_bytes=copy["original_bytes"],original_exit_code=0,original_exit_token_matches=True,
                          first_copy_bytes_compared=True,scientific_acceptance=False)):
        raise ValueError("original verification exit or copy differs")
    report = check.read(path)
    wanted = dict(check.w.specification(original)["expected_complete"],scheduler_task_id=task)
    if (any(report[k]!=v for k,v in wanted.items())
            or any(not math.isfinite(report[k]) or report[k]<=0 for k in ("elapsed_seconds","worker_peak_rss_KiB"))):
        raise ValueError("stored report differs from pilot or resource record")
    maxima = report["diagnostic_maxima"]
    if (not 0<=maxima["maximum_normalized_backward_error"]<=1e-10
            or not 0<=maxima["maximum_conservative_forward_error_bound"]<=1e-4):
        raise ValueError("stored numerical limits exceeded")
    for name in ("position_gain","degradation_difference"):
        counts = report["nominal_point_directions"][name]
        if (set(counts)!={"positive","negative","zero"} or any(type(n)!=int or n<0 for n in counts.values())
                or sum(counts.values())!=wanted["paired_columns"]):
            raise ValueError("incomplete paired directions")
    return report


def request(case):
    """Return only the six map inputs. Both decisions must cover this exact verification."""
    if case not in inputs.CASES:
        raise ValueError("unknown pilot case")
    receipt = check.read(check.path(case,"receipt"))
    main, independent = (_decision(case,role,receipt["task_id"]) for role in ("main","independent"))
    spec = check.reviewed()
    # This existing reader binds the pilot receipt, output path, full original summary and exit.
    req = check.original(spec,case)
    check.admission._stored(req,spec)
    checked = _checked(case,req,receipt,main["verification_original"])
    inputs._decisions(case,main,independent,req["expected"],checked)
    accepted,_ = joint.accepted_bindings()
    inputs.source_inputs(case,spec,accepted)
    return dict(spec=spec,accepted_inputs=accepted,main=main,independent=independent,
                original=req["expected"],checked=checked)
