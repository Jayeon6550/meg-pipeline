Masked Priming Experiment
~~~~~~~~~~~~~~~~~~~~~~~~~

The experiment is composed of a practice round followed by the actual experiment.

The .csv contains several prime words to be shown.
They are shuffled randomly first.

A mask "#######" appears for some duration then the prime word appear, then the target word appears, then we listen for a button from the user.

When running an actual experiment ensure that:


- in Initialise_vpixx code component
    - the RESPONSE_BOX_WAIT_TIME (in seconds) is set to 3 seconds
    - TRIGGER_TEST_NO_RESPONSE_BOX = False, if True this means we are testing the experiment and simulating the responses from the button response box

- make sure all routines are "Enabled"
- Make sure that the default list is not the debug one
- Make sure all Loop types are set to "random" (maybe we had used Sequential for debugging before)


Trigger count: (Practice trials do not have any triggers)
- channel 231 (name of channel in MNE-python: MISC 008): has one trigger at the beginning of the experiment for instruction display
- channel 224 (MISC 001): has one trigger per number of trials for the MASK (deduced from the csv)
- channel 225-230 (MISC 002-MISC 007): has one trigger per number of trials for the PRIME (from csv)
- channel 231 (MISC 008):
    - has one trigger per number of trials from the TARGET (from csv)
    - has one trigger per response (if no response it means it is 'None', no key has been pressed)

The total trigger count should be : 1 +  number of trials*(1+1+1)


It is strongly recommended to run the `sanity_check_masked_priming.py` script after every data acquisition

- the sanity check takes two input: the .con file from the MEG recording and the .csv from the output of PsychoPy
- you only need to set BASE_DIR to your BOX project folder, it will detect sessions and ask you to pick one for the sanity check
- the sanity check perform two checks:
- a count of the trigger events and validates it
- a duration check making sure the duration between the trigger signal is correct (Mask to Prime, Prime to Target)
- a logfile will automatically be saved in the meg-kit directory of the session to keep track of the validation