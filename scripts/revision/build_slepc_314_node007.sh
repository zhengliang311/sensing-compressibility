#!/usr/bin/env bash
#SBATCH --job-name=slepc314
#SBATCH --partition=gpu
#SBATCH --nodelist=node007
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=12
#SBATCH --mem=24G
#SBATCH --time=01:00:00
#SBATCH --output=logs/slepc314_%j.out
#SBATCH --error=logs/slepc314_%j.err

set -euo pipefail

ROOT="${ROOT:-/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007}"
SLEPC_DIR="${SLEPC_DIR:-/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2}"
PETSC_DIR="${PETSC_DIR:-/cm/shared/apps/petsc-3.14.0}"
PETSC_ARCH="${PETSC_ARCH:-test}"

cd "$ROOT"
mkdir -p logs

export SLEPC_DIR PETSC_DIR PETSC_ARCH
export PATH="$PETSC_DIR/$PETSC_ARCH/bin:$PATH"
export LD_LIBRARY_PATH="$SLEPC_DIR/$PETSC_ARCH/lib:$PETSC_DIR/$PETSC_ARCH/lib:${LD_LIBRARY_PATH:-}"
export MPICH_CC=/usr/bin/gcc
export MPICH_CXX=/usr/bin/g++
export MPICH_FC=/usr/bin/gfortran

pushd "$SLEPC_DIR" >/dev/null
./configure
popd >/dev/null
make -C "$SLEPC_DIR" clean
make -C "$SLEPC_DIR" -j "${SLURM_CPUS_PER_TASK:-12}"
make -C "$SLEPC_DIR" check

test -f "$SLEPC_DIR/$PETSC_ARCH/lib/libslepc.so"
grep -E '^#define SLEPC_VERSION_(MAJOR|MINOR|SUBMINOR)' "$SLEPC_DIR/include/slepcversion.h"
