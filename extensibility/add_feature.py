"""Scaffold a new feature extractor.

Reviewer 1 (R1-C3, R1-C4) wanted concrete procedures for modifying the
feature set. Running

    python3 extensibility/add_feature.py --type flow --name my_feature

writes `features/<type>/my_feature.py`, appends the feature to every
dataset YAML under `feature_extractor.features.<type>` (set to
`true` by default so it is exercised on the next run), and prints
guidance for re-running `renew.py` so `iutils/futils.py` picks the
file up automatically.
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


def make_template(ftype, name):
    cls = camel_code(name)
    if ftype in ("flow", "transition"):
        target_arg = "window"
        commit = 'window.add_feature_value(self.get_name(), val)'
    elif ftype == "packet":
        target_arg = "packet"
        commit = 'packet.add_feature_value(self.get_name(), val)'
    elif ftype == "host":
        target_arg = "hlog"
        commit = 'hlog.add_feature_value(self.get_name(), val)'
    else:
        target_arg = "window"
        commit = 'window.add_feature_value(self.get_name(), val)'
    return (
        'import os, sys, logging\n'
        'import pathlib\n'
        'fpath = pathlib.Path(__file__).parent.resolve()\n'
        'root_directory = os.path.abspath("{{}}/../..".format(fpath))\n'
        'from features.feature import Feature\n\n'
        'class {cls}(Feature):\n'
        '    """TODO(extender): describe what this feature measures."""\n\n'
        '    def __init__(self, name):\n'
        '        super().__init__(name, "{ftype}")\n\n'
        '    def extract_feature(self, {arg}):\n'
        '        # TODO(extender): replace with the real computation.\n'
        '        val = 0\n'
        '        {commit}\n'
        '        logging.debug("{{}}: {{}}".format(self.get_name(), val))\n'
    ).format(cls=cls, ftype=ftype, arg=target_arg, commit=commit)


def write_template(ftype, name):
    target_dir = os.path.join(root_directory, "features", ftype)
    os.makedirs(target_dir, exist_ok=True)
    target = os.path.join(target_dir, "{}.py".format(name))
    if os.path.exists(target):
        raise SystemExit("features/{}/{}.py already exists".format(ftype, name))
    with open(target, "w") as of:
        of.write(make_template(ftype, name))
    return target


def patch_yaml_configs(ftype, name):
    touched = []
    for entry in os.listdir(root_directory):
        if not entry.endswith(".yaml"):
            continue
        path = os.path.join(root_directory, entry)
        with open(path, "r") as f:
            lines = f.readlines()
        section_header = "    {}:".format(ftype)
        in_section = False
        already = False
        insert_at = None
        for idx, line in enumerate(lines):
            stripped = line.rstrip("\n")
            if stripped == section_header:
                in_section = True
                insert_at = idx + 1
                continue
            if in_section:
                if not line.startswith("      "):
                    break
                if "{}:".format(name) in stripped:
                    already = True
                    break
                insert_at = idx + 1
        if already or insert_at is None:
            continue
        lines.insert(insert_at, "      {}: true\n".format(name))
        with open(path, "w") as of:
            of.writelines(lines)
        touched.append(entry)
    return touched


def command_line_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("-t", "--type", required=True, choices=["packet", "flow", "host", "transition"])
    parser.add_argument("-n", "--name", required=True)
    parser.add_argument("-l", "--log", default="INFO")
    return parser.parse_args()


def main():
    args = command_line_args()
    logging.basicConfig(level=args.log)
    target = write_template(args.type, args.name)
    logging.info("Wrote %s", target)
    touched = patch_yaml_configs(args.type, args.name)
    if touched:
        logging.info("Enabled feature '%s' in: %s", args.name, ", ".join(touched))
    print(
        "[done] new {} feature '{}' scaffolded. Run 'python3 renew.py' to refresh "
        "iutils/futils.py.".format(args.type, args.name)
    )


if __name__ == "__main__":
    main()
