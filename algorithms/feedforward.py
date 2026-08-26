import sys
import copy
import logging
import numpy as np
from algorithms.algorithm import Algorithm
from keras.models import Sequential
from keras.layers import Dense, Activation, Dropout
from keras.metrics import Recall, Precision
from sklearn.preprocessing import MinMaxScaler, StandardScaler

THRESHOLD=0.5
DEFAULT_DEFAULT_BATCH=256
DEFAULT_EPOCHS=50

class Feedforward(Algorithm):
    def __init__(self, name, conf):
        super().__init__(name, conf)
        self.num = {}
        self.num["training"] = {}
        self.num["testing"] = {}
        hp = self.get_hyperparameters({
            "hidden": [128, 128],
            "epochs": DEFAULT_EPOCHS,
            "batch": DEFAULT_DEFAULT_BATCH,
            "optimizer": "adam",
            "threshold": THRESHOLD,
        })
        self.hidden_layers = hp.get("hidden", [128, 128])
        self.epochs = int(hp.get("epochs", DEFAULT_EPOCHS))
        self.batch = int(hp.get("batch", DEFAULT_DEFAULT_BATCH))
        self.optimizer = hp.get("optimizer", "adam")
        self.threshold = float(hp.get("threshold", THRESHOLD))

    # Please implement the following functions
    # Concerning dataset, refer to the class TrainingSet
    def learning(self, windows):
        conf = self.conf
        task = conf.get("task", "multi")
        target = conf.get("target", "attack_name")
        self.scale, dataset = windows.get_dataset(conf, scaler="minmax")
        #dataset = copy.deepcopy(dataset)
        dataset = dataset.reshape((dataset.shape[0], 1, dataset.shape[1]))
        features = len(windows.get_feature_names())
        labels = windows.get_labels(conf, dl=True)

        nlabels = 0
        lst = []
        for l in labels:
            if l not in lst:
                lst.append(l)
                nlabels += 1

        self.classifier = Sequential()
        for units in self.hidden_layers:
            self.classifier.add(Dense(int(units), activation='relu'))
        if task == "binary" or nlabels == 2:
            self.classifier.add(Dense(1, activation='sigmoid'))
            lf = "binary_crossentropy"
        else:
            self.classifier.add(Dense(nlabels, activation='softmax'))
            lf = "sparse_categorical_crossentropy"
        self.classifier.compile(loss=lf, optimizer=self.optimizer, metrics=['accuracy'])
        try:
            self.classifier.fit(dataset, labels, epochs=self.epochs, batch_size=self.batch, verbose=1)
            logging.info("  => Classifier based on {} is generated".format(self.get_name()))
        except:
            self.classifier = None
            logging.info("  => Classifier based on {} is not generated".format(self.get_name()))

    def detection(self, window):
        conf = self.conf
        task = conf.get("task", "multi")
        target = conf.get("target", "attack_name")
        if target not in self.num["testing"]:
            self.num["testing"][target] = 0
        self.num["testing"][target] += 1
        total = self.get_num_of_windows(False)
        self.enqueue(target, window)
        if self.get_num_item(target) < self.batch and self.num["testing"][target] < total:
            return None
        else:
            windows = self.get_queue(target)
            tests = []
            labels = []
            if len(windows) > 0:
                nfeatures = len(windows[0].get_code())
                for window in windows:
                    label = window.get_label(conf)
                    test = window.get_code().copy()
                    #test = window.get_code()
                    test = np.array(test)
                    test = self.scale.transform(test.reshape(1, -1))
                    test = test.reshape((test.shape[0], 1, test.shape[1]))
                    tests.append(test)
                    labels.append(label)

                rest = self.batch - len(tests)
                for _ in range(rest):
                    code = [-1] * nfeatures
                    code = np.array(code)
                    code = self.scale.transform(code.reshape(1, -1))
                    code = code.reshape((code.shape[0], 1, code.shape[1]))
                    tests.append(code)
                    labels.append(-1)

                tests = np.concatenate(tests, axis=0)
                labels = np.array(labels)

                preds = self.classifier.predict(tests, batch_size=self.batch)

                if rest > 0:
                    preds = preds[:-1*rest]
                    labels = labels[:-1*rest]

                ret = []
                probs = []
                idx = 0
                for pred in preds:
                    if task == "binary":
                        val = float(pred[0][0])
                        prob = [1-val, val]
                        val = int(val > self.threshold)
                    else:
                        val = max(range(len(pred)), key=pred.__getitem__)
                        prob = list(pred[0])

                    probs.append(prob)
                    ret.append(val)
                    idx += 1
                    logging.debug("label: {}, pred: {}, ret: {}".format(label, pred, ret))

                self.flush(target)
                return ret, probs
            else:
                return None
