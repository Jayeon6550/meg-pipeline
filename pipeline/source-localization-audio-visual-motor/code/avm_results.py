"""
Single access point for every number that appears in the manuscript.

Nothing in the manuscript is typed by hand: `Results()` loads the JSON and CSV
products of stages 01-05 and exposes them as attributes, so any figure quoted in
the text can be traced back to the file that produced it. If a stage has not been
run, the corresponding attribute is ``None`` and the manuscript builder says so
rather than inventing a value.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import avm_config as cfg  # noqa: E402


def _json(path):
    try:
        return cfg.load_json(path)
    except Exception:
        return None


def _csv(path):
    try:
        return pd.read_csv(path)
    except Exception:
        return None


class Results:
    def __init__(self):
        D, R = cfg.DERIV_DIR, cfg.RESULTS_DIR
        self.trigger_qc = _json(D / "events" / "trigger_qc.json")
        self.dig_qc = _json(D / "digitization" / "digitization_qc.json")
        self.preproc_qc = _json(D / "preproc" / "preproc_qc.json")
        self.coreg_qc = _json(D / "coreg" / "coreg_qc.json")
        self.source_qc = _json(D / "source" / "source_qc.json")
        self.stats_qc = _json(D / "stats" / "stats_qc.json")

        self.triggers = _csv(R / "table_trigger_counts.csv")
        self.preproc = _csv(R / "table_preprocessing.csv")
        self.coreg = _csv(R / "table_coregistration.csv")
        self.sensor_peaks = _csv(R / "table_sensor_peaks.csv")
        self.source_peaks = _csv(R / "table_source_peaks.csv")
        self.agreement = _csv(R / "table_method_agreement.csv")
        self.stats = _csv(R / "table_statistics.csv")

    # -- convenience accessors ---------------------------------------------
    def sensor(self, cond, field):
        return float(self.sensor_peaks.set_index("condition").loc[cond, field])

    def peak(self, cond, method):
        df = self.source_peaks
        return df[(df.condition == cond) & (df.method == method)].iloc[0]

    def agree(self, cond, a, b):
        df = self.agreement
        m = df[(df.condition == cond) &
               (((df.method_a == a) & (df.method_b == b)) |
                ((df.method_a == b) & (df.method_b == a)))]
        return m.iloc[0]

    def clusters(self, test, contrast=None):
        if self.stats is None or not len(self.stats):
            return pd.DataFrame()
        df = self.stats[self.stats.test == test]
        if contrast is not None:
            df = df[df.contrast == contrast]
        return df.sort_values("p_value")

    def max_agreement_distance(self):
        return float(self.agreement["distance_mm"].max())

    def median_agreement_distance(self):
        return float(self.agreement["distance_mm"].median())

    def roi_agreement(self):
        """Pairwise distance between the a priori-restricted peaks of each
        method, which is the comparison the hypothesis is about."""
        from itertools import combinations

        rows = []
        df = self.source_peaks
        for cond in df.condition.unique():
            sub = df[df.condition == cond].set_index("method")
            for a, b in combinations(sub.index, 2):
                pa = sub.loc[a, ["roi_mni_x", "roi_mni_y", "roi_mni_z"]] \
                    .to_numpy(float)
                pb = sub.loc[b, ["roi_mni_x", "roi_mni_y", "roi_mni_z"]] \
                    .to_numpy(float)
                rows.append(dict(
                    condition=cond, method_a=a, method_b=b,
                    distance_mm=float(np.linalg.norm(pa - pb)),
                    latency_difference_ms=float(abs(
                        sub.loc[a, "roi_latency_ms"]
                        - sub.loc[b, "roi_latency_ms"])),
                    same_hemisphere=bool(sub.loc[a, "roi_hemisphere"]
                                         == sub.loc[b, "roi_hemisphere"]),
                ))
        return pd.DataFrame(rows)

    def roi_fraction_range(self):
        v = self.source_peaks["roi_fraction_of_max"] * 100
        return float(v.min()), float(v.max())

    def total_trials(self):
        return int(self.preproc_qc["n_epochs_after"])

    def retention_pct(self):
        q = self.preproc_qc
        return 100.0 * q["n_epochs_after"] / q["n_epochs_before"]

    def ica_removed_range(self):
        v = [r["ica_variance_removed"] * 100 for r in self.preproc_qc["runs"]]
        return min(v), max(v)

    def n_ica_excluded(self):
        return [len(r["ica_excluded"]) for r in self.preproc_qc["runs"]]

    def pulse_width_stats(self):
        w = [c["width_ms_mean"] for q in self.trigger_qc
             for c in q["channels"].values()]
        return float(np.mean(w)), float(np.min(w)), float(np.max(w))

    def summary(self):
        """Terse console dump, used by the verification stage."""
        out = []
        for name in ("trigger_qc", "dig_qc", "preproc_qc", "coreg_qc",
                     "source_qc", "stats_qc"):
            out.append(f"{name:12s} {'present' if getattr(self, name) else 'MISSING'}")
        for name in ("triggers", "preproc", "sensor_peaks", "source_peaks",
                     "agreement", "stats"):
            v = getattr(self, name)
            out.append(f"{name:12s} {'%d rows' % len(v) if v is not None else 'MISSING'}")
        return "\n".join(out)


if __name__ == "__main__":
    print(Results().summary())
