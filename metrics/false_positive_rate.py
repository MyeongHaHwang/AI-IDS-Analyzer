import os, sys, logging
import pathlib
fpath = pathlib.Path(__file__).parent.resolve()
root_directory = os.path.abspath("{}/../..".format(fpath))
from metrics.metric import Metric


class FalsePositiveRate(Metric):
    """False Positive Rate = FP / (FP + TN).

    Reviewer 2 (R2-5) requested security-grained error reporting beyond F1.
    FPR captures how many benign windows are wrongly flagged as malicious,
    which drives operator alert fatigue.
    """

    def __init__(self, name, conf):
        super().__init__(name, conf)

    def get_init_value(self):
        return 0.0

    def get_unit(self):
        return "%"

    def evaluate(self, windows, amodel):
        conf = self.conf
        aname = amodel.get_name()
        fp = 0
        tn = 0
        for window in windows:
            true_label = window.get_label(conf)
            pred_label = window.get_labeled(conf, aname)
            true_benign = true_label in ["benign", 0]
            pred_benign = pred_label in ["benign", 0]
            if true_benign:
                if pred_benign:
                    tn += 1
                else:
                    fp += 1
        denom = fp + tn
        val = round(fp / denom * 100.0, 2) if denom > 0 else 0.0
        self.values[aname] = val
        return val
