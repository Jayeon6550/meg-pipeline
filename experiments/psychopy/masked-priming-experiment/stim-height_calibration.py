import numpy as np
from psychopy import visual

# 1. Replace with your monitor resolution and the 1-degree value from the calculator
RES_X, RES_Y = 1920, 1080 # distance nasion-center: 60 cm; distance nasion-perp: 54 cm
ONE_DEG_IN_HEIGHT_UNITS = 0.05  # <--- 0.040 is roughly = 1.0 degree; 0.03 roughly corresponds to 0.8 degrees
FONT_NAME = 'Courier New'        # Use a monospace font

win = visual.Window(screen =1, size=(RES_X, RES_Y), units='height', fullscr=True, color='black')

# 2. Measure the pixel width of a 10-character string at initial height
test_str = "MMMMMMMMMM"  # 10 characters
#test_str = "BASKET" # actual target word
#test_str = "casket" # actual prime word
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

# 0.5 deg = 0.02 height; the whole string: 4.5 x 0.5 cm
# 1 deg = 0.03 height; the whole string: 7 x 1 cm 
# 1.5 deg = 0.05 height; the whole string: 11 x 1.25 cm <-- MASK + TARGET
# 2 deg = 0.06 height; the whole string: 13.5 x 1.5 cm
### prime word height = (5/8)*target word height = 0.3125
