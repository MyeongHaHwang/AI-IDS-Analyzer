"""Scaffold a new dataset configuration.

Reviewer 1 (R1-C3, R1-C4) flagged the lack of a documented procedure for
on-boarding new datasets and customising feature/algorithm choices.
Running

    python3 extensibility/add_dataset.py --name my_dataset

creates `data/my_dataset/` (with placeholder file paths) and a
`my_dataset.yaml` populated by introspecting the current feature,
algorithm, and metric directories. The user then drops their CSV/PCAP
files into the data folder and edits the YAML's flags to enable the
algorithms and features they want to evaluate.
"""

import argparse
import copy
import logging
import os
import pathlib
import sys

import yaml

fpath = pathlib.Path(__file__).parent.resolve()
root_directory = os.path.abspath("{}/..".format(fpath))


def list_features():
    packet = []
    flow = []
    pdir = os.path.join(root_directory, "features", "packet")
    if os.path.isdir(pdir):
        for entry in sorted(os.listdir(pdir)):
            if entry.endswith(".py") and entry != "__init__.py":
                packet.append(entry[:-3])
    fdir = os.path.join(root_directory, "features", "flow")
    if os.path.isdir(fdir):
        for entry in sorted(os.listdir(fdir)):
            if entry.endswith(".py") and entry != "__init__.py":
                flow.append(entry[:-3])
    return packet, flow


def list_algorithms():
    out = []
    adir = os.path.join(root_directory, "algorithms")
    for entry in sorted(os.listdir(adir)):
        if not entry.endswith(".py"):
            continue
        if entry in ("algorithm.py", "__init__.py"):
            continue
        out.append(entry[:-3])
    return out


def list_metrics():
    out = []
    mdir = os.path.join(root_directory, "metrics")
    for entry in sorted(os.listdir(mdir)):
        if not entry.endswith(".py"):
            continue
        if entry in ("metric.py", "__init__.py"):
            continue
        out.append(entry[:-3])
    return out


def make_yaml(name, default_algorithm=None):
    packet, flow = list_features()
    algorithms = list_algorithms()
    metrics = list_metrics()

    conf = {
        "common": {
            "name": "ids-tester",
            "timeout": 600,
            "dataset_type": "csv",
            "training_packet_dataset": "data/{}/training-packet.csv".format(name),
            "training_flow_dataset": "data/{}/training-flow.csv".format(name),
            "training_network_log": "data/{}/training.pcap".format(name),
            "training_label": "data/{}/training.label".format(name),
            "test_packet_dataset": "data/{}/test-packet.csv".format(name),
            "test_flow_dataset": "data/{}/test-flow.csv".format(name),
            "test_network_log": "data/{}/test.pcap".format(name),
            "test_label": "data/{}/test.label".format(name),
            "prefix": name,
            "output": "output-{}.csv".format(name),
            "task": "multi",
            "target": "attack_name",
            "unknown": True,
        },
        "feature_extractor": {
            "name": "feature_extractor",
            "preprocessing": {
                "missing_value_strategy": "median",
                "scaler": "standard",
                "categorical_encoding": "ordinal",
            },
            "features": {
                "packet": {p: True for p in packet},
                "flow": {f: True for f in flow},
            },
            "network_window_manager": {
                "name": "network_window_manager",
                "window_length": 1000,
                "sliding_window": True,
                "sliding_window_interval": 100,
            },
        },
        "model_manager": {
            "name": "model_manager",
            "hyperparameters": {
                "random_forest": {"n_estimators": 100, "random_state": 42},
                "xgboost": {"n_estimators": 100, "max_depth": 6},
                "feedforward": {"hidden": [64, 32], "epochs": 50, "batch": 256},
            },
            "algorithms": {a: (a == default_algorithm) for a in algorithms},
        },
        "result_reporter": {
            "name": "result_reporter",
            "metrics": {m: True for m in metrics},
        },
    }
    return conf


def command_line_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("-n", "--name", required=True, help="Dataset name (snake_case)")
    parser.add_argument(
        "--default-algorithm",
        default="random_forest",
        help="Algorithm switched on by default in the new YAML",
    )
    parser.add_argument("-l", "--log", default="INFO")
    return parser.parse_args()


def main():
    args = command_line_args()
    logging.basicConfig(level=args.log)
    name = args.name
    yaml_path = os.path.join(root_directory, "{}.yaml".format(name))
    if os.path.exists(yaml_path):
        raise SystemExit("{} already exists".format(yaml_path))
    data_dir = os.path.join(root_directory, "data", name)
    os.makedirs(data_dir, exist_ok=True)
    conf = make_yaml(name, default_algorithm=args.default_algorithm)
    with open(yaml_path, "w") as of:
        yaml.dump(conf, of, sort_keys=False)
    logging.info("Wrote %s", yaml_path)
    logging.info("Created data directory %s (drop training/test CSVs and PCAPs here)", data_dir)
    print(
        "[done] dataset '{}' scaffolded. Edit {} to flip algorithms/metrics on/off "
        "or to override hyperparameters.".format(name, yaml_path)
    )


if __name__ == "__main__":
    main()
