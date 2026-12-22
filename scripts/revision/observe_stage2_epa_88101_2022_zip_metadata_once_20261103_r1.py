"""One bounded new ZIP metadata capture; no measurement or future values."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1ab_three_ready_routes_once_20261103_r1 as retained
import stage2_epa_88101_2022_validation_zip_metadata_20261103_r1 as scope

BASE = retained.LOCAL / ('logs/' + scope.NAME)


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write('\n')


def main():
    code = 2
    try:
        if Path.cwd().resolve() != retained.LOCAL.resolve(): raise RuntimeError('canonical project cwd required')
        save('intent', dict(state='CONSUMED_BEFORE_FIRST_EPA2022_ZIP_METADATA_REQUEST', workorder=scope.workorder()))
        with retained.access.KeyObservationSession(retained.keys()) as session:
            command = retained.access.transport.python_command(scope.SOURCE, environment={'PYTHONDONTWRITEBYTECODE': '1'})
            stdin, stdout, stderr = session.hpc.exec_command(command, timeout=35); stdin.close()
            reply = retained.access.transport.Result(
                retained.access.transport.channel_text(stdout.read(16385), 'EPA2022 metadata stdout'),
                retained.access.transport.channel_text(stderr.read(4097), 'EPA2022 metadata stderr'), stdout.channel.recv_exit_status())
            save('result', dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 16384:
            raise RuntimeError('EPA2022 selected metadata failed/incomplete; no later remote/CLI/replay')
        value = json.loads(reply.stdout)
        if ((value.get('schema'), value.get('path'), value.get('host'), value.get('uid'), value.get('gid')) != (
                scope.NAME, scope.ARCHIVE.as_posix(), 'zndx', 1004, 1008)
                or value.get('metadata_complete') is not True or value.get('measurement_values_parsed') is not False
                or value.get('future_archive_opened') is not False):
            raise RuntimeError('new fixed EPA2022 metadata identity/scope incomplete')
        report = dict(state='FIRST_EPA2022_METADATA_COMPLETE_NOT_VALIDATION_INPUT', observation=value,
            next='Bind actual new source metadata before any validation construction; no decoder or future execution.', scientific_acceptance=False)
        code = 0
    except Exception as exc:
        report = dict(state='HOLD_EPA2022_METADATA_NO_LATER_REMOTE_OR_CLI_NO_REPLAY', error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in retained.access.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    save('disposition', report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == '__main__': raise SystemExit(main())
