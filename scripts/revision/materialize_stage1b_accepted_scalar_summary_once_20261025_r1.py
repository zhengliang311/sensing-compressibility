"""One approved-gateway mechanical join of accepted small summaries; no science."""
import base64
import inspect
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import provision_stage1_l5_tamu_pandas232_reader_once_20261020_r7 as access

BASE = access.LOCAL / "logs/stage1b_accepted_scalar_summary_20261025_r1"
FILES = dict(time_merge="logs/stage1b_observed_slot_time_null_20261022_r1.scalar_merge.json",
    time_acceptance="logs/stage1b_observed_slot_time_null_main_scientific_acceptance_20261022_r1.json",
    single="logs/stage1b_all_single_layer_samek_scientific_acceptance_20261020_r3.json",
    dropout="logs/stage1b_layer_dropout_samek_scientific_acceptance_20261020_r4.json",
    ranking="logs/stage1b_full_training_complete_ranking_scientific_acceptance_20261020_r1.json")
STATES = dict(time_acceptance="SCIENTIFICALLY_ACCEPTED_CONDITIONAL_TIME_PERMUTATION_EXPECTATIONS_ONLY",
    single="SCIENTIFICALLY_ACCEPTED_COMPLETE_SAME_K_SINGLE_LAYER_COMPARISONS_ONLY",
    dropout="SCIENTIFICALLY_ACCEPTED_ALL_ELEVEN_FOLD_FIFTY_FOUR_FIXED_WEIGHT_LAYER_DROPOUT_COMPARISONS_ONLY",
    ranking="SCIENTIFICALLY_ACCEPTED_FIVE_FULL_TRAINING_COMPLETE_NODE_ORDERS_ONLY")


def materialize(wire):
    sources, values = wire["sources"], wire["values"]
    if sources != FILES or any(values[key].get("state") != wanted for key, wanted in STATES.items()):
        raise ValueError("fixed already-accepted small summary references required")
    panels = values["time_merge"]["panels"]
    counts = dict(old_eight_fold_followup_separate=8, new_three_fold_followup_separate=3)
    if set(panels) != set(counts) or any(len(panels[key]) != n for key, n in counts.items()):
        raise ValueError("original separate eight/three fold panels required")
    selected = {}
    columns = ("panel", "case", "family", "view", "N", "K", "main_fraction", "time_null_fraction", "delta", "observed_coverage")
    for key, rows in panels.items():
        if len({row["case"] for row in rows}) != len(rows) or any(row["panel"] != key for row in rows):
            raise ValueError("unique original fold identity required")
        selected[key] = [{name: row[name] for name in columns} for row in rows]
    single, dropout = values["single"], values["dropout"]
    return dict(schema="stage1b_accepted_scalar_summary_20261025_r1",
        state="EXISTING_ACCEPTED_SCALARS_MATERIALIZED_NO_NEW_SCIENCE", sources=sources,
        separate_held_fold_panels=selected,
        full_training_ranking_seed_diagnostics_separate_from_held_folds=values["ranking"]["results"],
        sameK_single_layer=dict(coordinates=single["coordinates"], old_eight=single["old_eight_fold_panel"], new_three=single["new_three_fold_panel"]),
        fixed_weight_dropout={key: dropout[key] for key in ("prescribed_coordinate_count", "positive_delta", "negative_delta", "zero_delta", "old_eight_fold_panel", "new_three_fold_panel", "delta_definition")},
        limitations=dict(time=values["time_acceptance"]["limits"], single=single["limitations"], dropout=dropout["limitations"],
            full_training="Seed diagnostics are not a full-budget stability curve and are not joined to a different held-view basis or axis."),
        projection_or_control_recomputed=False, differences_ratios_averages_or_pvalues_computed=False,
        fitted_bases_rankings_or_layers_changed=False, arrays_or_observations_read=False,
        new_scientific_inference=False, full_stage1b_or_stage2_promoted=False)


def source():
    return ("import base64,json,pathlib,pwd,socket,sys\nFILES=" + repr(FILES) + "\nSTATES=" + repr(STATES) + "\n"
        + inspect.getsource(materialize) + r'''
wire=json.loads(sys.argv[1])
report=materialize(wire)
work=pathlib.Path.home()/'sensing-compressibility-scalar-summary-20261025-r1'
if work.exists():raise RuntimeError('new mechanical-summary identity occupied; no replay')
work.mkdir()
report['gateway_observation']=dict(host=socket.gethostname().split('.')[0],user=pwd.getpwuid(__import__('os').getuid()).pw_name,python=sys.version.split()[0])
body=(json.dumps(report,sort_keys=True,allow_nan=False)+'\n').encode()
if not 0<len(body)<=16384:raise RuntimeError('mechanical summary exceeds16KiB')
with (work/'accepted_input_summaries.json').open('x') as stream:json.dump(wire,stream,sort_keys=True,allow_nan=False)
with (work/'summary.json').open('xb') as stream:stream.write(body)
print(json.dumps(dict(state='MECHANICAL_SUMMARY_CREATED',path=str(work/'summary.json'),bytes=len(body),data_base64=base64.b64encode(body).decode('ascii')),sort_keys=True))
''')


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def execute():
    wire = dict(sources=FILES, values={key: json.loads((access.LOCAL / name).read_text(encoding="utf-8")) for key, name in FILES.items()})
    expected = materialize(wire)
    payload = json.dumps(wire, separators=(",", ":"), allow_nan=False)
    if len(payload.encode()) > 65536:
        raise RuntimeError("fixed small-summary payload exceeds64KiB")
    save("intent", dict(state="MECHANICAL_SUMMARY_CONSUMED_BEFORE_SESSION", sources=FILES, no_scientific_recomputation=True))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with access.shared.KeyObservationSession(keys) as session:
        command = access.python_command(source(), payload, python="python3")
        stdin, stdout, stderr = session.gateway.exec_command(command, timeout=40); stdin.close()
        reply = access.shared.transport.Result(access.shared.transport.channel_text(stdout.read(32769), "mechanical summary stdout"),
            access.shared.transport.channel_text(stderr.read(4097), "mechanical summary stderr"), stdout.channel.recv_exit_status())
        save("result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 32768:
            raise RuntimeError("selected mechanical request incomplete; no later action or replay")
        observed = json.loads(reply.stdout)
    body = base64.b64decode(observed["data_base64"], validate=True)
    if observed.get("state") != "MECHANICAL_SUMMARY_CREATED" or len(body) != observed.get("bytes") or not 0 < len(body) <= 16384:
        raise RuntimeError("bounded mechanical original differs")
    report = json.loads(body)
    if {key: value for key, value in report.items() if key != "gateway_observation"} != expected:
        raise RuntimeError("mechanical report differs from accepted input scalars")
    target = Path(str(BASE) + ".original.json")
    with target.open("xb") as stream:stream.write(body)
    if target.read_bytes() != body:
        raise RuntimeError("first mechanical-summary copy differs")
    return dict(state="MECHANICAL_ACCEPTED_SCALAR_SUMMARY_SAVED_ONLY", selected_gateway=session.selected_gateway,
        remote_path=observed["path"], bytes=len(body), output=str(target.relative_to(access.LOCAL)).replace("\\", "/"),
        old_eight_and_new_three_kept_separate=True, full_training_ranking_not_joined_to_held_basis=True,
        new_scientific_inference=False, full_stage1b_or_stage2_promoted=False)


def main():
    code = 2
    try:
        if sys.argv[1:] != ["--materialize-only"] or Path.cwd().resolve() != access.LOCAL.resolve():
            raise RuntimeError("canonical cwd and explicit mechanical-only scope required")
        report = execute(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_MECHANICAL_SUMMARY_NO_LATER_ACTION_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.shared.PASSWORD_ENVIRONMENTS:os.environ.pop(name, None)
    save("disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":raise SystemExit(main())
