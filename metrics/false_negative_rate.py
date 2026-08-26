import os, sys, logging
import pathlib
fpath = pathlib.Path(__file__).parent.resolve()
root_directory = os.path.abspath("{}/../..".format(fpath))
from metrics.metric import Metric


class FalseNegativeRate(Metric):
    """False Negative Rate = FN / (FN + TP).

    Reviewer 2 (R2-5) flagged FNR as the more critical security metric: it
    measures how many malicious windows slip past the IDS undetected.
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
        fn = 0
        tp = 0
        for window in windows:
            true_label = window.get_label(conf)
            pred_label = window.get_labeled(conf, aname)
            true_attack = true_label not in ["benign", 0]
            pred_attack = pred_label not in ["benign", 0]
            if true_attack:
                if pred_attack:
                    tp += 1
                else:
                    fn += 1
        denom = fn + tp
        val = round(fn / denom * 100.0, 2) if denom > 0 else 0.0
        self.values[aname] = val
        return val
