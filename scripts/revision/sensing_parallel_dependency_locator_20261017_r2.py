"""New bounded metadata/source locators after the successful first observation."""

WEBTRIS_SOURCE = r'''
import json,os,pathlib,socket
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):
    raise RuntimeError('WebTRIS locator host/account differs')
base=pathlib.Path('/home/zhengliang01/scheduleurm_work/sensing-compressibility-webtris/data')
report=dict(scope='WEBTRIS_MISSING_REGISTERED_SOURCE_PARENT_NAMES_ONLY',directories=[],payload_opened=False)
for path in (base,base/'webtris',base/'webtris/raw',base/'webtris/metadata'):
    record=dict(path=str(path),present=path.is_dir(),names=[])
    if record['present']:
        with os.scandir(path) as stream:
            for index,entry in enumerate(stream):
                if index>=512:raise RuntimeError('fixed WebTRIS parent listing exceeds bound')
                if path!=base or 'webtris' in entry.name.lower():
                    record['names'].append(dict(name=entry.name,directory=entry.is_dir()))
        record['names'].sort(key=lambda item:item['name'])
    report['directories'].append(record)
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode())>32768:raise RuntimeError('WebTRIS names exceed bound')
print(encoded)
'''

COUNT_ASSIGNMENT_SOURCE = r'''
import json,os,pathlib,re,socket
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('node004',1004,1008):
    raise RuntimeError('count assignment source host/account differs')
base=pathlib.Path('/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2/src/eps/impls/krylov/krylovschur')
report=dict(scope='ACTUAL_INTERVAL_COUNT_ASSIGNMENTS_ONLY',files=[],scientific_data_read=False,eps_constructed=False)
for name in ('ks-slice.c','krylovschur.h'):
    path=base/name;record=dict(path=str(path),present=path.is_file(),snippets=[])
    if record['present']:
        if path.stat().st_size>524288:raise RuntimeError('fixed count source exceeds bound')
        lines=path.read_text().splitlines()
        positions=[i for i,line in enumerate(lines) if re.search(r'numEigs\s*(?:[+\-]?=|;)',line)]
        if len(positions)>24:raise RuntimeError('count assignment matches exceed scope')
        for i in positions:
            start=max(0,i-8);stop=min(len(lines),i+13)
            record['snippets'].append(dict(match_line=i+1,start_line=start+1,lines=lines[start:stop]))
    report['files'].append(record)
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode())>32768:raise RuntimeError('count assignment source output exceeds bound')
print(encoded)
'''
