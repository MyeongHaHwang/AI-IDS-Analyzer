import importlib
import os, sys, logging
import pathlib
fpath = pathlib.Path(__file__).parent.resolve()
root_directory = os.path.abspath("{}/..".format(fpath))
if root_directory not in sys.path:
    sys.path.insert(0, root_directory)

# (registry name, module, class, optional extra backend)
# Deep-learning backends are optional extras (see requirements.txt
# header): importing them lazily keeps the framework core importable
# in a direct-requirements environment. An algorithm whose backend is
# absent is reported and skipped at registry time; selecting it in a
# configuration then fails loudly in the model manager instead of the
# whole framework failing at import time.
ALGORITHMS = [
    ("xgboost", "algorithms.xgboost", "Xgboost", None),
    ("logistic_regression", "algorithms.logistic_regression",
     "LogisticRegression", None),
    ("feedforward", "algorithms.feedforward", "Feedforward", "keras"),
    ("decision_tree", "algorithms.decision_tree", "DecisionTree", None),
    ("lstm", "algorithms.lstm", "Lstm", "keras"),
    ("naive_bayes", "algorithms.naive_bayes", "NaiveBayes", None),
    ("rnn", "algorithms.rnn", "Rnn", "keras"),
    ("random_forest", "algorithms.random_forest", "RandomForest", None),
    ("cnn", "algorithms.cnn", "Cnn", "keras"),
    ("catboost", "algorithms.catboost", "Catboost", None),
    ("svm", "algorithms.svm", "Svm", None),
    ("extratrees", "algorithms.extratrees", "Extratrees", None),
    ("lightgbm", "algorithms.lightgbm", "Lightgbm", None),
    ("anomaly_transformer", "algorithms.anomaly_transformer",
     "AnomalyTransformer", "torch"),
]


def init_algorithms(model_manager, conf):
    for name, module, cls, backend in ALGORITHMS:
        try:
            algo_cls = getattr(importlib.import_module(module), cls)
        except ImportError as e:
            logging.warning(
                "algorithm '%s' unavailable (missing optional "
                "deep-learning backend %r: %s); install the extras from "
                "requirements.lock.txt to enable it", name, backend, e)
            continue
        model_manager.add_algorithm(algo_cls(name, conf))
