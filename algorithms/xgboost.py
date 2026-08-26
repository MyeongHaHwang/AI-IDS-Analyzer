######   XGBoost    ###### 


#import sys
#import logging
#from algorithms.algorithm import Algorithm

#class Algo1(Algorithm):
#    def __init__(self, name):
#        super().__init__(name)

#    # Please implement the following functions
#    # Concerning dataset, refer to the class TrainingSet
#    def learning(self, windows, tname):
#        pass

#    def detection(self, window, tname):
#        pass


############################################################

#import sys
#import logging
#import numpy as np
#from sklearn.preprocessing import StandardScaler
#from xgboost import XGBClassifier
#from algorithms.algorithm import Algorithm
#
#
#class Algo1(Algorithm):
#    def __init__(self, name):
#        super().__init__(name)
#
#    def learning(self, windows, tname):
#        # Get the dataset for the current tname
#        dataset = np.array(windows.get_dataset(tname))
#       
#        # Standardize the features
#        self.scale = StandardScaler().fit(dataset)
#        dataset = self.scale.transform(dataset)
#       
#        # Get the labels
#        labels = windows.get_labels(tname)
#       
#        # Initialize the XGBoost classifier
#        self.classifier[tname] = XGBClassifier(objective='binary:logistic', n_estimators=100, learning_rate=0.1)
#
#        try:
#            # Train the model
#            self.classifier[tname].fit(dataset, labels)
#            logging.info("  => {} {} classifier is generated".format(self.get_name(), tname))
#        except Exception as e:
#            # Handle exceptions during training
#            self.classifier[tname] = None
#            logging.error("  => {} {} classifier is not generated: {}".format(self.get_name(), tname, e))
#
#    def detection(self, window, tname):
#        # Get the test data and standardize it
#        test = np.array(window.get_code())
#        test = self.scale.transform(test.reshape(1, -1))
#
#        if self.classifier[tname]:
#            # Predict probabilities and class
#            pred_proba = self.classifier[tname].predict_proba(test)
#            pred_class = self.classifier[tname].predict(test)
#           
#            logging.debug("{}> pred_proba: {}, pred_class: {}".format(self.get_name(), pred_proba, pred_class))
#           
#            # Return the predicted class and the probabilities
#            return pred_class, list(pred_proba[0])
#        else:
#            logging.error("  => {} classifier not available for tname {}".format(self.get_name(), tname))
#            return [0], [0.5, 0.5]

###--------------------------------------------------------------------------------------------------


import sys
import copy
import logging
import numpy as np
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier
from algorithms.algorithm import Algorithm


class Xgboost(Algorithm):
    def __init__(self, name, conf):
        super().__init__(name, conf)

    def learning(self, windows):
        # Get the dataset for the current tname
        conf = self.conf
        task = conf.get("task", "multi")
        target = conf.get("target", "attack_name")

        self.scale, dataset = windows.get_dataset(conf, scaler="standard")
        labels = windows.get_labels(conf, dl=False)
        nlabels = len(np.unique(labels))
        
        # Calculate scale_pos_weight
        num_positive = np.sum(labels)
        num_negative = len(labels) - num_positive
        scale_pos_weight = num_negative / num_positive if num_positive > 0 else 1

        if task == "binary":
            hp = self.get_hyperparameters({
                "objective": "binary:logistic",
                "n_estimators": 300,
                "learning_rate": 0.05,
                "scale_pos_weight": scale_pos_weight,
            })
        else:
            hp = self.get_hyperparameters({
                "objective": "multi:softmax",
                "n_estimators": 300,
                "learning_rate": 0.05,
            })
        self.classifier = XGBClassifier(**hp)
       
        try:
            # Train the model
            self.classifier.fit(dataset, labels)
            logging.info("  => Classifier based on {} is generated".format(self.get_name()))
        except Exception as e:
            # Handle exceptions during training
            self.classifier = None
            logging.error("  => Classifier based on {} is not generated: {}".format(self.get_name(), e))

    def detection(self, window):
        # Get the test data and standardize it
        test = window.get_code()
        test = self.scale.transform(test.reshape(1, -1))

        if self.classifier:
            # Predict probabilities and class
            pred_proba = self.classifier.predict_proba(test)
            pred_class = self.classifier.predict(test)
           
            logging.debug("{}> pred_proba: {}, pred_class: {}".format(self.get_name(), pred_proba, pred_class))
           
            # Return the predicted class and the probabilities
            return pred_class, [pred_proba[0]]
        else:
            logging.error("  => Classifier based on {} is not available.".format(self.get_name()))
            return [0], [0.5, 0.5]


