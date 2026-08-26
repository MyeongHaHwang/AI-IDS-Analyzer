import os, sys, logging
import pathlib
fpath = pathlib.Path(__file__).parent.resolve()
root_directory = os.path.abspath("{}/../..".format(fpath))
from metrics.metric import Metric
from sklearn import metrics as m

class Accuracy(Metric):
    def __init__(self, name, conf):
        super().__init__(name, conf)

    # Please implement the following functions
    def get_init_value(self):
        # TODO: Implement the following statement to display the result
        return 0.0

    def get_unit(self):
        return "%"

    def evaluate(self, windows, amodel):
        # TODO: Implement the procedure to evaluate the model
        conf = self.conf
        task = conf.get("task", "multi")
        aname = amodel.get_name()
        test_labels = []
        predicted_labels = []

        for window in windows:
            test_labels.append(window.get_label(conf))
            predicted_labels.append(window.get_labeled(conf, aname))

        if task == "multi":
            avg = "macro"
        else:
            avg = "average"
        val = round(m.accuracy_score(test_labels, predicted_labels), 4) * 100
        self.values[aname] = val
        return val
