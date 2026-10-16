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
cfg.codeVersion = 'flipped_squares_meg_v1.0';
cfg.mode = mode;
cfg.taskName = 'flippedsquares';          % BIDS task label
cfg.taskLongName = 'Flipped squares (photosensitivity-safe pattern localizer)';

% ---------------------------------------------------------------------
% Run parameters editable in the launcher (defaults shown at start-up).
% ---------------------------------------------------------------------
d = struct();
d.nTrials = 120;            % total presentations (half pattern A, half B)
d.stimulusSeconds = 0.5;    % pattern on screen (first ramp frame -> grey)
d.isiSeconds = 1.5;         % grey screen + fixation between patterns
d.contrast = 0.4;           % Michelson contrast of the checks (0-1)
d.squareSizeDeg = 10.0;     % side length of the square image (deg)
d.checksPerSide = 4;        % checks along each side (even number)
d.rampSeconds = 0.05;       % raised-cosine contrast ramp at on and off
cfg.defaults = d;

% ---------------------------------------------------------------------
% Photosensitivity safety limits (hard limits, not launcher-editable).
%
% Basis: Epilepsy Foundation consensus/review (Harding et al. 2005; Fisher
% et al. 2022, Epilepsia) and broadcast guidance (ITU-R BT.1702 / UK
% Ofcom): risk rises for luminance changes at >= 3 per second, for
% oscillating patterns with >= 5 light-dark stripe pairs, for flashing
% areas above ~10-25 % of the visual field, for high luminance, and for
% saturated red flashes.  The defaults sit far inside every one of these.
% ---------------------------------------------------------------------
s = struct();
s.minContrast = 0.05;
s.maxContrast = 0.6;            % never full black/white
s.maxSquareSizeDeg = 12;        % central field (~7 % of the screen, < 10 %)
s.minCheckSizeDeg = 1.0;        % <= 0.5 cycles/deg: far below the
                                % 2-4 c/deg range most provocative
s.maxChecksPerSide = 8;         % <= 4 light-dark pairs per side (< 5)
s.requireEvenChecks = true;     % equal light/dark area: mean luminance of
                                % the screen never changes
s.minSoaSeconds = 1.0;          % <= 1 onset/s, i.e. <= 2 luminance
                                % transitions/s (< 3 per second)
s.minStimulusSeconds = 0.2;
s.maxStimulusSeconds = 2.0;
s.minIsiSeconds = 0.5;
s.maxIsiSeconds = 10.0;
s.maxRampSeconds = 0.25;
s.minTrials = 2;
s.maxTrials = 600;
s.maxRunSeconds = 15 * 60;      % keep each run short; schedule breaks
cfg.safety = s;

% ---------------------------------------------------------------------
% Fixed design / display settings.
% ---------------------------------------------------------------------
cfg.preRunBaselineSeconds = 2.0;  % grey + fixation before first pattern
cfg.endScreenSeconds = 2.0;
cfg.fadeOutSeconds = 2.0;         % grey -> black before the window closes
cfg.maxConditionRun = 3;          % never more than 3 identical patterns
cfg.autosaveEveryTrials = 20;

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
