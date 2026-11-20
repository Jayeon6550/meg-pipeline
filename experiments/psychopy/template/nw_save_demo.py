"""Demo of nw_save: a pretend experiment that saves its files the lab's way.

Nothing is shown on a screen and no hardware is needed: the "flips" are
computed from a 120 Hz frame counter, so this runs on any computer. Replace the
lines marked PSYCHOPY with the real calls to turn it into an experiment.

    python nw_save_demo.py                                   cue / target / response, button box
    python nw_save_demo.py --devices responsepixx photodiode eyelink audio microphone dial
    python nw_save_demo.py --mode binary_coded
    python nw_save_demo.py --mode none                       a run without triggers (rest)

The output goes to data_test/nw-save-demo/ next to this file, and is checked at
the end (the same check as ``python nw_save.py check <folder>``).
"""

import argparse
import os
import random
import wave

import nw_save

HERE = os.path.dirname(os.path.abspath(__file__))
FRAME = 1.0 / 120.0            # PROPixx at 120 Hz


def main():
    parser = argparse.ArgumentParser(description="Pretend experiment that shows how to use nw_save.")
    parser.add_argument("--mode", default="single_channel", choices=nw_save.TRIGGER_MODES)
    parser.add_argument("--devices", nargs="*", default=["responsepixx"], choices=sorted(nw_save.DEVICES))
    parser.add_argument("--subject", default="demo")
    parser.add_argument("--trials", type=int, default=8)
    args = parser.parse_args()
    devices = set(args.devices)

    # 1. Which pulse means what. single_channel: one KIT line per event;
    #    binary_coded: one code (1-255) per event.
    key = "line" if args.mode == "single_channel" else "code"
    first = 224 if args.mode == "single_channel" else 1
    triggers = None if args.mode == "none" else {
        "cue": {key: first, "modality": "visual", "description": "arrow cue on screen"},
        "target": {key: first + 1, "modality": "auditory" if "audio" in devices else "visual",
                   "description": "target (tone or grating)"},
        "response": {key: first + 2, "modality": "response", "description": "button press"},
    }

    # 2. Open the run. Everything that can be wrong with the names stops the
    #    script here, before the participant is in the MSR.
    run = nw_save.start_run(
        experiment_dir=HERE, dataset="nw-save-demo", task="nwsavedemo",
        subject=args.subject, session="01", run=None, official=False,      # official=False -> data_test/
        trigger_mode=args.mode, triggers=triggers,
        devices={name: {} for name in devices},
        task_description="Cue, then target; press the button when the target appears.",
        instructions="Press the red button as fast as you can when you see or hear the target.",
        clock="frame counter of the demo (in an experiment: the time returned by win.flip())",
        software={"name": "nw_save_demo", "version": "1.0"},               # PSYCHOPY: "PsychoPy", psychopy.__version__
        timing_constraints=[] if args.mode == "none" else [
            {"Name": "cue to target", "From": "cue", "To": "target", "GroupBy": "trial_index",
             "ExpectedMs": round(60 * FRAME * 1000, 2), "ToleranceMs": round(FRAME * 500, 1)},
            {"Name": "response window", "From": "target", "To": "response", "GroupBy": "trial_index",
             "MaxMs": 1500, "Required": False},
            nw_save.stimulus_log_constraint(tolerance_ms=round(FRAME * 500, 1)),
        ],
        # how long a pulse is meant to stay on: one frame. PSYCHOPY: the frame duration measured on the display
        trigger_duration=None if args.mode == "none" else {"Frames": 1, "FrameMs": FRAME * 1000})

    with run:                                    # an error inside is saved as a "crashed" run
        # 3. Things known before the first trial.
        run.info["Display"] = {"RefreshRateHz": 120, "Resolution": [1920, 1080], "Projector": "PROPixx"}
        run.describe("cue_side", "side the arrow points to", levels={"left": "left", "right": "right"})
        if "photodiode" in devices:
            run.set_device("photodiode", Patch="white square, top right corner, on the frames a trigger line is high")
        if "eyelink" in devices:
            # PSYCHOPY: open the EDF on the host PC under run.eyelink_host_name(), calibrate, then:
            run.set_device("eyelink", SamplingFrequency=1000, RecordedEye="right", CalibrationType="HV9",
                           Calibration={"AverageErrorDeg": 0.41, "MaxErrorDeg": 0.83})
        if "audio" in devices:
            run.set_device("audio", SamplingFrequency=44100)
        if "dial" in devices:
            run.set_device("dial", Units="degrees")
        # PSYCHOPY: logging.LogFile(run.path("psychopy_log"), level=logging.EXP)

        rng = random.Random(1)
        frame = 600                               # frame counter standing in for the clock
        for trial in range(1, args.trials + 1):
            side = rng.choice(["left", "right"])

            # 4. One trigger() per pulse, with the time of the flip that carries it, and how long
            #    the pulse stayed on (PSYCHOPY: time of the flip that ends the pulse - time of its first flip).
            t_cue = frame * FRAME                 # PSYCHOPY: t_cue = win.flip()  (pixel-mode pixel set for this frame)
            if triggers:
                run.trigger("cue", stim_time=t_cue, trial_index=trial, duration=20 * FRAME,
                            trigger_duration=FRAME, cue_side=side)
            frame += 60
            t_target = frame * FRAME
            if triggers:
                extra = {"stim_file": "tones/tone_1000Hz.wav"} if "audio" in devices else {}
                run.trigger("target", stim_time=t_target, trial_index=trial, duration=12 * FRAME,
                            trigger_duration=FRAME, cue_side=side, **extra)

            if "dial" in devices:
                for k in range(5):
                    run.dial(stim_time=t_target + k * 0.05, value=round(rng.uniform(0, 360), 1), trial_index=trial)

            # 5. Responses: every press goes to the presses table; the pulse of
            #    the response leaves on the next flip, so it has a trigger_delay.
            responded = rng.random() < 0.85
            rt = rng.uniform(0.25, 0.6) if responded else None
            if responded:
                t_press = t_target + rt
                press_frame = int(t_press / FRAME) + 1
                t_pulse = press_frame * FRAME
                if devices & {"responsepixx", "keyboard"}:
                    run.press(stim_time=t_press, button="right box/red", trial_index=trial, response_time=rt)
                if triggers:
                    run.trigger("response", stim_time=t_pulse, trial_index=trial, duration=0.0,
                                trigger_delay=t_pulse - t_press, trigger_duration=FRAME, cue_side=side)
                frame = press_frame

            if "microphone" in devices:
                path = run.voice(stim_time=t_target, trial_index=trial, duration=0.5, sampling_frequency=16000)
                with wave.open(path, "wb") as wav:                # PSYCHOPY: save the real recording at `path`
                    wav.setnchannels(1)
                    wav.setsampwidth(2)
                    wav.setframerate(16000)
                    wav.writeframes(b"\x00\x00" * 8000)

            # 6. One trial() per trial. It also saves everything logged so far.
            run.trial(trial_index=trial, block=1, condition="cued_" + side, cue_side=side,
                      response="press" if responded else None, response_time=rt,
                      correct=responded)
            frame += rng.randint(180, 300)        # inter-trial interval

        if "eyelink" in devices:
            # PSYCHOPY: tracker.receiveDataFile(run.eyelink_host_name(), run.path("edf"))
            with open(run.path("edf"), "wb") as fh:
                fh.write(b"placeholder written by nw_save_demo.py - not an EyeLink recording\n")
    # 7. Leaving the "with" block saved the run as completed and printed the self-check.
    print("Demo output: %s" % run.root)


if __name__ == "__main__":
    main()
