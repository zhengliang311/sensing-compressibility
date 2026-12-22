"""Complete loader for only the two fixed lossless TAMU neutral caches."""
import argparse
import json
from pathlib import Path
import sys

SCHEMA="tamu_l5_neutral_20261028_r1"
SOFTWARE_STATE="TAMU_NEUTRAL_ORIGINAL_RUNTIME_SOFTWARE_CANDIDATE"
EXACT_CORE_RUNTIME=dict(python="3.10.14",numpy="2.1.3",scipy="1.13.1")
PYTHON=Path("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
NEUTRAL=Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/software_readers/tamu_py311_pd302_glibc217_20261025_r1/neutral_caches")/SCHEMA
CASES={
    "tamu_load":dict(N=1125,T=8784,signal="load_mw",source_cache="/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/data/path_b_cache_fullscale/tamu_full2016_N1125.pkl",source_bytes=174655419,order="F"),
    "tamu_v2k":dict(N=2000,T=8784,signal="voltage_pu",source_cache="/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/data/path_b_cache_fullscale/tamu_voltage_full2016_N2000.pkl",source_bytes=316739361,order="C"),
}
COLUMNS=[dict(name="BUS_AREA",file="coords_BUS_AREA.npy",dtype="int64"),dict(name="BASE_KV",file="coords_BASE_KV.npy",dtype="float64"),dict(name="ZONE",file="coords_ZONE.npy",dtype="int64")]
GRAPHS=dict(W_road="W_road.npz",W_dist="W_road.npz",W_corr="W_corr.npz",W_mi="W_mi.npz",W_gran="W_gran.npz")
LAYER5=["layer5_%02d.npz"%index for index in range(12)]


def read_manifest(case_dir):
    with (Path(case_dir)/"manifest.json").open(encoding="utf-8") as stream:manifest=json.load(stream)
    key=manifest.get("case")
    if key not in CASES:raise ValueError("only the two fixed TAMU neutral cases are supported")
    item=CASES[key];N,T=item["N"],item["T"]
    expected=dict(schema=SCHEMA,case=key,**{name:item[name] for name in ("source_cache","source_bytes","N","T","signal")},
        dense={name:dict(file=name+".npy",dtype="float64",shape=[T] if name=="total_load_mw" else [T,N],order="CF" if name=="total_load_mw" else item["order"])
            for name in ("X","X_raw","total_load_mw")},graphs=GRAPHS,road_dist_alias=True,layer5_files=LAYER5,meta_file="meta.json")
    if any(manifest.get(name)!=value for name,value in expected.items()):raise ValueError("fixed neutral identity/dense/graph mapping differs")
    coords,dates=manifest.get("coords",{}),manifest.get("dates",{})
    if (coords.get("index_file"),coords.get("index_dtype"),coords.get("index_name"),coords.get("columns"))!=("coords_index.npy","int64","BUS_I",COLUMNS):
        raise ValueError("fixed numeric physical-axis mapping differs")
    if (dates.get("file"),dates.get("dtype"),dates.get("timezone"))!=("dates.npy","datetime64[us]",None):raise ValueError("original microsecond date mapping differs")
    if any(value is not None and not isinstance(value,str) for value in (coords.get("columns_name"),dates.get("name"),dates.get("freq"))):
        raise ValueError("observed axis names/frequency must be retained, not inferred")
    if not all(name in dates for name in ("name","freq")) or "columns_name" not in coords:
        raise ValueError("conversion must observe date name/frequency and column-axis name")
    return manifest


def array_order(value):
    return "CF" if value.flags.c_contiguous and value.flags.f_contiguous else "F" if value.flags.f_contiguous else "C" if value.flags.c_contiguous else "NEITHER"


def assemble(case_dir,manifest,*,np,pandas,sparse):
    """Read every fixed primitive once, retaining values, order and road alias."""
    case_dir=Path(case_dir);N,T=manifest["N"],manifest["T"];cache={}
    def array(name,dtype,shape):
        value=np.load(case_dir/name,allow_pickle=False)
        if value.dtype!=np.dtype(dtype) or value.shape!=shape:raise ValueError("neutral dtype/axes differ: "+name)
        return value
    for name,item in manifest["dense"].items():
        value=array(item["file"],item["dtype"],tuple(item["shape"]))
        if array_order(value)!=item["order"]:raise ValueError("original dense F/C order differs: "+name)
        cache[name]=value
    axes=manifest["coords"];index=array(axes["index_file"],axes["index_dtype"],(N,))
    columns={item["name"]:array(item["file"],item["dtype"],(N,)) for item in axes["columns"]}
    coords=pandas.DataFrame(columns,index=pandas.Index(index,name=axes["index_name"]));coords.columns.name=axes["columns_name"]
    if str(coords.index.dtype)!="int64" or not coords.index.is_unique or any(str(coords[name].dtype)!=item["dtype"] for name,item in zip(coords.columns,axes["columns"])):
        raise ValueError("neutral reconstructed physical axis differs")
    date_info=manifest["dates"];date_array=array(date_info["file"],date_info["dtype"],(T,))
    dates=pandas.DatetimeIndex(date_array,name=date_info["name"],freq=date_info["freq"])
    if (str(dates.dtype)!=date_info["dtype"] or dates.tz is not None or not dates.is_unique or not dates.is_monotonic_increasing
            or dates.name!=date_info["name"] or dates.freqstr!=date_info["freq"]):raise ValueError("neutral dates unit/name/frequency differs; no implicit ns conversion allowed")
    cache.update(coords=coords,dates=dates)
    with (case_dir/manifest["meta_file"]).open(encoding="utf-8") as stream:meta=json.load(stream)
    meta_types=dict(N=int,T=int,signal=str,system=str,time_window=str,year=int)
    if manifest["case"]=="tamu_v2k":meta_types["noise_rel"]=float
    if not isinstance(meta,dict) or set(meta)!=set(meta_types) or any(type(meta[name]) is not kind for name,kind in meta_types.items()):
        raise ValueError("original scalar meta types differ")
    cache["meta"]=meta
    def graph(name):
        value=sparse.load_npz(case_dir/name)
        if (not isinstance(value,sparse.csr_matrix) or value.shape!=(N,N) or value.dtype!=np.dtype("float64")
                or value.indices.dtype!=np.dtype("int32") or value.indptr.dtype!=np.dtype("int32")):
            raise ValueError("original CSR type/dtype/axes differ: "+name)
        return value
    for name in ("W_road","W_corr","W_mi","W_gran"):cache[name]=graph(manifest["graphs"][name])
    cache["W_dist"]=cache["W_road"]
    cache["W_layer5"]=[graph(name) for name in manifest["layer5_files"]]
    return cache


def load_case(case_dir):
    import numpy as np
    import pandas
    import scipy.sparse as sparse
    manifest=read_manifest(case_dir)
    return assemble(case_dir,manifest,np=np,pandas=pandas,sparse=sparse)


def original_runtime():
    import numpy as np
    import pandas
    import scipy
    runtime=dict(python=sys.version.split()[0],numpy=np.__version__,scipy=scipy.__version__,pandas=pandas.__version__)
    if (Path(sys.executable).resolve()!=PYTHON.resolve() or any(runtime[name]!=value for name,value in EXACT_CORE_RUNTIME.items())
            or any(not Path(module.__file__).resolve().is_relative_to(PYTHON.parent.parent.resolve()/"lib/python3.10/site-packages") for module in (np,pandas,scipy))):
        raise RuntimeError("unchanged original Py310/NumPy2.1.3/SciPy1.13.1 environment required")
    return runtime


def consumer_report(case_dir):
    """Complete old-runtime load once; no original pickle reread or science."""
    runtime=original_runtime();manifest=read_manifest(case_dir)
    import numpy as np
    import pandas
    import scipy.sparse as sparse
    cache=assemble(case_dir,manifest,np=np,pandas=pandas,sparse=sparse)
    result=dict(state=SOFTWARE_STATE,schema=SCHEMA,case=manifest["case"],case_dir=str(Path(case_dir)),runtime=runtime,
        complete_cache_contract_verified=True,pickle_read=False,scientific_execution=False,new_hashes=False,
        dense={key:dict(dtype=str(cache[key].dtype),shape=list(cache[key].shape),order=array_order(cache[key])) for key in ("X","X_raw","total_load_mw")},
        coords=dict(index_dtype=str(cache["coords"].index.dtype),index_name=cache["coords"].index.name,columns=list(cache["coords"].columns),
            column_dtypes=[str(dtype) for dtype in cache["coords"].dtypes],columns_name=cache["coords"].columns.name),
        dates=dict(dtype=str(cache["dates"].dtype),name=cache["dates"].name,freq=cache["dates"].freqstr,timezone=None),
        graph_nnz={key:int(cache[key].nnz) for key in GRAPHS},road_dist_same_object=cache["W_road"] is cache["W_dist"],
        ordered_l5_nnz=[int(value.nnz) for value in cache["W_layer5"]],native_array_files_loaded=8,unique_csr_files_loaded=16,
        metadata_values_returned=False,conversion_performed_by_consumer=False,numerical_analysis_or_fitting=False,scientific_acceptance=False)
    if len(json.dumps(result,sort_keys=True,allow_nan=False).encode())>16384:raise RuntimeError("neutral software metadata exceeds16KiB")
    return result


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--software-check",action="store_true");parser.add_argument("--case-dir",type=Path)
    args=parser.parse_args(argv)
    if not args.software_check:return dict(state="TAMU_NEUTRAL_LOADER_PREPARED_NOT_EXECUTED"),0
    if args.case_dir is None or args.case_dir not in [NEUTRAL/key for key in CASES]:raise RuntimeError("only the fixed two neutral case directories may be consumed")
    return consumer_report(args.case_dir),0


if __name__=="__main__":
    try:report,code=main()
    except Exception as exc:report=dict(state="HOLD_TAMU_NEUTRAL_ORIGINAL_RUNTIME_SOFTWARE",error_type=type(exc).__name__,error=str(exc),scientific_acceptance=False);code=2
    print(json.dumps(report,sort_keys=True,allow_nan=False),flush=True);raise SystemExit(code)
