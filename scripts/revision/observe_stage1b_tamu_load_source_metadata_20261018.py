"""New exact-path TAMU load source metadata scope; no Session or computation here."""
from __future__ import annotations

import json


ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2"
SOURCE_ROOTS = (ROOT, "/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007")
INPUTS = ("data/tamu/Time Series/ACTIVISg2000_load_time_series_MW.csv", "data/tamu/bus.csv", "data/tamu/branch.csv")
REMOTE_SOURCE = r'''
import csv,json,os,pathlib,re,socket
roots=tuple(map(pathlib.Path,('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2',
    '/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007')))
names=('data/tamu/Time Series/ACTIVISg2000_load_time_series_MW.csv','data/tamu/bus.csv','data/tamu/branch.csv')
if (socket.gethostname(),os.getuid(),os.getgid())!=('zndx',1004,1008):
    raise RuntimeError('TAMU metadata login host/account differs')
facts=[]
for candidate in roots:
    files=[]
    for name in names:
        path=candidate/name
        exists=path.is_file()
        files.append(dict(relative_path=name,exists=exists,readable=exists and os.access(path,os.R_OK),
                          bytes=path.stat().st_size if exists else None))
    facts.append(dict(root=str(candidate),files=files))
selected=next((item for item in facts if item['files'][0]['readable']),None)
report=dict(state='TAMU_LOAD_EXACT_SOURCE_METADATA_HELD',host=socket.gethostname(),uid=1004,gid=1008,
    candidates=facts,source_csv_available=selected is not None,
    selected_source_csv=None if selected is None else str(pathlib.Path(selected['root'])/names[0]),
    payload_fields_numerically_parsed=False,full_year_scanned=False,old_cache_read=False,
    voltage_source_read=False,scientific_execution=False)
if selected is not None:
    root=pathlib.Path(selected['root'])
    def line(stream):
        value=stream.readline(131073)
        if not value or len(value)>131072:raise RuntimeError('fixed TAMU source header/first-row bound exceeded')
        return next(csv.reader([value]))
    with (root/names[0]).open('r',encoding='utf-8-sig',newline='') as stream:
        first_header=line(stream);labels=line(stream)
        if 'Date' not in labels or 'Time' not in labels:raise RuntimeError('original TAMU second-header Date/Time absent')
        pattern=re.compile(r'^Bus\s+(\d+)\s+#(\d+)\s+(MW|MVAR)$')
        matches=[pattern.fullmatch(label) for label in labels]
        keys=[(int(match[1]),int(match[2])) for match in matches if match and match[3]=='MW']
        wrong_units=sum(bool(match and match[3]!='MW') for match in matches)
        if not keys or wrong_units or len(set(keys))!=len(keys):raise RuntimeError('TAMU contribution keys or MW units differ')
        counts={}
        for bus,load in keys:counts[bus]=counts.get(bus,0)+1
        first_data=line(stream)
        if len(first_data)!=len(labels):raise RuntimeError('first TAMU row/header width differs')
        report['load_header']=dict(first_header_columns=len(first_header),second_header_columns=len(labels),
            date_index=labels.index('Date'),time_index=labels.index('Time'),
            metadata_labels=labels[:5],MW_contribution_columns=len(keys),distinct_BUS_I=len(counts),
            multiple_contribution_bus_count=sum(count>1 for count in counts.values()),
            maximum_contributions_per_bus=max(counts.values()),duplicate_contribution_keys=0,
            first_calendar_label=dict(Date=first_data[labels.index('Date')],Time=first_data[labels.index('Time')]))
    report.update(state='TAMU_LOAD_EXACT_SOURCE_METADATA_OBSERVED_ONLY',
        calendar_continuity_observed=False,training_missingness_observed=False,static_tables_read=False,
        first_data_other_cells_mechanically_tokenized_not_numerically_parsed=True)
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode('utf-8'))>16384:raise RuntimeError('TAMU metadata response bound exceeded')
print(encoded)
'''


if __name__ == "__main__":
    print(json.dumps(dict(state="LOCAL_METADATA_SCOPE_ONLY", source_roots=SOURCE_ROOTS, inputs=INPUTS,
        response_bytes_max=16384, source_export="REMOTE_SOURCE", remote_requests=0), sort_keys=True))
