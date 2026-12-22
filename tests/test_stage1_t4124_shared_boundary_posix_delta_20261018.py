import importlib.util
from pathlib import Path, PurePosixPath
import shlex
import sys
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'scripts/revision'
sys.path.insert(0, str(SOURCE))
spec = importlib.util.spec_from_file_location('boundary_dispatch_delta',
    SOURCE / 'prepare_submit_stage1_t4124_shared_boundary_once_20261018.py')
controller = importlib.util.module_from_spec(spec)
spec.loader.exec_module(controller)


class NewPosixArgumentCase(unittest.TestCase):
    def test_reachable_windows_controller_linux_path_arguments(self):
        task = controller.prepared_task(['node001'])
        argv = task['argv']
        command = shlex.split(task['command'])
        root = argv[argv.index('--cwd')+1]
        self.assertTrue(PurePosixPath(root).is_absolute())
        self.assertNotIn('\\', root)
        self.assertTrue(PurePosixPath(command[-1]).is_absolute())
        self.assertNotIn('\\', command[-1])
        self.assertTrue(PurePosixPath(task['output']).is_absolute())
        for path in controller.ENV['PYTHONPATH'].split(':'):
            self.assertTrue(PurePosixPath(path).is_absolute())
            self.assertNotIn('\\', path)


if __name__=='__main__':
    unittest.main()
