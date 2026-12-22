"""New-controller synthetic tests only; no sockets, keys or real transfers."""

import contextlib
import io
import json
from pathlib import Path
import unittest
from unittest.mock import MagicMock, patch

from scripts.revision import readback_stage1_seq15_19391_terminal_scheduler_key_once_20261015 as readback


def inventory():
    return dict(job_id=readback.JOB, node=readback.NODE, sequence=15,
                run_id=readback.RUN, prefix=readback.PREFIX, interval=readback.INTERVAL,
                host='zndx', uid=1004, gid=1008, total_bytes=9,
                scientific_execution=False, payload_or_npz_content_reads=False,
                files=[dict(remote_path=remote, local_name=local, expected_bytes=1,
                            expected_sha256='a' * 64) for remote, local in readback.FILES])


class ReadbackTests(unittest.TestCase):
    @contextlib.contextmanager
    def memory_outputs(self):
        files = {}
        paths = {readback.ROOT / name for name in (readback.INTENT, readback.REPORT, readback.METADATA)}
        original_open = Path.open

        class Capture(io.StringIO):
            def __init__(self, path):
                super().__init__()
                self.path = path

            def flush(self):
                files[self.path] = self.getvalue()

            def close(self):
                if not self.closed:
                    self.flush()
                super().close()

        def open_file(path, mode='r', *args, **kwargs):
            if path not in paths:
                return original_open(path, mode, *args, **kwargs)
            self.assertEqual(mode, 'x')
            if path in files:
                raise FileExistsError(str(path))
            files[path] = ''
            return Capture(path)

        with patch.object(Path, 'open', open_file):
            yield files

    def session(self, reply):
        session = MagicMock()
        session.__enter__.return_value = session
        session.selected_gateway = 'GPU2'
        session.login.return_value = reply
        return session

    def test_success_fixed_nine_files_and_consumed_relaunch(self):
        session = self.session(readback.transport.Result(json.dumps(inventory()), '', 0))
        factory = MagicMock(return_value=session)
        with self.memory_outputs() as files:
            with patch.object(readback.pull, 'remote_preflight', return_value={}) as preflight:
                def transferred(sftp, specs, observed, root):
                    # The raw Result is durably retained before transfer begins.
                    retained = json.loads(files[readback.ROOT / readback.METADATA])
                    self.assertEqual(retained['returncode'], 0)
                    self.assertEqual(len(specs), 9)
                    self.assertEqual([spec.remote_path for spec in specs], [item[0] for item in readback.FILES])
                    self.assertTrue(all(spec.local_rel.startswith(readback.DESTINATION + '/') for spec in specs))
                with patch.object(readback.pull, 'pull_pending', side_effect=transferred) as transfer:
                    report, code = readback.run_once({}, session_factory=factory)
                    self.assertEqual(code, 0)
                    self.assertTrue(report['copy_inventory']['copied_byte_verified'])
                    self.assertFalse(report['scientific_acceptance'])
                    saved = files[readback.ROOT / readback.REPORT]
                    replay, code = readback.run_once({}, session_factory=factory)
                    self.assertEqual((code, replay['state']), (2, 'HOLD_ALREADY_CONSUMED_NO_SESSION'))
                    self.assertEqual(saved, files[readback.ROOT / readback.REPORT])
        factory.assert_called_once_with()
        session.login.assert_called_once()
        session.hpc.open_sftp.assert_called_once()
        session.hpc.open_sftp.return_value.close.assert_called_once()
        preflight.assert_called_once()
        transfer.assert_called_once()

    def test_invalid_metadata_is_retained_and_never_opens_sftp(self):
        session = self.session(readback.transport.Result('synthetic incomplete JSON', 'synthetic stderr', 1))
        with self.memory_outputs() as files:
            report, code = readback.run_once({}, session_factory=lambda: session)
            self.assertEqual(code, 2)
            retained = json.loads(files[readback.ROOT / readback.METADATA])
            self.assertEqual(retained, dict(returncode=1, stdout='synthetic incomplete JSON', stderr='synthetic stderr'))
            self.assertEqual(json.loads(files[readback.ROOT / readback.REPORT]), report)
        session.hpc.open_sftp.assert_not_called()

    def test_transfer_failure_stops_and_consumes_without_reconnect(self):
        session = self.session(readback.transport.Result(json.dumps(inventory()), '', 0))
        factory = MagicMock(return_value=session)
        with self.memory_outputs():
            with patch.object(readback.pull, 'remote_preflight', side_effect=OSError('synthetic SFTP uncertainty')):
                with patch.object(readback.pull, 'pull_pending') as transfer:
                    report, code = readback.run_once({}, session_factory=factory)
                    self.assertEqual(code, 2)
                    self.assertFalse(report['capture_complete'])
                    readback.run_once({}, session_factory=factory)
                    transfer.assert_not_called()
        factory.assert_called_once_with()
        session.hpc.open_sftp.return_value.close.assert_called_once()

    def test_inventory_scope_and_small_file_bounds(self):
        for change in ('path', 'size', 'identity'):
            candidate = inventory()
            if change == 'path':
                candidate['files'][0]['remote_path'] += '.npz'
            elif change == 'size':
                candidate['files'][0]['expected_bytes'] = 65537
            else:
                candidate['job_id'] = '19376'
            with self.assertRaises(RuntimeError):
                readback.validate_inventory(candidate)


if __name__ == '__main__':
    unittest.main()
