import os, sys, argparse, logging
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '2'
import yaml, time
import subprocess
import signal
import warnings
from modules.feature_extractor import FeatureExtractor
from modules.dataset_handler import DatasetHandler
from modules.model_manager import ModelManager
from modules.result_reporter import ResultReporter
from modules.framework_diagnostics import FrameworkDiagnostics
from modules.realtime_inference import RealtimeInferenceRunner, stream_flow_csv
from iutils.etc import check_file_availability
from iutils.etc import load_configuration_file

warnings.filterwarnings("ignore", message="X does not have valid feature *")

class MultiTester:
    def __init__(self, conf, realtime_csv=None):
        self.realtime_csv = realtime_csv
        logging.info("Starting the MultiTester")
        self.start_time = int(time.time())
        self.config = conf
        self.root_directory = conf["common"]["root_directory"]

        self.packet_dataset = {}
        self.flow_dataset = {}
        self.network_log = {}
        self.label = {}
        self.data_type = conf["common"].get("dataset_type", "raw")
        self.packet_dataset["training"] = conf["common"].get("training_packet_dataset", None)
        self.flow_dataset["training"] = conf["common"].get("training_flow_dataset", None)
        self.network_log["training"] = conf["common"].get("training_network_log", None)
        self.label["training"] = conf["common"].get("training_label", None)
        self.packet_dataset["test"] = conf["common"].get("test_packet_dataset", None)
        self.flow_dataset["test"] = conf["common"].get("test_flow_dataset", None)
        self.network_log["test"] = conf["common"].get("test_network_log", None)
        self.label["test"] = conf["common"].get("test_label", None)

        self.packets = {}
        self.windows = {}

        self.output_directory = None
        self.output_file_prefix = conf["common"]["prefix"]
        self.ofname = conf["common"]["output"]

        self.labeled_packet_dataset = []
        self.labeled_flow_dataset = []

        self.timestamp = int(time.time())

        self.sig = signal.SIGINT

        def signal_handler(signum, frame):
            logging.error("Stopping gracefully on capturing Ctrl+C")
            self.quit()
            sys.exit(1)
        signal.signal(self.sig, signal_handler)

        self.diagnostics = FrameworkDiagnostics(prefix=self.output_file_prefix)
        self.init_modules()
        self.run()

        self.quit()
        self.end_time = int(time.time())
        logging.info("Total elapsed time: {} s".format(self.end_time - self.start_time))

    def init_modules(self):
        conf = self.config

        # Initialize the feature extractor
        c = conf.get("feature_extractor", {})
        update_config(conf, c)
        self.feature_extractor = FeatureExtractor(self, c)

        # Initialize the data handler
        c = conf.get("dataset_handler", {})
        update_config(conf, c)
        self.dataset_handler = DatasetHandler(self, c)

        # Initialize the model manager
        c = conf.get("model_manager", {})
        update_config(conf, c)
        # Surface the preprocessing block to algorithms so they can pick
        # the configured scaler / missing-value strategy without having
        # to introspect the feature_extractor section themselves.
        fe_conf = conf.get("feature_extractor", {})
        if isinstance(fe_conf, dict) and "preprocessing" in fe_conf:
            c.setdefault("preprocessing", fe_conf["preprocessing"])
        self.model_manager = ModelManager(self, c)

        # Initialize the result reporter
        c = conf.get("result_reporter", {})
        update_config(conf, c)
        self.result_reporter = ResultReporter(self, c)

    def run(self):
        complete_training = False
        complete_test = False
        diag = self.diagnostics

        logging.info("[IDS Tester] Load the dataset for training")
        diag.begin("load_training")
        if self.data_type == "raw":
            self.packets["training"], self.windows["training"], self.tnames = self.feature_extractor.run(phase="training")
        elif self.data_type == "csv":
            self.packets["training"], self.windows["training"], self.tnames = self.dataset_handler.run(phase="training")
        diag.end(
            "load_training",
            data_type=self.data_type,
            packet_count=len(self.packets.get("training") or []),
            window_count=len(self.windows.get("training") or []),
            attack_classes=list(self.tnames or []),
        )

        logging.info("[IDS Tester] Make the model based on the training set")
        if self.packets.get("training", None) or self.windows.get("training", None):
            if self.packets.get("training"):
                logging.info(" - Training packet dataset: {}".format(len(self.packets["training"])))
            if self.windows.get("training"):
                logging.info(" - Training flow dataset: {}".format(len(self.windows["training"])))
            diag.begin("model_training")
            self.model_manager.run(phase="training", tnames=self.tnames)
            diag.end(
                "model_training",
                training_window_count=len(self.windows.get("training") or []),
                algorithms=list(self.model_manager.names),
            )
            complete_training = True

        logging.info("[IDS Tester] Load the dataset for testing")
        diag.begin("load_test")
        if self.data_type == "raw":
            self.packets["test"], self.windows["test"], _ = self.feature_extractor.run(phase="test")
        elif self.data_type == "csv":
            self.packets["test"], self.windows["test"], _ = self.dataset_handler.run(phase="test")
        diag.end(
            "load_test",
            data_type=self.data_type,
            packet_count=len(self.packets.get("test") or []),
            window_count=len(self.windows.get("test") or []),
        )

        logging.info("[IDS Tester] Test the model based on the test set")
        if self.packets.get("test", None) or self.windows.get("test", None):
            if self.packets.get("test"):
                logging.info(" - Test packet dataset: {}".format(len(self.packets["test"])))
            if self.windows.get("test"):
                logging.info(" - Test flow dataset: {}".format(len(self.windows["test"])))
            diag.begin("model_inference")
            self.model_manager.run(phase="test")
            diag.end(
                "model_inference",
                test_window_count=len(self.windows.get("test") or []),
            )
            complete_test = True

        logging.info("[IDS Tester] Report the performance results")
        if complete_training and complete_test:
            diag.begin("result_reporting")
            self.result_reporter.set_tnames(self.tnames)
            self.result_reporter.run()
            diag.end(
                "result_reporting",
                metrics=list(self.result_reporter.metrics.keys()),
            )

        # Reviewer 2 (R2-6): replay a flow CSV as a stream so we can report
        # end-to-end inference latency under production-style conditions.
        if complete_training and self.realtime_csv:
            logging.info("[IDS Tester] Streaming replay from %s", self.realtime_csv)
            diag.begin("realtime_replay")
            runner = RealtimeInferenceRunner(self.model_manager, prefix=self.output_file_prefix)
            stats = runner.run(stream_flow_csv(self.realtime_csv))
            diag.end("realtime_replay", **{k: v for k, v in stats.items() if not isinstance(v, dict)})
            logging.info("[realtime] stats=%s", stats)

        diag.dump()

    def quit(self):
        logging.info("Quitting the entire processes")
        self.feature_extractor.quit()

    def set_tnames(self, tnames):
        self.tnames = tnames

    def get_tnames(self):
        return self.tnames

    def set_algorithms(self, algorithms):
        self.algorithms = algorithms

    def get_algorithms(self):
        return self.algorithms

    def set_reverse_values(self, rvalues):
        self.rvalues = rvalues

    def get_reverse_values(self):
        return self.rvalues

    def get_root_directory(self):
        return self.root_directory

    def get_labeled_packet_dataset(self):
        return self.labeled_packet_dataset

    def get_labeled_flow_dataset(self):
        return self.labeled_flow_dataset

    def set_output_directory(self, odir):
        self.output_directory = odir

    def get_output_directory(self):
        return self.output_directory

    def set_output_file_prefix(self, ofprefix):
        self.output_file_prefix = ofprefix

    def get_output_filename(self):
        return self.ofname

    def get_output_file_prefix(self):
        return self.output_file_prefix

    def get_training_packet_dataset(self):
        return self.packet_dataset["training"]

    def get_training_flow_dataset(self):
        return self.flow_dataset["training"]

    def get_training_network_log(self):
        return self.network_log["training"]

    def get_training_label(self):
        return self.label["training"]

    def get_test_packet_dataset(self):
        return self.packet_dataset["test"]

    def get_test_flow_dataset(self):
        return self.flow_dataset["test"]

    def get_test_network_log(self):
        return self.network_log["test"]

    def get_test_label(self):
        return self.label["test"]

    def get_timestamp(self):
        return self.timestamp

    def get_packets(self, phase=None):
        if not phase:
            return self.packets
        else:
            return self.packets.get(phase, None)

    def get_windows(self, phase=None):
        if not phase:
            return self.windows
        else:
            return self.windows.get(phase, None)

def update_config(conf, c):
    cconf = conf.get("common", None)
    if cconf:
        c["common"] = {}
        if "task" in cconf:
            c["common"]["task"] = cconf["task"]

        if "target" in cconf:
            c["common"]["target"] = cconf["target"]

        if "unknown" in cconf:
            c["common"]["unknown"] = cconf["unknown"]

def command_line_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("-c", "--config", metavar="<configuration file>", help="Configuration file", type=str, default="config.yaml")
    parser.add_argument("-l", "--log", metavar="<log level (DEBUG/INFO/WARNING/ERROR/CRITICAL)>", help="Log level (DEBUG/INFO/WARNING/ERROR/CRITICAL)", type=str, default="INFO")
    parser.add_argument(
        "--realtime",
        metavar="<flow CSV>",
        help="After training, replay the given flow CSV row-by-row as a streaming inference workload "
             "(addresses Reviewer 2 R2-6). Latency stats are written to <prefix>-realtime.json.",
        type=str,
        default=None,
    )
    args = parser.parse_args()
    return args

def main():
    args = command_line_args()
    logging.basicConfig(level=args.log)

    if not check_file_availability(args.config):
        logging.error("The configuration file ({}) does not exist.".format(args.config))
        sys.exit(1)

    conf = load_configuration_file(args.config, ".")

    logging.debug("configuration: {}".format(conf))
    MultiTester(conf, realtime_csv=args.realtime)

if __name__ == "__main__":
	main()
