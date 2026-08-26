"""Scaffold a new evaluation metric.

Reviewer 1 (R1-C3) explicitly listed metric extensibility as missing.
Running

    python3 extensibility/add_metric.py --name my_metric

writes `metrics/my_metric.py` from a runnable stub, appends the metric
to `iutils/mutils.py`'s CATALOG so it auto-registers, and adds a
`my_metric: true` switch to every dataset YAML's result_reporter
section.
"""

import argparse
import logging
import os
import pathlib
import sys

fpath = pathlib.Path(__file__).parent.resolve()
root_directory = os.path.abspath("{}/..".format(fpath))
if root_directory not in sys.path:
    sys.path.insert(0, root_directory)
from iutils.etc import camel_code

METRIC_TEMPLATE = '''import os, sys, logging
import pathlib
fpath = pathlib.Path(__file__).parent.resolve()
root_directory = os.path.abspath("{{}}/../..".format(fpath))
from metrics.metric import Metric


class {cls}(Metric):
    """TODO(extender): describe what this metric measures."""

    def __init__(self, name, conf):
        super().__init__(name, conf)

    def get_init_value(self):
        return 0.0

    def get_unit(self):
        return ""

    def evaluate(self, windows, amodel):
        conf = self.conf
        aname = amodel.get_name()
        # TODO(extender): compute the metric across `windows`.
        val = 0.0
        self.values[aname] = val
        return val
'''


def write_template(name):
    target = os.path.join(root_directory, "metrics", "{}.py".format(name))
    if os.path.exists(target):
        raise SystemExit("metrics/{}.py already exists".format(name))
    with open(target, "w") as of:
        of.write(METRIC_TEMPLATE.format(cls=camel_code(name)))
    return target


def patch_mutils(name):
    mutils = os.path.join(root_directory, "iutils", "mutils.py")
    cls = camel_code(name)
    with open(mutils, "r") as f:
        content = f.read()
    import_line = "from metrics.{n} import {c}".format(n=name, c=cls)
    if import_line in content:
        return False
    last_import_idx = content.rfind("from metrics.")
    eol = content.find("\n", last_import_idx)
    content = content[: eol + 1] + import_line + "\n" + content[eol + 1 :]
    catalog_marker = "CATALOG = ["
    if catalog_marker in content:
        marker_idx = content.find(catalog_marker)
        close_idx = content.find("]", marker_idx)
        new_entry = '    ("{n}", {c}),\n'.format(n=name, c=cls)
        content = content[:close_idx] + new_entry + content[close_idx:]
    with open(mutils, "w") as of:
        of.write(content)
    return True


def patch_yaml_configs(name):
    touched = []
    for entry in os.listdir(root_directory):
        if not entry.endswith(".yaml"):
            continue
        path = os.path.join(root_directory, entry)
        with open(path, "r") as f:
            lines = f.readlines()
        in_metrics = False
        already = False
        insert_at = None
        for idx, line in enumerate(lines):
            stripped = line.rstrip("\n")
            if stripped.strip() == "metrics:" and (idx == 0 or "result_reporter" in lines[max(0, idx - 5):idx][-1] or any("result_reporter" in l for l in lines[max(0, idx - 5):idx])):
                in_metrics = True
                insert_at = idx + 1
                continue
            if in_metrics:
                if not line.startswith("    ") and stripped.strip() != "":
                    break
                if "{}:".format(name) in stripped:
                    already = True
                    break
                insert_at = idx + 1
        if already or insert_at is None:
            continue
        lines.insert(insert_at, "    {}: true\n".format(name))
        with open(path, "w") as of:
            of.writelines(lines)
        touched.append(entry)
    return touched


def command_line_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("-n", "--name", required=True, help="Metric name (snake_case)")
    parser.add_argument("-l", "--log", default="INFO")
    return parser.parse_args()


def main():
    args = command_line_args()
    logging.basicConfig(level=args.log)
    name = args.name
    target = write_template(name)
    logging.info("Wrote %s", target)
    if patch_mutils(name):
        logging.info("Registered %s in iutils/mutils.py CATALOG", name)
    touched = patch_yaml_configs(name)
    if touched:
        logging.info("Enabled '%s' in: %s", name, ", ".join(touched))
    print(
        "[done] new metric '{}' scaffolded. Implement evaluate() in metrics/{}.py.".format(name, name)
    )


if __name__ == "__main__":
    main()
