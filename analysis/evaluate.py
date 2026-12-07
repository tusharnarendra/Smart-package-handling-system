"""
Compare the rule-based classifier with machine learning models.

Goal: predict how roughly a box was handled (gentle, medium, rough).
Training data: runs whose workbook names contain a severity label.
Evaluation: repeated stratified 5-fold cross-validation; rule tuning happens inside each fold.
"""

import json
import os
import warnings

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix, f1_score
from sklearn.model_selection import RepeatedStratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

from analysis import classify
from analysis.features import FEATURE_NAMES, run_features
from analysis.loader import SEVERITIES, load_dataset

OUT_DIR = os.path.join("analysis", "models")
SEED = 7

# Two feature sets: everything, and without the light features.
# The light features are relative to each run's own starting level, so they do not
# depend on how bright the room was in that session.
NO_LIGHT = [f for f in FEATURE_NAMES if not f.startswith("light_")]
FEATURE_SETS = {"": FEATURE_NAMES, " [no light]": NO_LIGHT}


def models():
    """The machine learning models being compared."""
    return {
        "logistic": make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=2000)),
        "tree(depth2)": DecisionTreeClassifier(max_depth=2, random_state=SEED),
        "random_forest": RandomForestClassifier(n_estimators=300, min_samples_leaf=2, random_state=SEED),
        "grad_boost": GradientBoostingClassifier(n_estimators=100, max_depth=2,
                                                 learning_rate=0.1, random_state=SEED),
    }


def summarize(name, truth, pred):
    """Accuracy, macro F1 and confusion matrix for one classifier."""
    return {
        "model": name,
        "accuracy": np.mean(np.array(truth) == np.array(pred)),
        "macro_f1": f1_score(truth, pred, labels=SEVERITIES, average="macro", zero_division=0),
        "cm": confusion_matrix(truth, pred, labels=SEVERITIES),
    }


def cross_validate(X, y, table):
    """Predict every labelled run with every classifier, using repeated 5-fold CV.

    Returns (true labels, {classifier name: predicted labels}), both in the same order.
    """
    default_key = tuple(4 if k in ("lid_points", "shock_cap") else v[0]
                        for k, v in classify.GRID.items())
    default_scores = table[default_key]

    names = ["rules(default caps)", "rules(tuned)"]
    names += [model + tag for tag in FEATURE_SETS for model in models()]
    preds = {name: [] for name in names}
    truth = []

    cv = RepeatedStratifiedKFold(n_splits=5, n_repeats=10, random_state=SEED)
    for train, test in cv.split(X, y):
        train_labels = list(y[train])

        # Rules with default caps: only the cut points are fitted, on training runs.
        cuts, _ = classify.best_cuts([default_scores[i] for i in train], train_labels)
        preds["rules(default caps)"] += [classify.classify_score(default_scores[i], cuts)
                                         for i in test]

        # Rules with tuned caps: caps and cut points both fitted on training runs.
        params, cuts, _ = classify.tune(table, train, train_labels)
        tuned_scores = table[tuple(params.values())]
        preds["rules(tuned)"] += [classify.classify_score(tuned_scores[i], cuts) for i in test]

        # Machine learning models, with and without the light features.
        for tag, columns in FEATURE_SETS.items():
            for name, model in models().items():
                model.fit(X.iloc[train][columns], y[train])
                preds[name + tag] += list(model.predict(X.iloc[test][columns]))

        truth += list(y[test])

    return truth, preds


def results_section(results, n_runs):
    """Markdown: accuracy table and confusion matrices."""
    lines = [
        "# Handling classification: cross-validated results",
        "",
        f"{n_runs} labelled runs, repeated stratified 5-fold x10.",
        "",
        "| model | accuracy | macro F1 |",
        "|---|---|---|",
    ]
    for r in results:
        lines.append(f"| {r['model']} | {r['accuracy']:.3f} | {r['macro_f1']:.3f} |")

    lines += [
        "",
        "Confusion matrices (rows = truth, cols = predicted; "
        "order gentle, medium, rough; summed over repeats):",
        "",
    ]
    for r in results:
        lines += [f"**{r['model']}**", "```", str(r["cm"]), "```"]
    return lines


def main():
    warnings.filterwarnings("ignore")

    # Load every run and compute its features.
    runs = load_dataset()
    X_all = pd.DataFrame([run_features(r["rows"]) for r in runs])[FEATURE_NAMES]

    # Runs with a severity in their name are used for training; the rest are held out.
    labelled = [i for i, r in enumerate(runs) if r["severity"] in SEVERITIES]
    held_out = [i for i in range(len(runs)) if i not in labelled]
    X = X_all.iloc[labelled].reset_index(drop=True)
    y = np.array([runs[i]["severity"] for i in labelled])
    print(f"{len(labelled)} labelled runs: "
          + ", ".join(f"{s}={(y == s).sum()}" for s in SEVERITIES))

    # Rule scores for every run under every scoring setting (computed once).
    table = classify.score_table([runs[i]["rows"] for i in labelled])

    # Cross-validated comparison of all classifiers.
    truth, preds = cross_validate(X, y, table)
    results = [summarize(name, truth, pred) for name, pred in preds.items()]
    lines = results_section(results, len(labelled))

    # Final models, fitted on all labelled runs.
    params, cuts, train_acc = classify.tune(table, list(range(len(y))), list(y))
    rules = {"params": params, "cuts": list(cuts)}
    forest = models()["random_forest"].fit(X[FEATURE_NAMES], y)
    logistic = models()["logistic"].fit(X[FEATURE_NAMES], y)

    lines += [
        "",
        "## Final rule settings (fit on all labelled runs)",
        "",
        "```json",
        json.dumps(rules, indent=1),
        "```",
        f"Training accuracy (optimistic): {train_acc:.3f}",
        "",
        "## Random forest importance",
        "",
    ]
    importance = sorted(zip(FEATURE_NAMES, forest.feature_importances_), key=lambda item: -item[1])
    for feature, value in importance[:8]:
        lines.append(f"- {feature}: {value:.3f}")

    # Predictions for runs we have no severity label for (sanity check only).
    lines += [
        "",
        "## Held-out runs (not used for training; no true severity)",
        "",
        "| run | name | rules(tuned) | logistic | random_forest |",
        "|---|---|---|---|---|",
    ]
    for i in held_out:
        run = runs[i]
        features = X_all.iloc[[i]][FEATURE_NAMES]
        rule_class = classify.predict(run["rows"], params, cuts)
        lines.append(
            f"| {run['run']} | {run['name'] or 'unlabeled'} | {rule_class} | "
            f"{logistic.predict(features)[0]} | {forest.predict(features)[0]} |"
        )

    # Save the models and the report.
    os.makedirs(OUT_DIR, exist_ok=True)
    joblib.dump({"model": forest, "features": FEATURE_NAMES, "classes": SEVERITIES},
                os.path.join(OUT_DIR, "handling_forest.joblib"))
    with open(os.path.join(OUT_DIR, "rules.json"), "w") as file:
        json.dump(rules, file, indent=1)

    report = "\n".join(lines)
    with open(os.path.join("analysis", "RESULTS.md"), "w") as file:
        file.write(report + "\n")
    print(report)


if __name__ == "__main__":
    main()
