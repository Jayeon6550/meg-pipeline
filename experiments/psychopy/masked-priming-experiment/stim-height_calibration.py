import numpy as np
from psychopy import visual

# 1. Replace with your monitor resolution and the 1-degree value from the calculator
RES_X, RES_Y = 1920, 1080
ONE_DEG_IN_HEIGHT_UNITS = 0.03125  # <--- Paste your calculator Y value here
FONT_NAME = 'Courier New'        # Use a monospace font

win = visual.Window(screen =1, size=(RES_X, RES_Y), units='height', fullscr=True, color='black')

# 2. Measure the pixel width of a 10-character string at initial height
#test_str = "BASKET"  # actual target
test_str = "casket" # actual prime
#test_str = "MMMMMMMMMM" # 10 characters
stim = visual.TextStim(
    win=win,
    text=test_str,
    font=FONT_NAME,
    height=ONE_DEG_IN_HEIGHT_UNITS,
    units='height',
    color='yellow'
)

while True:
    stim.draw()
    win.flip()

# Grab rendered pixels to measure exact horizontal span
img = np.array(win.getMovieFrame(buffer='back'))
gray = img.mean(axis=2)
ink_cols = np.where(np.abs(gray - gray[0, 0]) > 10)[0]

measured_10char_pix = ink_cols.max() - ink_cols.min() + 1
measured_1char_height_units = (measured_10char_pix / 10.0) / RES_Y

# 3. Compute the exact height parameter needed for 1-degree character width
target_height_param = ONE_DEG_IN_HEIGHT_UNITS * (ONE_DEG_IN_HEIGHT_UNITS / measured_1char_height_units)



print(f"Set your TextStim / Builder Letter height to: {target_height_param:.5f}")
win.close()

# Verify with a ruler: Display a 10-character string (e.g., XXXXXXXXXX) 
# and measure its total width in cm; it should equal 10 x 1° cm 
# (which is also displayed in the cm row of the Nottingham calculator).