import sys
import copy
import logging
import numpy as np
import sklearn.linear_model
from sklearn.preprocessing import StandardScaler
from algorithms.algorithm import Algorithm

class LogisticRegression(Algorithm):
    def __init__(self, name, conf):
        super().__init__(name, conf)

    # Please implement the following functions
    # Concerning dataset, refer to the class TrainingSet
    def learning(self, windows):
        conf = self.conf
        self.scale, dataset = windows.get_dataset(conf, scaler="standard")
        labels = windows.get_labels(conf, dl=False)
        cnt = 0
        for l in labels:
            if l > 0:
                cnt += 1
        self.classifier = sklearn.linear_model.LogisticRegression(verbose=0, max_iter=1000, random_state=self.get_seed())
        try:
            self.classifier = self.classifier.fit(dataset, labels)
            logging.info("  => Classifier based on {} is generated".format(self.get_name()))
        except:
            self.classifier = None
            logging.info("  => Classifier based on {} is not generated".format(self.get_name()))

    def detection(self, window):
        conf = self.conf
        test = window.get_code()
        test = self.scale.transform(test.reshape(1, -1))
        label = window.get_label(conf)
        if self.classifier:
            ret = self.classifier.predict(test)
            pred = self.classifier.predict_proba(test)
            logging.debug("{}> pred: {}, ret: {}".format(self.get_name(), pred, ret))
            return ret, [pred[0]]
        else:
            return [0], [0, 1]
