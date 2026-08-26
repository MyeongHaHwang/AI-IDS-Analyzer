"""Measurement-environment capture (stored with every experiment artefact).

Collects OS/kernel, CPU model, core counts, RAM, Python and package
versions, BLAS/OpenMP configuration, thread counts, CPU affinity,
frequency governor / turbo state, GPU inventory, seeds, and the exact
command line. `git_revision` is null: git is not installed on this host
(recorded in reports/COMNET_INITIAL_STATE.md).
"""
from __future__ import annotations

import os
import platform
import subprocess
import sys
import time
from pathlib import Path


def _read(path: str) -> str | None:
    try:
        return Path(path).read_text().strip()
    except OSError:
        return None


def capture_environment(extra: dict | None = None) -> dict:
    import numpy
    import psutil

    cpu_model = None
    for line in Path("/proc/cpuinfo").read_text().splitlines():
        if line.startswith("model name"):
            cpu_model = line.split(":", 1)[1].strip()
            break

    pkgs = {}
    for mod in ("numpy", "pandas", "sklearn", "xgboost", "lightgbm",
                "catboost", "dpkt", "scapy", "psutil", "joblib", "torch"):
        try:
            pkgs[mod] = __import__(mod).__version__
        except Exception:
            pkgs[mod] = None

    blas = None
    try:
        from threadpoolctl import threadpool_info
        blas = threadpool_info()
    except Exception:
        try:
            cfg = numpy.__config__.show(mode="dicts")  # numpy >= 1.26
            blas = cfg.get("Build Dependencies", {}).get("blas")
        except Exception:
            blas = "unavailable"

    gpus = None
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total,driver_version",
             "--format=csv,noheader"], capture_output=True, text=True, timeout=5)
        gpus = out.stdout.strip().splitlines() if out.returncode == 0 else None
    except Exception:
        gpus = None

    env = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "hostname": platform.node(),
        "os": f"{platform.system()} {platform.release()}",
        "kernel_version": platform.version(),
        "cpu_model": cpu_model,
        "cpu_physical_cores": psutil.cpu_count(logical=False),
        "cpu_logical_cores": psutil.cpu_count(logical=True),
        "ram_total_bytes": psutil.virtual_memory().total,
        "python": sys.version,
        "python_executable": sys.executable,
        "packages": pkgs,
        "blas_openmp": blas,
        "thread_env": {k: os.environ.get(k) for k in
                       ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS",
                        "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS")},
        "cpu_affinity": sorted(os.sched_getaffinity(0)),
        "frequency_governor": _read(
            "/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor"),
        "turbo_no_turbo": _read("/sys/devices/system/cpu/intel_pstate/no_turbo"),
        "gpus_present_but_unused": gpus,
        "git_revision": None,
        "command": " ".join(sys.argv),
        # Shared-workstation disclosure: background processes are not
        # fully controllable; the 1/5/15-min load average at measurement
        # time is recorded so runs on a loaded host are identifiable.
        "loadavg_1_5_15": list(os.getloadavg()),
    }
    if extra:
        env.update(extra)
    return env


def set_single_thread(pin_cores=None) -> dict:
    """Force single-threaded model/BLAS execution; optionally pin the
    process to an explicit core set.

    The model/BLAS thread count is always 1. Component benchmarks pin to
    one core; pipeline cells pin to two cores so the replay producer and
    the single inference worker do not time-share one core (documented
    in every artefact's thread_state record).

    Must be called before numpy/sklearn are imported to be fully
    effective, so runner scripts call it at the very top.
    """
    for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
              "NUMEXPR_NUM_THREADS"):
        os.environ[k] = "1"
    if isinstance(pin_cores, int):
        pin_cores = [pin_cores]
    applied = {"model_blas_threads": 1, "pinned_cores": None}
    if pin_cores:
        try:
            os.sched_setaffinity(0, set(pin_cores))
            applied["pinned_cores"] = sorted(pin_cores)
        except OSError:
            applied["pinned_cores"] = "unsupported"
    return applied
