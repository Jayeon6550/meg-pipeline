"""Demo of the experiment template: spatial cueing (PsychoPy).

This is the template (experiments/psychopy/template) after its three edits:
experiment.json, make_trials and run_trial. Everything else is unchanged.
Compared with the template it shows binary-coded triggers, an eye tracker, two
extra fields in the start-up window, a break, and timing constraints for the
pipeline.

A trial: fixation cross, an arrow (cue) for 200 ms, and 500 ms after the cue a
dot on the left or on the right; the participant presses the button.

To try it on any computer: run this file, untick the triggers, the button box
and the eye tracker, untick "Official run" and "Full screen", tick "Simulate
the responses".
"""

import os
import random
import time

import psychopy
from psychopy import visual

import nw_launcher
import nw_psychopy
import nw_save

HERE = os.path.dirname(os.path.abspath(__file__))
ARROWS = {"left": "<", "right": ">"}


# ===========================================================================
#  The trials of a run
# ===========================================================================
def make_trials(launch):
    """The two extra fields of the start-up window arrive as text in launch["fields"]."""
    n_trials = int(launch["fields"]["n_trials"])
    n_valid = round(n_trials * float(launch["fields"]["percent_valid"]) / 100)
    validity = ["valid"] * n_valid + ["invalid"] * (n_trials - n_valid)
    random.shuffle(validity)
    trials = []
    for valid in validity:
        cue = random.choice(["left", "right"])
        other = "right" if cue == "left" else "left"
        trials.append({"cue_side": cue, "target_side": cue if valid == "valid" else other,
                       "validity": valid, "iti": 1 + 0.5 * random.random()})
    return trials


# ===========================================================================
#  One trial
# ===========================================================================
def run_trial(hw, trial, k):
    # the same three columns go with every pulse of the trial
    columns = {"trial_index": k, "cue_side": trial["cue_side"], "target_side": trial["target_side"],
               "validity": trial["validity"]}

    # fixation cross, no trigger
    hw.text("+")
    t_fixation = hw.flip()

    # cue: the arrow, 500 ms after the fixation; trigger cue_left or cue_right
    hw.text(ARROWS[trial["cue_side"]])
    t_cue = hw.flip_trigger("cue_" + trial["cue_side"], when=t_fixation + 0.5, **columns)

    # back to the fixation cross 200 ms after the cue, no trigger
    hw.text("+")
    hw.flip(when=t_cue + 0.2)

    # target: a dot, 500 ms after the cue; trigger target_valid or target_invalid
    hw.text("+")
    offset = hw.width / 4.0 * (-1 if trial["target_side"] == "left" else 1)
    dot = visual.Circle(hw.win, radius=12, units="pix", pos=(offset, 0),
                        fillColor=hw.text_color, lineColor=None, colorSpace="rgb255")
    dot.draw()
    t_target = hw.flip_trigger("target_" + trial["validity"], when=t_cue + 0.5, **columns)

    # response: the button, for up to 1.5 s
    r = hw.wait_response(1.5, reference=t_target, trial_index=k)
    if r.pressed:
        hw.text("+")                                     # the dot disappears, the cross stays
        hw.flip_trigger("response", event_time=r.time, **columns)

    # fixation cross for the inter-trial interval
    hw.text("+")
    t_blank = hw.flip()
    hw.wait(t_blank + trial["iti"])

    return {"block": 1, "condition": trial["validity"], "cue_side": trial["cue_side"],
            "target_side": trial["target_side"], "validity": trial["validity"],
            "response": r.name, "response_time": r.rt, "correct": r.pressed}


# ===========================================================================
#  The run: MANDATORY, except the texts
# ===========================================================================
def main(launch=None):
    # 1. MANDATORY: start-up window (participant, session, run, options)
    if launch is None:
        launch = nw_launcher.ask(os.path.join(HERE, "experiment.json"))
    if launch is None:
        return                                           # the window was cancelled

    # 2. MANDATORY: start saving. Wrong labels stop the script here.
    run = nw_save.start_run(experiment_dir=HERE, definition="experiment.json", launch=launch,
                            clock="PsychoPy clock (the times returned by win.flip())",
                            software={"name": "PsychoPy", "version": psychopy.__version__})
    with run:                                            # an error inside is saved as a crashed run
        # 3. The trials of this run
        seed = int(time.time())                          # MANDATORY: a different random order in every run
        random.seed(seed)
        run.info["RandomSeed"] = seed
        trials = make_trials(launch)

        # 4. MANDATORY: window, DataPixx, button box, eye tracker, as ticked in the start-up window
        hw = nw_psychopy.Hardware(launch, run)
        try:
            # 5. MANDATORY: introduction page. The operator starts the MEG recording, then presses SPACE.
            hw.introduction_page("Keep looking at the cross.\n\n"
                                 "Press the button as fast as you can when the dot appears.\n\n"
                                 "Please wait for the experimenter.")

            # 6. The trials
            for k, trial in enumerate(trials, start=1):
                result = run_trial(hw, trial, k)
                run.trial(trial_index=k, **result)       # MANDATORY: one row of beh.tsv, written to disk

                # a break every 20 trials, ended by the participant
                if k % 20 == 0 and k < len(trials):
                    hw.page("Short break.\n\nPress the button to continue.", "participant")

            # 7. MANDATORY: end of the run
            hw.page("End of this part. Thank you!", 2)
            status = "completed"
        except nw_psychopy.Quit:                         # ESC was pressed
            status = "aborted"
        finally:
            hw.close()                                   # MANDATORY: whatever happens, close the devices
        run.finish(status)


if __name__ == "__main__":
    main()
