"""Swap points for the outside world. Tests replace these attributes with fakes."""
from app.healing.executor import Executor
from app.monitoring import clients, workload_admin


class Deps:
    def __init__(self) -> None:
        self.fetch_metrics = clients.fetch_metrics
        self.probe = clients.probe
        self.admin_call = workload_admin.admin_call
        self.executor = Executor()


deps = Deps()
