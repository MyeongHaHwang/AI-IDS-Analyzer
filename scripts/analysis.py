import os, sys, argparse, logging
import yaml
from iutils.etc import camel_code

def analysis(fname, threshold):
    tp = 0
    fp = 0
    tn = 0
    fn = 0

    with open(fname, "r") as f:
        f.readline()
        for line in f:
            tmp = line.strip().split(",")
            label = int(tmp[-1])
            prob = float(tmp[-3])

            if prob <= threshold:
                labeled = 1
            else:
                labeled = 0

            if label == 1:
                if labeled == 1:
                    tp += 1
                else:
                    fn += 1
            else:
                if labeled == 1:
                    fp += 1
                else:
                    tn += 1

    print ("precision: {}%".format(round(tp/(tp + fp) * 100, 2)))
    print ("recall: {}%".format(round(tp/(tp + fn) * 100, 2)))

def command_line_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("-i", "--input", help="Input filename", type=str, required=True)
    parser.add_argument("-t", "--threshold", help="Threshold", type=float, default=0.5)
    parser.add_argument("-l", "--log", help="Log level (DEBUG/INFO/WARNING/ERROR/CRITICAL)", default="INFO", type=str)
    args = parser.parse_args()
    return args

def main():
    args = command_line_args()

    logging.basicConfig(level=args.log)

    if not os.path.exists(args.input):
        logging.error("File not exists: {}".format(args.input))
        sys.exit(1)

    fname = args.input
    threshold = args.threshold
    analysis(fname, threshold)

if __name__ == "__main__":
    main()
