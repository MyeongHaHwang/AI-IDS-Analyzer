import sys
import copy
import logging
import numpy as np
from algorithms.algorithm import Algorithm
from keras.models import Sequential
from keras.layers import SimpleRNN, Dense, Input
from keras.metrics import Recall, Precision
from sklearn.preprocessing import MinMaxScaler

THRESHOLD = 0.5
DEFAULT_BATCH = 256
DEFAULT_EPOCHS = 50

class Rnn(Algorithm):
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
        # 1) 데이터 복사 & numpy 배열 변환
        conf = self.conf
        task = conf.get("task", "multi")
        self.scale, dataset = windows.get_dataset(conf, scaler="minmax")

        # 3) RNN 입력 형태로 reshape: (샘플 수, time_step, 피처 수)
        #    여기서는 time_step=1 가정
        dataset = dataset.reshape((dataset.shape[0], 1, dataset.shape[1]))
        
        # 라벨 준비
        features = len(windows.get_feature_names())
        tmp = windows.get_labels(conf)
        labels = np.array([[l] for l in tmp])  # shape=(샘플 수, 1)

        nlabels = 0
        lst = []
        for l in tmp:
            if l not in lst:
                lst.append(l)
                nlabels += 1

        # 4) RNN 모델 정의
        self.classifier = Sequential()
        # 첫 RNN 레이어. (batch, time_step=1, features) => time_step=1로 가정
        self.classifier.add(Input(shape=(1, features)))
        self.classifier.add(SimpleRNN(self.units, activation='relu'))
        self.classifier.add(Dense(self.units, activation='relu'))

        if task == "binary":
            self.classifier.add(Dense(1, activation='sigmoid'))
            lf = "binary_crossentropy"
        else:
            self.classifier.add(Dense(nlabels, activation='softmax'))
            lf = "sparse_categorical_crossentropy"

        # 5) 모델 컴파일
        self.classifier.compile(
            loss=lf, 
            optimizer='adam', 
            metrics=['accuracy']
        )

        # 6) 모델 학습
        try:
            self.classifier.fit(dataset, labels, epochs=self.epochs, batch_size=self.batch, verbose=1)
            logging.info(f"  => {self.get_name()} classifier (RNN) is generated")
        except:
            self.classifier = None
            logging.info(f"  => {self.get_name()} classifier (RNN) is not generated")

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
                    #test = window.get_code().copy()
                    test = window.get_code()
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
                        val = float(pred[0])
                        prob = [1-val, val]
                        val = int(val > THRESHOLD)
                    else:
                        val = max(range(len(pred)), key=pred.__getitem__)
                        prob = pred

                    probs.append(prob)
                    ret.append(val)
                    idx += 1
                    logging.debug("label: {}, pred: {}, ret: {}".format(label, pred, ret))

                self.flush(target)
                return ret, probs
            else:
                return None
