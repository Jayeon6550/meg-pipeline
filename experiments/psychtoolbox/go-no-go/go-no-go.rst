.. gallery-section: psychtoolbox

Experiment example: Go-No/Go experiment
---------------------------------------

Author: Gianluca Marsciano, gm3598@nyu.edu

Description
^^^^^^^^^^^

The participant sees a fixation cross for ``400 ms``, followed by a blank period of 100 ms and then a stimulus, which is either:

- a circle, in which case the participant should press the ``Yellow`` response button
- a triangle, in which case the participant should not respond

The stimulus is presented for 50 ms, and the response window is 1 second.

If the participant reacts incorrectly (a wrong press, or no press when there should be one), negative feedback is given both visually and auditorily (150 ms).

Used trigger channels
^^^^^^^^^^^^^^^^^^^^^

- For the resting state experiment, the trigger stays on during the whole event period:

  - the eyes-closed trigger corresponds to channel 224
  - the eyes-open trigger corresponds to channel 225

- For the Go-No/Go experiment:

  .. code-block:: matlab

     trig.start       = [4  0  0];   % ch224
     trig.end         = [16 0  0];   % ch225
     trig.go          = [64 0  0];   % ch226
     trig.nogo        = [0  1  0];   % ch227
     trig.go_resp     = [0  4  0];   % ch228 Go trials with responses (correct)
     trig.go_noresp   = [0  16 0];   % ch229 Go trials with NO responses (too slow / error)
     trig.nogo_resp   = [0  64 0];   % ch230 NoGo trials with responses (error)
     trig.nogo_noresp = [0  0  1];   % ch231 NoGo trials with NO responses (correct)

Protocol for the Heal Project usage of the Go-No/Go experiment
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

#. Resting state, eyes closed (5 min)

   - Run ``experiments/psychtoolbox/restingstate/resting_state_meg_EYES_CLOSED.m``
   - Ensure that ``time2rest = 60*5``

#. Resting state, eyes open (5 min)

   - Run ``experiments/psychtoolbox/restingstate/resting_state_meg_EYES_OPEN.m``
   - Ensure that ``time2rest = 60*5``

#. Go-No/Go experiment (10 min)

   - Ensure that ``nGo = 150`` and ``nNoGo = 150``
   - Run ``experiments/psychtoolbox/go-no-go/meg_main_go_no_go.m``
   - Enter all the details of the participant in the pop-up window

#. Resting state, eyes closed (10 min)

   - Run ``experiments/psychtoolbox/restingstate/resting_state_meg_EYES_CLOSED.m``
   - Set ``time2rest = 60*10`` (if the participant and the schedule allow more, please increase ``time2rest``)

Code Access
^^^^^^^^^^^

:github-file:`Go-No/Go project directory <experiments/psychtoolbox/go-no-go/>`

.. dropdown:: Go-No/Go main script (meg_main_go_no_go.m)

    .. literalinclude:: /../../experiments/psychtoolbox/go-no-go/meg_main_go_no_go.m
      :language: matlab
