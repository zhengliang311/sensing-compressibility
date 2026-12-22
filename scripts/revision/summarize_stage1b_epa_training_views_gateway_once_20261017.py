"""Summarize four accepted scalar records on the existing gateway, not arrays."""
import json
import os
from pathlib import Path
import shlex
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from observe_stage1_confirmed_19391_19395_scheduler_key_once_20261015 import KeyObservationSession, PASSWORD_ENVIRONMENTS
import dispatch_stage1_v10k_parallel_v3_via_gpu2 as transport

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'logs/stage1b_epa_gateway_scalar_summary_20261017_r1'
ACCEPTANCE = ROOT / 'logs/stage1b_epa_four_graph_scientific_acceptance_20261017_r1.json'
SOURCE = r'''
import json,socket,sys
records=json.loads(sys.argv[1])
periods={'full_training':'2018-2021','train2018_hold2019':'2018','train2018_2019_hold2020':'2018-2019','train2018_2020_hold2021':'2018-2020'}
if len(records)!=4 or {x['view'] for x in records}!=set(periods):raise RuntimeError('four distinct fitting views required')
rows=[]
for item in records:
    n=item['N'];k=item['K_op']
    if type(n) is not int or type(k) is not int or not 1<=k<=n:raise RuntimeError('accepted scalar dimensions differ')
    rows.append(dict(fitting_period=periods[item['view']],physical_sites=n,K95=k,K95_over_N=k/n,
                     fitting_hours=item['rows'],monthly_slices=item['monthly_slices']))
print(json.dumps(dict(scope='EPA_FITTING_MODEL_INPUT_NODE_STRUCTURE_ONLY',epsilon=0.05,rows=rows,
    interpretation='Representation dimension for training-model-input energy; not retained-sensor quantity or out-of-sample service',
    cross_view_K_averaged=False,independent_network_replicates=1,server_hostname=socket.gethostname(),
    server_scientific_arrays_read=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def main():
    report, code = dict(state='NEW_GATEWAY_SCALAR_SUMMARY_PENDING'), 2
    try:
        if Path.cwd().resolve() != ROOT.resolve():
            raise RuntimeError('canonical cwd required')
        accepted = json.loads(ACCEPTANCE.read_text())
        if accepted.get('state') != 'ACCEPTED_FOUR_EPA_TRAINING_GRAPH_NODE_STRUCTURES_ONLY':
            raise RuntimeError('accepted four-view scalar summary required')
        save('intent', dict(state='CONSUMED_BEFORE_SESSION', input=str(ACCEPTANCE.relative_to(ROOT)),
                            scalar_records=4, server_array_or_original_read=False))
        keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2','GPU1','311linux','HPC')}
        with KeyObservationSession(keys) as connection:
            command = shlex.join(['python3', '-B', '-c', SOURCE, json.dumps(accepted['views'])])
            stdin, stdout, stderr = connection.gateway.exec_command(command, timeout=30)
            stdin.close()
            reply = transport.Result(transport.channel_text(stdout.read(16385), 'gateway scalar stdout'),
                transport.channel_text(stderr.read(16385), 'gateway scalar stderr'), stdout.channel.recv_exit_status())
            save('result', dict(selected_gateway=connection.selected_gateway, stdout=reply.stdout,
                               stderr=reply.stderr, returncode=reply.returncode))
            if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 16384:
                raise RuntimeError('gateway scalar result incomplete; no later remote action or replay')
            table = json.loads(reply.stdout)
            if (table.get('scope') != 'EPA_FITTING_MODEL_INPUT_NODE_STRUCTURE_ONLY' or len(table.get('rows', [])) != 4
                    or table.get('server_scientific_arrays_read') is not False or table.get('cross_view_K_averaged') is not False):
                raise RuntimeError('new gateway scalar output scope differs')
            save('summary', table)
            report.update(state='GATEWAY_FOUR_VIEW_SCALAR_SUMMARY_COMPLETE', selected_gateway=connection.selected_gateway,
                          server_array_or_future_read=False, full_stage1b_mechanism=False)
        code = 0
    except Exception as exc:
        report.update(state='HOLD_NO_LATER_REMOTE_ACTION_OR_REPLAY', error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save('disposition', report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == '__main__':
    sys.exit(main())
