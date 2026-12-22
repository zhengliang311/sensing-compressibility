"""First checks of this new two-case binding; no remote or scheduler calls."""
import json
import shlex
import unittest

from scripts.revision import prepare_submit_stage2_epa_training_block_length_once_20261110_r1 as control


class TrainingDiagnosticDispatch(unittest.TestCase):
    def test_exact_sources_and_configuration(self):
        module = control.worker()
        sources = control.inputs(module)
        self.assertEqual(len(sources), 17)  #15 scientific files, runtime and saved ID helper.
        self.assertEqual(len({row['path'] for row in sources.values()}), 17)
        self.assertEqual(sources['accepted_ID_metadata']['path'], module.ID_RECORD.as_posix())
        self.assertTrue(all('train_' in row['path'] or role.endswith(('boundary_manifest', 'boundary_complete', 'physical_ids'))
            for role, row in sources.items() if role not in ('runtime', 'identity_module', 'accepted_ID_metadata')))
        wire, inventory = control.members()
        self.assertEqual([r['name'] for r in inventory], [control.NAME + '.py', control.NAME + '.json'])
        self.assertEqual(len(json.loads(wire)), 2)
        self.assertEqual(control.read('configs/' + control.NAME + '.json'), module.binding_definition())

    def test_one_fixed_two_case_descriptor(self):
        module = control.worker(); item = control.descriptor('node003')
        argv = shlex.split(item['command'])
        self.assertEqual(argv[:3], ['timeout', '3600s', 'env'])
        self.assertEqual(argv[-4:], [module.PYTHON.as_posix(), '-B', (module.SNAPSHOT / (control.NAME + '.py')).as_posix(), '--write'])
        self.assertEqual(item['output'], (module.OUTPUT / 'two_cases').as_posix())
        self.assertEqual((item['cpu_cores'], item['ram_mib'], item['max_auto_retry'], item['result_sync']), (1, 4096, 0, False))
        self.assertEqual(control.task_binding(item)['allowed_nodes'], ['node003'])
        self.assertNotIn('\\', item['command'])
        with self.assertRaises(ValueError): control.descriptor('cpu1')


if __name__ == '__main__': unittest.main()
