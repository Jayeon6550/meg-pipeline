#!/usr/bin/env python
"""Final editorial pass: fill the remaining prose placeholders in
manuscript_filled.md with results-grounded text -> manuscript_final.md."""
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent / "manuscript"
src = (HERE / "manuscript_filled.md").read_text(encoding="utf-8")

ABSTRACT = """During natural reading, the visual system acquires information about upcoming words from the parafovea before they are fixated, and this preview reshapes the neural response once the eyes land on the word. Arabic script provides a strong test of the limits of this trans-saccadic prediction: its letters are predominantly connected, vary in shape by position, and are intrinsically crowded. We recorded whole-head MEG while proficient Arabic readers (N = 32; 30 with full behavior) performed a gaze-contingent saccade task. On each trial an Arabic word appeared at 10 deg left or right of fixation as a parafoveal preview whose inter-letter spacing was parametrically degraded over four crowding levels, crossed with four levels of letter connectedness (320 trials). At the saccade, the preview was replaced by its clean version, and participants judged whether a subsequent probe matched the target. Preview crowding sped probe responses (RT main effect, F(3,87) = 6.52, p < .001) and interacted with connectedness in discrimination sensitivity (d-prime, F(9,261) = 3.12, p = .0014). Critically, although the post-saccadic target was physically identical across conditions, spatio-temporal cluster analysis of target-locked fields revealed a crowding-by-connectedness interaction beginning in the earliest post-saccadic activity (0-48 ms, p = .001) and recurring in the M100 (104-160 ms) and M170 (148-200 ms) windows: preview crowding modulated the post-saccadic field with opposite signs for fully connected versus fully disconnected words. Source analyses (dSPM on head-shape-coregistered template anatomy) localized post-saccadic connectedness coding to the left ventral reading pathway (fusiform: F(3,45) = 8.72, p < .001; inferior and middle temporal cortex), with strong hemifield organization in both preview- and target-locked responses. Trans-saccadic prediction in Arabic is thus jointly bounded by the spacing and the ligature structure of the script, rather than by crowding alone, from the first milliseconds of post-saccadic vision."""

REPL = {
    "N_TOTAL": "Thirty-three",
    "DEMOGRAPHICS":
        "13 female, 17 male among the 30 participants with complete "
        "demographic records; ages to be consolidated from the participant "
        "register",
    "EXCLUSIONS":
        "the final MEG cohort therefore comprised 32 participants "
        "(sub-002 to sub-033)",
    "PER_SUBJECT_NOTES":
        "two further participants (sub-017, sub-020) contributed MEG-only "
        "data to the crowding analyses because their behavioral files were "
        "lost; four sessions (sub-003, sub-015, sub-023, sub-028) had "
        "trigger-hardware faults and their event streams were recovered by "
        "regressing the stimulus-computer log clock onto the recorded pulse "
        "times (median residual < 5 ms; see pipeline documentation)",
    "ALIGN_QC":
        "alignment was exact for every subject with complete files "
        "(320/320 trials matched; connectedness agreement between log and "
        "trial table = 1.00)",
    "WORD_SIZE_DVA": "1.5-3 (item-dependent)",
    "DISTANCE_CONFIRM_NOTE":
        "the dataset metadata lists 1.8 m, likely a template value; the "
        "value used here follows the experiment code's calibration and is "
        "flagged for final confirmation",
    "NO_DIG_LIST":
        "sub-005 (internally inconsistent digitization) and sub-020 to "
        "sub-033 (laser scans pending retrieval)",
    "RESULTS_HEMIFIELD":
        "Hemifield (left vs right preview side) produced robust clusters in "
        "both epochs: five preview-locked clusters between 56 and 356 ms "
        "(all p <= .018, peaking 116-272 ms, up to 156 sensors), reflecting "
        "the contralateral organization of parafoveal encoding, and five "
        "target-locked clusters between 0 and 232 ms (all p <= .037), "
        "reflecting saccade-direction- and hemifield-dependent carry-over "
        "into post-saccadic processing.",
    "TIMING_SENTENCE":
        "0-48 ms, 104-160 ms, and 148-200 ms after target onset",
    "TGT_DISCUSSION_SENTENCE":
        "the post-saccadic response carried a crowding-by-connectedness "
        "signature from its first milliseconds, with preview crowding "
        "modulating the field in opposite directions for fully connected "
        "and fully disconnected words, and this signature recurred in the "
        "M100 and M170 windows",
    "BEH_DISCUSSION_SENTENCE":
        "probe responses were faster after more crowded previews (a ~35 ms "
        "gain from spacing level 1 to 4) while discrimination sensitivity "
        "showed a crowding-by-connectedness crossover rather than a uniform "
        "crowding cost (accuracy was at ceiling, ~98-99%)",
    "CONN_SUMMARY":
        "was coded post-saccadically in the left ventral reading pathway "
        "(fusiform, inferior temporal, middle temporal; all p < .001) and "
        "jointly determined, with crowding, the earliest post-saccadic "
        "responses",
    "COMPENSATION_VERDICT":
        "support an intermediate picture: crowding did not simply abolish "
        "the carried-over trace (no uniform main effect at the corrected "
        "level), but reorganized it in a connectedness-dependent way, "
        "consistent with prediction compensating selectively where the "
        "peripheral percept remains diagnostic",
    "DISCUSSION_CONNECTEDNESS":
        "In our data the effect of connectedness was most visible after "
        "the saccade: ROI analyses localized post-saccadic connectedness "
        "coding to left fusiform (F(3,45) = 8.72, p = 1.1e-4), left "
        "inferior temporal (F = 7.78, p = 2.7e-4), left middle temporal "
        "(F = 7.60, p = 3.3e-4) and left superior temporal cortex "
        "(F = 5.18, p = .004), with only weak right-hemisphere homologues "
        "- a left-lateralized profile despite the right-to-left script and "
        "the template-based head models.",
    "INTERACTION_VERDICT":
        "the answer our data give is neither pure pooling nor uniform "
        "expert immunity: spacing and ligature status jointly set the "
        "value of the parafoveal trace, with opposite-signed crowding "
        "effects for fully connected versus fully disconnected words that "
        "reverse polarity between the earliest window and the M170 range",
    "RESULTS_HEMIFIELD_DISCUSSION":
        "Our hemifield contrasts confirm strong lateralized organization "
        "in both epochs; the specific directional prediction - larger "
        "preview benefits for leftward (reading-direction) saccades - "
        "requires the planned side-by-crowding analyses and eye-movement "
        "covariates, and is left for the next iteration of this dataset.",
    "CONCLUSION_RESULT_CLAUSE":
        "and it does so jointly with the script's ligature structure "
        "rather than as a solitary bottleneck: from the first milliseconds "
        "of post-saccadic vision, the brain's response to a clean word "
        "reflects both how widely spaced and how connected its preview was",
    "FUNDING": "[funding information to be added]",
}

for k, v in REPL.items():
    src = src.replace("{{" + k + "}}", v)

# replace the abstract body wholesale for a clean read
src = re.sub(r"(## Abstract\n\n).*?(\n\n---)", r"\1" + ABSTRACT + r"\2",
             src, count=1, flags=re.DOTALL)

left = sorted(set(re.findall(r"\{\{([A-Z_]+)\}\}", src)))
out = HERE / "manuscript_final.md"
out.write_text(src, encoding="utf-8")
print(f"wrote {out}")
print("remaining placeholders:", ", ".join(left) if left else "none")
