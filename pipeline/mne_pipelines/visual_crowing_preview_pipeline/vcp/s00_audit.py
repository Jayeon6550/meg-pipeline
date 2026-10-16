"""Stage 00 - dataset audit and manifest construction.

Scans the Box dataset and resolves, per subject:
  con_raw, con_denoised, mrk files, behavioral .mat, trigger log, EDF,
  laser surface (hsp), laser stylus points (elp), T1/anat, session date.

Known layout quirks handled (audit of 2026-08-24):
  * meg-computer-data/sub-004..006 keep files under meg/ + derivatives/
  * denoised con naming: *_denoised.con, *_Noise_Reduction_Filter.con,
    *_analysis_01_noise-reduced-file.con, sub-21_denoised.con (unpadded)
  * .mat may live in subject folder, its derivatives/, stimuli/,
    top-level sub-032/, or stimulus-computer-data/Sub-XXX-vcp.mat
  * laser scans live in data-before-mar-14/sort elsewhere/laserscan/sub-XXX
    (001..019; 017 & 018 share one file), meg-computer-data/sub-006/laserscan,
    and BIDS-named .pos in data-before-mar-14/sub-XXX/meg
  * sub-001 files partly named sub-pilot*
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from .config import Cfg
from .utils import save_json


def _find(globs, base: Path, exclude_substr=()):
    hits = []
    for g in globs:
        hits += [p for p in base.glob(g) if p.is_file()]
    out = []
    for p in hits:
        if any(x.lower() in p.name.lower() for x in exclude_substr):
            continue
        if p not in out:
            out.append(p)
    return out


def _pick_first(paths):
    return str(paths[0]) if paths else ""


def build_manifest(cfg: Cfg) -> pd.DataFrame:
    root = cfg.bids_root
    mc = root / "meg-computer-data"
    stim_pc = root / "stimulus-computer-data"
    dbm = root / "data-before-mar-14"
    laser_root = dbm / "sort elsewhere" / "laserscan"

    subs = sorted(d.name.split("-")[1] for d in mc.glob("sub-*") if d.is_dir())
    rows = []
    for sub in subs:
        sdir = mc / f"sub-{sub}"
        subn = int(sub)
        ov = cfg.overrides.get(sub, {}) or cfg.overrides.get(str(subn), {})

        # ---------------- con files ----------------
        cons = _find(["**/*.con"], sdir)
        den = [p for p in cons if re.search(
            r"denoi|noise[-_ ]?reduc|_NR|CALM", p.name, re.IGNORECASE)]
        raw = [p for p in cons if p not in den]
        # sub-001 special: top-level sub-001 folder
        if not cons and (root / f"sub-{sub}" / "meg").exists():
            cons = _find(["**/*.con"], root / f"sub-{sub}")
            den = [p for p in cons if re.search(
                r"denoi|noise[-_ ]?reduc|CALM", p.name, re.IGNORECASE)]
            raw = [p for p in cons if p not in den]

        # ---------------- mrk ----------------
        mrks = _find(["**/*.mrk"], sdir,
                     exclude_substr=tuple(ov.get("mrk_exclude", [])) + ("OLD",))
        if not mrks and (root / f"sub-{sub}" / "meg").exists():
            mrks = _find(["**/*.mrk"], root / f"sub-{sub}",
                         exclude_substr=("OLD",))
        mrks = sorted(mrks, key=lambda p: p.name)
        if len(mrks) > 2:      # policy: first + last (pre/post experiment)
            mrks = [mrks[0], mrks[-1]]

        # session date from mrk name YYMMDD-*.mrk
        sess_date = ""
        if mrks:
            m = re.match(r"(\d{6})-", mrks[0].name)
            if m:
                y, mo, d = m.group(1)[:2], m.group(1)[2:4], m.group(1)[4:6]
                sess_date = f"20{y}-{mo}-{d}"

        # ---------------- behavioral .mat ----------------
        mats = _find([f"**/*{subn:03d}-vcp*.mat", f"**/*-{subn}-vcp*.mat"],
                     sdir)
        if not mats:
            mats = _find([f"Sub-{subn:03d}-vcp*.mat", f"Subj-{subn:03d}-vcp*.mat",
                          f"Sub-{subn}-vcp*.mat"], root / f"sub-{sub}") \
                if (root / f"sub-{sub}").exists() else []
        if not mats:
            mats = _find([f"Sub-{subn:03d}-vcp*.mat",
                          f"Subj-{subn:03d}-vcp*.mat"], stim_pc)
        mats = [p for p in mats if "aborted" not in p.name.lower()] or mats

        # ---------------- trigger log ----------------
        logs = _find([f"**/trigger_log_s{subn:03d}_*.txt"], sdir)
        if not logs:
            logs = _find([f"trigger_log_s{subn:03d}_*.txt"], stim_pc)
        if not logs and (root / f"sub-{sub}").exists():
            logs = _find([f"**/trigger_log_s{subn:03d}_*.txt"],
                         root / f"sub-{sub}")
        logs = sorted(logs, key=lambda p: p.name)[-1:]  # latest

        # ---------------- eye tracker EDF ----------------
        edfs = _find([f"**/Subj{subn:03d}*.edf", f"**/Subj{subn}.edf"], sdir)
        if not edfs:
            edfs = _find([f"Subj{subn:03d}*.edf", f"Subj{subn}.edf"], stim_pc)

        # ---------------- laser digitization ----------------
        hsp = elp = ""
        cand_dirs = [laser_root / f"sub-{sub}", sdir / "laserscan"]
        # 017/018 share one scan file set stored in each folder
        for cd in cand_dirs:
            if not cd.exists():
                continue
            surf = _find(["*surface*.txt"], cd) or \
                _find(["*laser-project*.txt"], cd)   # sub-011 naming
            styl = _find(["*stylus*.txt", "*laser-points*.txt",
                          "*points*.txt"], cd)
            styl = [p for p in styl
                    if "surface" not in p.name.lower()
                    and "project" not in p.name.lower()]
            if surf and not hsp:
                hsp = str(surf[0])
            if styl and not elp:
                elp = str(styl[0])
        # NOTE: BIDS .pos files exist for some subjects in
        # data-before-mar-14/sub-XXX/meg but mne.read_raw_kit rejects the
        # .pos extension, so they are not used automatically.

        # ---------------- anat ----------------
        # 1) central BIDS anat store keyed by MRI facility ID: choose the
        #    T1 acquired closest to the MEG session date
        t1 = ""
        t1_date = ""
        t1_n = 0
        mri_map = cfg.d.get("mri_id_map", {}) or {}
        mri_id = mri_map.get(sub) or mri_map.get(str(subn))
        if mri_id:
            cand_dir = root / "anat" / "rawdata" / f"sub-{int(mri_id):04d}"
            cands = sorted(cand_dir.glob("ses-*/anat/*_T1w.nii.gz"))
            t1_n = len(cands)
            if cands:
                import datetime as _dt
                import json as _json
                ref = None
                if sess_date:
                    ref = _dt.date.fromisoformat(sess_date)

                # date tables supplied by the MRI facility. Two accepted
                # formats in <bids_root>/anat/rawdata/:
                #   t1_session_dates.csv        mri_id,ses,acq_date
                #   MRI_ID_VCP_Project_dates.txt  tab-sep: Subject ID/Session/Date
                date_tab = {}
                for fname, sep, cols in [
                        ("t1_session_dates.csv", ",",
                         ("mri_id", "ses", "acq_date")),
                        ("MRI_ID_VCP_Project_dates.txt", "\t",
                         ("Subject ID", "Session", "Date"))]:
                    fp = root / "anat" / "rawdata" / fname
                    if not fp.exists():
                        continue
                    try:
                        _d = pd.read_csv(fp, sep=sep, dtype=str,
                                         skip_blank_lines=True,
                                         engine="python")
                        _d.columns = [c.strip() for c in _d.columns]
                        for _, rr in _d.dropna().iterrows():
                            key = (int(str(rr[cols[0]]).strip()),
                                   str(rr[cols[1]]).strip()
                                   .replace("ses-", "").zfill(2))
                            date_tab[key] = _dt.date.fromisoformat(
                                str(rr[cols[2]]).strip()[:10])
                    except Exception as e:  # noqa: BLE001
                        print(f"warning: could not parse {fname}: {e}")

                def _t1_date(p):
                    # 1) facility-provided date table
                    m = re.search(r"ses-(\d+)", str(p))
                    if m and (int(mri_id), m.group(1).zfill(2)) in date_tab:
                        return date_tab[(int(mri_id), m.group(1).zfill(2))]
                    # 2) BIDS sidecar (works if a re-export keeps dates)
                    js = p.parent / (p.name.replace(".nii.gz", ".json"))
                    try:
                        meta = _json.loads(js.read_text())
                        acq = meta.get("AcquisitionDateTime") or \
                            meta.get("AcquisitionDate") or ""
                        return _dt.date.fromisoformat(acq[:10])
                    except Exception:  # noqa: BLE001
                        return None

                dated = [(p, _t1_date(p)) for p in cands]
                if ref and any(d for _, d in dated):
                    pick = min(
                        dated,
                        key=lambda pd_: abs((pd_[1] - ref).days)
                        if pd_[1] else 10**6)
                else:
                    pick = dated[-1]      # latest session as fallback
                t1 = str(pick[0])
                t1_date = pick[1].isoformat() if pick[1] else ""
        # 2) legacy per-subject anat folders (e.g. sub-001 DICOM)
        if not t1:
            for cand in [dbm / f"sub-{sub}" / "anat",
                         root / f"sub-{sub}" / "anat", sdir / "anat"]:
                if cand.exists():
                    hits = _find(["*.nii", "*.nii.gz", "*.dcm", "*.mgz"],
                                 cand)
                    if hits:
                        t1 = str(hits[0])
                        break
        fs_dir = dbm / "derivatives" / "freesurfer_output" / f"sub-{sub}"
        has_fs = (fs_dir / "surf").exists()

        row = dict(
            subject=sub,
            session_date=sess_date,
            con_raw=_pick_first(sorted(raw, key=lambda p: len(p.name))),
            con_denoised=_pick_first(den),
            n_con=len(cons),
            mrk1=str(mrks[0]) if mrks else "",
            mrk2=str(mrks[1]) if len(mrks) > 1 else "",
            mat=_pick_first(mats),
            trigger_log=_pick_first(logs),
            edf=_pick_first(edfs),
            hsp=hsp,
            elp=elp,
            t1=t1,
            t1_date=t1_date,
            t1_n_candidates=t1_n,
            freesurfer=str(fs_dir) if has_fs else "",
            note=ov.get("note", ""),
        )
        # apply explicit per-subject overrides for any manifest column
        for k, v in ov.items():
            if k in row and k not in ("note",):
                row[k] = v
        rows.append(row)

    man = pd.DataFrame(rows)
    out = cfg.manifest_csv
    out.parent.mkdir(parents=True, exist_ok=True)
    man.to_csv(out, index=False)

    # availability summary
    summary = {
        "n_subjects": len(man),
        "with_denoised_con": int((man.con_denoised != "").sum()),
        "with_mat": int((man.mat != "").sum()),
        "with_trigger_log": int((man.trigger_log != "").sum()),
        "with_edf": int((man.edf != "").sum()),
        "with_laser(hsp&elp)": int(((man.hsp != "") & (man.elp != "")).sum()),
        "with_t1": int((man.t1 != "").sum()),
        "missing_mat": man.loc[man.mat == "", "subject"].tolist(),
        "missing_log": man.loc[man.trigger_log == "", "subject"].tolist(),
        "missing_laser": man.loc[(man.hsp == "") | (man.elp == ""),
                                 "subject"].tolist(),
    }
    save_json(cfg.deriv_root / "manifest" / "manifest_summary.json", summary)
    print(pd.Series(summary).to_string())
    return man


def main(cfg_path=None):
    cfg = Cfg(cfg_path)
    build_manifest(cfg)


if __name__ == "__main__":
    main()
