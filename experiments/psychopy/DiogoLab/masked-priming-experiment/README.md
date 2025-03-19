Masked Priming Experiment
-------------------------

The experiment is composed of a practice round followed by the actual experiment.

The .csv contains several prime words to be shown.
They are shuffled randomly first.

A mask "#######" appears for some duration then the prime word appear, then the target word appears, then we listen for a button from the user.

When running an actual experiment ensure that:


- in Initialise_vpixx code component, the RESPONSE_BOX_WAIT_TIME (in seconds) is set to 3 seconds
- make sure all routines are "Enabled"
- Make sure that the default list is not the debug one
- Make sure all Loop types are set to "random" (maybe we had used Sequential for debugging before)
- Make sure that in "Initialise Vpixx" routine, the TRIGGER_TEST_NO_RESPONSE_BOX is set to False


Trigger count: (Practice trials do not have any triggers)
- channel 231 (name of channel in MNE-python: MISC 008): has one trigger at the beginning of the experiment for instruction display
- channel 224 (MISC 001): has one trigger per number of trials for the MASK (deduced from the csv)
- channel 225-230 (MISC 002-MISC 007): has one trigger per number of trials for the PRIME (from csv)
- channel 231 (MISC 008): has one trigger per number of trials from the TARGET (from csv)

The total trigger count should be : 1 +  number of trials*(1+1+1)