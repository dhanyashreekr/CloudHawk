"""python -m app.ml  [--out DIR] [--fast]   ->  train both models and write evaluation.json"""
import argparse
import json
import logging

from app.ml.training import train_all

logging.basicConfig(level=logging.INFO)
ap = argparse.ArgumentParser()
ap.add_argument("--out", default="models")
ap.add_argument("--fast", action="store_true", help="smaller synthetic dataset (for tests)")
a = ap.parse_args()
rep = train_all(a.out, scale=0.2 if a.fast else 1.0)
print(json.dumps({"anomaly_f1": rep["anomaly_detector"]["metrics"]["f1"], "risk_f1": rep["risk_model"]["metrics"]["f1"]}))
