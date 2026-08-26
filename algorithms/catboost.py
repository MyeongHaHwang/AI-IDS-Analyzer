######    CatBoost    ######


#import sys
#import logging
#from algorithms.algorithm import Algorithm

#class Algo3(Algorithm):
#    def __init__(self, name):
#        super().__init__(name)

    # Please implement the following functions
    # Concerning dataset, refer to the class TrainingSet
#    def learning(self, windows, tname):
#        pass

#    def detection(self, window, tname):
#        pass

import sys
#import copy
import logging
import numpy as np
from sklearn.preprocessing import StandardScaler
from catboost import CatBoostClassifier  # CatBoost 분류기 임포트
from algorithms.algorithm import Algorithm  # 부모 알고리즘 클래스 임포트

class Catboost(Algorithm):  # Algo3 클래스
    def __init__(self, name, conf):
        super().__init__(name, conf)  # 부모 클래스 초기화

    def learning(self, windows):
        # 학습 데이터를 가져오고, NumPy 배열로 변환
        conf = self.conf
        task = conf.get("task", "multi")
        self.scale, dataset = windows.get_dataset(conf, scaler="standard")
        #dataset = copy.deepcopy(dataset)
        labels = windows.get_labels(conf, dl=False)  # 라벨 데이터를 가져옵니다.

        if task == "multi":
            lf = 'MultiClass'
        else:
            lf = 'Logloss'

        # CatBoost 분류기 초기화
        self.classifier = CatBoostClassifier(
            iterations=200,
            learning_rate=0.01,
            depth=8,
            loss_function=lf,
            verbose=0  # 학습 중 출력을 끄기 위해 설정
        )

        try:
            # CatBoost 모델 학습
            self.classifier.fit(dataset, labels)
            logging.info("  =>  Classifier based on {} is generated".format(self.get_name()))
        except Exception as e:
            self.classifier = None
            logging.error("  => Classifier based on {} is not generated: {}".format(self.get_name(), e))

    def detection(self, window):
        # 예측할 데이터를 가져옵니다.
        conf = self.conf
        task = conf.get("task", "multi")
        test = window.get_code()
        test = self.scale.transform(test.reshape(1, -1))  # 데이터를 2차원 배열로 변환 후 표준화

        if self.classifier:
            # CatBoost 모델로 확률과 클래스를 예측
            pred_proba = self.classifier.predict_proba(test)
            pred_class = self.classifier.predict(test)
            
            if task == "multi":
                pred_class = pred_class[0]

            logging.debug(" - {}> pred_proba: {}, pred_class: {}".format(self.get_name(), pred_proba, pred_class))

            # 예측된 클래스와 확률 반환
            return pred_class, [pred_proba[0]]
        else:
            logging.error("  => Classifier based on {} is not available.".format(self.get_name()))
            return [0], [0.5, 0.5]
