import os, sys, logging
import pathlib
fpath = pathlib.Path(__file__).parent.resolve()
root_directory = os.path.abspath("{}/../..".format(fpath))
from metrics.metric import Metric

class TruePositive(Metric):
    def __init__(self, name, conf):
        super().__init__(name, conf)

    # Please implement the following functions
    def get_init_value(self):
        # TODO: Implement the following statement to display the result
        return 0

    def get_unit(self):
        return ""

    def evaluate(self, windows, amodel):
        # TODO: Implement the procedure to evaluate the model
        conf = self.conf
        aname = amodel.get_name()
        val = 0
        
        for window in windows:
            if window.get_label(conf) not in ["benign", 0]:
                if window.get_labeled(conf, aname) not in ["benign", 0]:
                    val += 1

        self.values[aname] = val
        return val


