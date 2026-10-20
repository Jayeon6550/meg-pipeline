function cfg = two_tones_config(mode)
%TWO_TONES_CONFIG Settings for one supported run preset.
%
%   production  Full MEG run. DataPixx triggers; full screen; 120 Hz checked.
%   nohardware  Same run without DataPixx (full-screen rehearsal).
%   debug       Windowed rehearsal; no DataPixx; visible 50 px trigger patch.
%
% Sound is played through the stimulus PC's sound card with PsychPortAudio
% (default device, low-latency mode, 48 kHz stereo), the same route as the
% lab's other KIT auditory experiments (Visual_Imagery, oddball,
% auditory_vs_visual), to the participant's foam insert earphones.
%
% Parameters in cfg.defaults are editable in the launcher.  The SAFETY
% LIMITS in cfg.safety are not: the launcher and the run both refuse values
% outside them.  Change them here only with the responsible clinician's
% approval when testing a participant with epilepsy.

if nargin < 1 || isempty(mode)
    mode = 'production';
end
mode = lower(strtrim(char(mode)));
if ~ismember(mode, {'production', 'nohardware', 'debug'})
    error('TwoTones:InvalidMode', ...
        'Mode must be production, nohardware, or debug.');
end

cfg = struct();
cfg.codeVersion = 'two_tones_meg_v1.0';
cfg.mode = mode;
cfg.taskName = 'twotones';                 % BIDS task label
cfg.taskLongName = 'Two-tone passive auditory localizer';

% ---------------------------------------------------------------------
% Run parameters editable in the launcher.
% ---------------------------------------------------------------------
d = struct();
d.nTrials = 120;           % total tones (half low, half high)
d.lowFreqHz = 500;         % pure tone, condition tone_low
d.highFreqHz = 1000;       % pure tone, condition tone_high
d.toneSeconds = 0.1;       % tone duration including ramps
d.rampSeconds = 0.01;      % raised-cosine on/off ramp (no clicks)
d.levelDbfs = -2;          % peak level re digital full scale (0.79):
                           % same as the lab's other KIT tone tasks (0.8)
d.soaMinSeconds = 1.2;     % onset-to-onset interval, jittered uniformly
d.soaMaxSeconds = 1.6;     % between min and max (exact run length)
cfg.defaults = d;

% ---------------------------------------------------------------------
% Safety limits (hard limits, not launcher-editable).
%
% Loudness: dBFS is a DIGITAL level; the sound pressure at the ear depends
% on the PC volume, amplifier and earphones.  Calibrate the chain once
% (sound level meter / ear simulator) so the default is comfortable
% (about 60-70 dB SPL) and keep the Windows volume fixed.  The lab's KIT
% sound chain is set up for tones at ~0.8 of full scale (-2 dBFS), so the
% default matches that; -20 dBFS was inaudible through the earphone tubes.
% The cap stops a value above digital full scale (clipping).
% Sudden loud sounds can startle and, rarely, trigger reflex seizures, so
% every tone has on/off ramps and the level is capped.  The screen shows
% only a static fixation dot (no visual flashes at all).
% ---------------------------------------------------------------------
s = struct();
s.maxLevelDbfs = -1;
s.minLevelDbfs = -60;
s.minFreqHz = 250;
s.maxFreqHz = 4000;
s.minToneSeconds = 0.05;
s.maxToneSeconds = 1.0;
s.minRampSeconds = 0.005;      % >= 5 ms: no audible click
s.maxRampFraction = 0.25;      % each ramp <= 25 % of the tone
s.minSoaSeconds = 0.8;         % <= 1.25 tones per second
s.maxSoaSeconds = 5.0;
s.minSilenceSeconds = 0.5;     % silence between tones >= 0.5 s
s.minTrials = 2;
s.maxTrials = 1000;
s.maxRunSeconds = 15 * 60;
cfg.safety = s;

% ---------------------------------------------------------------------
% Fixed design / audio / display settings.
% ---------------------------------------------------------------------
cfg.preRunBaselineSeconds = 2.0;   % silent baseline before the first tone
cfg.endScreenSeconds = 2.0;
cfg.fadeOutSeconds = 2.0;
cfg.maxConditionRun = 3;
cfg.autosaveEveryTrials = 20;

cfg.audioSampleRate = 48000;
cfg.audioChannels = 2;             % same tone in both ears (diotic)
cfg.audioDevice = [];              % [] = default output device
cfg.audioLatencyClass = 1;         % low latency (as other lab tasks)
cfg.audioScheduleLeadSeconds = 0.10;   % Start() is called this early
% |PsychPortAudio start time - trigger frame| above this prints a warning.
% It is never fatal: the exact per-tone delay is logged in events.tsv
% (trigger_delay) and corrected when onsets are filled.  The stimulus PC
% shows a steady ~3 ms, so 5 ms only flags real outliers.
cfg.audioSyncToleranceSeconds = 0.005;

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
