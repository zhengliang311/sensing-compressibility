# TAMU portable native-reader route

The newly observed GPU2 interpreter imports Python 3.11.15, pandas 3.0.2, NumPy 2.4.4 and SciPy 1.17.1 on glibc 2.39. This establishes a real, historically documented reader candidate; it does not identify the original cache producer or demonstrate a complete cache load. The gateway environment must not be copied as a portable environment for the glibc 2.17 compute nodes.

## Supported binary candidates

The [PyPI pandas 3.0.2 CPython 3.11 x86-64 wheel](https://pypi.org/project/pandas/3.0.2/#files) requires glibc 2.24 or newer, so it is not the compute-node route. The conda-forge release metadata instead provides these Linux x86-64 candidates, all explicitly depending on `__glibc >=2.17,<3.0.a0`:

- [Python 3.11.15](https://api.anaconda.org/release/conda-forge/python/3.11.15): `python-3.11.15-hd63d673_0_cpython.conda`.
- [pandas 3.0.2](https://api.anaconda.org/release/conda-forge/pandas/3.0.2): `pandas-3.0.2-py311h8032f78_0.conda`; NumPy ≥1.26 and <3; CPython 3.11 ABI.
- [NumPy 2.4.4](https://api.anaconda.org/release/conda-forge/numpy/2.4.4): `numpy-2.4.4-py311h2e04523_0.conda`; CPython 3.11 ABI and BLAS/LAPACK runtime dependencies.
- [SciPy 1.17.1](https://api.anaconda.org/release/conda-forge/scipy/1.17.1): `scipy-1.17.1-py311hbe70eeb_0.conda`; Python ≥3.11,<3.12 and NumPy ≥1.25.2,<2.7, compatible with the candidate above.

SciPy is not required merely to import pandas. It is required for this complete cache reader because the existing cache contract includes five SciPy sparse graph layers and an ordered sparse `W_layer5` list. No PyArrow or unrelated pandas optional-analysis packages are justified by the present evidence. The selected metadata and full direct requirements are retained in `logs/tamu_py311_pd302_glibc217_package_metadata_20261023_r1.json`.

## Next software-only action

First close the complete transitive conda-forge dependency set for `linux-64` and the target virtual constraint `__glibc=2.17`, including the CPython 3.11 ABI, compiler runtime, BLAS/LAPACK, dateutil and its dependencies. The solve must target the compute-node libc, not inherit the downloading gateway's glibc 2.39. Keep actual filenames, builds, sizes, URLs and dependency requirements in a small reviewed manifest. This metadata finding is not yet a complete environment solution.

The local entry `scripts/revision/resolve_tamu_py311_reader_glibc217_once_20261023_r1.py --resolve-only` was initially prepared for main and independent review. It permits one fixed GPU2 request, checks the known base conda path within that command, and uses a new server-side metadata cache and absent reader prefix. It fixes `CONDA_SUBDIR=linux-64`, `CONDA_OVERRIDE_GLIBC=2.17`, `CONDA_OVERRIDE_ARCHSPEC=x86_64` and empty `CONDA_OVERRIDE_CUDA`; it must not choose binaries using GPU2-specific CPU/CUDA capabilities. Only `conda create --dry-run --json` is run. The full native output remains server-side; the returned selected dependency closure is limited to 32 KiB and excludes filelists and digest fields. Any failure, incomplete LINK/FETCH closure, actual target-prefix creation or package archive appearance holds the route with no later request or retry. Its subsequent sole execution is recorded below; it must not be replayed.

Only after that review may a separately named offline-provisioning work order obtain the official packages on an approved internet-connected gateway and install an independent reader prefix. Package archives stay server-side; no existing shared or Stage2 environment is modified or borrowed. The old pandas 2.3.2 attempt, failed pilot identities and all prior results remain intact.

The first compute-node use must be a new Scheduleurm software/reader-only task with measured resources: establish native imports and then, under a separately reviewed exact cache scope, test the original full-cache contract without changing constructors or pickle states. Import success alone is not cache compatibility. No eigenproblem, L5 collapse or other frozen numerical calculation may be run in this new Python 3.11 environment.

If the native reader succeeds, decide and review the smallest lossless server-side materialization needed by the unchanged Python 3.10/NumPy 2.1.3/SciPy 1.13.1 numerical consumer. Preserve the original float64 values, physical/time axes and their order, missing-value semantics, sparse shapes/data/indices/indptr and ordered L5 slices. That step is not performed or granted merely by the package-metadata finding; it needs its own concrete scientific-equivalence and execution review before the two pilots, then any remaining panel, can proceed. Existing accepted baselines are not rewritten or reclassified.

## Current limit

Supported glibc 2.17 binary candidates exist, so there is no present reason to attempt an unsupported Python 3.10 build of pandas 3 or a constructor/state patch. Compute-node native operation and actual cache compatibility remain unobserved. No archive download, installation, remote HPC request, queue action, cache read or conversion was performed in this metadata preparation.

## Actual dependency plan

After main and independent source review, the sole GPU2 dry-run completed with Python/remote/solver exit0 and empty stderr. It selected39 unique packages totaling103981526 bytes; the complete LINK/FETCH plan retains the four fixed versions and the target Linux64/glibc2.17/generic CPU constraints. The12,277-byte returned report is `logs/tamu_py311_reader_glibc217_resolution_20261023_r1.report.json`; the45,725-byte original dry-run output remains server-side. Actual Python and SciPy builds differ from the illustrative metadata candidates, so the actual39-package closure, not those examples, determines later acquisition.

No package archive was downloaded and no target environment was created. This closes software dependency planning only. A new reviewed acquisition/install entry must keep archives server-side and use an independent reader prefix without changing the original numerical or Stage2 environments. Original compute imports and the exact full-cache reader remain new Scheduleurm tasks before any conversion or scientific pilot can be released. The completed resolution identity is retired; no repeated solver run is needed.
