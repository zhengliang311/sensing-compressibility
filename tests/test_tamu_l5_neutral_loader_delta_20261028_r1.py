"""FIRST two fixed neutral-loader fixtures; only small RAM NPY/NPZ and JSON."""
from contextlib import ExitStack
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np
import pandas
import scipy.sparse as sparse

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts/revision"))
import tamu_l5_neutral_loader_20261028_r1 as loader


def manifest_for(key,N=None,T=None):
    item=loader.CASES[key];N=item["N"] if N is None else N;T=item["T"] if T is None else T
    return dict(schema=loader.SCHEMA,case=key,source_cache=item["source_cache"],source_bytes=item["source_bytes"],N=N,T=T,signal=item["signal"],
        dense={name:dict(file=name+".npy",dtype="float64",shape=[T] if name=="total_load_mw" else [T,N],order="CF" if name=="total_load_mw" else item["order"])
            for name in ("X","X_raw","total_load_mw")},
        coords=dict(index_file="coords_index.npy",index_dtype="int64",index_name="BUS_I",columns=loader.COLUMNS,columns_name="bus_fields"),
        dates=dict(file="dates.npy",dtype="datetime64[us]",timezone=None,name="clock",freq="h"),
        graphs=loader.GRAPHS,road_dist_alias=True,layer5_files=loader.LAYER5,meta_file="meta.json")


def ram_case(key):
    manifest=manifest_for(key,3,4);order=loader.CASES[key]["order"]
    values=np.arange(12,dtype=np.float64).reshape(4,3)
    dense=np.array(values,order=order)
    arrays={"X.npy":dense,"X_raw.npy":np.array(values+.25,order=order),"total_load_mw.npy":np.arange(4,dtype=np.float64),
        "coords_index.npy":np.array([101,103,107],dtype=np.int64),"coords_BUS_AREA.npy":np.array([1,1,2],dtype=np.int64),
        "coords_BASE_KV.npy":np.array([110.,220.,110.]),"coords_ZONE.npy":np.array([1,2,3],dtype=np.int64),
        "dates.npy":np.arange(np.datetime64("2020-01-01T00","h"),np.datetime64("2020-01-01T04","h")).astype("datetime64[us]")}
    primitives={}
    for name,value in arrays.items():
        stream=io.BytesIO();np.save(stream,value,allow_pickle=False);primitives[name]=stream.getvalue()
    matrices={}
    for index,name in enumerate(["W_road.npz","W_corr.npz","W_mi.npz","W_gran.npz"]+loader.LAYER5):
        matrix=sparse.csr_matrix((np.array([index+1.,index+2.]),np.array([1,2],dtype=np.int32),np.array([0,1,2,2],dtype=np.int32)),shape=(3,3))
        stream=io.BytesIO();sparse.save_npz(stream,matrix);matrices[name]=(matrix,stream.getvalue())
    meta=dict(N=3,T=4,signal=loader.CASES[key]["signal"],system="power",time_window="fixture",year=2020)
    if key=="tamu_v2k":meta["noise_rel"]=.005
    return manifest,arrays,primitives,matrices,meta


class FirstNeutralLoaderContracts(unittest.TestCase):
    def assemble_ram(self,key):
        manifest,arrays,primitives,matrices,meta=ram_case(key);array_reads=[];graph_reads=[]
        numpy_load,scipy_load=np.load,sparse.load_npz
        def load_array(path,**kwargs):
            if hasattr(path,"read"):return numpy_load(path,**kwargs)
            name=Path(path).name;array_reads.append(name)
            self.assertIs(kwargs.get("allow_pickle"),False)
            return numpy_load(io.BytesIO(primitives[name]),**kwargs)
        def load_graph(path):
            name=Path(path).name;graph_reads.append(name);return scipy_load(io.BytesIO(matrices[name][1]))
        with patch.object(np,"load",side_effect=load_array),patch.object(sparse,"load_npz",side_effect=load_graph),patch.object(
                Path,"open",side_effect=lambda *args,**kwargs:io.StringIO(json.dumps(meta))):
            cache=loader.assemble("RAM/"+key,manifest,np=np,pandas=pandas,sparse=sparse)
        self.assertCountEqual(array_reads,list(primitives));self.assertEqual(len(array_reads),8)
        self.assertEqual(graph_reads,["W_road.npz","W_corr.npz","W_mi.npz","W_gran.npz"]+loader.LAYER5)
        return manifest,arrays,matrices,meta,cache

    def test_complete_eight_primitive_sixteen_csr_roundtrip_layout_axes_meta_and_alias(self):
        for key in loader.CASES:
            manifest,arrays,matrices,meta,cache=self.assemble_ram(key)
            for name in ("X","X_raw","total_load_mw"):
                np.testing.assert_array_equal(cache[name],arrays[name+".npy"])
                self.assertEqual(loader.array_order(cache[name]),manifest["dense"][name]["order"])
            np.testing.assert_array_equal(cache["coords"].index.to_numpy(),arrays["coords_index.npy"])
            self.assertEqual((cache["coords"].index.name,cache["coords"].columns.name),("BUS_I","bus_fields"))
            self.assertEqual(list(cache["coords"].columns),[row["name"] for row in loader.COLUMNS])
            for row in loader.COLUMNS:np.testing.assert_array_equal(cache["coords"][row["name"]].to_numpy(),arrays[row["file"]])
            self.assertEqual((str(cache["dates"].dtype),cache["dates"].name,cache["dates"].freqstr),("datetime64[us]","clock","h"))
            np.testing.assert_array_equal(cache["dates"].to_numpy(),arrays["dates.npy"])
            self.assertEqual(cache["meta"],meta);self.assertIs(cache["W_road"],cache["W_dist"])
            for index,value in enumerate(cache["W_layer5"]):
                original=matrices[loader.LAYER5[index]][0]
                for field in ("data","indices","indptr"):np.testing.assert_array_equal(getattr(value,field),getattr(original,field))

    def test_fixed_manifest_and_once_only_original_runtime_software_result(self):
        manifest=manifest_for("tamu_load")
        with patch.object(Path,"open",return_value=io.StringIO(json.dumps(manifest))):self.assertEqual(loader.read_manifest("RAM"),manifest)
        bad=dict(manifest,dates=dict(manifest["dates"],dtype="datetime64[ns]"))
        with patch.object(Path,"open",return_value=io.StringIO(json.dumps(bad))):
            with self.assertRaisesRegex(ValueError,"microsecond"):loader.read_manifest("RAM")
        small,_arrays,_matrices,_meta,cache=self.assemble_ram("tamu_v2k")
        runtime=dict(loader.EXACT_CORE_RUNTIME,pandas="2.2.3")
        with patch.object(loader,"original_runtime",return_value=runtime),patch.object(loader,"read_manifest",return_value=small),patch.object(
                loader,"assemble",return_value=cache) as consume:
            report=loader.consumer_report("RAM/tamu_v2k")
        consume.assert_called_once()
        self.assertEqual((report["state"],report["runtime"]),(loader.SOFTWARE_STATE,runtime))
        self.assertTrue(report["complete_cache_contract_verified"])
        self.assertFalse(report["pickle_read"]);self.assertFalse(report["scientific_execution"]);self.assertFalse(report["scientific_acceptance"])
        self.assertEqual((report["native_array_files_loaded"],report["unique_csr_files_loaded"]),(8,16))
        self.assertLess(len(json.dumps(report).encode()),16384)


if __name__=="__main__":unittest.main()
