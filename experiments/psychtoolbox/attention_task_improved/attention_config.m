function cfg = attention_config(opts)
%ATTENTION_CONFIG Settings for one run of the attention task.
%
%   cfg = attention_config()       production settings
%   cfg = attention_config(opts)   opts overrides the launcher options below
%
% Launcher options (cfg.opts):
%   useDataPixx       true  = DataPixx pixel-mode triggers on KIT 224-230
%   eyeTracker        'off' | 'on' | 'dummy' (EyeLink code path without a tracker)
%   fullScreen        false = 1200 x 800 window on the same screen
%   skipSyncTests     true  = Psychtoolbox sync tests skipped (testing only)
%   bigTriggerPatch   true  = 50 px visible trigger patch (testing only)
%   nTargetsPerBlock  []    = full 10-minute block (462 targets); even number
%   blocks            'both' (attend left, then right) | 'left' | 'right'
%   screenNumber      []    = highest-numbered screen
%
% The STIMULUS section reproduces experiments/psychtoolbox/attention/
% meg_attention_task.m exactly.  Do not edit it without renaming the task.

defaults = struct('useDataPixx', true, 'eyeTracker', 'off', ...
    'fullScreen', true, 'skipSyncTests', false, 'bigTriggerPatch', false, ...
    'nTargetsPerBlock', [], 'blocks', 'both', 'screenNumber', []);
if nargin < 1 || isempty(opts)
    opts = struct();
end
names = fieldnames(opts);
for k = 1:numel(names)
    if ~isfield(defaults, names{k})
        error('Attention:UnknownOption', 'Unknown option %s.', names{k});
    end
    defaults.(names{k}) = opts.(names{k});
end
opts = defaults;
opts.eyeTracker = lower(strtrim(char(opts.eyeTracker)));
opts.blocks = lower(strtrim(char(opts.blocks)));
if ~ismember(opts.eyeTracker, {'off', 'on', 'dummy'})
    error('Attention:InvalidOption', 'eyeTracker must be off, on or dummy.');
end
if ~ismember(opts.blocks, {'both', 'left', 'right'})
    error('Attention:InvalidOption', 'blocks must be both, left or right.');
end

cfg = struct();
cfg.codeVersion = 'attention_task_improved_v1.0';
cfg.taskName = 'attention';                 % BIDS task label
cfg.taskLongName = 'Sustained visuospatial attention task (KIT MEG)';
cfg.opts = opts;

% ---------------------------------------------------------------------
% STIMULUS (identical to meg_attention_task.m, September 2024)
% ---------------------------------------------------------------------
s = struct();
s.backgroundRgb = [255/2 255/2 255/2];      % grey window
s.textSize = 25;
s.fixationColor = [255 255 255];            % white cross
s.fixationSizePx = 12;                      % half-length of each arm
s.fixationWidthPx = 5;
s.targetColorRgba = [0 0 0 0.06 * 255];     % black disc, 6 % opacity
s.targetSizePx = 30;
s.targetEccentricityFraction = 0.5;         % of half the screen width
s.cueSizePx = 35;
s.cueFiles = {'arrowLeft.png', 'arrowRight.png'};
s.welcomeText = 'Welcome to our experiment! \n Press the spacebar to begin.';
s.endBlockText = 'End of block %s \n Press the spacebar to proceed to the next block. \n\n';
s.endSessionText = 'This is the end of the experiment. \n Thank you for participating! Please wait for the experimenter.';
cfg.stimulus = s;

d = struct();
d.initialCenterFixation = 1.5;   % s, fixation before the cue
d.cueDuration = 0.5;             % s
d.delay = 1.0;                   % s, cue offset to first target
d.targetDuration = 0.1;          % s
d.delayInBetween = 1.2;          % s, target offset to next target onset
d.blockDuration = 10 * 60;       % s
n = floor(d.blockDuration / (d.targetDuration + d.delayInBetween));
if mod(n, 2) ~= 0
    n = n + 1;
end
d.fullTargetsPerBlock = n;       % 462, half left and half right
if isempty(opts.nTargetsPerBlock)
    d.nTargetsPerBlock = n;
else
    d.nTargetsPerBlock = opts.nTargetsPerBlock;
    if ~(isnumeric(d.nTargetsPerBlock) && isscalar(d.nTargetsPerBlock) && ...
            d.nTargetsPerBlock >= 2 && mod(d.nTargetsPerBlock, 2) == 0 && ...
            d.nTargetsPerBlock <= n)
        error('Attention:InvalidOption', ...
            'nTargetsPerBlock must be an even number from 2 to %d.', n);
    end
end
switch opts.blocks
    case 'both',  d.blockOrder = [1 2];   % 1 = attend left, 2 = attend right
    case 'left',  d.blockOrder = 1;
    case 'right', d.blockOrder = 2;
end
d.blockSeconds = d.initialCenterFixation + d.cueDuration + d.delay + ...
    d.nTargetsPerBlock * (d.targetDuration + d.delayInBetween);
d.totalSeconds = numel(d.blockOrder) * d.blockSeconds;
cfg.design = d;

% ---------------------------------------------------------------------
% Display, triggers, eye tracker
% ---------------------------------------------------------------------
cfg.windowSizePx = [1200 800];           % when fullScreen is false
cfg.expectedRefreshHz = 120;             % PROPixx
cfg.refreshToleranceHz = 0.5;
cfg.triggerPulseFrames = 1;
if opts.bigTriggerPatch
    cfg.triggerRectSizePx = 50;
else
    cfg.triggerRectSizePx = 1;
end
cfg.timingToleranceFrames = 1;
% Measured KIT trigger -> PROPixx light delay (docs: Display and trigger
% timing).  Logged for preprocessing; NOT applied to any logged time.
cfg.triggerToProjectorLagSeconds = 0.00836;
cfg.progressEveryTrials = 50;

% EyeLink set-up copied from MSWM/MEG_metacog.m (initEyeTracker_costomCalTargets).
e = struct();
e.calibrationBackground = 'black';       % MSWM value; 'task' = task grey
e.calibrationType = 'HV9';
e.calibrationAreaProportion = [0.5 0.5];
e.validationAreaProportion = [0.5 0.5];
e.xdatRecordingStart = 110;
e.xdatRecordingEnd = 111;
cfg.eyelink = e;

% A run is PRODUCTION only with every test option off.  Anything else is
% saved under data_rehearsal/ so that it cannot be mistaken for real data.
cfg.isProduction = opts.useDataPixx && opts.fullScreen && ...
    ~opts.skipSyncTests && ~opts.bigTriggerPatch && ...
    d.nTargetsPerBlock == d.fullTargetsPerBlock;
if cfg.isProduction
    cfg.outputRootName = 'data';
else
    cfg.outputRootName = 'data_rehearsal';
end
end
