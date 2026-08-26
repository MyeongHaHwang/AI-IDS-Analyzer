"""Scaffold a new detection algorithm.

Reviewer 1 (R1-C3) noted the framework presented extensibility as a key
advantage but provided no concrete procedures. Running

    python3 extensibility/add_algorithm.py --name my_algo

now creates `algorithms/my_algo.py` from a template, registers it inside
`iutils/autils.py`, and inserts a disabled-by-default switch in every
top-level dataset YAML so the user can enable it without hand-editing
multiple files.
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

ALGORITHM_TEMPLATE = '''import sys
import logging
from algorithms.algorithm import Algorithm


class {cls}(Algorithm):
    """TODO(extender): describe the algorithm and reference the paper."""

    def __init__(self, name, conf):
        super().__init__(name, conf)

    # The hyperparameter block from the YAML config is reachable via
    # ``self.conf.get("hyperparameters", {{}}).get(self.get_name(), {{}})``.
    def learning(self, windows):
        # TODO(extender): fit the model on `windows`.
        raise NotImplementedError

    def detection(self, window):
        # TODO(extender): return (predictions, probabilities).
        raise NotImplementedError
'''


def write_template(name):
    target = os.path.join(root_directory, "algorithms", "{}.py".format(name))
    if os.path.exists(target):
        raise SystemExit("algorithms/{}.py already exists".format(name))
    with open(target, "w") as of:
        of.write(ALGORITHM_TEMPLATE.format(cls=camel_code(name)))
    return target


def patch_autils(name):
    """Insert the new algorithm into the ALGORITHMS registry list
    (lazy-import tuples: name, module, class, optional backend)."""
    autils = os.path.join(root_directory, "iutils", "autils.py")
    cls = camel_code(name)
    with open(autils, "r") as f:
        content = f.read()
    entry = '    ("{n}", "algorithms.{n}", "{c}", None),'.format(n=name,
                                                                 c=cls)
    if '"algorithms.{n}"'.format(n=name) in content:
        return False
    anchor = content.find("ALGORITHMS = [")
    close_idx = content.find("\n]", anchor)
    if anchor < 0 or close_idx < 0:
        logging.error("could not locate the ALGORITHMS registry in %s",
                      autils)
        return False
    content = (content[:close_idx] + "\n" + entry
               + content[close_idx:])
    with open(autils, "w") as of:
        of.write(content)
    return True


def patch_yaml_configs(name):
    """Append a `name: false` entry to every dataset YAML."""
    touched = []
    for entry in os.listdir(root_directory):
        if not entry.endswith(".yaml"):
            continue
        path = os.path.join(root_directory, entry)
        with open(path, "r") as f:
            lines = f.readlines()
        in_algorithms = False
        already = False
        insert_at = None
        for idx, line in enumerate(lines):
            stripped = line.rstrip("\n")
            if stripped.strip() == "algorithms:":
                in_algorithms = True
                insert_at = idx + 1
                continue
            if in_algorithms:
                if not line.startswith("    ") and stripped.strip() != "":
                    break
                if "{}:".format(name) in stripped:
                    already = True
                    break
                insert_at = idx + 1
        if already or insert_at is None:
            continue
        lines.insert(insert_at, "    {}: false\n".format(name))
        with open(path, "w") as of:
            of.writelines(lines)
        touched.append(entry)
    return touched


def command_line_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("-n", "--name", required=True, help="Algorithm name (snake_case)")
    parser.add_argument("-l", "--log", default="INFO")
    return parser.parse_args()


def main():
    args = command_line_args()
    logging.basicConfig(level=args.log)
    name = args.name
    target = write_template(name)
    logging.info("Wrote %s", target)
    if patch_autils(name):
        logging.info("Registered %s in iutils/autils.py", name)
    touched = patch_yaml_configs(name)
    if touched:
        logging.info("Added '%s: false' switch to: %s", name, ", ".join(touched))
    else:
        logging.info("No YAML files updated (already present or no algorithms section)")
    print(
        "[done] new algorithm '{}' scaffolded. Implement learning()/detection() in algorithms/{}.py "
        "and flip the YAML switch to enable it.".format(name, name)
    )


if __name__ == "__main__":
    main()
