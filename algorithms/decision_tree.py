import sys
import copy
import logging
import numpy as np
from sklearn.tree import DecisionTreeClassifier
from sklearn.preprocessing import StandardScaler
from algorithms.algorithm import Algorithm

class DecisionTree(Algorithm):
    def __init__(self, name, conf):
        super().__init__(name, conf)

    # Please implement the following functions
    # Concerning dataset, refer to the class WindowSet
    def learning(self, windows):
        #dataset = copy.deepcopy(windows.get_dataset(target))
        conf = self.conf
        target = conf.get("target", "attack_name")
        self.scale, dataset = windows.get_dataset(conf, scaler="standard")
        #dataset = copy.deepcopy(dataset)
        labels = windows.get_labels(conf, dl=False)

        self.classifier = DecisionTreeClassifier(random_state=self.get_seed())

        try:
            self.classifier = self.classifier.fit(dataset, labels)
            logging.info("  => Classifier based on {} is generated".format(self.get_name()))
        except:
            self.classifier = None
            logging.info("  => Classifier based on {} is not generated".format(self.get_name()))

    def detection(self, window):
        test = window.get_code()
        test = np.array(test)
        test = self.scale.transform(test.reshape(1, -1))
        
        if self.classifier:
            pred = self.classifier.predict_proba(test)
            ret = self.classifier.predict(test)

            logging.debug("{}> pred: {}, ret: {}".format(self.get_name(), pred, ret))
            return ret, [pred[0]]
        else:
            logging.debug("{}> pred: {}, ret: {}".format(self.get_name(), pred, ret))
            return [0], [0, 1]
