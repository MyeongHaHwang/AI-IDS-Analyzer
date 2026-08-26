import os, sys, logging
import pathlib
fpath = pathlib.Path(__file__).parent.resolve()
root_directory = os.path.abspath("{}/..".format(fpath))
if root_directory not in sys.path:
    sys.path.insert(0, root_directory)
from metrics.learning_time import LearningTime
from metrics.f1_score import F1Score
from metrics.test_packets import TestPackets
from metrics.true_negative import TrueNegative
from metrics.accuracy import Accuracy
from metrics.num_of_step_windows import NumOfStepWindows
from metrics.precision import Precision
from metrics.false_negative import FalseNegative
from metrics.recall import Recall
from metrics.num_of_test_samples import NumOfTestSamples
from metrics.num_of_benign_windows import NumOfBenignWindows
from metrics.feature_importance import FeatureImportance
from metrics.detection_time import DetectionTime
from metrics.false_positive import FalsePositive
from metrics.true_positive import TruePositive
from metrics.false_positive_rate import FalsePositiveRate
from metrics.false_negative_rate import FalseNegativeRate
from metrics.per_class_report import PerClassReport

CATALOG = [
    ("learning_time", LearningTime),
    ("f1_score", F1Score),
    ("test_packets", TestPackets),
    ("true_negative", TrueNegative),
    ("accuracy", Accuracy),
    ("num_of_step_windows", NumOfStepWindows),
    ("precision", Precision),
    ("false_negative", FalseNegative),
    ("recall", Recall),
    ("num_of_test_samples", NumOfTestSamples),
    ("num_of_benign_windows", NumOfBenignWindows),
    ("feature_importance", FeatureImportance),
    ("detection_time", DetectionTime),
    ("false_positive", FalsePositive),
    ("true_positive", TruePositive),
    ("false_positive_rate", FalsePositiveRate),
    ("false_negative_rate", FalseNegativeRate),
    ("per_class_report", PerClassReport),
]


def init_metrics(result_reporter, conf, enabled=None):
    """Register metrics into the result reporter.

    `conf` is the per-metric configuration (typically the YAML 'common'
    block carrying task/target). `enabled` is an optional dict mapping
    metric name to a boolean — when provided, only metrics with a truthy
    entry are registered. Unknown metric names default to enabled, so a
    new metric dropped into metrics/ via add_metric.py shows up without
    needing a YAML edit (see Reviewer 1, R1-C3 on extensibility).
    """
    for name, cls in CATALOG:
        if enabled is None or enabled.get(name, True):
            result_reporter.add_metric(cls(name, conf))
