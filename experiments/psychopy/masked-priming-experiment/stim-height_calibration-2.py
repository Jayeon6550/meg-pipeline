import random
from psychopy import visual, core, event, data

TARGET_HEIGHT = 0.05
MASK_HEIGHT = TARGET_HEIGHT
PRIME_HEIGHT = TARGET_HEIGHT * (5/8)

TARGET_DURATION = 2.5
MASK_DURATION = 0.5
PRIME_DURATION = 0.05

# 1. Create full-screen window with a black background
win = visual.Window(
    screen=1,
    size=(1920, 1080),
    units='height',
    fullscr=True,
    color='black',
    colorSpace='rgb'
)

# 2. Define your three distinct stimuli (different text, heights, and/or colors)
stim_list = [
    {
        'label': 'mask',
        'duration': MASK_DURATION,       
        'stim': visual.TextStim(
            win=win, text="#########", font='Courier New',
            height=MASK_HEIGHT, color='yellow', pos=(0, 0), units='height'
        )
    },
    {
        'label': 'prime',
        'duration': PRIME_DURATION,
        'stim': visual.TextStim(
            win=win, text="casket", font='Courier New',
            height=PRIME_HEIGHT, color='yellow', pos=(0, 0), units='height'
        )
    },
    {
        'label': 'target',
        'duration': TARGET_DURATION,
        'stim': visual.TextStim(
            win=win, text="BASKET", font='Courier New',
            height=TARGET_HEIGHT, color='yellow', pos=(0, 0), units='height'
        )
    }
]

prime2 = visual.TextStim(
            win=win, text="inference", font='Courier New',
            height=PRIME_HEIGHT, color='yellow', pos=(0, 0), units='height'
        )

target2 = visual.TextStim(win=win, text="<INFER>", font='Courier New',
            height=TARGET_HEIGHT, color='yellow', pos=(0, 0), units='height'
        )

prime2.draw()
target2.draw()
win.flip()

keys = event.waitKeys(keyList=['space', 'esc'])

# 3. Set up the trial loop (repeats the 3 stimuli for nReps cycles)
# Change method='random' to 'sequential' if you want fixed A -> B -> C order every loop
""" trials = data.TrialHandler(
    trialList=stim_list,
    nReps=10,              # Number of times to loop through the 3 stimuli (5 x 3 = 15 trials)
    method='sequential'       # Randomizes order within each repetition
)

# 4. Run the looped presentation with jittered ITI
for trial in trials[-2]:
    # Check for Escape key to abort cleanly
    if 'escape' in event.getKeys(keyList=['escape']):
        break

    # Draw and display the current stimulus
    #current_stim = trial['stim']
    #current_duration = trial['duration']

    trial['stim'][0].draw()
    trial['stim'][1].draw()
    win.flip()
    #core.wait(current_duration)

    # Clear screen to black for the ITI (700 ms to 1500 ms)
    #iti_duration = random.uniform(0.7, 1.5)
    #win.flip()  # Flips an empty back-buffer, leaving only the black background
    #core.wait(iti_duration)

    # Optional: save the exact ITI used for this trial]
    #trials.addData('stim_duration', current_duration)
    #trials.addData('iti_duration', iti_duration)
 """
win.close()
core.quit()
