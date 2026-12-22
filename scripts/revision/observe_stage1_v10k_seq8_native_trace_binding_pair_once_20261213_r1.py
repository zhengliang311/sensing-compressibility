"""One named no-matrix PETSc observation. Matching paths do not prove file identity."""
import argparse
import json
import os
from pathlib import Path

import observe_stage1_v10k_seq8_native_trace_delivery_once_20261213_r1 as prior


route, probe = prior.route, prior.probe
NAME = "stage1_v10k_seq8_native_trace_binding_pair_20261213_r1"
STEM = "logs/" + NAME
SCRIPT = "scripts/revision/" + Path(__file__).name
RAW = "logs/stage1_v10k_seq8_reference_log_binding_20261117_r1.observed.json"
RESOLVED = "logs/stage1_v10k_seq8_inner_true_residual_numpyfirst_petscconfig_build_facts_20261108_r1.observation.json"
CANONICAL = (probe.WORK + "/python_pkgs/slepc314-18896/petsc4py/lib/test/"
             "PETSc.cpython-310-x86_64-linux-gnu.so")
RUNTIME = dict(probe.RUNTIME, import_realpath=CANONICAL, extension_realpath=CANONICAL)
PREFIX = "s255_native_trace_binding_pair_"
SOURCE = prior.SOURCE.replace("s255_native_trace_", PREFIX)


def read(path):
    return json.loads((route.LOCAL/path).read_text(encoding="utf-8"))


def save(stage, value):
    with (route.LOCAL/(STEM+"."+stage+".json")).open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def paired_source(body):
    """Derive a distinct worker in memory; leave the reviewed worker and event protocol intact."""
    changes = (
        ('NAME = "'+probe.NAME+'"', 'NAME = "'+NAME+'"'),
        ('mapped=[PETSC+"/test/lib/libpetsc.so.3.14.0"]',
         f'import_realpath={CANONICAL!r}, extension_realpath={CANONICAL!r}, '
         'mapped=[PETSC+"/test/lib/libpetsc.so.3.14.0"]'),
        ('binding=str(pathlib.Path(PETSc.__file__).resolve()),',
         'binding=PETSc.__file__,\n'
         '               import_realpath=str(pathlib.Path(json.loads(sys.argv[1])["binding"]).resolve(strict=True)),\n'
         '               extension_realpath=str(pathlib.Path(PETSc.__file__).resolve(strict=True)),'),
    )
    for old, new in changes:
        if body.count(old) != 1:
            raise ValueError("unexpected original probe source")
        body = body.replace(old, new)
    return body


def ready():
    body = prior.ready()
    main = read(prior.STEM+".main.json")
    independent = read(prior.STEM+".independent.json")
    intent, result = prior.STEM+".intent.json", prior.STEM+".result.json"
    if (main["main"] != "HOLD_BINDING_PATH_REPRESENTATION_BEFORE_EVENTS"
            or independent["independent"] != "PASS_RUNTIME_MISMATCH_DISPOSITION_ONLY"
            or (main["intent"],main["original"],independent["result"]) != (intent,result,result)
            or read(intent)["state"] != "CONSUMED_BEFORE_SINGLE_OBSERVATION"
            or main["unexpected_fields"] != ["binding"] or main["delivery_determined"] is not False
            or not (main["expected_import_location"] == independent["expected_binding"]
                    == read(RAW)["binding"]["petsc_binding"] == probe.RUNTIME["binding"])
            or not (main["reported_resolved_location"] == independent["observed_resolved_binding"]
                    == read(RESOLVED)["imported_extension_realpaths"]["PETSc"] == CANONICAL)):
        raise ValueError("original path observations and separate mismatch decisions required")
    tests = read(STEM+"_tests.json")
    review = read(STEM+"_independent_review.json")
    if ((tests["main"], tests["python_exit"], tests["controller"], tests["test_module"]) !=
            ("PASS", 0, SCRIPT, "tests.test_"+NAME)
            or (review["independent"], review["controller"]) != ("PASS", SCRIPT)):
        raise ValueError("binding-pair tests and independent review required")
    return paired_source(body)


def qualify(wrapper):
    if (wrapper["exit"] or wrapper["truncated"] or wrapper["stderr"]
            or not wrapper["directory"].startswith("/tmp/"+PREFIX)
            or wrapper["mem_available_kib"] < 4194304):
        raise ValueError("incomplete software observation")
    item = json.loads(wrapper["stdout"])
    fixed = dict(schema=NAME, node=probe.NODE, uid=1004, gid=1008, child_exit=0, stderr="",
                 state="NATIVE_TRACE_DELIVERED_SOFTWARE_ONLY", problem=None, stderr_truncated=False,
                 observed_runtime=RUNTIME, both_begins_received_live=True, child_acknowledged=True,
                 default_counts_requested=False, matrix_constructed=False, solver_executed=False,
                 independent_inertia_verified=False, interrupted_delivery_verified=False, scientific_acceptance=False)
    if (any(item[k] != v for k, v in fixed.items()) or len(item["selected"]) != 4
            or not 0 < item["stdout_bytes_read"] <= 32768):
        raise ValueError("unconfirmed binding pair or marker delivery")
    return dict(item, physical_file_identity_verified=False)


def main():
    try:
        parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
        parser.add_argument("--observe-binding-pair", required=True, action="store_true")
        parser.parse_args()
        command = route.access.transport.python_command(SOURCE, ready())
        save("intent", dict(node=probe.NODE, state="CONSUMED_BEFORE_SINGLE_BINDING_PAIR_OBSERVATION",
                            controller=SCRIPT, source_worker=prior.WORKER, runtime=RUNTIME,
                            solver=False, build=False, default_logging=False))
        with route.access.KeyObservationSession(route.keys()) as session:
            reply = session.node(probe.NODE, command, timeout=150)
            save("result", dict(gateway=session.selected_gateway, returncode=reply.returncode,
                                stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
            raise RuntimeError("retain original result; no replay")
        record = qualify(json.loads(reply.stdout))
        save("observed", record)
        print(json.dumps(record, allow_nan=False))
        return 0
    finally:
        for key in route.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(key, None)


if __name__ == "__main__":
    raise SystemExit(main())
