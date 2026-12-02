#!/bin/bash
# runs INSIDE nvcr.io/nvidia/pytorch container; source + build live in /data/triton (mounted)
set -x
cd /data/triton
[ -d triton ] || git clone --recursive https://github.com/triton-hydro/triton.git
cd triton && git log -1 --format="%H %cd" ; nvcc --version | tail -2; which mpicxx mpicc; ls /opt/hpcx 2>/dev/null | head -3
rm -rf build && mkdir build && cd build
cmake .. -DBACKEND=CUDA -DCMAKE_CUDA_ARCHITECTURES=121 2>&1 | tail -40
ls; (./triton_build.sh 2>&1 || make -j16 2>&1) | tail -60
ls -la triton.exe && echo TRITON_BUILD_OK || echo TRITON_BUILD_FAIL
