# TAMU independent reader: first archive acquisition and offline installation sequence

The accepted actual plan contains 39 conda-forge archives, totaling 103,981,526 bytes, for Python 3.11.15, pandas 3.0.2, NumPy 2.4.4 and SciPy 1.17.1 on Linux x86-64/glibc 2.17. Use the exact builds, URLs and sizes in logs/tamu_py311_reader_glibc217_resolution_20261023_r1.report.json, with its main and independent acceptances. The completed dependency solve is not repeated.

## First action: GPU2 acquisition only

scripts/revision/acquire_tamu_py311_reader_archives_once_20261025_r1.py --acquire-only is prepared for main and independent review. It permits one pinned GPU2 command and creates the new exclusive server directory /home/erzhu419/sensing-compressibility-v10k/tamu_reader_archives_20261025_r1. It downloads only the 39 accepted HTTPS URLs into archives/, using exclusive files and accepted byte counts. It retains the manifest, intent, per-package completions and final or partial record there. A small returned summary identifies the exact package paths and totals; archive bodies never enter local disk. There is no installation, new dependency solve, existing-environment change or TAMU-cache read.

The local intent is consumed before Session establishment; the remote intent precedes the first HTTPS request. Any incomplete or uncertain action preserves its evidence and stops. This identity is not retried, and a new destination must not be used to disguise a retry. A completed size-bound download establishes acquisition only, not native operation or complete-cache compatibility.

## Next action: separately reviewed offline transfer and independent prefix

After actual acquisition is accepted, prepare one linked installation entry. First observe only the necessary exact HPC destination occupancy and available installer path. An HPC conda executable able to install .conda archives is not established by the GPU2 solve; do not guess it or copy the gateway's glibc 2.39 environment. Select one new, independent reader root only after that concrete check. Do not borrow a Stage2 prefix or modify the original Python 3.10 numerical environment.

The existing authenticated transfer pattern can relay each original GPU2 archive directly between session.gateway.open_sftp() and session.hpc.open_sftp(): source stat must match its accepted size, destination is exclusive wx, chunks are at most 1 MiB, and destination stat must match. The archive bytes are in bounded RAM, never local files. The old pandas 2.3.2 relay hardcodes a consumed source and destination and must not be invoked or modified; the new linked entry needs only the 39 actual source/destination paths and sizes. Keep the same connections, retain partial counts, and stop on the first uncertain transfer without reconnecting or replaying it.

An exclusive HPC @EXPLICIT file should list only file:// URLs for those new, completed HPC archive paths. With an actually observed compatible conda installer, the intended installation form is conda create --offline --prefix <independent-reader-prefix> --file <explicit-file> --yes --no-default-packages, with a new package-cache directory and no remote resolution. The concrete paths, installer, occupancy and command still require their own source review before execution. No six-node installation or shared-prefix availability is inferred from old path visibility.

## Reader and scientific dependencies

Use Scheduleurm for the first compute-node native imports and then the separately reviewed exact full-cache reader. Establish visibility on the actual using node; install a single independent prefix first, and only measure further node visibility when it changes placement. A nonshared prefix can support a fixed qualified reader/converter node rather than six large installations.

Only a successful complete native-cache read can release a reviewed, one-time lossless server-side materialization. Preserve float64 values, axes, ID types and order, missing values, sparse shapes/data/indices/indptr and the ordered L5 slices. Numerical consumption then returns to the unchanged Python 3.10.14/NumPy 2.1.3/SciPy 1.13.1 environment: two new L5 pilots first, followed by the respective remaining 9 and 12 coordinates only after scientific acceptance. The new Python 3.11 reader is not a replacement spectral runtime, and existing accepted baselines remain unchanged.

At preparation, no acquisition, transfer, installation, queue action, cache read, conversion or numerical calculation has occurred.
