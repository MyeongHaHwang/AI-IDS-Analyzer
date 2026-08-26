import sys
import copy
import logging
try:
    import cuml
    from cuml.svm import SVC
    import cupy as cp
except:
    from sklearn.svm import SVC
    import numpy as cp
    cp.asnumpy = lambda x: x
from sklearn.model_selection import train_test_split
from sklearn import metrics
from sklearn.preprocessing import MinMaxScaler
from sklearn.preprocessing import StandardScaler
from algorithms.algorithm import Algorithm

class Svm(Algorithm):
    def __init__(self, name, conf):
        super().__init__(name, conf)

    # Please implement the following functions
    # Concerning dataset, refer to the class TrainingSet
    def learning(self, windows):
        conf = self.conf
        self.scale, dataset = windows.get_dataset(conf, scaler="minmax")
        labels = windows.get_labels(conf, dl=False)
        logging.info("# of dataset: {}, # of labels: {}".format(len(dataset), len(labels)))

        self.classifier = SVC(kernel='rbf', C=1.0, gamma='scale', verbose=True, probability=True)

        dataset = cp.asarray(dataset)
        labels = cp.asarray(labels)

        try:
            self.classifier.fit(dataset, labels)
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
            pred = self.classifier.predict_proba(test)
            pred = cp.asnumpy(pred)
            ret = self.classifier.predict(test)
            ret = cp.asnumpy(ret)
            logging.debug("label: {}, pred: {}".format(label, pred))
            return ret, [pred[0]]
        else:
            return [0], [0, 1]
