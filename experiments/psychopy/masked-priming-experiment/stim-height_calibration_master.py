import numpy as np
from psychopy import visual, core, event, gui

# ==============================================================================
# 1. DEFAULT PARAMETERS & STARTUP GUI DIALOG
# ==============================================================================
config = {
    'Screen Index (0=Main, 1=Ext)': 0,
    'Resolution X (px)': 1920,
    'Resolution Y (px)': 1080,
    'Screen Width (cm)': 53.1,
    'Screen Height (cm)': 29.9,
    'Viewing Distance (cm)': 60.0,
    'Target Visual Angle (deg)': 1,
    'Prime Scale Ratio': 0.625, # 5/8 = 0.625
    'Font Name': 'Courier New',
    'Mask Sample': '#########',
    'Prime Sample': 'inference',
    'Target Sample': '<INFER>',
}

dlg = gui.DlgFromDict(
    dictionary=config,
    title='PsychoPy Visual Angle Calibration',
    order=[
        'Screen Index (0=Main, 1=Ext)',
        'Resolution X (px)',
        'Resolution Y (px)',
        'Screen Width (cm)',
        'Screen Height (cm)',
        'Viewing Distance (cm)',
        'Target Visual Angle (deg)',
        'Prime Scale Ratio',
        'Font Name',
        'Mask Sample',
        'Prime Sample',
        'Target Sample',
    ]
)

if not dlg.OK:
    print("Calibration cancelled by user.")
    core.quit()

# Unpack validated values from the dialog
SCREEN_INDEX = int(config['Screen Index (0=Main, 1=Ext)'])
RES_X = int(config['Resolution X (px)'])
RES_Y = int(config['Resolution Y (px)'])
SCREEN_WIDTH_CM = float(config['Screen Width (cm)'])
SCREEN_HEIGHT_CM = float(config['Screen Height (cm)'])
VIEWING_DIST_CM = float(config['Viewing Distance (cm)'])
TARGET_VISUAL_ANGLE_DEG = float(config['Target Visual Angle (deg)'])
PRIME_SCALE_RATIO = float(config['Prime Scale Ratio'])
FONT_NAME = str(config['Font Name'])

MASK_TEXT = str(config['Mask Sample'])
PRIME_TEXT = str(config['Prime Sample'])
TARGET_TEXT = str(config['Target Sample'])

# ==============================================================================
# 2. VISUAL ANGLE CALCULATIONS
# ==============================================================================
def deg_to_height_units(deg: float, dist_cm: float, screen_h_cm: float) -> float:
    """Convert visual angle in degrees to PsychoPy 'height' units."""
    size_cm = 2.0 * dist_cm * np.tan(np.deg2rad(deg) / 2.0)
    return size_cm / screen_h_cm

def height_units_to_cm(h_units: float, screen_h_cm: float) -> float:
    """Convert PsychoPy 'height' units to physical centimeters on screen."""
    return h_units * screen_h_cm

initial_height = deg_to_height_units(
    TARGET_VISUAL_ANGLE_DEG, VIEWING_DIST_CM, SCREEN_HEIGHT_CM
)
expected_char_cm = height_units_to_cm(initial_height, SCREEN_HEIGHT_CM)

# ==============================================================================
# 3. INITIALIZE WINDOW & MEASURE ACTUAL RENDERED GLYPH WIDTH
# ==============================================================================
win = visual.Window(
    screen=SCREEN_INDEX,
    size=(RES_X, RES_Y),
    units='height',
    fullscr=True,
    color='black',
    colorSpace='rgb',
    winType = 'pyglet',
    checkTiming=False,
    waitBlanking=False
)

ruler_stim = visual.TextStim(
    win=win,
    text="MMMMMMMMMM",
    font=FONT_NAME,
    height=initial_height,
    color='yellow',
    pos=(0, 0),
    units='height'
)

ruler_stim.draw()
frame = np.array(win.getMovieFrame(buffer='back'))
win.flip()

# Detect non-background pixels along the horizontal axis
gray = frame.mean(axis=2)
bg_val = gray[0, 0]
ink_cols = np.where(np.abs(gray - bg_val) > 10)[1]

if len(ink_cols) > 0:
    actual_res_y = frame.shape[0]
    measured_10char_pix = ink_cols.max() - ink_cols.min() + 1
    measured_1char_height = (measured_10char_pix / 10.0) / actual_res_y
    
    # Corrected height parameter so 1 character width == TARGET_VISUAL_ANGLE_DEG
    calibrated_target_height = initial_height * (initial_height / measured_1char_height)
else:
    calibrated_target_height = initial_height
    print("Warning: Could not detect stimulus pixels; falling back to theoretical height.")

calibrated_prime_height = calibrated_target_height * PRIME_SCALE_RATIO
calibrated_mask_height = calibrated_target_height
expected_10char_ruler_cm = expected_char_cm * 10.0

# ==============================================================================
# 4. INTERACTIVE VERIFICATION & STIMULUS PREVIEW
# ==============================================================================
ruler_stim.height = calibrated_target_height

mask_stim = visual.TextStim(
    win=win, text=MASK_TEXT, font=FONT_NAME,
    height=calibrated_mask_height, color='yellow', pos=(0, 0.08)
)
prime_stim = visual.TextStim(
    win=win, text=PRIME_TEXT, font=FONT_NAME,
    height=calibrated_prime_height, color='cyan', pos=(0, 0)
)
target_stim = visual.TextStim(
    win=win, text=TARGET_TEXT, font=FONT_NAME,
    height=calibrated_target_height, color='yellow', pos=(0, -0.08)
)

prime_overlay = visual.TextStim(
    win=win, text=PRIME_TEXT, font=FONT_NAME,
    height=calibrated_prime_height, color='cyan', pos=(0, 0), opacity=0.85
)
target_overlay = visual.TextStim(
    win=win, text=TARGET_TEXT, font=FONT_NAME,
    height=calibrated_target_height, color='yellow', pos=(0, 0), opacity=0.65
)

hud_text = visual.TextStim(
    win=win,
    text=(
        f"Target Angle: {TARGET_VISUAL_ANGLE_DEG}° | Distance: {VIEWING_DIST_CM} cm\n"
        f"Expected 10-char ('M') Ruler Width: {expected_10char_ruler_cm:.2f} cm\n"
        f"Calibrated Target Height: {calibrated_target_height:.5f} | "
        f"Prime Height: {calibrated_prime_height:.5f}\n\n"
        "[TAB]: Switch View (Ruler / Stacked / Overlaid)   |   [SPACE / ESC]: Exit & Print"
    ),
    font=FONT_NAME,
    height=0.022,
    color='white',
    pos=(0, -0.35),
    wrapWidth=1.4
)

modes = ['ruler', 'stacked', 'overlaid']
mode_idx = 0

while True:
    current_mode = modes[mode_idx]
    
    if current_mode == 'ruler':
        ruler_stim.draw()
    elif current_mode == 'stacked':
        mask_stim.draw()
        prime_stim.draw()
        target_stim.draw()
    elif current_mode == 'overlaid':
        target_overlay.draw()
        prime_overlay.draw()
        
    hud_text.draw()
    win.flip()
    
    keys = event.waitKeys(keyList=['tab', 'space', 'escape'])
    if 'tab' in keys:
        mode_idx = (mode_idx + 1) % len(modes)
    else:
        break

win.close()

# ==============================================================================
# 5. PRINT COPY-PASTE CONSTANTS FOR YOUR EXPERIMENT SCRIPT
# ==============================================================================
print("\n" + "=" * 60)
print("CALIBRATION SUMMARY (Copy into your main PsychoPy script)")
print("=" * 60)
print(f"Viewing Distance       : {VIEWING_DIST_CM} cm")
print(f"Screen Dimensions      : {SCREEN_WIDTH_CM} x {SCREEN_HEIGHT_CM} cm ({RES_X}x{RES_Y})")
print(f"Desired Visual Angle   : {TARGET_VISUAL_ANGLE_DEG} deg (1 char width = {expected_char_cm:.3f} cm)")
print(f"10-Char Ruler Check    : {expected_10char_ruler_cm:.2f} cm")
print("-" * 60)
print(f"TARGET_HEIGHT = {calibrated_target_height:.5f}")
print(f"MASK_HEIGHT   = {calibrated_mask_height:.5f}")
print(f"PRIME_HEIGHT  = {calibrated_prime_height:.5f}")
print("=" * 60 + "\n")

core.quit()