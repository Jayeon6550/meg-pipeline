"""Stage 11 - HTML reports (per subject + group) via mne.Report."""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import mne

from .config import Cfg, load_manifest, subject_list


def subject_report(cfg: Cfg, sub: str):
    rep = mne.Report(title=f"VCP sub-{sub}")
    conv = cfg.deriv_root / "convert" / f"sub-{sub}"
    ev = cfg.deriv_root / "events" / f"sub-{sub}"
    epo = cfg.deriv_root / "epochs" / f"sub-{sub}"
    evo = cfg.deriv_root / "evoked" / f"sub-{sub}"

    psd = conv / f"sub-{sub}_psd.png"
    if psd.exists():
        rep.add_image(psd, title="Raw PSD (denoised con)")
    qc_f = ev / f"sub-{sub}_qc.json"
    if qc_f.exists():
        rep.add_code(json.dumps(json.loads(qc_f.read_text()), indent=2),
                     title="Events QC", language="json")
    pq = epo / f"sub-{sub}_preproc_qc.json"
    if pq.exists():
        rep.add_code(json.dumps(json.loads(pq.read_text()), indent=2),
                     title="Preprocessing QC", language="json")
    for lock in ("preview", "target"):
        f = evo / f"sub-{sub}_lock-{lock}-ave.fif"
        if f.exists():
            evokeds = mne.read_evokeds(f, verbose="ERROR")
            ga = [e for e in evokeds if e.comment == "all"]
            if ga:
                rep.add_evokeds(ga[0], titles=f"{lock}-locked (all trials)",
                                n_time_points=6)
    out = cfg.subj_dir("reports", sub) / f"sub-{sub}_report.html"
    rep.save(out, overwrite=True, open_browser=False)
    print(f"sub-{sub}: report -> {out}")


def group_report(cfg: Cfg):
    rep = mne.Report(title="VCP group")
    g = cfg.deriv_root / "evoked" / "group"
    for img in sorted(g.glob("*.png")):
        rep.add_image(img, title=img.stem)
    for extra in [cfg.deriv_root / "behavior",
                  cfg.deriv_root / "stats_sensor",
                  cfg.deriv_root / "stats_source"]:
        for img in sorted(extra.glob("*.png")):
            rep.add_image(img, title=f"{extra.name}/{img.stem}")
    out = cfg.deriv_root / "reports" / "group_report.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    rep.save(out, overwrite=True, open_browser=False)
    print(f"group report -> {out}")


def main(cfg_path=None, subjects=None):
    cfg = Cfg(cfg_path)
    man = load_manifest(cfg)
    subs = subjects or subject_list(cfg, man)
    for sub in subs:
        try:
            subject_report(cfg, sub)
        except Exception as e:  # noqa: BLE001
            print(f"sub-{sub}: report failed: {e}")
    group_report(cfg)


if __name__ == "__main__":
    main()
