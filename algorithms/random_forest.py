import sys
import copy
import logging
import numpy as np
from joblib import parallel_backend
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import StandardScaler
from algorithms.algorithm import Algorithm
from algorithms.algorithm import TQDMProgressBar

class RandomForest(Algorithm):
    def __init__(self, name, conf):
        super().__init__(name, conf)

    # Please implement the following functions
    # Concerning dataset, refer to the class TrainingSet
    def learning(self, windows):
        conf = self.conf
        self.scale, dataset = windows.get_dataset(conf, scaler=self.get_scaler_name("standard"))
        labels = windows.get_labels(conf, dl=False)

        hp = self.get_hyperparameters({"n_estimators": 100})
        self.classifier = RandomForestClassifier(**hp)
        try:
            self.classifier = self.classifier.fit(dataset, labels)
            logging.info("  => Classifier based on {} is generated".format(self.get_name()))
        except:
            self.classifier = None
            logging.info("  => Classifier based on {} is not generated".format(self.get_name()))

    def detection(self, window):
        test = window.get_code()
        test = self.scale.transform(test.reshape(1, -1))
        if self.classifier:
            pred = self.classifier.predict_proba(test)
            ret = self.classifier.predict(test)
            logging.debug("ret: {}, pred: {}".format(ret, pred))
            return ret, [pred[0]]
        else:
            return [0]
