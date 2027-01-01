"""Elapsed seconds on one machine. Keep worker and client clocks separate."""
from time import perf_counter


class Stages:
    def __init__(self, announce=False):
        self.durations = {}
        self.name = None
        self.started = None
        self.announce = announce

    def start(self, name=None):
        now = perf_counter()
        if self.name is not None:
            seconds = self.durations.get(self.name, 0) + now - self.started
            self.durations[self.name] = round(seconds, 6)
            if self.announce:
                print(f"[local {seconds:.2f}s] {self.name}", flush=True)
        self.name, self.started = name, now
