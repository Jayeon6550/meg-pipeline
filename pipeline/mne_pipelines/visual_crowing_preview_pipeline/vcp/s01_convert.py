"""Stage 01 - KIT .con loading with digitization.

Provides `load_raw_with_dig` used by later stages, plus a standalone QC main
that records info snapshots (channel counts, dig points, PSD figure) without
writing full FIF copies (con files are read directly by each stage; this
keeps disk usage manageable).

Laser convention (NYUAD):
  hsp = *_basic-surface.txt / *_surface.txt  (head point cloud)
  elp = *_stylus-points.txt / *_laser-points.txt, 3 header lines, keep first
        3 columns; point order NAS, LT, RT, LPA, RPA, CF, LF, RF. MNE takes
        rows 1-3 as cardinal points and rows 4-8 as the 5 HPI coils, matching
        the .mrk coil order (LPA, RPA, CF, LF, RF).
"""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import mne

from .config import Cfg, load_manifest, subject_list
from .utils import write_edited_points, save_json


def load_raw_with_dig(cfg: Cfg, sub: str, man, preload=False,
                      prefer="denoised"):
    """Return (raw, used) where used is a dict of the files consumed."""
    row = man.loc[sub]
    con = row.con_denoised if prefer == "denoised" and row.con_denoised \
        else row.con_raw
    if not isinstance(con, str) or not con:
        raise FileNotFoundError(f"sub-{sub}: no .con in manifest")

    mrks = [m for m in [row.mrk1, row.mrk2] if isinstance(m, str) and m]
    # drop unreadable/empty marker files (e.g. sub-004's 250526-1.mrk)
    good_mrks = []
    for m in mrks:
        try:
            from mne.io.kit import read_mrk
            pts = read_mrk(m)
            if pts is not None and len(pts) >= 3:
                good_mrks.append(m)
        except Exception as e:  # noqa: BLE001
            print(f"sub-{sub}: skipping bad mrk {Path(m).name} ({e})")
    mrks = good_mrks
    hsp, elp = row.hsp, row.elp
    used = dict(con=con, mrk=mrks, hsp=hsp, elp=elp, dig=False)

    if mrks and isinstance(hsp, str) and hsp and isinstance(elp, str) and elp:
        try:
            if str(elp).lower().endswith(".txt"):
                elp_use = str(write_edited_points(
                    Path(elp), cfg.subj_dir("convert", sub)))
            else:
                elp_use = elp
            raw = mne.io.read_raw_kit(
                con, mrk=mrks, elp=elp_use, hsp=hsp,
                preload=preload, verbose="ERROR")
            used["dig"] = True
            used["elp_used"] = elp_use
            return raw, used
        except Exception as e:  # noqa: BLE001
            print(f"sub-{sub}: dig load failed ({e}); falling back to no-dig")
            used["dig_error"] = str(e)
    raw = mne.io.read_raw_kit(con, preload=preload, verbose="ERROR")
    return raw, used


def main(cfg_path=None, subjects=None):
    cfg = Cfg(cfg_path)
    man = load_manifest(cfg)
    subs = subjects or subject_list(cfg, man, need=["con_denoised"])
    for sub in subs:
        try:
            raw, used = load_raw_with_dig(cfg, sub, man, preload=False)
            info = raw.info
            qc = dict(subject=sub, **{k: v for k, v in used.items()},
                      sfreq=info["sfreq"],
                      n_channels=len(raw.ch_names),
                      n_meg=len(mne.pick_types(info, meg=True)),
                      n_dig=len(info["dig"]) if info["dig"] else 0,
                      duration_min=float(raw.times[-1] / 60),
                      highpass=info["highpass"], lowpass=info["lowpass"])
            out = cfg.subj_dir("convert", sub)
            save_json(out / f"sub-{sub}_info_qc.json", qc)
            fig = raw.compute_psd(fmax=100, picks="meg",
                                  n_fft=4096).plot(show=False)
            fig.savefig(out / f"sub-{sub}_psd.png", dpi=120)
            plt.close("all")
            print(f"sub-{sub}: dig={used['dig']} n_dig={qc['n_dig']} "
                  f"dur={qc['duration_min']:.1f}min")
        except Exception as e:  # noqa: BLE001
            print(f"sub-{sub}: ERROR {e}")


if __name__ == "__main__":
    main()
