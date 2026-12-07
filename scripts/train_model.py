"""Train both CloudHawk models on synthetic data.

Usage (from the project root):
    pip install -r backend/requirements.txt
    python scripts/train_model.py [--out ml/saved_models] [--fast]
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.ml.training import train_all  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--out", default=str(ROOT / "ml" / "saved_models"))
ap.add_argument("--fast", action="store_true", help="smaller dataset (quick check)")
a = ap.parse_args()
report = train_all(a.out, scale=0.2 if a.fast else 1.0)
print(json.dumps({"saved_to": a.out, "anomaly": report["anomaly_detector"]["metrics"]["f1"],
                  "risk": report["risk_model"]["metrics"]["f1"]}, indent=2))
