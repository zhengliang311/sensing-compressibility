"""First local scalar acceptance of the new single WebTRIS original, not its peers."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import accept_stage1b_three_fixed_validation_matched_controls_20261105_r1 as scalar
import prepare_submit_stage1b_webtris_fixed_validation_matched_controls_once_20261105_r2 as dispatch
import stage1b_webtris_fixed_validation_matched_controls_20261105_r2 as worker

LOCAL = Path(__file__).resolve().parents[2]
CASE, NAME = worker.CASE, worker.NAME
TASK, NODE = 't28793', 'node004'
PUBLICATION_STATE = 'WEBTRIS_FIXED_VALIDATION_SAME_K_CONTROLS_PUBLISHED_ONLY'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def main():
    if Path.cwd().resolve() != LOCAL.resolve():
        raise RuntimeError('canonical project cwd required')
    config = LOCAL / 'configs' / (NAME + '.json')
    if read(config) != worker.binding_definition():
        raise ValueError('the new single-WebTRIS definition differs')
    prefix = LOCAL / 'logs' / (NAME + '.dispatch.controls.' + CASE)
    receipt_path = Path(str(prefix) + '.submission_receipt.json')
    first_path = Path(str(prefix) + '.first_copy.json')
    receipt = read(receipt_path)
    task, node = receipt.get('task_id', ''), receipt.get('node', '')
    if (task, node) != (TASK, NODE):
        raise ValueError('the actual t28793/node004 WebTRIS receipt is required')
    item = dispatch.descriptor('controls', CASE, node)
    if receipt != dict(item, state='NEW_VALIDATION_MATCHED_CONTROLS_SUBMITTED_NOT_ACCEPTED',
                       task_id=task, scientific_acceptance=False):
        raise ValueError('the new sole WebTRIS receipt differs')
    original_path = LOCAL / 'logs' / (NAME + '_originals') / 'controls' / CASE / 'complete.json'
    original_relative = original_path.relative_to(LOCAL).as_posix()
    first = read(first_path)
    expected_copy = dict(state='NEW_VALIDATION_MATCHED_CONTROLS_FIRST_ORIGINAL_COPIED_PENDING_ACCEPTANCE',
        family='controls', case=CASE, task_id=task, original=original_relative,
        first_copy_bytes_compared=True, scientific_acceptance=False)
    if any(first.get(key) != value for key, value in expected_copy.items()):
        raise ValueError('the new successful first-copy record differs')
    original = read(original_path)
    if (original.get('previous_failed_task'), original.get('graph_schema_only_correction'),
            original.get('successful_EEA_TAMU_controls_repeated')) != ('t28742', True, False):
        raise ValueError('the single-case metadata continuation scope differs')
    row = scalar.qualify(CASE, original, definition=worker, task_binding={CASE: (task, node)},
                         publication_state=PUBLICATION_STATE)
    report = dict(main='PASS_WEBTRIS_R2_FIXED_VALIDATION_CONTROLS_ONLY', rows=[row], unique_cases=1,
        original=original_relative, receipt=receipt_path.relative_to(LOCAL).as_posix(),
        first_copy=first_path.relative_to(LOCAL).as_posix(), previous_failed_task='t28742',
        previous_failure_or_review_rewritten=False, successful_EEA_TAMU_controls_reaccepted=False,
        random_indices_reused_as_independent_networks=False, cross_case_energy_denominators_pooled=False,
        arrays_or_new_science_computed=False, copied_bytes_reverified=False,
        complete_stage1b_or_service_claimed=False, formal_stage2_count_changed=False, manuscript_changed=False)
    with (LOCAL / 'logs' / (NAME + '_main_acceptance.json')).open('x', encoding='utf-8') as stream:
        json.dump(report, stream, sort_keys=True, allow_nan=False); stream.write('\n')
    print(json.dumps(report, sort_keys=True, allow_nan=False)); return 0


if __name__ == '__main__':
    raise SystemExit(main())
