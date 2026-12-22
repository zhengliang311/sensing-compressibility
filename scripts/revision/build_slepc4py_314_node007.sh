#!/usr/bin/env bash
#SBATCH --job-name=slepc4py314
#SBATCH --partition=gpu
#SBATCH --nodelist=node007
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=01:00:00
#SBATCH --output=logs/slepc4py314_%j.out
#SBATCH --error=logs/slepc4py314_%j.err

set -euo pipefail

ROOT="${ROOT:-/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007}"
PYTHON_BIN="${PYTHON_BIN:-/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python}"
PETSC_DIR="${PETSC_DIR:-/cm/shared/apps/petsc-3.14.0}"
PETSC_ARCH="${PETSC_ARCH:-test}"
SLEPC_DIR="${SLEPC_DIR:-/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2}"
SOURCE_DIR="${SOURCE_DIR:-/home/zhengliang01/scheduleurm_work/third_party/python-src}"
INSTALL_ROOT="${INSTALL_ROOT:-/home/zhengliang01/scheduleurm_work/python_pkgs}"
WORK_DIR="${WORK_DIR:-/home/zhengliang01/scheduleurm_work/third_party/python-build-314/${SLURM_JOB_ID}}"
SITE_DIR="$INSTALL_ROOT/slepc314-$SLURM_JOB_ID"

cd "$ROOT"
mkdir -p logs "$WORK_DIR" "$SITE_DIR"

export PETSC_DIR PETSC_ARCH SLEPC_DIR
export PATH="$PETSC_DIR/$PETSC_ARCH/bin:$PATH"
export LD_LIBRARY_PATH="$SLEPC_DIR/$PETSC_ARCH/lib:$PETSC_DIR/$PETSC_ARCH/lib:${LD_LIBRARY_PATH:-}"
export MPICH_CC=/usr/bin/gcc
export MPICH_CXX=/usr/bin/g++
export MPICH_FC=/usr/bin/gfortran
export TMPDIR="$WORK_DIR/tmp"
mkdir -p "$TMPDIR"

"$PYTHON_BIN" -m pip install \
  --no-deps \
  --no-build-isolation \
  --target "$SITE_DIR" \
  "$SOURCE_DIR/petsc4py-3.14.1.tar.gz"

PYTHONPATH="$SITE_DIR" "$PYTHON_BIN" -m pip install \
  --no-deps \
  --no-build-isolation \
  --target "$SITE_DIR" \
  "$SOURCE_DIR/slepc4py-3.14.0.tar.gz"

export PYTHONPATH="$SITE_DIR"
"$PYTHON_BIN" -c "import slepc4py; slepc4py.init([]); from petsc4py import PETSc; from slepc4py import SLEPc; print(PETSc.Sys.getVersion()); print(SLEPc.Sys.getVersion())"

ln -sfn "$SITE_DIR" "$INSTALL_ROOT/slepc314-current"
printf '%s\n' "$SITE_DIR" > "$INSTALL_ROOT/slepc314-current.path"
