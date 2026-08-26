import sys
import copy
import logging
import numpy as np
from algorithms.algorithm import Algorithm
from keras.models import Sequential
from keras.layers import Input, Conv1D, GlobalMaxPooling1D, Dense
from keras.metrics import Recall, Precision
from sklearn.preprocessing import MinMaxScaler

THRESHOLD = 0.5
DEFAULT_BATCH = 256
DEFAULT_EPOCHS = 50

class Cnn(Algorithm):
    def __init__(self, name, conf):
        super().__init__(name, conf)
        self.num = {}
        self.num["training"] = {}
        self.num["testing"] = {}
        hp = self.get_hyperparameters({
            "filters": 32,
            "kernel_size": 3,
            "epochs": DEFAULT_EPOCHS,
            "batch": DEFAULT_BATCH,
        })
        self.epochs = int(hp.get("epochs", DEFAULT_EPOCHS))
        self.batch = int(hp.get("batch", DEFAULT_BATCH))
        self.filters = int(hp.get("filters", 32))
        self.kernel_size = int(hp.get("kernel_size", 3))

    # Please implement the following functions
    # Concerning dataset, refer to the class TrainingSet
    def learning(self, windows):
        # 1) 데이터 복사 & numpy 배열 변환
        conf = self.conf
        task = conf.get("task", "multi")
        target = conf.get("target", "attack_name")
        self.scale, dataset = windows.get_dataset(conf, scaler="minmax")

        # 3) CNN 입력 형태로 reshape
        #    Conv1D는 (samples, time_steps, channels) 형태를 기대합니다.
        #    여기서는 "features"를 time_steps로 보고, channels=1 로 지정.
        #    즉 (samples, features, 1)
        dataset = dataset.reshape((dataset.shape[0], dataset.shape[1], 1))

        # 라벨 준비
        features = len(windows.get_feature_names())
        labels = windows.get_labels(conf, dl=True)

        nlabels = 0
        lst = []
        for l in labels:
            if l not in lst:
                lst.append(l)
                nlabels += 1

        # 4) CNN 모델 정의
        self.classifier = Sequential()

        # Conv1D : 필터 수=32, 커널사이즈=3, relu 활성화
        # input_shape=(features, 1)
        self.classifier.add(Input(shape=(features,1)))
        self.classifier.add(Conv1D(filters=self.filters, kernel_size=self.kernel_size, activation='relu'))
        # GlobalMaxPooling1D: Conv1D 출력 중 최댓값을 추출
        # (길이가 점차 줄어드는 대신 연산량이 적고 간단함)
        self.classifier.add(GlobalMaxPooling1D())

        # 분류를 위한 Dense
        self.classifier.add(Dense(32, activation='relu'))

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
        #try:
        self.classifier.fit(dataset, labels, epochs=self.epochs, batch_size=self.batch, verbose=1)
        logging.info(f"  => {self.get_name()} classifier (CNN) is generated")
        #except:
        #    self.classifier = None
        #    logging.info(f"  => {self.get_name()} classifier (CNN) is not generated")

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
                    test = window.get_code()
                    test = np.array(test)
                    test = self.scale.transform(test.reshape(1, -1))
                    test = test.reshape((test.shape[0], test.shape[1], 1))
                    tests.append(test)
                    labels.append(label)

                rest = self.batch - len(tests)
                for _ in range(rest):
                    code = [-1] * nfeatures
                    code = np.array(code)
                    code = self.scale.transform(code.reshape(1, -1))
                    code = code.reshape((code.shape[0], code.shape[1], 1))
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
