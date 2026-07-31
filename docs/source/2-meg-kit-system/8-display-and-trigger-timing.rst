.. _display_trigger_timing:

---------------------------
Display and trigger timing
---------------------------

What this page is for
---------------------

A trigger in your ``.con`` file marks the moment PsychToolbox **asked** for a
frame. It does not mark the moment the participant **saw** it. If you epoch on
the raw trigger, every evoked response is time-locked to an event that had not
happened yet.

In July 2026 we measured that gap directly, with photodiodes on both the stimulus
monitor and the projector screen, over 1000 trials per condition. This page gives
the numbers, what they mean for your analysis, and what to do about them.

.. admonition:: The short version
   :class: important

   - Trigger to **stimulus monitor**: **+4.4 ms**. Stable, trust it.
   - Trigger to **projector** (what the participant sees): **+11.6 ms**.
     Correct for it, but it varies by a few milliseconds between sessions.
   - The projector is **not a stable instrument**. Its lag was measured at 8.5,
     7.0 and 5.5 ms relative to the monitor on three separate occasions, and it
     drifts within a single session.
   - **Record a photodiode during your real experiments.** A constant correction
     cannot track the drift. This is the single most useful change you can make.


How it was measured
-------------------

A PsychToolbox script alternated a white and black 250x250 px patch in the top
right corner of the frame at 1 s intervals, for 1000 trials, while writing a
trigger through DataPixx pixel mode. Two photodiodes recorded the actual light:
one on the stimulus monitor, one on the projector screen inside the MSR.

Two recording configurations:

- **PicoScope**, 2 kHz, both photodiodes, no trigger. Isolates monitor versus
  projector.
- **KIT MEG**, 1 kHz, both photodiodes plus the trigger on channel 224. Gives the
  trigger-to-display latency directly.

Measured refresh rate was 119.94 Hz, so one frame is 8.33 ms. Keep that number in
mind: most of the effects below are a fraction of a frame or a small multiple of
one.

.. figure:: figures/display-timing/photodiode-signals-dc.png
   :width: 100%
   :alt: Photodiode traces from both screens

   What the photodiodes actually record, DC coupled and unclipped. Top: one
   2 s trial. Middle: the black to white transition, where the projector
   (green) follows the stimulus monitor (orange) by about half a frame.
   Bottom: the white to black transition, where the projector lags by nearly
   three frames. The asymmetry between the two is the point.


Results: trigger to display
---------------------------

.. figure:: figures/display-timing/meg-trigger-to-display.png
   :width: 100%
   :alt: Trigger to display latency distributions

   Trigger to display latency, KIT session, 1000 trials. Top row: the three
   pairwise latencies. Bottom left: stability across the session. Bottom middle:
   the white versus black asymmetry. Bottom right: how the number moves if you
   change where the trigger is deemed to fire.

.. list-table::
   :header-rows: 1
   :widths: 40 12 16 16 16

   * - Measurement
     - n
     - Mean
     - SD
     - U (k=2)
   * - Trigger to stimulus monitor
     - 1000
     - **+4.39 ms**
     - 0.49
     - ±0.13
   * - Trigger to projector
     - 1000
     - **+11.61 ms**
     - 0.49
     - ±0.13
   * - Stimulus monitor to projector
     - 1001
     - +7.22 ms
     - 0.51
     - ±0.13

Exactly 1000 triggers and 1001 photodiode transitions were found, the extra one
being the single-frame start flash. No data was lost.

.. note::

   The ±0.13 ms is the **statistical** uncertainty only. It is not the whole
   story. See :ref:`display_timing_uncertainty` below.


Results: white versus black are not symmetric
---------------------------------------------

The lag depends strongly on which direction the patch is changing.

.. list-table::
   :header-rows: 1
   :widths: 40 30 30

   * - Measurement
     - To white (onset)
     - To black (offset)
   * - Trigger to stimulus monitor
     - +4.4 ms
     - +1.8 ms
   * - Trigger to projector
     - +11.6 ms
     - +24.4 ms
   * - Stimulus monitor to projector
     - +7.2 ms
     - +22.6 ms

The projector takes roughly twice as long to turn a patch off as to turn it on.
If your design uses stimulus **offset** as an event of interest, this matters a
great deal, and the correction is different from the onset correction.


Results: the projector is the unstable element
----------------------------------------------

This is the most important finding on this page, and it was only visible once the
photodiode channels were recorded unclipped.

.. figure:: figures/display-timing/projector-drift.png
   :width: 100%
   :alt: Projector drift across two sessions

   Left: white-patch duration measured against a constant 1000 ms command. The
   stimulus monitor (orange) is flat in both runs. The projector (green) is not.
   Middle: monitor to projector onset lag. Right: projector glitch frames.

.. list-table::
   :header-rows: 1
   :widths: 44 28 28

   * -
     - Run 1
     - Run 2
   * - Stimulus monitor pulse width, start to end
     - 997.9 → 998.1 ms
     - 999.2 → 999.1 ms
   * - Projector pulse width, start to end
     - 1019 → 1006 ms
     - 1019.5 → **1025.0 ms**
   * - Monitor to projector onset lag
     - 8.07 → 8.28 ms
     - 5.39 → 4.20 ms
   * - Projector glitch frames
     - **0**
     - **89**

Both runs were recorded on the same scope with the same settings, minutes apart,
with the photodiodes untouched. The stimulus monitor is flat to 0.15 ms across
both. The projector is not: in run 2 its displayed white duration climbed steadily
against a constant command, and it emitted 89 glitch frames, meaning brief
spurious flashes outside the commanded window, starting about 7 minutes in and
rising to 14 per 100 s.

.. warning::

   Glitch frames mean the projector sometimes shows the patch when the
   experiment did not ask it to. For a real study this is a more serious problem
   than a few milliseconds of latency, because it puts unmodelled visual events
   into your data. If your paradigm depends on precise stimulus presence or
   absence, verify with a photodiode rather than assuming.

The cause was not determined from the photodiode data alone. Worth checking the
PROPixx sequence mode, whether it is genlocked to the source, and its thermal
state, since run 2 was the projector's second consecutive 34 minute run.


.. _display_timing_uncertainty:

How much should you trust these numbers
---------------------------------------

For the headline trigger-to-projector figure:

.. list-table::
   :header-rows: 1
   :widths: 56 16 28

   * - Component
     - Type
     - u (ms)
   * - Statistical, SEM over 1000 trials
     - A
     - 0.016
   * - Trigger criterion, where the edge is deemed to fire
     - B
     - 0.064
   * - Combined standard uncertainty
     -
     - 0.066
   * - **Expanded, k = 2, 95 percent**
     -
     - **0.13**

That budget is real but incomplete, and quoting it alone would mislead you. A
one-sided systematic dominates it by roughly a factor of 50: the same quantity
measured on three separate occasions gave 8.5, 7.0 and 5.5 ms. That 3 ms spread
is about ten times the internal precision of any single measurement, so it is not
noise. It is the projector genuinely behaving differently on different days.

**The practical conclusion: 11.6 ms is good to well under one frame, and no
amount of re-measuring will make it better than that, because the thing being
measured moves.**


What to do in your analysis
---------------------------

Preferred: record a photodiode and correct per trial
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Put a photodiode on the projector screen and patch it into an unused MISC
channel for your real recordings. Add a small patch to a corner of your stimulus
frame that changes with the event you care about. Then every trial carries its
own ground truth, and drift, warm-up and dropped frames stop being a problem.

.. code-block:: python

   import mne
   from apply_photodiode_correction import correct_events

   raw = mne.io.read_raw_kit('sub-01_task-xyz.con', preload=True)
   events = mne.find_events(raw, stim_channel='MISC 001')

   events, report = correct_events(events, raw, photodiode='MISC 010')
   print(report)

   epochs = mne.Epochs(raw, events, tmin=-0.2, tmax=0.8, baseline=(None, 0))

The helper warns you if the measured lag has an SD above 3 ms or drifts more than
2 ms across the session. Events with no matching photodiode transition are
dropped rather than left uncorrected, so you never mix two time bases in one
``Epochs`` object.

Fallback: a constant, for data already acquired
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

.. code-block:: python

   from apply_photodiode_correction import correct_events, PROJECTOR_MS

   events, report = correct_events(events, raw, offset_ms=PROJECTOR_MS)  # +11.6 ms

Use ``STIM_MONITOR_MS`` (+4.4 ms) instead if your participant viewed the stimulus
monitor rather than the projector.

.. list-table::
   :header-rows: 1
   :widths: 34 22 44

   * - If your analysis...
     - Correction needed
     - Why
   * - Compares conditions within one session
     - Optional
     - A common offset shifts all conditions equally and cancels in the contrast.
   * - Reports absolute latencies (M100, P300)
     - **Required**
     - An uncorrected latency is 11.6 ms too early.
   * - Compares against published latencies
     - **Required**
     - Other labs' numbers are display-corrected; yours must be too.
   * - Pools sessions recorded weeks apart
     - **Required, per session**
     - The projector lag moved 3 ms between our own sessions.
   * - Uses stimulus offset as an event
     - **Required, different value**
     - Offset lag is +24.4 ms, not +11.6 ms.
   * - Needs better than 10 ms absolute accuracy
     - Photodiode, not a constant
     - A constant cannot do better than a few ms here.

.. note::

   Correcting a common offset does not change the **shape** of an evoked
   response or the **difference** between two conditions in the same session. If
   your finding is a within-session contrast, this correction will not overturn
   it. It changes reported latencies and cross-session or cross-lab comparisons.


Recommendations for acquisition
-------------------------------

These came out of things that went wrong in the first attempt, and each cost real
time to diagnose.

**Set the input range so nothing clips.** In the first MEG recording both
photodiode channels railed at 4.9998 V, collapsing the plateau onto a handful of
ADC codes. Once a channel is clipped, its observed amplitude is not its true
amplitude, a 50 percent threshold is not really 50 percent, and the resulting
bias cannot be removed afterwards. Check that the plateau spans hundreds of ADC
codes, not six.

**Use DC coupling, not AC.** AC coupling was chosen on the first PicoScope run in
the belief that it was the more raw setting. It is the opposite: DC passes the
signal unaltered, AC inserts a series capacitor that high-pass filters at a few
Hz. That capacitor turned each 1 s plateau into a spike with an exponential
decay, and the decay tail re-crossed any fixed threshold, inflating the detected
event count from 1000 to 1326. Edge timing survives AC coupling, so the results
were still usable, but you lose the ability to verify the plateau at all.

**Two channels fed the same frame must report the same pulse width.** This is the
single most useful sanity check available. Our two channels reported 996.5 ms and
1011.9 ms for the same 1000 ms command. A 15 ms disagreement means they are not
triggering at the same point on their luminance ramps, which biases their lags in
opposite directions.

**Run the pre-flight check on a short test recording.**

.. code-block:: bash

   python check_acquisition.py test_run.con --expect-trials 20

It verifies no clipping, matching pulse widths and consistent counts, and prints
``PASS`` or ``FAIL`` with the reason. Twenty trials takes under a minute and
would have caught every problem above before 34 minutes of recording.

**Keep both photodiodes at the same height on their screens.** The raster draws
top to bottom over 8.33 ms, so a diode at the bottom of one screen and the top of
the other reads up to a full frame apart for reasons that have nothing to do with
display latency.

**If you must compare two displays across separate recordings**, counterbalance:
put the second photodiode on the other screen in each run, so the channel bias
reverses and averages out. It costs nothing and gives you a within-session
estimate alongside the between-session one.


Other findings worth knowing
----------------------------

**The trigger line rises slowly and falls fast.** Averaged over 1000 trials, the
rising edge fits an exponential RC curve with tau 1.24 ms (R² 0.964, against
0.875 for a linear ramp), while the falling edge completes inside a single 1 ms
sample. That is the signature of a passive pull-up with an active pull-down,
almost certainly the opto-isolator on the MEG trigger input. It is harmless
provided you threshold low on the curve, but it means "when the trigger fired" is
ambiguous by 1 to 2 ms depending on your criterion.

**Channel 229 (MISC 006) carries a pulse but is not a trial trigger.** It fires
once per run, from the ``[0 16 0]`` write in the start-flash block of the
experiment script, which sets a different DataPixx bit than the per-trial
``[4 0 0]``. There is separately about 2 mV of genuine crosstalk on that channel,
which is 0.08 percent of a logic level and can be ignored.

**The PicoScope drops about 1 s between capture files.** Its 21 sequential 100 s
captures have roughly 0.85 to 1.25 s of dead time at each boundary, which cost
about 10 of 1000 trials. This is a capture artefact, not an experiment problem,
but it does mean the ``.mat`` files must not be concatenated as if continuous.

**Use the PicoScope ``.mat`` export, not ``.psdata``.** The ``.mat`` files load in
one line with ``scipy.io.loadmat``. There is no open Python reader for
``.psdata``.

**EyeLink analog output.** The DT334 card is 8 channels at 16 bit (the 12 bit part
in that family is the DT332), on a single 68 pin connector, with a fixed ±10 V
hardware range. If you patch it into the MEG, note that the MEG analog inputs
clipped at 4.9998 V in this dataset, so they are a ±5 V range. An EyeLink output
configured for ±5 V has no headroom and will clip at gaze extremes, which is the
same failure mode described above. A high-density connector mating physically
with a lab breakout box does not mean the pinouts match; route through an STP68
screw terminal panel rather than plugging card straight into box.


Code and data
-------------

Code lives in `pipeline/mne_pipelines/photodiode_pipelines
<https://github.com/BioMedicalImaging-Core-NYUAD/neurowaves-lab-documentation/tree/main/pipeline/mne_pipelines/photodiode_pipelines>`_.
Its ``README.rst`` covers how to run each script.

Raw data and derived outputs, including per-trial CSVs, JSON summaries and
figures, are in ``Box/MEG/Data/photo-diode/sub-photodiode-27-07-2026/``.

The stimulus script is
``experiments/psychtoolbox/photodiode/photodiode_test.m``.

.. note::

   Two comments in that script are out of date and worth fixing so the next
   person is not misled: it describes 500 ms phases where the loops actually
   produce 1 s, and it refers to channel 233 as the trigger reference where 233
   is in fact the projector photodiode.
