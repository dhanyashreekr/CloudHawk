"""Shared ML constants. Window/horizon are counted in collection samples."""
WINDOW = 12          # samples of history used to build features (about 2 min at 10 s interval)
HORIZON = 30         # failure horizon in samples (about 5 min at 10 s interval)
MIN_SAMPLES = 5      # fewer samples than this -> "insufficient data"
MODEL_VERSION = "1.0.0-synthetic"

# Raw metrics used by the anomaly detector. Network is excluded on purpose: its normal
# level depends on the deployment, and the demo workload has almost no real traffic.
ANOMALY_FEATURES = ["cpu", "mem", "disk", "rt", "err"]

# Window features used by the failure-risk model.
RISK_FEATURES = [
    "cpu_mean", "cpu_trend", "mem_mean", "mem_trend", "mem_growth",
    "rt_mean", "rt_trend", "err_mean", "err_trend", "disk",
    "recent_anomalies", "health_failures",
]
FEATURE_LABELS = {
    "cpu_mean": "average CPU", "cpu_trend": "CPU trend", "mem_mean": "average memory",
    "mem_trend": "memory trend", "mem_growth": "memory growth rate", "rt_mean": "average response time",
    "rt_trend": "response-time trend", "err_mean": "average error rate", "err_trend": "error-rate trend",
    "disk": "disk usage", "recent_anomalies": "recent anomalies", "health_failures": "recent health-check failures",
}
FEATURE_UNITS = {
    "cpu_mean": "%", "cpu_trend": " pts", "mem_mean": "%", "mem_trend": " pts", "mem_growth": " pts/sample",
    "rt_mean": " ms", "rt_trend": " ms", "err_mean": "%", "err_trend": " pts", "disk": "%",
    "recent_anomalies": "", "health_failures": "",
}
