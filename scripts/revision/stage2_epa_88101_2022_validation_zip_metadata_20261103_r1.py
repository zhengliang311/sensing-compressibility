"""One fixed EPA2022 ZIP metadata request, not validation-data construction."""
from pathlib import PurePosixPath

NAME = "stage2_epa_88101_2022_validation_zip_metadata_20261103_r1"
ARCHIVE = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/data/epa/hourly_pm25_2018_2024/raw/hourly_88101_2022.zip")
SOURCE = r'''
import csv,io,json,os,pathlib,re,socket,sys,zipfile
NAME='stage2_epa_88101_2022_validation_zip_metadata_20261103_r1'
ARCHIVE='/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/data/epa/hourly_pm25_2018_2024/raw/hourly_88101_2022.zip'
REQUIRED=('state_code','county_code','site_num','parameter_code','poc','units_of_measure','date_gmt','time_gmt','sample_measurement')

def inspect_archive(path):
 report=dict(schema=NAME,path=ARCHIVE,parameter='88101',archive_year=2022,
  metadata_complete=True,present=path.exists(),source_ready_for_new_binding=False,
  measurement_rows_read=False,measurement_values_parsed=False,training_arrays_read=False,
  future_archive_opened=False,archive_extracted_or_downloaded=False,source_modified=False,
  validation_input_constructed=False,scientific_execution=False)
 if not report['present']:
  report.update(state='EPA2022_METADATA_COMPLETE_SOURCE_ABSENT',bytes=None,header_read=False)
  return report
 report.update(regular_file=path.is_file(),bytes=path.stat().st_size)
 if not report['regular_file'] or report['bytes']<=0:
  report.update(state='EPA2022_METADATA_COMPLETE_SOURCE_NOT_USABLE_FILE',header_read=False)
  return report
 with path.open('rb') as handle:
  with zipfile.ZipFile(handle) as archive:
   entries=archive.infolist()
   candidates=[row for row in entries if not row.is_dir() and row.filename.lower().endswith('.csv')]
   if len(candidates)>16:raise RuntimeError('EPA2022 CSV metadata inventory exceeds fixed small scope')
   report.update(central_directory_entries=len(entries),csv_members=[dict(name=row.filename,uncompressed_bytes=row.file_size,compressed_bytes=row.compress_size) for row in candidates])
   exact=[row for row in candidates if pathlib.PurePosixPath(row.filename).name=='hourly_88101_2022.csv']
   if len(candidates)!=1 or len(exact)!=1:
    report.update(state='EPA2022_METADATA_COMPLETE_CSV_MEMBER_NOT_UNIQUE',header_read=False)
    return report
   member=exact[0]
   with archive.open(member) as stream:header=stream.readline(16385)
 if not header or len(header)>16384 or not header.endswith(b'\n'):
  raise RuntimeError('EPA2022 first CSV header incomplete/oversized')
 columns=next(csv.reader(io.StringIO(header.decode('utf-8-sig'))))
 normalized=[re.sub(r'[^0-9a-zA-Z]+','_',name.strip().lower()).strip('_') for name in columns]
 missing=[name for name in REQUIRED if name not in normalized]
 report.update(state='EPA2022_METADATA_COMPLETE_CSV_HEADER_ONLY',csv_member=member.filename,
  header_bytes=len(header),header_columns=columns,normalized_header_columns=normalized,
  missing_required_fields=missing,header_read=True,source_ready_for_new_binding=not missing)
 return report

def main():
 if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):
  raise RuntimeError('fixed EPA2022 source metadata host/account differs')
 report=inspect_archive(pathlib.Path(ARCHIVE));report.update(host='zndx',uid=1004,gid=1008)
 encoded=json.dumps(report,sort_keys=True,allow_nan=False)
 if len(encoded.encode())>16384:raise RuntimeError('EPA2022 metadata exceeds16KiB')
 print(encoded)

if __name__=='__main__':main()
'''


def workorder():
    return dict(schema=NAME, scope="one fixed new2022 ZIP stat/central-directory/exact CSV header only",
        path=ARCHIVE.as_posix(), path_state="CANDIDATE_FROM_EXISTING_PRODUCER_NOT_YET_OBSERVED",
        selected_host="zndx", uid=1004, gid=1008, timeout_seconds=35,
        stdout_max_bytes=16384, stderr_max_bytes=4096, maximum_header_bytes=16384,
        observation_rows_or_arrays=False, future_archives=False, downloads_or_route_changes=False,
        missing_source="metadata_complete True/source_ready_for_new_binding False; no download or replacement",
        post_metadata="Bind the newly observed archive size/member/header before any new validation construction; metadata alone is not accepted validation input.",
        retained_training_2021_reference=dict(path=ARCHIVE.with_name("hourly_88101_2021.zip").as_posix(), bytes=62926845,
            csv_member="hourly_88101_2021/hourly_88101_2021.csv", reobserve_stat_or_header=False),
        next_scientific_definition=dict(fixed_fitting="2018-2021 chosen stations/88101 stream POC/unit/physical axis and saved center/scale/order unchanged",
            validation_gmt_interval=["2022-01-01T00:00:00", "2023-01-01T00:00:00"],
            archive_boundary="Known2021 archive may contain2022 GMT tail;2022 archive may contain2023 GMT tail. Select2022 by GMT date/time before converting or using measurement values; retain raw exact-hour mask and no cross-stream averaging.",
            forbidden="No2023/2024 archive opening, validation-based qualification/POC change/centering/refitting or decoder/service computation.",
            service_requirements="Domain physical-unit thresholds/event endpoints/statistical design remain to be fixed; never copy PeMS requirements or639-replicate plan."))
