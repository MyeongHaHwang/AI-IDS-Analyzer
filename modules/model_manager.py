import os, sys, argparse, logging
import time
import threading
import copy
import pathlib
fpath = pathlib.Path(__file__).parent.resolve()
root_directory = os.path.abspath("{}/..".format(fpath))
if root_directory not in sys.path:
    sys.path.insert(0, root_directory)
from iutils.etc import check_file_availability
from iutils.etc import load_configuration_file
from iutils.autils import init_algorithms
from definitions.window_set import WindowSet
from modules.module import Module
from sklearn import metrics
from tqdm import tqdm

usleep = lambda x: time.sleep(x/1000000.0)
THREAD_USLEEP_TIME = 30000
WAITING_USLEEP_TIME = 10000
PROCESS_TIMEOUT = 3/1000000.0
OFFSET = 0.2

class ModelManager(Module):
    def __init__(self, core, conf):
        logging.debug("Initialize ModelManager")
        super().__init__(core, conf)
        
        self.algorithms = {}
        cconf = conf.get("common", {})
        # Reviewer 2 (R2-4): forward the YAML hyperparameter block to each
        # algorithm by merging it into the per-algorithm config object so
        # Algorithm.get_hyperparameters() can resolve overrides.
        algo_conf = dict(cconf)
        hp_block = conf.get("hyperparameters", None)
        if isinstance(hp_block, dict):
            algo_conf["hyperparameters"] = hp_block
        pp_block = conf.get("preprocessing", None)
        if isinstance(pp_block, dict):
            algo_conf["preprocessing"] = pp_block
        init_algorithms(self, algo_conf)

        self.training_set = WindowSet()
        self.training_packets = 0
        self.test_set = WindowSet()
        self.test_packets = 0
    
        self.detections = 0
        self.total_windows = 0

        self.learning_time = {}

        self.tnames = []

        self.names = []
        self.amodels = {}
        self.wlst = {}
        algorithms = self.config.get("algorithms", None)
        for a in algorithms:
            if algorithms[a]:
                self.names.append(a)
                self.amodels[a] = self.algorithms[a]
        self.set_algorithms(self.amodels)
        logging.debug("algorithms: {}".format(self.names))

    def run(self, phase=None, tnames=None):
        logging.info("Running the model manager")
        if tnames:
            for tname in tnames:
                if tname not in self.tnames:
                    self.tnames.append(tname)
            self.set_tnames(self.tnames)
        tnames = self.tnames

        if not phase:
            logging.error("No phase is specified")
            sys.exit(1)

        windows = self.get_windows(phase=phase)
        if not windows:
            logging.error("No window is assigned")
            sys.exit(1)

        for aname in self.names:
            self.algorithms[aname].set_num_of_windows(is_training=(phase=="training"), num=len(windows))

        if phase == "training":
            logging.info("  - Training the model")
            start = int(time.time())
            for window in tqdm(windows, leave=True, colour='magenta'):
                self.learning(window=window)
            end = int(time.time())
            #for tname in tnames:
            #    conf = self.config
            #    cconf = conf.get("common", {})
            #    labels = self.training_set.get_labels(cconf, tname)

            #    if sum(self.training_set.get_labels(cconf, tname)) > 0:
            #        if tname not in self.tnames:
            #            self.tnames.append(tname)
            #    else:
            #        if tname in self.tnames:
            #            self.tnames.remove(tname)
            self.learning(window=None)
            self.fvalues = self.training_set.get_forward_values()
            self.rvalues = self.training_set.get_reverse_values()
            self.set_reverse_values(self.rvalues)
        elif phase == "test":
            logging.info("  - Testing the model")
            self.total_windows = len(windows)
            for window in tqdm(windows, leave=True, colour='magenta'):
                self.detection(window=window)

        #print ("self.fvalues: {}".format(self.fvalues))
        #print ("self.rvalues: {}".format(self.rvalues))

    def add_algorithm(self, algorithm):
        self.algorithms[algorithm.get_name()] = algorithm
        logging.debug("Algorithm {} is loaded".format(algorithm.get_name()))

    def learning(self, window):
        tnames = self.tnames
        conf = self.config
        cconf = conf.get("common", {})
        task = cconf.get("task", "multi")
        target = cconf.get("target", "attack_name")
        if window:
            self.training_packets += window.get_num_of_packets("both")
            self.training_set.add_window(window)

        else:
            logging.info("Generating the model based on the training set")
            length = self.training_set.get_windows_length()
            logging.info("  - # of Samples in Dataset: {}".format(length))
            remove = []

            if task == "binary":
                logging.info("# Generating the binary classification models based on {}".format(target))
            else:
                logging.info("# Generating the multi-classification models based on {}".format(target))

            if self.names:
                for aname in self.names:
                    logging.info(" - Building the model based on {}".format(aname))
                    before = time.time()
                    self.algorithms[aname].learning(self.training_set)
                    after = time.time()
                    self.learning_time[aname] = round(after - before, 2)
                    logging.info("  => Model created for {} s".format(self.learning_time[aname]))

            logging.info("Finishing the model creation based on the training set")

    def detection(self, window):
        logging.debug("Detecting the anomalies on windows")
        conf = self.config
        cconf = conf.get("common", {})
        target = cconf.get("target", "attack_name")
        task = cconf.get("task", "multi")
        if window:
            aresult = None
            for aname in self.names:
                if aname not in self.wlst:
                    self.wlst[aname] = []
                self.wlst[aname].append(window)
                logging.debug("# Detecting anomalies based on {}".format(aname))
                start = time.time()
                result = self.algorithms[aname].detection(window)
                end = time.time()
                logging.debug("  - detection time: {} s".format(end - start))

                if result:
                    aresult, aprob = result
                    for i in range(len(aresult)):
                        if target == "attack_flag":
                            self.wlst[aname][i].set_attack_flag_labeled(aname, aresult[i])
                        elif target == "attack_step":
                            step = self.rvalues.get(aresult[i], "error")
                            self.wlst[aname][i].set_attack_step_labeled(aname, step)
                        elif target == "attack_name":
                            name = self.rvalues.get(aresult[i], "error")
                            self.wlst[aname][i].set_attack_name_labeled(aname, name)
                            #if name != "benign":
                            #print ("{}> aresult[{}]: {}, aprob[{}]: {}, aprob[{}][{}]: {}, name: {}".format(aname, i, aresult[i], i, aprob[i], i, aresult[i], aprob[i][aresult[i]], name))
                            #print ("{}> aresult[{}]: {}, aprob[{}]: {}, name: {}".format(aname, i, aresult[i], i, aprob[i], name))
                        self.wlst[aname][i].set_attack_prob(aname, aprob[i])
                        if aresult[i] == 1:
                            logging.debug("{}) The Window is identified as an anomalous one".format(aname))
                        ltime = self.learning_time[aname]
                        self.wlst[aname][i].set_learning_time(aname, ltime)
                        dtime = (end - start) / len(aresult)
                        self.wlst[aname][i].set_detection_time(aname, dtime)
                    self.wlst[aname] = []

            logging.debug("# Finishing the detection")

def command_line_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("-c", "--config", metavar="<configuration file>", help="Configuration file", type=str, required=True)
    parser.add_argument("-l", "--log", help="Log level (DEBUG/INFO/WARNING/ERROR/CRITICAL)", type=str)

    args = parser.parse_args()
    return args

def main():
    args = command_line_args()
    logging.basicConfig(level=args.log)

    if not check_file_availability(args.config):
        logging.error("The configuration file ({}) does not exist.".format(args.config))
        sys.exit(1)

    conf = load_configuration_file(args.config, "..")
    c = conf.get("model_manager", None)
    mm = ModelManager(None, c)

if __name__ == "__main__":
    main()
