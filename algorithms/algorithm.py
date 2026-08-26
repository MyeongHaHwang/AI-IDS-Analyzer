from tqdm.auto import tqdm
from joblib import parallel_backend
import joblib

class Algorithm:
    def __init__(self, name, conf):
        self.name = name
        self.conf = conf
        self.classifier = {}
        self.scale = None
        self.queue = {}
        self.numbers = {}

    def get_name(self):
        return self.name

    def get_preprocessing(self):
        """Return the YAML-driven preprocessing block (Reviewer 2, R2-4)."""
        if isinstance(self.conf, dict):
            block = self.conf.get("preprocessing", None)
            if isinstance(block, dict):
                return block
        return {}

    def get_scaler_name(self, default="standard"):
        return (self.get_preprocessing() or {}).get("scaler", default)

    def get_seed(self, default=42):
        """Return the random seed for this algorithm, read from configuration.

        Stochastic algorithms (decision tree, random forest, gradient-boosted
        trees, neural nets) consume this for reproducibility and for multi-seed
        retraining experiments. Deterministic algorithms (logistic regression
        under lbfgs, naive Bayes) accept it for API symmetry.
        """
        if isinstance(self.conf, dict):
            seed = self.conf.get("seed", None)
            if seed is not None:
                try:
                    return int(seed)
                except (TypeError, ValueError):
                    pass
        return int(default)

    def get_hyperparameters(self, defaults=None):
        """Return YAML-driven hyperparameters for this algorithm.

        Reviewer 2 (R2-4) flagged that hyperparameter choices were
        opaque. The YAML schema now carries::

            model_manager:
              hyperparameters:
                random_forest:
                  n_estimators: 200
                  max_depth: null

        Subclasses call ``self.get_hyperparameters({...defaults...})``
        and feed the result into their classifier constructor.
        """
        merged = dict(defaults or {})
        if isinstance(self.conf, dict):
            block = self.conf.get("hyperparameters", None)
            if isinstance(block, dict):
                override = block.get(self.name, None)
                if isinstance(override, dict):
                    merged.update(override)
        return merged

    def get_queue_length(self, step):
        lst = self.queue.get(step, [])
        return len(lst)

    def add_queue(self, window, step):
        ret = True
        if step not in self.queue:
            self.queue[step] = []

        if len(lst) < 5:
            lst.append(item)
        else:
            ret = False
        return ret

    def learning(self, windows):
        pass

    def detection(self, window):
        pass

    def get_queue(self, step):
        ret = []
        if step in self.queue:
            ret = self.queue[step]
        return ret

    def get_num_item(self, step):
        ret = 0
        if step in self.queue:
            ret = len(self.queue[step])
        return ret

    def set_num_of_windows(self, is_training, num):
        if is_training:
            self.numbers["training"] = num
        else:
            self.numbers["testing"] = num

    def get_num_of_windows(self, is_training):
        ret = 0
        if is_training:
            ret = self.numbers["training"]
        else:
            ret = self.numbers["testing"]
        return ret

    def enqueue(self, step, item):
        if step not in self.queue:
            self.queue[step] = []
        self.queue[step].append(item)

    def flush(self, step):
        if step in self.queue:
            del self.queue[step]
            self.queue[step] = []

class TQDMProgressBar(joblib.parallel.Parallel):
    def __init__(self, *args, total=None, **kwargs):
        self._total = total
        self._pbar = tqdm(total=total)
        super().__init__(*args, **kwargs)

    def print_progress(self):
        completed = self.n_completed_tasks
        self._pbar.n = completed
        self._pbar.refresh()

    def __del__(self):
        self._pbar.close()
