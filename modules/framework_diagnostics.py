"""Framework-level diagnostics.

Reviewer 1 raised two concerns this module answers:

* R1-C1: The 2025 manuscript over-emphasised algorithm benchmarking. The
  framework itself needs to be the artifact under test, with measurable
  internal behaviour.
* R1-C2: The conclusion claimed the analyzer enables a "comprehensive"
  evaluation, but the paper only reported dataset-level results.

`FrameworkDiagnostics` records per-stage wall-clock latency, RSS memory
deltas, and sample counts for every framework module (feature extraction,
dataset loading, model training, model inference, result reporting). The
record is dumped as JSON at the end of a run so it can be referenced as
internal evidence rather than just per-dataset detection scores.
"""

import json
import logging
import os
import time

try:
    import psutil
    _proc = psutil.Process(os.getpid())
except Exception:
    _proc = None


def _rss_mb():
    if _proc is None:
        return None
    try:
        return round(_proc.memory_info().rss / (1024 * 1024), 2)
    except Exception:
        return None


class FrameworkDiagnostics:
    """Record stage-level timing and resource usage for the pipeline."""

    def __init__(self, prefix=None):
        self.prefix = prefix or "framework"
        self.records = []
        self.context = {}

    def begin(self, stage):
        self.context[stage] = {
            "stage": stage,
            "start_ts": time.time(),
            "start_rss_mb": _rss_mb(),
        }
        logging.info("[diag] begin stage={}".format(stage))

    def end(self, stage, **details):
        ctx = self.context.pop(stage, None)
        if ctx is None:
            logging.warning("[diag] end called without matching begin: {}".format(stage))
            return
        end_ts = time.time()
        end_rss = _rss_mb()
        record = {
            "stage": stage,
            "elapsed_sec": round(end_ts - ctx["start_ts"], 4),
            "start_rss_mb": ctx["start_rss_mb"],
            "end_rss_mb": end_rss,
            "rss_delta_mb": (
                round(end_rss - ctx["start_rss_mb"], 2)
                if end_rss is not None and ctx["start_rss_mb"] is not None
                else None
            ),
        }
        record.update(details or {})
        self.records.append(record)
        logging.info("[diag] end stage={} elapsed={}s details={}".format(
            stage, record["elapsed_sec"], details))

    def annotate(self, **details):
        if self.records:
            self.records[-1].update(details)

    def dump(self):
        path = "{}-framework-diagnostics.json".format(self.prefix)
        try:
            with open(path, "w") as of:
                json.dump({
                    "prefix": self.prefix,
                    "records": self.records,
                }, of, indent=2, default=str)
            logging.info("[diag] wrote {}".format(path))
        except Exception as e:
            logging.warning("[diag] failed to write diagnostics: {}".format(e))
        return path
