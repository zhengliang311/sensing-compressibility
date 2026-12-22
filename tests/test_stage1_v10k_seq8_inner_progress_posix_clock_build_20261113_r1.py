"""Only the new POSIX-clock declaration/identity delta; no C build or old suite."""
import json
from pathlib import Path
import unittest

from scripts.revision import stage1_v10k_seq8_inner_progress_exclusive_build_20261112_r1 as prior
from scripts.revision import stage1_v10k_seq8_inner_progress_posix_clock_build_20261113_r1 as worker

ROOT = Path(__file__).resolve().parents[1]
MACRO = ('#if !defined(_POSIX_C_SOURCE) || _POSIX_C_SOURCE < 200809L\n'
         '#undef _POSIX_C_SOURCE\n#define _POSIX_C_SOURCE 200809L\n#endif\n')


def replace_identity(text):
    return text.replace(prior.NAME, worker.NAME).replace(prior.MARKER, worker.MARKER).replace(
        'slepc-3.14.2-seq8-inner-progress-20261112-r1',
        'slepc-3.14.2-seq8-inner-progress-posix-clock-20261113-r1')


class PosixClockBuildDelta(unittest.TestCase):
    def test_feature_declaration_precedes_every_header_and_helper_is_unchanged(self):
        # Prevent recurrence of declarations hidden when the first header is included.
        original = '/* '+worker.PREVIOUS_MARKER+' */\n'+worker.ANCHOR+'\n'
        generated = worker.patch_source(original)
        self.assertEqual(generated.count(MACRO), 1)
        self.assertLess(generated.index(MACRO)+len(MACRO)-1, generated.index('#include'))
        self.assertEqual(worker.PRELUDE.replace(MACRO, '', 1), replace_identity(prior.PRELUDE))
        self.assertIn('clock_gettime(CLOCK_MONOTONIC,&stamp)', worker.PRELUDE)
        self.assertEqual(worker.PATCH, replace_identity(prior.PATCH))
        self.assertEqual(worker.ANCHOR, prior.ANCHOR)
        self.assertEqual(generated.count(worker.ANCHOR), 1)

    def test_exclusive_identity_and_config_keep_accepted_original_source(self):
        # Prevent accidental reuse of the consumed failed tree or incompatible config.
        config = json.loads((ROOT/'configs'/(worker.NAME+'.json')).read_text(encoding='utf-8'))
        prior_config = json.loads((ROOT/'configs'/(prior.NAME+'.json')).read_text(encoding='utf-8'))
        self.assertEqual(config, worker.binding_definition())
        self.assertEqual(config, json.loads(replace_identity(json.dumps(prior_config))))
        self.assertEqual(worker.ORIGINAL, prior.ORIGINAL)
        self.assertNotEqual(worker.SOURCE, prior.SOURCE)
        self.assertNotEqual(worker.SNAPSHOT, prior.SNAPSHOT)
        self.assertNotEqual(worker.OUTPUT, prior.OUTPUT)
        self.assertEqual(worker.BUILD.as_posix(), '/home/zhengliang01/scheduleurm_work/third_party/'
                         'slepc-3.14.2-seq8-inner-progress-posix-clock-20261113-r1')
        self.assertEqual(worker.source_inputs(), prior.source_inputs())
        self.assertFalse(config['scientific_solve_released'])

    def test_full_source_difference_is_only_new_identity_comment_and_macro(self):
        # Prevent an unintended solver, sampling, resource, build or import change.
        old = Path(prior.__file__).read_text(encoding='utf-8')
        expected = replace_identity(old).replace(
            '# Standard C helpers are before the original includes; they use no PETSc type.',
            '# Declare POSIX clock interfaces before every header in this new translation unit.\n'
            '# Standard C helpers still use no PETSc type.')
        expected = expected.replace('#include <stdio.h>\n', MACRO+'#include <stdio.h>\n', 1)
        self.assertEqual(Path(worker.__file__).read_text(encoding='utf-8'), expected)
        self.assertEqual(worker.BINDING_PROBE, prior.BINDING_PROBE)


if __name__ == '__main__':
    unittest.main()
