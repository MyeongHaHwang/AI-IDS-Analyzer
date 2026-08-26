import os, sys, logging
import pathlib
fpath = pathlib.Path(__file__).parent.resolve()
root_directory = os.path.abspath("{}/../..".format(fpath))
from metrics.metric import Metric

class LearningTime(Metric):
    def __init__(self, name, conf):
        super().__init__(name, conf)

    # Please implement the following functions
    def get_init_value(self):
        # TODO: Implement the following statement to display the result
        return 0

    def get_unit(self):
        return "s"

    def evaluate(self, windows, amodel):
        # TODO: Implement the procedure to evaluate the model
        aname = amodel.get_name()
        val = windows[0].get_learning_time(aname)
        self.values[aname] = val
        return val


