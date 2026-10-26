function cfg = houses_vs_faces_config(mode)
%HOUSES_VS_FACES_CONFIG Return settings for one supported run mode.
%
% production  Full MEG run. DataPixx required; full screen; 120 Hz checked.
% nohardware  Full run without DataPixx (for timing rehearsal).
% debug       Short windowed rehearsal; no DataPixx; PsychHID keyboard used.
% visual      Short auto-starting visual preview; no DataPixx or PsychHID.

if nargin < 1 || isempty(mode)
    mode = "production";
end
mode = lower(strtrim(string(mode)));
validModes = ["production", "nohardware", "debug", "visual"];
if ~isscalar(mode) || ~ismember(mode, validModes)
    error('HousesVsFaces:InvalidMode', ...
        'Mode must be production, nohardware, debug, or visual.');
end

cfg = struct();
cfg.codeVersion = 'houses_vs_faces_meg_v1.0';
cfg.mode = char(mode);
cfg.taskName = 'housesvsfaces';          % BIDS task label
cfg.taskLongName = 'Houses vs faces localizer';
% Faces and houses of the arabic_localizer, without the Arabic word and
% nonword trials.

% ---------------------------------------------------------------------
% Run parameters editable in the launcher (defaults shown at start-up).
% They are copied onto cfg below and again by main() after the operator's
% values pass houses_vs_faces_check_params().
% ---------------------------------------------------------------------
d = struct();
d.nPasses = 2;              % each pass shows every image once (40 images)
d.stimulusSeconds = 1.0;    % first ramp frame -> first fully blank frame
d.blankSeconds = 1.0;       % black screen + fixation cross
d.rampSeconds = 0.25;       % raised-cosine fade in and fade out
cfg.defaults = d;

% Limits checked by the launcher and again by the run.
s = struct();
s.minPasses = 1;
s.maxPasses = 8;
s.minStimulusSeconds = 0.3;
s.maxStimulusSeconds = 3.0;
s.minBlankSeconds = 0.3;
s.maxBlankSeconds = 5.0;
s.maxRampSeconds = 0.4;
s.minSoaSeconds = 1.0;      % at most one image onset per second
s.maxRunSeconds = 15 * 60;  % keep each run short; schedule breaks
cfg.safety = s;

% Experimental design: 40 unique items (20 faces, 20 houses), once in each
% of cfg.nPasses passes.
cfg.nPasses = d.nPasses;
cfg.maxConditionRun = 3;
cfg.itemsPerCondition = Inf;

% Visual timing and layout.  The SEEG source task requested a 60 Hz display,
% but the MEG VPixx/PROPixx project runs at 120 Hz.  Durations stay defined
% in seconds: at 120 Hz the 1 s stimulus and blank each occupy nominally 120
% refreshes, and the 2 s pre-run baseline occupies nominally 240 refreshes.
cfg.stimulusSeconds = d.stimulusSeconds;
cfg.blankSeconds = d.blankSeconds;
cfg.preRunBlankSeconds = 2.0;
cfg.endScreenSeconds = 2.0;
% Smooth start and end (same behaviour as the other MEG experiments):
% instruction and end texts fade in/out over textFadeSeconds instead of
% appearing abruptly, and warmupFrames trigger-free frames follow SPACE
% before the run-start trigger, so a bad first-flip timestamp on the
% stimulus PC never lands on a trigger frame.
cfg.textFadeSeconds = 1.0;
% Each image fades in and out with a raised-cosine luminance ramp of
% rampSeconds (30 frames at 120 Hz) instead of switching on and off in one
% frame: no abrupt luminance step for the photosensitive participant.  The
% trigger is on the FIRST ramp frame; the configured stimulusSeconds runs
% from that frame to the first fully blank frame (ramps included).  The
% fixation cross cross-fades the other way.  0 restores hard onsets.
cfg.rampSeconds = d.rampSeconds;
cfg.warmupFrames = 30;            % 0.25 s at 120 Hz
cfg.textureSizePx = 500;
cfg.nominalViewingDistanceCm = 60;
% Preserve the source SEEG protocol: discard PNG alpha channels and present
% the stored RGB image as an opaque square on the black background.
cfg.ignoreImageAlpha = true;
cfg.backgroundColor = [0 0 0];
cfg.textColor = [200 200 200];   % soft grey, not full white, on black
cfg.fixationColor = [180 180 180];
cfg.fixationCrossSizePx = 24;
cfg.fixationCrossThicknessPx = 4;
cfg.triggerPulseFrames = 1;
cfg.timingToleranceFrames = 1;

% Production must use the MEG project's measured 120 Hz refresh.  A trigger
% pulse is one measured refresh (nominally 8.33 ms), not the 16.67 ms frame
% duration of the SEEG setup.
cfg.fullScreen = true;
cfg.windowSizePx = [1200 800];
cfg.skipSyncTests = false;
cfg.expectedRefreshHz = 120;
cfg.refreshToleranceHz = 0.5;
cfg.requireExpectedRefresh = true;

% DataPixx is enabled only after the operator leaves the introduction page.
cfg.useDataPixx = true;
cfg.usePsychtoolboxScreen = true;
cfg.usePsychHIDKeyboardQueue = true;
cfg.autoStartDelaySeconds = NaN;
cfg.visualTriggerPreviewSeconds = NaN;
cfg.triggerRectSizePx = 1;
cfg.autosaveEveryTrials = 10;
% BIDS root below the experiment folder.  Rehearsal presets write to
% data_rehearsal/ so test runs never mix with participant data.
cfg.outputRootName = 'data';

switch mode
    case "nohardware"
        cfg.useDataPixx = false;
        cfg.requireExpectedRefresh = false;
        cfg.outputRootName = 'data_rehearsal';
    case "debug"
        cfg.useDataPixx = false;
        cfg.fullScreen = false;
        cfg.skipSyncTests = true;
        cfg.requireExpectedRefresh = false;
        cfg.itemsPerCondition = 4;   % 16 presentations
        cfg.triggerRectSizePx = 50;
        cfg.endScreenSeconds = 1.0;
        cfg.outputRootName = 'data_rehearsal';
    case "visual"
        % Local preview for computers without DataPixx or a working
        % Psychtoolbox MEX. It uses a standard MATLAB figure, auto-starts,
        % and can be interrupted by closing that preview window.
        cfg.useDataPixx = false;
        cfg.usePsychtoolboxScreen = false;
        cfg.usePsychHIDKeyboardQueue = false;
        cfg.autoStartDelaySeconds = 1.5;
        % A normal MATLAB figure cannot display a reliable 8.33 ms pulse.
        % Hold the enlarged patch long enough to inspect its placement/color.
        cfg.visualTriggerPreviewSeconds = 0.25;
        cfg.fullScreen = false;
        cfg.skipSyncTests = true;
        cfg.requireExpectedRefresh = false;
        cfg.itemsPerCondition = 4;   % 16 presentations
        cfg.triggerRectSizePx = 50;
        cfg.endScreenSeconds = 1.0;
        cfg.outputRootName = 'data_rehearsal';
end
end
