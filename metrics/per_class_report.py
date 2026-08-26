import os, sys, logging
import pathlib
fpath = pathlib.Path(__file__).parent.resolve()
root_directory = os.path.abspath("{}/../..".format(fpath))
from metrics.metric import Metric


class PerClassReport(Metric):
    """Per-attack-class precision/recall/FNR breakdown.

    Reviewer 1 (R1-C2) asked for framework-level diagnostic evidence and
    Reviewer 2 (R2-5) asked for error-type granularity. A single F1 hides
    which attack classes are leaking through. This metric records, for each
    attack class observed in the test set, the count of true labels, the
    count of correct predictions, and the per-class FN. The reporter
    serializes the dict per algorithm to a sidecar JSON.
    """

    def __init__(self, name, conf):
        super().__init__(name, conf)

    def get_init_value(self):
        return {}

    def get_unit(self):
        return ""

    def evaluate(self, windows, amodel):
        conf = self.conf
        aname = amodel.get_name()
        per_class = {}
        for window in windows:
            true_label = window.get_label(conf)
            pred_label = window.get_labeled(conf, aname)
            key = str(true_label)
            if key not in per_class:
                per_class[key] = {"support": 0, "tp": 0, "fn": 0, "predicted": 0}
            per_class[key]["support"] += 1
            if true_label == pred_label:
                per_class[key]["tp"] += 1
            else:
                per_class[key]["fn"] += 1
            pkey = str(pred_label)
            if pkey not in per_class:
                per_class[pkey] = {"support": 0, "tp": 0, "fn": 0, "predicted": 0}
            per_class[pkey]["predicted"] += 1
        for k in per_class:
            row = per_class[k]
            support = row["support"]
            row["recall"] = round(row["tp"] / support * 100.0, 2) if support > 0 else 0.0
            row["fnr"] = round(row["fn"] / support * 100.0, 2) if support > 0 else 0.0
            predicted = row["predicted"]
            row["precision"] = round(row["tp"] / predicted * 100.0, 2) if predicted > 0 else 0.0
        self.values[aname] = per_class
        return per_class

    def print(self, aname):
        per_class = self.get_value(aname) or {}
        if not per_class:
            print("  - {}: (no data)".format(self.get_name()))
            return
        print("  - {}:".format(self.get_name()))
        for cls in sorted(per_class.keys()):
            row = per_class[cls]
            print(
                "      [{}] support={} tp={} fn={} precision={}% recall={}% fnr={}%".format(
                    cls,
                    row["support"],
                    row["tp"],
                    row["fn"],
                    row["precision"],
                    row["recall"],
                    row["fnr"],
                )
            )
