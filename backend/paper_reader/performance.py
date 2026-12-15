"""Worker-local timing and request counters. Nothing here changes the PDF stages."""
from collections import Counter
from contextlib import contextmanager
from functools import wraps
from pathlib import Path
from threading import Event, Lock, Thread
from time import perf_counter

import psutil


def cgroup_oom_kills():
    try:
        fields = dict(line.split() for line in Path("/sys/fs/cgroup/memory.events").read_text().splitlines())
        return int(fields["oom_kill"])
    except (OSError, KeyError, ValueError):
        return None


class ProcessTreeMemory:
    """Sample RSS outside the worker so native calls cannot stall sampling."""

    def __init__(self, pid):
        self.pid = pid
        self.peak = 0
        self.stop = Event()
        self.monitor = Thread(target=self._sample, daemon=True)

    def __enter__(self):
        self.monitor.start()
        return self

    def __exit__(self, *_):
        self.stop.set()
        self.monitor.join()

    def _sample(self):
        try:
            parent = psutil.Process(self.pid)
        except psutil.Error:
            return
        while not self.stop.is_set():
            try:
                children = parent.children(recursive=True)
            except psutil.Error:
                break
            memory = 0
            for process in [parent, *children]:
                try:
                    memory += process.memory_info().rss
                except psutil.Error:
                    pass
            self.peak = max(self.peak, memory)
            self.stop.wait(.05)

    @property
    def peak_mib(self):
        return self.peak / 1048576 if self.peak else None


class Performance:
    def __init__(self):
        self.started = perf_counter()
        self.stages = Counter()
        self.stage_gaps = Counter()
        self.operations = Counter()
        self.counts = Counter(requests=0, failures=0, retries=0, cache_hits=0, cache_misses=0)
        self.request_seconds = 0.0
        self.request_model = None
        self.response_model = None
        self.thinking = None
        self.usage = Counter()
        self.lock = Lock()

    def record_usage(self, usage):
        if usage is None:
            return
        self.usage["reported_responses"] += 1
        for key in ("prompt_tokens", "completion_tokens",
                    "prompt_cache_hit_tokens", "prompt_cache_miss_tokens"):
            value = getattr(usage, key, None)
            if isinstance(value, int):
                self.usage[key] += value
        if (getattr(usage, "prompt_cache_hit_tokens", None) is not None
                and getattr(usage, "prompt_cache_miss_tokens", None) is not None):
            self.usage["reported_cache_breakdowns"] += 1

    @contextmanager
    def measure(self, name):
        start = perf_counter()
        try:
            yield
        finally:
            with self.lock:
                self.operations[name] += perf_counter() - start

    def wrap(self, owner, method, name):
        original = getattr(owner, method)

        @wraps(original)
        def timed(*args, **kwargs):
            with self.measure(name):
                return original(*args, **kwargs)

        setattr(owner, method, timed)

    def report(self):
        with self.lock:
            return {
                "schema_version": 1,
                "stage_seconds": dict(self.stages),
                "operation_seconds": dict(self.operations),
                "between_stages_seconds": dict(self.stage_gaps),
                "worker_seconds": perf_counter() - self.started,
                "model": {
                    **self.counts,
                    "request_seconds_sum": self.request_seconds,
                    "request_model": self.request_model,
                    "response_model": self.response_model,
                    "thinking": self.thinking,
                    "usage": dict(self.usage),
                },
            }
