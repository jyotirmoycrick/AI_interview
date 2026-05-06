"""
MAIIS Model Trainer
====================
Trains and evaluates two scikit-learn classifiers on the MAIIS user-state
dataset, then persists the better-performing model.

Classifiers
───────────
  • DecisionTreeClassifier  (max_depth=4)
  • LogisticRegression      (max_iter=1000, C=1.0)

Both are trained on an 80/20 stratified split.  The model with the higher
test-set accuracy is saved as ``<model_dir>/user_state_model.pkl``.

Usage (CLI)
───────────
  python -m local_voice_ai.train_model
  python -m local_voice_ai.train_model --csv data/dataset/maiis_dataset.csv --model-dir models/

Output artefacts
────────────────
  models/user_state_model.pkl   — best sklearn model (joblib)
  models/feature_names.json     — ordered list of feature column names
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import joblib
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
from sklearn.model_selection import train_test_split
from sklearn.tree import DecisionTreeClassifier


FEATURE_COLUMNS: List[str] = [
    "confidence", "speech_rate", "hesitation",
    "energy_var", "pitch_var", "similarity",
]
LABEL_COLUMN = "label"


def load_dataset(csv_path: Path) -> Tuple[np.ndarray, np.ndarray]:
    """
    Load the MAIIS dataset CSV → (X, y).

    Returns
    -------
    X : float64 array (n_samples, n_features)
    y : object array (n_samples,) of label strings
    """
    if not csv_path.exists():
        raise FileNotFoundError(f"Dataset not found: {csv_path}")

    X_rows: List[List[float]] = []
    y_rows: List[str] = []

    with csv_path.open("r", newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None:
            raise ValueError("CSV file appears to be empty.")
        missing = set(FEATURE_COLUMNS + [LABEL_COLUMN]) - set(reader.fieldnames)
        if missing:
            raise ValueError(f"CSV missing required columns: {missing}")

        for line_no, row in enumerate(reader, start=2):
            try:
                features = [float(row[col]) for col in FEATURE_COLUMNS]
                label = row[LABEL_COLUMN].strip().upper()
            except (KeyError, ValueError) as exc:
                print(f"[train_model] Skipping row {line_no}: {exc}", file=sys.stderr)
                continue
            X_rows.append(features)
            y_rows.append(label)

    if len(X_rows) < 4:
        raise ValueError(f"Dataset has only {len(X_rows)} valid rows. Need ≥ 4.")

    X = np.array(X_rows, dtype=np.float64)
    y = np.array(y_rows, dtype=object)
    print(f"[train_model] Loaded {len(X)} samples from {csv_path}")
    return X, y


def print_feature_importance(model: object, feature_names: List[str]) -> None:
    """Print sorted feature importances for a DecisionTree (no-op otherwise)."""
    if not isinstance(model, DecisionTreeClassifier):
        return
    importances = model.feature_importances_
    order = np.argsort(importances)[::-1]
    print("\n  Feature importances (DecisionTree):")
    print(f"  {'Feature':<16}  Importance")
    print(f"  {'─'*28}")
    for idx in order:
        print(f"  {feature_names[idx]:<16}  {importances[idx]:.4f}")
    print()


def train_and_evaluate(
    X: np.ndarray,
    y: np.ndarray,
    model_dir: Path,
) -> Dict:
    """
    Train both classifiers, evaluate, save the best model.

    Returns dict with dt_accuracy, lr_accuracy, best_model, best_accuracy, report.
    """
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.20, stratify=y, random_state=42
    )
    print(f"[train_model] Split: {len(X_train)} train / {len(X_test)} test (80/20 stratified)")

    labels_sorted = sorted(set(y))

    # ── DecisionTree ──────────────────────────────────────────────────────────
    dt = DecisionTreeClassifier(max_depth=4, random_state=42)
    dt.fit(X_train, y_train)
    dt_pred = dt.predict(X_test)
    dt_acc = float(accuracy_score(y_test, dt_pred))
    dt_report = classification_report(y_test, dt_pred, zero_division=0)
    dt_cm = confusion_matrix(y_test, dt_pred, labels=labels_sorted)

    print("\n" + "═"*52)
    print("  DecisionTreeClassifier (max_depth=4)")
    print("═"*52)
    print(f"  Test accuracy : {dt_acc:.4f}")
    print("\n  Classification report:")
    for line in dt_report.splitlines():
        print(f"  {line}")
    print(f"\n  Confusion matrix  labels={labels_sorted}")
    for row in dt_cm:
        print(f"  {list(row)}")
    print_feature_importance(dt, FEATURE_COLUMNS)

    # ── LogisticRegression ────────────────────────────────────────────────────
    lr = LogisticRegression(max_iter=1000, random_state=42, C=1.0)
    lr.fit(X_train, y_train)
    lr_pred = lr.predict(X_test)
    lr_acc = float(accuracy_score(y_test, lr_pred))
    lr_report = classification_report(y_test, lr_pred, zero_division=0)
    lr_cm = confusion_matrix(y_test, lr_pred, labels=labels_sorted)

    print("\n" + "═"*52)
    print("  LogisticRegression (C=1.0, max_iter=1000)")
    print("═"*52)
    print(f"  Test accuracy : {lr_acc:.4f}")
    print("\n  Classification report:")
    for line in lr_report.splitlines():
        print(f"  {line}")
    print(f"\n  Confusion matrix  labels={labels_sorted}")
    for row in lr_cm:
        print(f"  {list(row)}")
    print()

    # ── Select and save best ──────────────────────────────────────────────────
    if dt_acc >= lr_acc:
        best_obj, best_name, best_acc, best_report = dt, "DecisionTree", dt_acc, dt_report
    else:
        best_obj, best_name, best_acc, best_report = lr, "LogisticRegression", lr_acc, lr_report

    print(f"[train_model] Best model: {best_name} (accuracy={best_acc:.4f})")

    model_dir.mkdir(parents=True, exist_ok=True)
    model_path = model_dir / "user_state_model.pkl"
    joblib.dump(best_obj, model_path)
    print(f"[train_model] Model saved → {model_path}")

    feat_path = model_dir / "feature_names.json"
    with feat_path.open("w", encoding="utf-8") as fh:
        json.dump(FEATURE_COLUMNS, fh, indent=2)
    print(f"[train_model] Feature names saved → {feat_path}")

    return {
        "dt_accuracy":   dt_acc,
        "lr_accuracy":   lr_acc,
        "best_model":    best_name,
        "best_accuracy": best_acc,
        "report":        best_report,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="MAIIS Model Trainer")
    parser.add_argument("--csv", type=Path, default=Path("data/dataset/maiis_dataset.csv"))
    parser.add_argument("--model-dir", type=Path, default=Path("models"), dest="model_dir")
    args = parser.parse_args()

    X, y = load_dataset(args.csv)
    results = train_and_evaluate(X, y, args.model_dir)

    print("\n" + "─"*52)
    print("  Training complete.")
    print(f"  DecisionTree accuracy   : {results['dt_accuracy']:.4f}")
    print(f"  LogisticRegression acc  : {results['lr_accuracy']:.4f}")
    print(f"  Saved model             : {results['best_model']}")
    print(f"  Best accuracy           : {results['best_accuracy']:.4f}")
    print("─"*52 + "\n")


if __name__ == "__main__":
    main()
