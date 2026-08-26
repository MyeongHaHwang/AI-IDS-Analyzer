import os, sys, argparse, logging
import yaml, json, time
import pathlib
fpath = pathlib.Path(__file__).parent.resolve()
root_directory = os.path.abspath("{}/..".format(fpath))
if root_directory not in sys.path:
    sys.path.insert(0, root_directory)
from iutils.etc import check_file_availability
from iutils.etc import load_configuration_file
from iutils.mutils import init_metrics
from modules.module import Module

class ResultReporter(Module):
    def __init__(self, core, conf):
        logging.debug("Initialize ResultReporter")
        super().__init__(core, conf)
        
        self.metrics = {}

        cconf = conf.get("common", {})
        enabled = conf.get("metrics", None)
        init_metrics(self, cconf, enabled=enabled)

        self.windows = None
        self.tnames = None
        self.algorithms = None

        self.values = {}

    def set_tnames(self, tnames):
        self.tnames = tnames

    def set_algorithms(self, anames):
        self.algorithms = anames

    def initialize_results(self, anames):
        metrics = self.metrics

        for m in metrics:
            metric = metrics[m]
            mname = metric.get_name()
            self.values[mname] = {}
            
            for aname in anames:
                self.values[mname][aname] = metric.get_init_value()

    def add_metric(self, metric):
        self.metrics[metric.get_name()] = metric
        logging.debug("Metric {} is loaded".format(metric.get_name()))

    def run(self):
        logging.info("Running the result reporter")
        metrics = self.metrics
        windows = self.get_windows(phase="test")
        algorithms = self.algorithms = self.get_algorithms()
        anames = []
        for aname in algorithms:
            anames.append(aname)

        if windows and algorithms:
            self.initialize_results(anames) 

        for m in metrics:
            metric = metrics[m]
            for aname in algorithms:
                metric.evaluate(windows, algorithms[aname])

        self.report()
    
    def report(self):
        print (">>> Result of Anomaly Detection <<<")
        num = 0
        tnames = self.tnames
        anames = self.algorithms
        metrics = self.metrics
        index = 0
        for aname in anames:
            index += 1
            print (" {}) {}".format(index, aname))
            for m in metrics:
                metric = metrics[m]
                metric.print(aname)
            self.output(aname)
            self.dump_confusion_matrix(aname)
        print ("\n")
        ofname = self.get_output_filename()
        self.write_result(ofname)
        self.write_diagnostics()

    def dump_confusion_matrix(self, aname):
        """Write a per-algorithm confusion matrix CSV.

        Reviewer 1 (R1-C2) asked for framework-level diagnostic evidence;
        a confusion matrix is the standard artifact for that.
        """
        conf = self.config
        cconf = conf.get("common", {})
        windows = self.get_windows(phase="test")
        if not windows:
            return
        prefix = self.get_output_file_prefix()
        cm = {}
        labels = set()
        for window in windows:
            true_label = str(window.get_label(cconf))
            pred_label = str(window.get_labeled(cconf, aname))
            labels.add(true_label)
            labels.add(pred_label)
            cm.setdefault(true_label, {})
            cm[true_label][pred_label] = cm[true_label].get(pred_label, 0) + 1
        ordered = sorted(labels)
        cmname = "{}-{}-confusion.csv".format(prefix, aname)
        with open(cmname, "w") as of:
            of.write("true\\predicted")
            for c in ordered:
                of.write(",{}".format(c))
            of.write("\n")
            for r in ordered:
                of.write(r)
                row = cm.get(r, {})
                for c in ordered:
                    of.write(",{}".format(row.get(c, 0)))
                of.write("\n")

    def write_diagnostics(self):
        """Emit a JSON sidecar with rich/non-scalar metric values.

        Some metrics (for example per_class_report) return dicts that do
        not survive a flat CSV. Reviewer 1 (R1-C2) and Reviewer 2 (R2-5)
        both asked for richer evidence; this file is the place for it.
        """
        prefix = self.get_output_file_prefix()
        anames = self.algorithms
        metrics = self.metrics
        diag = {"prefix": prefix, "algorithms": list(anames), "metrics": {}}
        for mname, metric in metrics.items():
            diag["metrics"][mname] = {}
            for aname in anames:
                diag["metrics"][mname][aname] = metric.get_value(aname)
        dname = "{}-diagnostics.json".format(prefix)
        try:
            with open(dname, "w") as of:
                json.dump(diag, of, indent=2, default=str)
        except Exception as e:
            logging.warning("Failed to write diagnostics JSON: {}".format(e))

    def output(self, aname):
        conf = self.config
        cconf = conf.get("common", {})
        target = cconf.get("target", "attack_name")
        windows = self.get_windows(phase="test")
        prefix = self.get_output_file_prefix()
        rvalues = self.get_reverse_values()
        ofname = "{}-{}.csv".format(prefix, aname)
        features = windows[0].get_feature_names()
        if target == "attack_flag":
            features.append("attack_flag_labeled")
            features.append("attack_flag_prob")
        elif target == "attack_name":
            features.append("attack_name_labeled")
            features.append("attack_name_prob")
        elif target == "attack_step":
            features.append("attack_step_labeled")
            features.append("attack_step_prob")
        else:
            features.append("attack_flag_labeled")
            features.append("attack_flag_prob")
        for n in rvalues:
            features.append(rvalues[n])
        features.append("label")

        with open(ofname, "w") as of:
            fnames = ','.join(features)
            of.write("{}\n".format(fnames))
            for window in windows:
                code = list(window.get_code())
                val = window.get_labeled(cconf, aname)
                probs = window.get_attack_prob(aname)
                probs = list(probs)
                code.append(val)
                idx = 0
                for num in rvalues:
                    if val == rvalues[num]:
                        idx = num
                        break
                if 0 <= idx < len(probs):
                    code.append(probs[idx])
                else:
                    code.append(0)
                for n in rvalues:
                    if n < 0:
                        code.append(-1)
                    else:
                        try:
                            code.append(probs[n])
                        except:
                            code.append(0)
                label = window.get_label(cconf)
                code.append(label)
                line = ','.join(map(str, code))
                of.write("{}\n".format(line))

    def write_result(self, ofname):
        tnames = self.tnames
        anames = self.algorithms
        metrics = self.metrics
        with open(ofname, "w") as of:
            of.write("metric")
            for aname in anames:
                of.write(",{}".format(aname))
            of.write("\n")
            for m in metrics:
                metric = metrics[m]
                of.write(metric.get_name())
                for aname in anames:
                    of.write(",{}".format(metric.get_value(aname)))
                of.write("\n")
            of.write("\n")

    def quit(self):
        logging.info(" - Quitting the feature extractor")
        pass

def command_line_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("-c", "--config", metavar="<configuration file>", help="Configuration file", type=str, required=True)
    parser.add_argument("-p", "--network-log", metavar="<pcap filename>", help="Pcap filename", type=str, required=True)
    parser.add_argument("-q", "--network-label-file", metavar="<network label filename>", help="Network lable filename", type=str, required=True)
    parser.add_argument("-o", "--output", metavar="<output filename prefix>", help="Output filename prefix", type=str, default="noname")
    parser.add_argument("-l", "--log", metavar="<log level (DEBUG/INFO/WARNING/ERROR/CRITICAL)>", help="Log level (DEBUG/INFO/WARNING/ERROR/CRITICAL)", type=str, default="INFO")
    args = parser.parse_args()
    return args

def main():
    args = command_line_args()
    logging.basicConfig(level=args.log)

    if not check_file_availability(args.config):
        logging.error("The configuration file ({}) does not exist.".format(args.config))
        sys.exit(1)

    if not check_file_availability(args.network_log):
        logging.error("The network log file ({}) does not exist.".format(network_log))
        sys.exit(1)

    if not check_file_availability(args.network_label_file):
        logging.error("The network label file ({}) does not exist.".format(network_label_file))
        sys.exit(1)
    
    pname = args.network_log
    nlname = args.network_label_file

    conf = load_configuration_file(args.config, "..")
    c = conf.get("feature_extractor", None)
    fe = FeatureExtractor(None, c)
    logging.debug("pname: {}".format(pname))
    logging.debug("nlname: {}".format(nlname))
    fe.run(pname=pname, nlname=nlname)
    fe.packet_feature_extractor.output(odir=".", ofprefix="mirai", interface="noname", timestamp=time.time())
    fe.flow_feature_extractor.output(odir=".", ofprefix="mirai", interface="noname", timestamp=time.time())

if __name__ == "__main__":
    main()
