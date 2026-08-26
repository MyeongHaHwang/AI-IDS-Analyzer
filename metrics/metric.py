from tqdm.auto import tqdm
from joblib import parallel_backend
import joblib

class Metric:
    def __init__(self, name, conf):
        self.name = name
        self.conf = conf
        self.values = {}

    def get_name(self):
        return self.name

    def get_value(self, aname):
        ret = self.values.get(aname, None)
        return ret

    def print(self, aname):
        print ("  - {}: {}{}".format(self.get_name(), self.get_value(aname), self.get_unit()))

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
