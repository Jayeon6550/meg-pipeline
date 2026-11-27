function cfg = worden_config(opts)
%WORDEN_CONFIG Settings of the Worden et al. (2000) spatial cueing task.
%
%   cfg = worden_config()       production settings
%   cfg = worden_config(opts)   opts overrides the launcher options below
%
% Launcher options (cfg.opts):
%   useDataPixx      true  = DataPixx: pixel-mode triggers (KIT 224-230) and
%                            RESPONSEPixx buttons; false = keyboard (J key)
%   eyeTracker       'off' | 'on' | 'dummy'
%   fullScreen       false = 1200 x 800 window
%   skipSyncTests    true  = Psychtoolbox sync tests skipped (testing only)
%   bigTriggerPatch  true  = 50 px visible trigger patch (testing only)
%   nBlocks          blocks of 16 trials in this run (default 8)
%   practice         true  = feedback after each block; saved as a test
%   screenNumber     []    = highest-numbered screen
%   greenValue       []    = use the participant's flicker calibration if
%                            there is one, otherwise the nominal default
%   autopilot        true  = no key presses needed, simulated responses
%                            (automatic testing only)
%
% Everything under STIMULUS and DESIGN is taken from the Methods of
% Worden, Foxe, Wang & Simpson (2000) J Neurosci 20:RC63.  Values the paper
% does not give are marked "not in the paper".

defaults = struct('useDataPixx', true, 'eyeTracker', 'off', ...
    'fullScreen', true, 'skipSyncTests', false, 'bigTriggerPatch', false, ...
    'nBlocks', 8, 'practice', false, 'screenNumber', [], 'greenValue', [], ...
    'autopilot', false);
if nargin < 1 || isempty(opts)
    opts = struct();
end
names = fieldnames(opts);
for k = 1:numel(names)
    if ~isfield(defaults, names{k})
        error('Worden:UnknownOption', 'Unknown option %s.', names{k});
    end
    defaults.(names{k}) = opts.(names{k});
end
opts = defaults;
opts.eyeTracker = lower(strtrim(char(opts.eyeTracker)));
if ~ismember(opts.eyeTracker, {'off', 'on', 'dummy'})
    error('Worden:InvalidOption', 'eyeTracker must be off, on or dummy.');
end
if ~(isnumeric(opts.nBlocks) && isscalar(opts.nBlocks) && isfinite(opts.nBlocks) && ...
        opts.nBlocks == round(opts.nBlocks) && opts.nBlocks >= 1 && opts.nBlocks <= 32)
    error('Worden:InvalidOption', 'The number of blocks must be a whole number from 1 to 32.');
end
if ~isempty(opts.greenValue) && ~(isnumeric(opts.greenValue) && isscalar(opts.greenValue) && ...
        opts.greenValue >= 0 && opts.greenValue <= 255)
    error('Worden:InvalidOption', 'greenValue must be between 0 and 255.');
end

cfg = struct();
cfg.codeVersion = 'attention_task_worden_v1.0';
cfg.taskName = 'attentionworden';            % BIDS task label
cfg.taskLongName = 'Spatial cueing task of Worden et al. (2000) for KIT MEG';
cfg.opts = opts;

% ---------------------------------------------------------------------
% STIMULUS (paper: Materials and Methods, Stimuli)
% ---------------------------------------------------------------------
s = struct();
s.backgroundRgb = [0 0 0];          % black background
s.fixationColor = [255 255 255];
s.fixationDiameterDeg = 0.15;       % "small dot"; size not in the paper
s.markerColor = [64 64 64];         % "dark gray squares"; value not in the paper
s.markerSizeDeg = 1.2;
s.markerLateralDeg = 3.5;           % lateral to fixation
s.markerVerticalDeg = 3.5;          % above or below the horizontal meridian
s.cueDiameterDeg = 1.0;             % circle with an embedded arrow
s.redRgb = [255 0 0];
% Green matched to the red by flicker photometry for each participant
% (worden_flicker).  Nominal default: Rec. 709 luminance ratio on a display
% with linear gamma (PROPixx).
s.defaultGreenValue = round(255 * 0.2126 / 0.7152);
s.stimulusColor = [255 255 255];    % colour of T and dots; not in the paper
s.tSizeDeg = 1.0;                   % rotated T from two orthogonal segments
s.tLineWidthDeg = 0.15;             % not in the paper
s.dotDiameterDeg = 0.25;
s.dotDisplacementDeg = 0.5;         % apparent-motion step; not in the paper
s.textColor = [255 255 255];
s.textSize = 26;
cfg.stimulus = s;

% ---------------------------------------------------------------------
% DESIGN (paper: Procedure and Figure 1)
% ---------------------------------------------------------------------
d = struct();
d.cueDuration = 0.035;              % s
d.delay = 1.000;                    % s, cue offset to stimulus onset
d.orientationDuration = 0.085;      % s
d.dotDuration = 0.030;              % s, each of the two dots
d.dotGap = 0.015;                   % s, blank between the dots
d.itiRange = [1.5 3.0];             % s, stimulus offset to next cue, uniform
d.trialsPerBlock = 16;              % 4 stimuli x 2 cue sides x 2 stimulus sides
d.extraTargetProbability = 0.1;     % per trial: target at the cued side instead
d.tasks = {'orientation', 'motion'};
d.fields = {'upper', 'lower'};
d.identities = struct( ...
    'orientation', {{'T_000', 'T_090', 'T_180', 'T_270'}}, ...
    'motion', {{'motion_up', 'motion_right', 'motion_down', 'motion_left'}});
d.nBlocks = opts.nBlocks;
d.balanced = mod(d.nBlocks, 4) == 0;        % every task x field equally often
meanStim = mean([d.orientationDuration, 2 * d.dotDuration + d.dotGap]);
d.meanTrialSeconds = d.cueDuration + d.delay + meanStim + mean(d.itiRange);
d.blockSeconds = mean(d.itiRange) + d.trialsPerBlock * d.meanTrialSeconds;
d.totalSeconds = d.nBlocks * d.blockSeconds;    % without instruction screens
cfg.design = d;

% ---------------------------------------------------------------------
% Display geometry (KIT PROPixx, as in flipped_squares_config.m)
% ---------------------------------------------------------------------
cfg.viewingDistanceCm = 60;
cfg.screenWidthCm = 65;
cfg.windowSizePx = [1200 800];           % when fullScreen is false
cfg.expectedRefreshHz = 120;
cfg.refreshToleranceHz = 0.5;

% ---------------------------------------------------------------------
% Triggers, responses, eye tracker
% ---------------------------------------------------------------------
cfg.triggerPulseFrames = 1;
if opts.bigTriggerPatch
    cfg.triggerRectSizePx = 50;
else
    cfg.triggerRectSizePx = 1;
end
cfg.timingToleranceFrames = 1;
cfg.triggerToProjectorLagSeconds = 0.00836;   % logged, never applied

r = struct();
% RESPONSEPixx on the DataPixx digital inputs (lab mapping, as in
% button_press_lr): bits 0-4 right box, bits 5-9 left box.  The paper asks
% for a right-hand button press, so only the right box counts.
r.dinBits = 0:9;
r.dinBox = [repmat({'right'}, 1, 5), repmat({'left'}, 1, 5)];
r.dinButton = {'red', 'yellow', 'green', 'blue', 'white', ...
    'red', 'yellow', 'green', 'blue', 'white'};
r.buttonActiveHigh = true;
r.useDinDebounce = true;
r.keyboardKey = 'j';                     % stand-in without DataPixx
cfg.response = r;

e = struct();                            % EyeLink, as in MSWM/MEG_metacog.m
e.calibrationBackground = 'black';       % also the background of this task
e.calibrationType = 'HV9';
e.calibrationAreaProportion = [0.5 0.5];
e.validationAreaProportion = [0.5 0.5];
e.xdatRecordingStart = 110;
e.xdatRecordingEnd = 111;
cfg.eyelink = e;

f = struct();                            % heterochromatic flicker photometry
f.rateHz = 15;                           % red/green alternation cycles per second
f.discDiameterDeg = 2.0;
f.coarseStep = 5;
f.fineStep = 1;
cfg.flicker = f;

cfg.isProduction = opts.useDataPixx && opts.fullScreen && ...
    ~opts.skipSyncTests && ~opts.bigTriggerPatch && ~opts.practice && ...
    ~opts.autopilot && d.balanced;
if cfg.isProduction
    cfg.outputRootName = 'data';
else
    cfg.outputRootName = 'data_rehearsal';
end
end
