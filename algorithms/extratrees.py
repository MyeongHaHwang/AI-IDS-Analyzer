import logging
import numpy as np
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.preprocessing import StandardScaler
from algorithms.algorithm import Algorithm

class Extratrees(Algorithm):
    def __init__(self, name, conf):
        super().__init__(name, conf)  # 부모 클래스의 __init__ 메서드 호출
        self.scale = None  # 스케일러 변수 초기화

    def learning(self, windows):
        # Get the dataset for the current tname
        conf = self.conf
        self.scale, dataset = windows.get_dataset(conf, scaler="standard")
        labels = windows.get_labels(conf, dl=False)

        self.classifier = ExtraTreesClassifier(n_estimators=100, random_state=42, n_jobs=-1)  # ExtraTreesClassifier 모델

        # Train the ExtraTrees classifier
        try:
            self.classifier = self.classifier.fit(dataset, labels)
            logging.info("  => Classifier based on {} is generated".format(self.get_name()))
        except:
            self.classifier = None
            logging.info("  => Classifier based on {} is not generated".format(self.get_name()))

    def detection(self, window):
        # Get the test data and standardize it
        test_data = window.get_code()
        test_data = self.scale.transform(test_data.reshape(1, -1))

        # Predict using the trained model
        if self.classifier:
            pred = self.classifier.predict_proba(test_data)
            ret = self.classifier.predict(test_data)

            logging.debug("{}> pred: {}, ret: {}".format(self.get_name(), pred, ret))
            return ret, [pred[0]]  # Returning prediction as both class and as a list for consistency
        else:
            return [0], [0, 1]
