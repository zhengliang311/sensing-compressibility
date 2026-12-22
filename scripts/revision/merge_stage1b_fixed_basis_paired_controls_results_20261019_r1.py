"""Mechanical scalar merge of eight actually submitted, first-copied controls."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_fixed_basis_paired_controls_once_20261018 as dispatch
import readback_stage1b_fixed_basis_paired_controls_once_20261018 as readback
from stage1b_fixed_basis_paired_controls_20261018 import merge_eight_folds


def main():
    root = dispatch.LOCAL
    expected = json.loads((root / 'logs/stage1b_fixed_basis_paired_controls_expected_tasks_20261019_r1.json').read_text())
    records, originals, total_bytes = [], [], 0
    for family, view in dispatch.FOLDS:
        label = family + '_' + view
        disposition = json.loads(Path(str(readback.BASE) + '.' + label + '_disposition.json').read_text())
        if (disposition.get('state'), disposition.get('task'), disposition.get('original_exit_code')) != (
                'ONE_CONTROL_ORIGINAL_FIRST_COPY_BYTE_VERIFIED_ONLY', expected[family + '/' + view]['task_id'], 0):
            raise RuntimeError('all eight actual original-exit-zero first copies are required')
        original = root / disposition['destination']
        records.append(json.loads(original.read_text()))
        originals.append(disposition['destination'])
        total_bytes += disposition['original_bytes']
    result = merge_eight_folds(records, expected)
    result.update(originals=originals, first_copied_original_bytes=total_bytes,
        all_eight_original_exit_codes_zero=True, copied_bytes_rehashed=False,
        scientific_arrays_or_held_data_read=False, main_method_recomputed=False,
        scalar_merge_only_not_new_scientific_computation=True)
    output = root / 'logs/stage1b_fixed_basis_paired_controls_scalar_merge_20261019_r1.json'
    with output.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
