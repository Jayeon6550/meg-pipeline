function cfg = button_lr_config(mode)
%BUTTON_LR_CONFIG Settings for one supported run preset.
%
%   production  DataPixx triggers + RESPONSEPixx boxes (DIN log); full
%               screen; 120 Hz checked.
%   nohardware  No DataPixx: keyboard F = left hand, J = right hand.
%   debug       Windowed, keyboard F/J, visible 50 px trigger patch.
%
% Parameters in cfg.defaults are editable in the launcher.  The SAFETY
% LIMITS in cfg.safety are not.  The only visual events are a small,
% low-contrast arrow cue on a mean-grey screen (photosensitivity-safe).

if nargin < 1 || isempty(mode)
    mode = 'production';
end
mode = lower(strtrim(char(mode)));
if ~ismember(mode, {'production', 'nohardware', 'debug'})
    error('ButtonLR:InvalidMode', 'Mode must be production, nohardware, or debug.');
end

cfg = struct();
cfg.codeVersion = 'button_press_lr_meg_v1.0';
cfg.mode = mode;
cfg.taskName = 'buttonlr';                    % BIDS task label
cfg.taskLongName = 'Cued left/right button press';

% ---------------------------------------------------------------------
% Run parameters editable in the launcher.
% ---------------------------------------------------------------------
d = struct();
d.nTrials = 80;                 % half left-hand cues, half right-hand cues
d.cueSeconds = 0.5;             % arrow visible
d.responseWindowSeconds = 1.5;  % from cue onset; later presses = outside
d.soaMinSeconds = 3.0;          % cue onset to next cue onset, jittered
d.soaMaxSeconds = 4.0;          % uniformly (exact run length)
d.cueSizeDeg = 3.0;             % arrow width (height 0.6 x width)
d.cueContrast = 0.4;            % arrow darker than the grey background
cfg.defaults = d;

% ---------------------------------------------------------------------
% Safety / design limits (not launcher-editable).
% ---------------------------------------------------------------------
s = struct();
s.minTrials = 2;
s.maxTrials = 600;
s.minCueSeconds = 0.2;
s.maxCueSeconds = 2.0;
s.minResponseWindowSeconds = 0.5;
s.minSoaSeconds = 1.5;          % <= 0.67 cues/s (2 transitions per cue)
s.maxSoaSeconds = 10.0;
s.minPostWindowSeconds = 0.5;   % gap from window end to the next cue
s.maxCueSizeDeg = 6.0;          % central cue (< 1 % of the screen)
s.minCueSizeDeg = 0.4;
s.maxCueContrast = 0.6;
s.minCueContrast = 0.1;
s.maxRunSeconds = 15 * 60;
cfg.safety = s;

% ---------------------------------------------------------------------
% Fixed design / response / display settings.
% ---------------------------------------------------------------------
cfg.preRunBaselineSeconds = 2.0;
cfg.endScreenSeconds = 2.0;
cfg.fadeOutSeconds = 2.0;
cfg.maxConditionRun = 3;

% RESPONSEPixx boxes on DataPixx DIN bits 0-9 (lab mapping, same as
% experiments/psychtoolbox/general/getButtonColor.m): bits 0-4 = right
% box (red, yellow, green, blue, white), bits 5-9 = left box (same order).
% Any button on the left box = left hand, right box = right hand.
cfg.dinBits = 0:9;
cfg.dinHand = [repmat({'right'}, 1, 5), repmat({'left'}, 1, 5)];
cfg.dinButton = {'right box red', 'right box yellow', 'right box green', ...
    'right box blue', 'right box white', 'left box red', 'left box yellow', ...
    'left box green', 'left box blue', 'left box white'};
cfg.buttonActiveHigh = true;    % lab code reads a pressed button as bit = 1
cfg.useDinDebounce = true;
cfg.keyboardLeftKey = 'f';      % rehearsal/debug stand-ins
cfg.keyboardRightKey = 'j';

cfg.backgroundGrey = 128;
cfg.viewingDistanceCm = 60;
cfg.screenWidthCm = 65;
cfg.fixationDiameterDeg = 0.2;
cfg.fixationMinDiameterPx = 4;
cfg.fixationColor = [220 0 0];
cfg.textColor = [30 30 30];
cfg.textSize = 30;

cfg.triggerPulseFrames = 1;
% Trigger-free flips between the operator's SPACE and the run-start
% trigger (30 = 0.25 s at 120 Hz). They absorb the bad first-flip
% timestamps seen on the stimulus PC, so no trigger frame is affected.
cfg.warmupFrames = 30;
cfg.timingToleranceFrames = 1;
cfg.triggerRectSizePx = 1;
cfg.fullScreen = true;
cfg.windowSizePx = [1200 800];
cfg.skipSyncTests = false;
cfg.expectedRefreshHz = 120;
cfg.refreshToleranceHz = 0.5;
cfg.requireExpectedRefresh = true;
cfg.useDataPixx = true;
cfg.outputRootName = 'data';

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
