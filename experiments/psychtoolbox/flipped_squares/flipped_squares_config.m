function cfg = flipped_squares_config(mode)
%FLIPPED_SQUARES_CONFIG Settings for one supported run preset.
%
%   production  Full MEG run. DataPixx required; full screen; 120 Hz checked.
%   nohardware  Same run without DataPixx (full-screen timing rehearsal).
%   debug       Windowed rehearsal; no DataPixx; visible 50 px trigger patch.
%
% The run parameters the operator may change in the launcher live in
% cfg.defaults.  The photosensitivity SAFETY LIMITS in cfg.safety are NOT
% editable from the launcher: the launcher and the run both refuse values
% outside them.  Change them here only with the responsible clinician's
% written approval, and record that approval with the study protocol.

if nargin < 1 || isempty(mode)
    mode = 'production';
end
mode = lower(strtrim(char(mode)));
validModes = {'production', 'nohardware', 'debug'};
if ~ismember(mode, validModes)
    error('FlippedSquares:InvalidMode', ...
        'Mode must be production, nohardware, or debug.');
end

cfg = struct();
cfg.codeVersion = 'flipped_squares_meg_v2.0';
cfg.mode = mode;
cfg.taskName = 'flippedsquares';          % BIDS task label
cfg.taskLongName = 'Flipped squares (pattern reversal, epilepsy-safe by default)';

% Design: one continuous block.  After a grey baseline the checkerboard
% (pattern A) fades in, then reverses abruptly A <-> B at reversalRateHz
% for nReversals reversals, then fades out to grey.  Every reversal swaps
% light and dark checks; the mean luminance never changes.

% ---------------------------------------------------------------------
% Run parameters editable in the launcher (defaults shown at start-up).
% ---------------------------------------------------------------------
d = struct();
% Participant safety profile.  1 (default) = the participant has (or may
% have) photosensitive epilepsy: every limit in cfg.safety applies and the
% pattern is a small central square.  0 = participant without epilepsy:
% the full-screen checkerboard may be selected (all other limits still
% apply).  The launcher asks the operator to confirm before setting 0.
d.epilepsySafe = 1;
d.fullScreen = 0;           % 1 = checkerboard fills the whole screen
                            % (only allowed with epilepsySafe = 0)
d.nReversals = 240;         % pattern reversals (even: half to A, half to B)
d.reversalRateHz = 2.0;     % reversals per second (2/s = one every 0.5 s)
d.contrast = 0.4;           % Michelson contrast of the checks (0-1)
d.squareSizeDeg = 10.0;     % side length of the square image (deg)
d.checksPerSide = 4;        % checks along each side (even number)
d.checkSizeDeg = 2.5;       % check size for the full-screen board (deg)
d.rampSeconds = 1.0;        % raised-cosine fade in at the start of the
                            % block and fade out at its end (reversals
                            % themselves are abrupt)
cfg.defaults = d;

% ---------------------------------------------------------------------
% Photosensitivity safety limits (hard limits, not launcher-editable).
%
% Basis: Epilepsy Foundation consensus/review (Harding et al. 2005; Fisher
% et al. 2022, Epilepsia) and broadcast guidance (ITU-R BT.1702 / UK
% Ofcom): risk rises for luminance changes at >= 3 per second, for
% oscillating patterns with >= 5 light-dark stripe pairs, for flashing
% areas above ~10-25 % of the visual field, for high luminance, and for
% saturated red flashes.  Each reversal changes the luminance of every
% check once, so <= 2 reversals/s means <= 2 luminance changes per second
% at any point of the screen (< 3 per second).  The defaults sit far inside
% every one of these limits.
% ---------------------------------------------------------------------
s = struct();
s.minContrast = 0.05;
s.maxContrast = 0.6;            % never full black/white
s.maxSquareSizeDeg = 12;        % central field (~7 % of the screen, < 10 %)
                                % (epilepsy profile; the full-screen board
                                % is refused for that profile)
s.maxCheckSizeDeg = 20;         % full-screen board
s.minCheckSizeDeg = 1.0;        % <= 0.5 cycles/deg: far below the
                                % 2-4 c/deg range most provocative
s.maxChecksPerSide = 8;         % <= 4 light-dark pairs per side (< 5)
s.requireEvenChecks = true;     % equal light/dark area: mean luminance of
                                % the screen never changes
s.maxReversalRateHz = 2.0;      % <= 2 luminance changes/s per check (< 3)
s.minReversalRateHz = 0.5;
s.maxRampSeconds = 3.0;
s.minReversals = 2;
s.maxReversals = 1200;
s.maxRunSeconds = 15 * 60;      % keep each run short; schedule breaks
cfg.safety = s;

% ---------------------------------------------------------------------
% Fixed design / display settings.
% ---------------------------------------------------------------------
cfg.preRunBaselineSeconds = 2.0;  % grey + fixation before the fade-in
cfg.postRunBaselineSeconds = 2.0; % grey + fixation after the fade-out
cfg.endScreenSeconds = 2.0;
cfg.fadeOutSeconds = 2.0;         % grey -> black before the window closes
cfg.progressEveryReversals = 20;  % console progress line

% Mean-luminance grey background.  Luminance values are normalized 0-1
% and converted to 8-bit pixel values through displayGamma.  The VPixx
% PROPixx is specified with a linear gamma (displayGamma = 1).  If a
% photometer measurement shows otherwise, enter the measured exponent.
cfg.backgroundLuminance = 0.5;
cfg.displayGamma = 1.0;

% KIT PROPixx geometry measured 2026-09-06: 0.60 m viewing distance and a
% 65 x 37 cm projected image.  Used only to convert degrees to pixels.
cfg.viewingDistanceCm = 60;
cfg.screenWidthCm = 65;
cfg.screenHeightCm = 37;
cfg.nominalScreenWidthPx = 1920;  % launcher estimate before the window opens

% Static fixation dot (never flashes, so its colour is not a red-flash risk).
cfg.fixationDiameterDeg = 0.2;
cfg.fixationMinDiameterPx = 4;
cfg.fixationColor = [220 0 0];
cfg.textColor = [30 30 30];       % dark text on the grey background
cfg.textSize = 30;

% Triggers (single-channel DataPixx pixel mode; see trigger map).
cfg.triggerPulseFrames = 1;
% Trigger-free flips between the operator's SPACE and the run-start
% trigger (30 = 0.25 s at 120 Hz). They absorb the bad first-flip
% timestamps seen on the stimulus PC, so no trigger frame is affected.
cfg.warmupFrames = 30;
cfg.timingToleranceFrames = 1;
cfg.triggerRectSizePx = 1;
% Measured KIT trigger -> PROPixx light delay (docs: Display and trigger
% timing).  Logged for preprocessing; NOT applied to any logged time.
cfg.triggerToProjectorLagSeconds = 0.00836;

% Display / hardware for production.
cfg.fullScreen = true;
cfg.windowSizePx = [1200 800];
cfg.skipSyncTests = false;
cfg.expectedRefreshHz = 120;
cfg.refreshToleranceHz = 0.5;
cfg.requireExpectedRefresh = true;
cfg.useDataPixx = true;
cfg.outputRootName = 'data';      % BIDS root below the experiment folder

switch mode
    case 'nohardware'
        cfg.useDataPixx = false;
        cfg.requireExpectedRefresh = false;
        cfg.outputRootName = 'data_rehearsal';
    case 'debug'
        cfg.useDataPixx = false;
        cfg.fullScreen = false;
        cfg.skipSyncTests = true;
        cfg.requireExpectedRefresh = false;
        cfg.triggerRectSizePx = 50;
        cfg.endScreenSeconds = 1.0;
        cfg.outputRootName = 'data_rehearsal';
end
end
