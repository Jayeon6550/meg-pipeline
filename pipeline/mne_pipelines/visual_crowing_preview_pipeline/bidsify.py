#!/usr/bin/env python
"""BIDSify the Visual Crowding Preview dataset (non-destructive).

Source of truth: the stage-00 manifest + events metadata + behav CSVs.
Target: C:/Users/hz3752/Box/MEG/Data/visual_crowding_preview_bids
Original dataset is only read, never modified.

Naming follows the lab's own VCP precedent (data-before-mar-14) and
pipeline/bids_validation conventions:
  sub-XXX/meg/sub-XXX_task-visualcrowdpreview_meg.con
  sub-XXX/meg/sub-XXX_task-visualcrowdpreview_proc-CALMnoisereduction_meg.con
  sub-XXX/meg/sub-XXX_task-visualcrowdpreview_acq-N_space-ALS_markers.mrk
  sub-XXX/meg/sub-XXX_acq-head_headshape.pos      (laser surface)
  sub-XXX/meg/sub-XXX_acq-points_headshape.pos    (stylus points)
  sub-XXX/meg/sub-XXX_coordsystem.json
  sub-XXX/meg/sub-XXX_task-visualcrowdpreview_events.tsv / _channels.tsv
  sub-XXX/anat/sub-XXX_T1w.nii.gz (+.json, closest-to-MEG session)
  sub-XXX/beh/sub-XXX_task-visualcrowdpreview_beh.tsv
  sourcedata/sub-XXX/  (trigger logs, .mat, .edf, laser project files)
  derivatives/mne-vcp-pipeline/, derivatives/freesurfer/

Usage:
  python bidsify.py --phase meta      # tree, sidecars, events, small files
  python bidsify.py --phase heavy     # con files (raw + denoised)
  python bidsify.py --phase deriv     # pipeline derivatives + freesurfer
  python bidsify.py --phase all
Re-runnable: existing files are skipped when sizes match.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vcp.config import Cfg, load_manifest  # noqa: E402

cfg = Cfg()
BIDS = Path(r"C:\Users\hz3752\Box\MEG\Data\visual_crowding_preview_bids")
TASK = "visualcrowdpreview"
DER = cfg.deriv_root
PROG = DER / "bids_progress.tsv"


def log(sub, item, state):
    with open(PROG, "a", encoding="utf-8") as f:
        f.write(f"{sub}\t{item}\t{state}\n")
    print(f"{sub}: {item} {state}", flush=True)


def cp(src, dst, sub="root", item=None):
    """Copy if missing or size differs. src may be str/Path; '' -> skip."""
    if not src or not isinstance(src, (str, Path)):
        return False
    src = Path(src)
    item = item or dst.name
    if not src.exists():
        log(sub, item, "SOURCE_MISSING")
        return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        ds, ss = dst.stat(), src.stat()
        # skip only when size matches AND the copy is not older than the
        # source (copy2 preserves mtime; recomputed derivatives with equal
        # sizes still propagate)
        if ds.st_size == ss.st_size and ds.st_mtime >= ss.st_mtime - 2:
            return True
    shutil.copy2(src, dst)
    log(sub, item, "copied")
    return True


# ------------------------------------------------------------------ root
def write_root(man):
    BIDS.mkdir(parents=True, exist_ok=True)
    dd = {
        "Name": "Visual Crowding Preview - Arabic reading MEG "
                "(NYU Abu Dhabi NeuroWaves/PAC Lab)",
        "BIDSVersion": "1.8.0",
        "DatasetType": "raw",
        "License": "Internal - NYUAD IRB restrictions apply",
        "Authors": ["Maitha AlShaali", "Hadi Zaatiti", "Tasnim Ezzeddin",
                    "Osama Abdullah", "David Melcher"],
        "Acknowledgements": "NYUAD MEG facility (NeuroWaves); Kawader "
                            "research fellowship program",
        "EthicsApprovals": ["NYU Abu Dhabi IRB (protocol TBD)"],
        "ReferencesAndLinks": [
            "https://paclab-nyuad.readthedocs.io/en/latest/projects/"
            "arabic_visual_crowding.html"],
        "GeneratedBy": [{
            "Name": "vcp bidsify.py",
            "Description": "Non-destructive conversion from "
                           "MEG/Data/visual_crowding_preview using the "
                           "pipeline manifest (naming per lab conventions)",
        }],
    }
    (BIDS / "dataset_description.json").write_text(
        json.dumps(dd, indent=2), encoding="utf-8")

    readme = """# Visual Crowding Preview (Arabic reading, MEG)

Gaze-contingent single-saccade preview paradigm in Arabic: peripheral word
previews at +/-600 px (18.7 deg at the measured display geometry: 0.60 m
distance, 65 x 37 cm projected image) with 4 crowding (inter-letter
spacing) x 4 letter
connectedness levels, swapped to the clean word during the saccade
(320 trials/subject). KIT/Yokogawa 208-channel MEG at 1000 Hz + EyeLink
1000 Plus. Data 2025-05 .. 2026-02, sub-001..sub-033 (sub-001 = pilot task
version, excluded from analyses; see participants.tsv).

Trigger channels (KIT 224-231): experiment start / fixation confirmed /
preview onset coding crowding 1-4 / target onset / probe onset.
Connectedness is not in the triggers; per-trial variables live in
*_events.tsv (recovered from stimulus logs and behavioral tables; see
derivatives/mne-vcp-pipeline documentation and AUDIT_REPORT in the
pipeline repository).

Conversion is non-destructive; original files remain in
MEG/Data/visual_crowding_preview. sourcedata/ holds per-subject stimulus
logs, MATLAB .mat trial tables, EyeLink .edf files, and laser scanner
project files. derivatives/ holds the MNE pipeline outputs and FreeSurfer
reconstructions.
"""
    (BIDS / "README.md").write_text(readme, encoding="utf-8")

    # participants
    demo_f = DER / "behav" / "demographics.csv"
    demo = pd.read_csv(demo_f, dtype={"subject": str}) if demo_f.exists() \
        else pd.DataFrame()
    demo = demo.set_index(demo.subject.str.zfill(3)) if len(demo) else demo
    rows = []
    for sub in man.index:
        age = sex = "n/a"
        if len(demo) and sub in demo.index:
            a = demo.loc[sub, "age"]
            age = int(a) if pd.notna(a) and int(a) > 0 else "n/a"
            s = str(demo.loc[sub, "sex"]).upper()
            sex = s if s in ("M", "F") else "n/a"
        grp = "pilot" if sub == "001" else "main"
        rows.append(dict(participant_id=f"sub-{sub}", age=age, sex=sex,
                         group=grp))
    pd.DataFrame(rows).to_csv(BIDS / "participants.tsv", sep="\t",
                              index=False)
    (BIDS / "participants.json").write_text(json.dumps({
        "age": {"Description": "Age at MEG session", "Units": "years"},
        "sex": {"Description": "Self-reported sex", "Levels":
                {"M": "male", "F": "female"}},
        "group": {"Description": "main cohort or pilot (different task "
                                 "version, excluded from analyses)"},
    }, indent=2), encoding="utf-8")

    # task-level meg sidecar (real values)
    meg_json = {
        "TaskName": TASK,
        "TaskDescription":
            "Gaze-contingent saccade task: Arabic word preview at +/-600 "
            "px = 18.7 deg (crowding 1-4 x connectedness 1-4), swap to clean word "
            "during saccade, 500 ms target, then probe match judgment "
            "(yes/no buttons).",
        "Instructions":
            "Fixate the central dot; when it turns green look at the "
            "word; then judge whether the probe word matches the word "
            "you looked at (yellow=yes, red=no).",
        "InstitutionName": "New York University Abu Dhabi",
        "InstitutionalDepartmentName": "NeuroWaves MEG Laboratory",
        "Manufacturer": "KIT/Yokogawa",
        "ManufacturersModelName": "KIT 208-channel system (KIT-NYUAD)",
        "SamplingFrequency": 1000,
        "PowerLineFrequency": 50,
        "DewarPosition": "upright",
        "SoftwareFilters": "n/a",
        "HardwareFilters": {"HighpassRCFilter": {
            "HalfAmplitudeCutoffHz": 0.0159, "RollOff": "6dB/Octave"}},
        "RecordingType": "continuous",
        "MEGChannelCount": 208,
        "MEGREFChannelCount": 0,
        "EEGChannelCount": 0,
        "EOGChannelCount": 0,
        "ECGChannelCount": 0,
        "MiscChannelCount": 32,
        "TriggerChannelCount": 8,
        "ContinuousHeadLocalization": False,
        "HeadCoilFrequency": [],
        "DigitizedLandmarks": True,
        "DigitizedHeadPoints": True,
        "AssociatedEmptyRoom": "n/a (see MEG/Data/empty-room)",
    }
    (BIDS / f"task-{TASK}_meg.json").write_text(
        json.dumps(meg_json, indent=2), encoding="utf-8")

    ev_json = {
        "onset": {"Description": "Event onset from recording start",
                  "Units": "s"},
        "duration": {"Description": "Event duration (preview: until "
                     "gaze-contingent swap; target: 0.5 s)", "Units": "s"},
        "trial_type": {"Levels": {
            "preview": "parafoveal preview onset",
            "target": "post-saccadic clean word onset",
            "probe": "probe word onset (response collected)"}},
        "trial": {"Description": "Trial index within session (1-320)"},
        "crowding": {"Description": "Preview inter-letter spacing "
                     "degradation level", "Levels": {str(i): f"level {i}"
                                                    for i in range(1, 5)}},
        "connection": {"Description": "Letter connectedness level "
                       "(1 fully connected .. 4 fully disconnected)"},
        "side": {"Levels": {"-1": "left hemifield", "1": "right hemifield"}},
        "image_index": {"Description": "Stimulus item number (1-20)"},
        "response": {"Levels": {"8": "yes", "9": "no"}},
        "correct": {"Levels": {"0": "incorrect", "1": "correct"}},
        "response_time": {"Description": "Probe onset to button press",
                          "Units": "s"},
        "saccade_latency": {"Description": "Cue to saccade onset (from "
                            "stimulus log)", "Units": "s"},
        "StimulusPresentation": {
            "OperatingSystem": "Windows 10",
            "SoftwareName": "Psychtoolbox 3 / MATLAB, Datapixx PixelMode",
            "ScreenRefreshRate": 120,
            "ScreenResolution": [1920, 1200],
            "ScreenSize": [0.65, 0.37],
            "ScreenDistance": "0.60 m (measured at apparatus 2026-09-06; "
                              "600 px = 18.7 deg)",
            "HeadStabilization": "none"},
    }
    (BIDS / f"task-{TASK}_events.json").write_text(
        json.dumps(ev_json, indent=2), encoding="utf-8")

    (BIDS / ".bidsignore").write_text(
        "sourcedata/\nderivatives/\n*.md\n", encoding="utf-8")
    log("root", "root files", "written")


# ------------------------------------------------------------- per subject
def subj_meta(sub, row):
    meg = BIDS / f"sub-{sub}" / "meg"
    meg.mkdir(parents=True, exist_ok=True)

    # markers (acq-N, space-ALS per lab precedent)
    for i, mrk in enumerate([row.mrk1, row.mrk2], start=1):
        if isinstance(mrk, str) and mrk:
            cp(mrk, meg / f"sub-{sub}_task-{TASK}_acq-{i}_space-ALS_"
                          f"markers.mrk", sub)

    # headshapes: keep native laser text content, .pos extension
    cp(row.hsp, meg / f"sub-{sub}_acq-head_headshape.pos", sub)
    cp(row.elp, meg / f"sub-{sub}_acq-points_headshape.pos", sub)

    # coordsystem
    (meg / f"sub-{sub}_coordsystem.json").write_text(json.dumps({
        "MEGCoordinateSystem": "ALS",
        "MEGCoordinateUnits": "m",
        "MEGCoordinateSystemDescription":
            "KIT/Yokogawa device coordinates (ALS); head coordinates via "
            "5 HPI coils measured pre/post session (markers files); "
            "digitized head surface and stylus points from handheld laser "
            "scanner (headshape files).",
        "DigitizedLandmarks": bool(isinstance(row.elp, str) and row.elp),
        "DigitizedHeadPoints": bool(isinstance(row.hsp, str) and row.hsp),
        "IntendedFor": f"sub-{sub}_task-{TASK}_meg.con",
    }, indent=2), encoding="utf-8")

    # events.tsv from pipeline metadata
    md_f = DER / "events" / f"sub-{sub}" / f"sub-{sub}_metadata.tsv"
    if md_f.exists():
        md = pd.read_csv(md_f, sep="\t")
        sf = 1000.0
        rows = []
        for _, r in md.iterrows():
            base = dict(
                trial=int(r.get("meg_trial", 0)) or "n/a",
                crowding=int(r["crowding"]),
                connection=int(r["connection"]) if pd.notna(
                    r.get("connection")) else "n/a",
                side=int(r["side"]) if pd.notna(r.get("side")) else "n/a",
                image_index=int(r["image_index"]) if pd.notna(
                    r.get("image_index")) else "n/a")
            prev_dur = (r.get("preview_to_target_ms") or np.nan)
            rows.append(dict(onset=r["s_preview"] / sf,
                             duration=round(prev_dur / 1000, 3)
                             if pd.notna(prev_dur) else "n/a",
                             trial_type="preview", **base,
                             response="n/a", correct="n/a",
                             response_time="n/a", saccade_latency="n/a"))
            if r.get("s_target", -1) > 0:
                rows.append(dict(onset=r["s_target"] / sf, duration=0.5,
                                 trial_type="target", **base,
                                 response="n/a", correct="n/a",
                                 response_time="n/a",
                                 saccade_latency=round(
                                     r["saccade_latency_ms"] / 1000, 3)
                                 if pd.notna(r.get("saccade_latency_ms"))
                                 else "n/a"))
            if r.get("s_question", -1) > 0:
                rows.append(dict(
                    onset=r["s_question"] / sf, duration="n/a",
                    trial_type="probe", **base,
                    response=int(r["response"]) if pd.notna(
                        r.get("response")) else "n/a",
                    correct=int(r["correctness"]) if pd.notna(
                        r.get("correctness")) else "n/a",
                    response_time=round(r["rt_ms"] / 1000, 3)
                    if pd.notna(r.get("rt_ms")) else "n/a",
                    saccade_latency="n/a"))
        ev = pd.DataFrame(rows).sort_values("onset")
        ev.to_csv(meg / f"sub-{sub}_task-{TASK}_events.tsv", sep="\t",
                  index=False)
        log(sub, "events.tsv", f"{len(ev)} rows")

    # channels.tsv from the denoised con header
    try:
        import mne
        con = row.con_denoised or row.con_raw
        raw = mne.io.read_raw_kit(con, preload=False, verbose="ERROR")
        types = raw.get_channel_types()
        tmap = {"mag": "MEGMAG", "grad": "MEGGRADAXIAL", "misc": "MISC",
                "stim": "TRIG", "ref_meg": "MEGREFMAG"}
        ch = pd.DataFrame(dict(
            name=raw.ch_names,
            type=[tmap.get(t, t.upper()) for t in types],
            units=["T" if t in ("mag", "grad") else "V" for t in types],
            sampling_frequency=raw.info["sfreq"],
            status=["good"] * len(raw.ch_names)))
        ch.to_csv(meg / f"sub-{sub}_task-{TASK}_channels.tsv", sep="\t",
                  index=False)
    except Exception as e:  # noqa: BLE001
        log(sub, "channels.tsv", f"FAILED {e}")

    # anat
    if isinstance(row.t1, str) and row.t1 and row.t1.endswith(".nii.gz"):
        anat = BIDS / f"sub-{sub}" / "anat"
        cp(row.t1, anat / f"sub-{sub}_T1w.nii.gz", sub)
        srcj = Path(row.t1.replace(".nii.gz", ".json"))
        tj = {}
        if srcj.exists():
            tj = json.loads(srcj.read_text())
        tj["SourceFile"] = str(row.t1)
        if isinstance(row.get("t1_date"), str) and row.t1_date:
            tj["AcquisitionDate"] = row.t1_date
        tj["SelectionRule"] = ("closest facility session to MEG date "
                               f"({row.session_date})")
        (anat / f"sub-{sub}_T1w.json").write_text(json.dumps(tj, indent=2),
                                                  encoding="utf-8")
    elif isinstance(row.t1, str) and row.t1:      # sub-001 DICOM fallback
        cp(row.t1, BIDS / f"sub-{sub}" / "anat" / f"sub-{sub}_T1w.dcm", sub)

    # beh
    beh_f = DER / "behav" / f"sub-{sub}_expTable.csv"
    if beh_f.exists():
        beh = pd.read_csv(beh_f)
        bdir = BIDS / f"sub-{sub}" / "beh"
        bdir.mkdir(parents=True, exist_ok=True)
        beh.to_csv(bdir / f"sub-{sub}_task-{TASK}_beh.tsv", sep="\t",
                   index=False)

    # sourcedata
    sd = BIDS / "sourcedata" / f"sub-{sub}"
    for attr in ("trigger_log", "mat", "edf"):
        v = row.get(attr)
        if isinstance(v, str) and v:
            cp(v, sd / Path(v).name, sub)
    log(sub, "meta", "done")


def subj_heavy(sub, row):
    meg = BIDS / f"sub-{sub}" / "meg"
    cp(row.con_raw, meg / f"sub-{sub}_task-{TASK}_meg.con", sub,
       "raw con")
    cp(row.con_denoised,
       meg / f"sub-{sub}_task-{TASK}_proc-CALMnoisereduction_meg.con",
       sub, "denoised con")


# ------------------------------------------------------------ derivatives
def deriv():
    droot = BIDS / "derivatives" / "mne-vcp-pipeline"
    droot.mkdir(parents=True, exist_ok=True)
    (droot / "dataset_description.json").write_text(json.dumps({
        "Name": "MNE-Python VCP pipeline outputs",
        "BIDSVersion": "1.8.0",
        "DatasetType": "derivative",
        "GeneratedBy": [{"Name": "vcp pipeline",
                         "Description": "see pipeline repository "
                         "pipeline/mne_pipelines/visual_crowing_preview_"
                         "pipeline (MNE-Python 1.9)"}],
    }, indent=2), encoding="utf-8")
    # per-subject stages
    for stage in ("events", "epochs", "ica", "evoked", "source"):
        src = DER / stage
        if not src.exists():
            continue
        for sdir in sorted(src.glob("sub-*")):
            dst = droot / sdir.name / "meg" / stage
            for f in sdir.iterdir():
                if f.is_file():
                    cp(f, dst / f.name, sdir.name, f"{stage}/{f.name}")
    # group-level
    for stage in ("evoked/group", "stats_sensor", "stats_source",
                  "behavior", "manifest", "reports"):
        src = DER / stage
        if not src.exists():
            continue
        for f in src.rglob("*"):
            if f.is_file():
                cp(f, droot / "group" / stage.replace("/", "_") /
                   f.relative_to(src), "group", str(f.name))
    # freesurfer
    fs_src = DER / "fs_subjects"
    fs_dst = BIDS / "derivatives" / "freesurfer"
    for sdir in sorted(fs_src.glob("sub-*")):
        if not (sdir / "surf" / "lh.white").exists():
            continue
        dst = fs_dst / sdir.name
        if not dst.exists():
            shutil.copytree(sdir, dst)
            log(sdir.name, "freesurfer", "copied")
    log("root", "derivatives", "done")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=["meta", "heavy", "deriv", "all"],
                    default="meta")
    ap.add_argument("--subjects", nargs="*", default=None)
    args = ap.parse_args()

    man = load_manifest(cfg)
    subs = [s.zfill(3) for s in args.subjects] if args.subjects \
        else list(man.index)

    if args.phase in ("meta", "all"):
        write_root(man)
        for sub in subs:
            try:
                subj_meta(sub, man.loc[sub])
            except Exception as e:  # noqa: BLE001
                import traceback
                traceback.print_exc()
                log(sub, "meta", f"ERROR {e}")
    if args.phase in ("heavy", "all"):
        for sub in subs:
            try:
                subj_heavy(sub, man.loc[sub])
            except Exception as e:  # noqa: BLE001
                log(sub, "heavy", f"ERROR {e}")
    if args.phase in ("deriv", "all"):
        deriv()
    print("bidsify phase complete")


if __name__ == "__main__":
    main()
