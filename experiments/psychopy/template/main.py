"""Experiment template (PsychoPy), NYUAD MEG lab.

To start a new experiment, copy this whole folder, rename it, and then:

  1. edit experiment.json   what the experiment is: dataset, task, trigger
                            mode and triggers, devices, responses
  2. edit make_trials       the list of trials of a run        (below)
  3. edit run_trial         what happens in one trial          (below)

Everything marked MANDATORY stays as it is. Do not edit nw_save.py,
nw_launcher.py and nw_psychopy.py: they are the lab's files (their first lines
say how to use them). Run this file from PsychoPy (Coder) or with the PsychoPy
python:  python main.py

As it is, the template is a complete small experiment: the word LEFT or RIGHT
appears and the participant presses the button on that side.
Documentation: docs > MEG KIT system > Experiment design.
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


# ===========================================================================
#  EDIT: the trials of a run
# ===========================================================================
def make_trials(launch):
    """Returns a list with one dictionary per trial, holding whatever your trial
    needs. launch["fields"] holds the extra fields of the start-up window
    (experiment.json, Launcher), as text."""
    n_trials = int(launch["fields"]["n_trials"])
    trials = []
    for _ in range(n_trials):
        trials.append({"word": random.choice(["LEFT", "RIGHT"]),
                       "iti": 1 + 0.5 * random.random()})              # seconds
    return trials


# ===========================================================================
#  EDIT: one trial
# ===========================================================================
def run_trial(hw, trial, k):
    """Draw your stimuli on hw.win as usual (stim.draw()), then show them with
        hw.flip()                    no trigger
        hw.flip_trigger(name, ...)   with the trigger <name> of experiment.json
    Return a dictionary: its keys are the columns of this trial in beh.tsv."""
    # fixation cross, no trigger
    hw.text("+")
    t_fixation = hw.flip()

    # the word, 500 ms after the fixation, with the trigger "stimulus".
    # word= is a column of your own: it goes into events.tsv.
    word = visual.TextStim(hw.win, text=trial["word"], height=hw.text_size,
                           color=hw.text_color, colorSpace="rgb255")
    word.draw()
    t_word = hw.flip_trigger("stimulus", when=t_fixation + 0.5, trial_index=k, word=trial["word"])

    # the response: one of the "Responses" of experiment.json, for up to 2 seconds
    r = hw.wait_response(2, reference=t_word, trial_index=k)
    if r.pressed:
        # mark the press in the MEG recording with the trigger "response".
        # Nothing was drawn since the last flip, so this flip also removes the word.
        hw.flip_trigger("response", event_time=r.time, trial_index=k, word=trial["word"])

    # blank screen for the inter-trial interval
    t_blank = hw.flip()
    hw.wait(t_blank + trial["iti"])

    # OPTIONAL devices, when they are in experiment.json (see the documentation):
    #   sound       hw.run.trigger("tone", stim_time=t, stim_file="tones/1000Hz.wav", ...) after playing it
    #   microphone  path = hw.run.voice(stim_time=t, trial_index=k, duration=2), then save the sound there
    #   dial        hw.run.dial(stim_time=t, value=angle, trial_index=k)

    return {"block": 1, "condition": trial["word"], "word": trial["word"],
            "response": r.name, "response_time": r.rt,
            "correct": r.pressed and r.name.upper() == trial["word"]}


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
        # 3. EDIT (in the function above): the trials of this run
        seed = int(time.time())                          # MANDATORY: a different random order in every run
        random.seed(seed)
        run.info["RandomSeed"] = seed
        trials = make_trials(launch)

        # 4. MANDATORY: window, DataPixx, button box, eye tracker, as ticked in the start-up window
        hw = nw_psychopy.Hardware(launch, run)
        try:
            # 5. MANDATORY: introduction page. The operator starts the MEG recording, then presses SPACE.
            #    EDIT the text.
            hw.introduction_page("Press the LEFT button when you read LEFT\n"
                                 "and the RIGHT button when you read RIGHT.\n\n"
                                 "Please wait for the experimenter.")

            # 6. The trials
            for k, trial in enumerate(trials, start=1):
                result = run_trial(hw, trial, k)         # EDIT (in the function above)
                run.trial(trial_index=k, **result)       # MANDATORY: one row of beh.tsv, written to disk

                # OPTIONAL: a break every 10 trials, ended by the participant
                # if k % 10 == 0 and k < len(trials):
                #     hw.page("Short break.\n\nPress a button to continue.", "participant")

            # 7. MANDATORY: end of the run
            hw.page("End of this part. Thank you!", 2)   # EDIT the text; 2 = shown for 2 seconds
            status = "completed"
        except nw_psychopy.Quit:                         # ESC was pressed
            status = "aborted"
        finally:
            hw.close()                                   # MANDATORY: whatever happens, close the devices
        run.finish(status)


if __name__ == "__main__":
    main()
