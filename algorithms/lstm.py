import sys
import copy
import logging
import numpy as np
import tensorflow as tf
from algorithms.algorithm import Algorithm
from tensorflow.keras.models import Sequential
from tensorflow.keras.layers import Dense
from tensorflow.keras.layers import LSTM
from tensorflow.keras.layers import Activation
from tensorflow.keras.layers import Dropout
from sklearn.metrics import mean_squared_error
from sklearn.preprocessing import StandardScaler
from sklearn.utils.class_weight import compute_class_weight

TIME_STEP = 2
THRESHOLD = 0.3
DEFAULT_BATCH = 256
DEFAULT_EPOCHS = 100

class Lstm(Algorithm):
    def __init__(self, name, conf):
        super().__init__(name, conf)
        self.num = {}
        self.num["training"] = {}
        self.num["testing"] = {}
        hp = self.get_hyperparameters({
            "units": 128,
            "epochs": DEFAULT_EPOCHS,
            "batch": DEFAULT_BATCH,
        })
        self.epochs = int(hp.get("epochs", DEFAULT_EPOCHS))
        self.batch = int(hp.get("batch", DEFAULT_BATCH))
        self.units = int(hp.get("units", 128))

    # Please implement the following functions
    # Concerning dataset, refer to the class TrainingSet
    def learning(self, windows):
        conf = self.conf
        task = conf.get("task", "multi")
        target = conf.get("target", "attack_name")
        self.scale, dataset = windows.get_dataset(conf, scaler="minmax")
        fallback = False
        try:
            dataset = dataset.reshape((dataset.shape[0], TIME_STEP, int(dataset.shape[1] / TIME_STEP)))
        except:
            fallback = True
            dataset = dataset.reshape((dataset.shape[0], 1, dataset.shape[1]))

        labels = windows.get_labels(conf, dl=True)
        nlabels = len(np.unique(labels))
        features = len(windows.get_feature_names())
        
        n = (len(dataset) // self.batch) * self.batch
        dataset = dataset[:n].astype("float32")
        labels = labels[:n].astype("float32").reshape(-1, 1)

        self.classifier = Sequential()
        if fallback:
            self.classifier.add(LSTM(self.units, return_sequences=True, activation='tanh', recurrent_activation="sigmoid", input_shape=(1, int(dataset.shape[2]))))
        else:
            self.classifier.add(LSTM(self.units, return_sequences=True, activation='tanh', recurrent_activation="sigmoid", input_shape=(int(dataset.shape[1]), int(dataset.shape[2]))))
        self.classifier.add(LSTM(self.units, return_sequences=False, activation='tanh', recurrent_activation="sigmoid"))

        if task == "binary":
            self.classifier.add(Dense(1, activation='sigmoid'))
            lf = "binary_crossentropy"
            classes = np.unique(labels)
            cw = compute_class_weight(class_weight="balanced", classes=classes, y=labels.reshape(-1).astype(int))
            class_weight = {int(c): float(w) for c, w in zip(classes, cw)}
            metrics = [
                    "accuracy",
                    tf.keras.metrics.AUC(name="auc"),
                    tf.keras.metrics.Precision(name="precision"),
                    tf.keras.metrics.Recall(name="recall")]
        else:
            self.classifier.add(Dense(nlabels, activation='softmax'))
            lf = "sparse_categorical_crossentropy"
            class_weight = None
            metrics = ["accuracy"]
        self.classifier.compile(loss=lf, optimizer='adam', metrics=metrics)

        try:
            self.classifier.fit(dataset, labels, epochs=self.epochs, batch_size=self.batch, validation_split=0.2, class_weight=class_weight, verbose=1)
            if fallback:
                logging.info("  => Classifier based on {} is generated with the time step 1".format(self.get_name()))
            else:
                logging.info("  => Classifier based on {} is generated with the time step {}".format(self.get_name(), TIME_STEP))
        except:
            self.classifier = None
            logging.info("  => Classifier based on {} is not generated".format(self.get_name()))

        print (np.unique(labels, return_counts=True))

    def detection(self, window):
        logging.debug("window.get_code(): {}".format(window.get_code()))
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
                    test = window.get_code()
                    test = np.array(test)
                    test = self.scale.transform(test.reshape(1, -1))
                    fallback = False
                    try:
                        test = test.reshape((test.shape[0], TIME_STEP, int(test.shape[1] / TIME_STEP)))
                    except:
                        fallback = True
                        test = test.reshape((test.shape[0], 1, test.shape[1]))
                    tests.append(test)
                    labels.append(label)

                rest = self.batch - len(tests)
                for _ in range(rest):
                    code = [-1] * nfeatures
                    code = np.array(code)
                    code = self.scale.transform(code.reshape(1, -1))
                    try:
                        code = code.reshape((code.shape[0], TIME_STEP, int(code.shape[1] / TIME_STEP)))
                    except:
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
                        val = float(pred[0])
                        prob = [1-val, val]
                        val = int(val > THRESHOLD)
                    else:
                        val = max(range(len(pred)), key=pred.__getitem__) 
                        prob = pred
                    probs.append(prob)
                    ret.append(val)

                    if fallback:
                        logging.debug("lstm> idx: {}, label: {}, pred: {}, ret: {}, time_step: 1".format(idx, label, pred, ret))
                    else:
                        logging.debug("lstm> idx: {}, label: {}, pred: {}, ret: {}, time_step: {}".format(idx, label, pred, ret, TIME_STEP))
                    idx += 1

                self.flush(target)
                return ret, probs
            else:
                return None
