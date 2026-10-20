function main(varargin)
%MAIN Two-tone passive auditory localizer for the KIT MEG system.
%
%   main                 % launcher (production preset selected)
%   main('validate')     % headless self-test, no Psychtoolbox needed
%   spec = struct('subject', 'P01', 'session', '01', 'mode', 'debug');
%   spec.params = struct('nTrials', 10);
%   main(spec)           % scripted; safety limits still enforced
%
% The participant fixates a static red dot on a grey screen and listens
% passively to a low and a high pure tone (insert earphones).  Each tone is
% scheduled with PsychPortAudio to start exactly on the video frame that
% carries its DataPixx pixel-mode trigger (KIT 224 low / 225 high); the
% end of each tone is marked on KIT 226, the run start on 228 and the end
% of a completed run on 229.
%
% Operator keys: SPACE starts; ESC or Q stops at once (sound stopped,
% partial data saved).

if nargin >= 1 && ischar(varargin{1}) && strcmpi(varargin{1}, 'validate')
    self_test();
    return
end
if nargin == 0 || isempty(varargin{1})
    spec = launchSetupWindow();
    if isempty(spec)
        fprintf('Two-tone localizer cancelled before start-up.\n');
        return
    end
else
    spec = varargin{1};
    if ~isstruct(spec)
        error('TwoTones:InvalidSpec', ...
            'Pass a struct with fields subject, session, run, mode, params.');
    end
end
runExperiment(spec);
end

%% =======================================================================
%  Run
%  =======================================================================
function runExperiment(spec)
cfg = two_tones_config(getOr(spec, 'mode', 'production'));
params = cfg.defaults;
if isfield(spec, 'params') && isstruct(spec.params)
    names = fieldnames(spec.params);
    for k = 1:numel(names)
        if ~isfield(params, names{k})
            error('TwoTones:UnknownParameter', 'Unknown parameter %s.', names{k});
        end
        params.(names{k}) = spec.params.(names{k});
    end
end
[paramsOk, problems, derived] = two_tones_check_params(params, cfg);
if ~paramsOk
    error('TwoTones:ParametersRefused', 'Run refused:\n  - %s', ...
        strjoin(problems, sprintf('\n  - ')));
end

triggerMap = two_tones_trigger_map();
projectRoot = fileparts(mfilename('fullpath'));
bidsRoot = fullfile(projectRoot, cfg.outputRootName);
if ~isfield(spec, 'subject')
    error('TwoTones:MissingSubject', 'spec.subject is required.');
end
subject = two_tones_bids_label(spec.subject, 'sub');
session = two_tones_bids_label(getOr(spec, 'session', '01'), 'ses');
runNumber = getOr(spec, 'run', []);
if isempty(runNumber)
    runNumber = two_tones_next_run(bidsRoot, subject, session, cfg);
end
paths = two_tones_bids_paths(bidsRoot, subject, session, runNumber, cfg, true);
if runOutputExists(paths)
    error('TwoTones:RunExists', ['Output for %s already exists. Choose ' ...
        'run %d instead.'], paths.base, ...
        two_tones_next_run(bidsRoot, subject, session, cfg));
end
reserveConsoleLog(paths.consoleLog);

bgColor = cfg.backgroundGrey * [1 1 1];
[sounds, soundInfo] = two_tones_make_sounds(params, cfg);

runInfo = struct();
runInfo.subject = subject;
runInfo.session = session;
runInfo.run = runNumber;
runInfo.mode = cfg.mode;
runInfo.code_version = cfg.codeVersion;
runInfo.bids_root = bidsRoot;
runInfo.base_name = paths.base;
runInfo.created_at = datestr(now, 'yyyy-mm-ddTHH:MM:SS');
runInfo.operating_system = computer();
runInfo.matlab_version = version();
runInfo.psychtoolbox_version = 'n/a';
runInfo.run_start_drawn = false;
runInfo.run_start_emitted = false;
runInfo.run_start_vbl = NaN;
runInfo.run_start_pulse_duration = NaN;
runInfo.run_start_pulse_ok = false;
runInfo.run_end_drawn = false;
runInfo.run_end_emitted = false;
runInfo.run_end_vbl = NaN;
runInfo.run_end_pulse_duration = NaN;
runInfo.run_end_pulse_ok = false;
runInfo.actual_total_seconds = NaN;
runInfo.n_timestamp_anomalies = 0;   % impossible flip timestamps (logged, not fatal)

schedule = two_tones_init_results(emptySchedule(), cfg);
displayInfo = struct();
audioInfo = struct();
hardwareInfo = initialHardwareInfo(cfg);
rngStateBeforeSchedule = [];
rngStateAfterSchedule = [];
currentTrial = 0;
errorReport = '';
window = [];
pahandle = [];
keyboardCleanupRequired = false;

try
    diary(paths.consoleLog);
    consoleLogGuard = onCleanup(@() diary('off')); %#ok<NASGU>
    fprintf('\n%s\n', cfg.taskLongName);
    fprintf('  Started: %s\n', datestr(now, 'yyyy-mm-dd HH:MM:SS'));
    fprintf('  Run:     %s\n', paths.base);
    fprintf('  Mode:    %s (DataPixx %d)\n', cfg.mode, cfg.useDataPixx);
    fprintf('  Tones:   %d x (%g Hz / %g Hz), %.3f s, %g dBFS\n', ...
        params.nTrials, params.lowFreqHz, params.highFreqHz, ...
        params.toneSeconds, params.levelDbfs);
    fprintf('  SOA:     %.2f-%.2f s; planned run length %s\n\n', ...
        params.soaMinSeconds, params.soaMaxSeconds, ...
        two_tones_format_duration(derived.totalSeconds));

    rng('shuffle');
    rngStateBeforeSchedule = rng;
    schedule = two_tones_build_schedule(params, cfg, triggerMap);
    rngStateAfterSchedule = rng;
    schedule = two_tones_init_results(schedule, cfg);
    stimNames = saveStimulusSounds(paths, sounds, soundInfo, params);
    schedule.stim_file = stimNames(schedule.condition_index);
    two_tones_write_outputs(paths, 'initialized', collectState());

    % ---- Psychtoolbox, audio, DataPixx -----------------------------------
    if ~isempty(which('PsychStartup'))
        PsychStartup();
    end
    assertPsychtoolboxAvailable(cfg);
    try
        runInfo.psychtoolbox_version = PsychtoolboxVersion;
    catch
    end
    PsychDefaultSetup(1);
    keyboardCleanupRequired = true;
    configureKeyboard();
    ListenChar(-1);
    [pahandle, buffers, audioInfo] = openAudio(cfg, sounds);
    if cfg.useDataPixx
        hardwareInfo = initializeDataPixx(hardwareInfo);
    end
    [window, windowRect, displayInfo] = openExperimentWindow(cfg, bgColor);
    ifi = displayInfo.ifi;
    HideCursor(displayInfo.screen_number);
    [cx, cy] = RectCenter(windowRect);
    try
        SetMouse(round(cx), round(cy), window);
    catch
    end
    pxPerCm = displayInfo.screen_width_px / cfg.screenWidthCm;
    fixPx = max(cfg.fixationMinDiameterPx, round(2 * cfg.viewingDistanceCm * ...
        tand(cfg.fixationDiameterDeg / 2) * pxPerCm));
    fixRect = CenterRectOnPointd([0 0 fixPx fixPx], cx, cy);
    trigRect = [0 0 cfg.triggerRectSizePx cfg.triggerRectSizePx];
    displayInfo.fixation_rect = fixRect;
    displayInfo.trigger_rect = trigRect;
    toneFrames = round(params.toneSeconds / ifi);
    displayInfo.tone_frames = toneFrames;
    two_tones_write_outputs(paths, 'initialized', collectState());

    showStartScreen(window, cfg, params, derived, bgColor, trigRect, ...
        triggerMap.offRgb, fixRect);
    waitForOperatorStartOrAbort();
    if cfg.useDataPixx
        Datapixx('EnablePixelMode');
        Datapixx('RegWrRd');
        hardwareInfo.pixel_mode_enabled = true;
        hardwareInfo.pixel_mode_was_enabled = true;
        fprintf('DataPixx pixel mode enabled.\n');
        WaitSecs(0.1);
    end

    % ---- Warm-up flips (no trigger) ---------------------------------------
    % The first flips after the start screen can return a bad timestamp on
    % the stimulus PC (PTB "beamposition timestamping computed an impossible
    % stimulus onset"). Absorb that on frames that carry no trigger.
    for warm = 1:cfg.warmupFrames
        drawFrame(window, bgColor, fixRect, cfg.fixationColor, trigRect, ...
            triggerMap.offRgb);
        flipAt(window, 0, ifi);
    end

    % ---- Run start (KIT 228) ---------------------------------------------
    drawFrame(window, bgColor, fixRect, cfg.fixationColor, trigRect, ...
        triggerMap.runStart.rgb);
    t0 = flipAt(window, 0, ifi);
    runInfo.run_start_vbl = t0;
    runInfo.run_start_drawn = true;
    runInfo.run_start_emitted = hardwareInfo.pixel_mode_enabled;
    drawFrame(window, bgColor, fixRect, cfg.fixationColor, trigRect, ...
        triggerMap.offRgb);
    runInfo.run_start_pulse_duration = flipAt(window, t0 + ifi, ifi) - t0;
    runInfo.run_start_pulse_ok = checkPulse('run-start pulse', 0, ...
        runInfo.run_start_pulse_duration, ifi);

    % Onsets on the video-frame grid (the sound is scheduled for a frame).
    relFrames = round(schedule.planned_onset_from_run_start / ifi);
    schedule.planned_onset_vbl = t0 + relFrames * ifi;
    endFrames = round((schedule.planned_onset_from_run_start(end) + ...
        schedule.soa_seconds(end)) / ifi);
    plannedFrameRel = [relFrames; endFrames];
    nTrials = numel(schedule.presentation_index);

    for trial = 1:nTrials
        currentTrial = trial;
        schedule.status{trial} = 'running';
        nominalOnset = schedule.planned_onset_vbl(trial);
        trigRgb = [schedule.trigger_rgb_r(trial), ...
            schedule.trigger_rgb_g(trial), schedule.trigger_rgb_b(trial)];
        nMissed = 0;

        % Anchor the onset to a REAL flip about audioScheduleLeadSeconds
        % before it, so an error in the measured ifi cannot accumulate
        % over the run: the sound is scheduled a few frames ahead of a
        % frame that has just been displayed.
        waitUntilWithAbort(nominalOnset - cfg.audioScheduleLeadSeconds - 2 * ifi);
        drawFrame(window, bgColor, fixRect, cfg.fixationColor, trigRect, ...
            triggerMap.offRgb);
        [anchorVbl, missed] = flipAt(window, 0, ifi);
        nMissed = nMissed + double(missed > 0);
        plannedOnset = anchorVbl + max(3, round((nominalOnset - anchorVbl) / ifi)) * ifi;
        schedule.planned_onset_vbl(trial) = plannedOnset;

        % Schedule the sound for the exact time of the trigger frame.
        PsychPortAudio('FillBuffer', pahandle, ...
            buffers(schedule.condition_index(trial)));
        PsychPortAudio('Start', pahandle, 1, plannedOnset, 0);
        schedule.audio_scheduled_start(trial) = plannedOnset;
        waitUntilWithAbort(plannedOnset - 3 * ifi);

        drawFrame(window, bgColor, fixRect, cfg.fixationColor, trigRect, trigRgb);
        [onsetVbl, missed] = flipAt(window, plannedOnset, ifi);
        nMissed = nMissed + double(missed > 0);
        schedule.presented(trial) = true;
        schedule.trigger_emitted(trial) = hardwareInfo.pixel_mode_enabled;
        schedule.actual_onset_vbl(trial) = onsetVbl;
        schedule.actual_onset_from_run_start(trial) = onsetVbl - t0;
        schedule.onset_error_ms(trial) = 1000 * (onsetVbl - plannedOnset);
        drawFrame(window, bgColor, fixRect, cfg.fixationColor, trigRect, ...
            triggerMap.offRgb);
        [offVbl, missed] = flipAt(window, onsetVbl + ifi, ifi);
        nMissed = nMissed + double(missed > 0);
        schedule.trigger_off_vbl(trial) = offVbl;
        schedule.actual_trigger_pulse_duration(trial) = offVbl - onsetVbl;
        schedule.trigger_pulse_timing_ok(trial) = checkPulse( ...
            'onset trigger pulse', trial, offVbl - onsetVbl, ifi);
        if trial > 1
            checkSoa(trial - 1, onsetVbl, true);
        end

        % Offset trigger (KIT 226) on the frame nearest the sound end.
        offsetTarget = onsetVbl + toneFrames * ifi;
        waitUntilWithAbort(offsetTarget - 3 * ifi);
        drawFrame(window, bgColor, fixRect, cfg.fixationColor, trigRect, ...
            triggerMap.offset.rgb);
        [offTrigVbl, missed] = flipAt(window, offsetTarget, ifi);
        nMissed = nMissed + double(missed > 0);
        drawFrame(window, bgColor, fixRect, cfg.fixationColor, trigRect, ...
            triggerMap.offRgb);
        [offTrigOffVbl, missed] = flipAt(window, offTrigVbl + ifi, ifi);
        nMissed = nMissed + double(missed > 0);
        schedule.offset_trigger_vbl(trial) = offTrigVbl;
        schedule.offset_trigger_off_vbl(trial) = offTrigOffVbl;
        schedule.offset_trigger_emitted(trial) = hardwareInfo.pixel_mode_enabled;
        schedule.offset_trigger_delay(trial) = offTrigVbl - ...
            (onsetVbl + params.toneSeconds);
        schedule.actual_offset_trigger_pulse_duration(trial) = ...
            offTrigOffVbl - offTrigVbl;
        schedule.offset_trigger_pulse_timing_ok(trial) = checkPulse( ...
            'offset trigger pulse', trial, offTrigOffVbl - offTrigVbl, ifi);

        % Sound finished: read PsychPortAudio's own timing.
        waitUntilWithAbort(onsetVbl + params.toneSeconds + 0.02);
        [audioStart, ~, xruns, estStop] = PsychPortAudio('Stop', pahandle, 1);
        schedule.audio_start_time(trial) = audioStart;
        % Events are the sound itself: trigger_delay = pulse - sound time,
        % using PsychPortAudio's reported start (sample-exact duration).
        schedule.onset_trigger_delay(trial) = onsetVbl - audioStart;
        schedule.offset_trigger_delay(trial) = offTrigVbl - ...
            (audioStart + soundInfo.durationSeconds);
        schedule.audio_xruns(trial) = xruns;
        schedule.audio_est_stop_time(trial) = estStop;
        schedule.audio_start_minus_trigger_ms(trial) = 1000 * (audioStart - onsetVbl);
        schedule.audio_sync_ok(trial) = abs(audioStart - onsetVbl) <= ...
            cfg.audioSyncToleranceSeconds && xruns == 0;
        schedule.n_missed_flips(trial) = nMissed;
        schedule.status{trial} = 'completed';
        warnTiming(schedule.audio_sync_ok(trial), ...
            'audio start vs trigger', trial, audioStart - onsetVbl, 0, ...
            cfg.audioSyncToleranceSeconds);

        % Progress for the operator (printed in the silence after the tone).
        fprintf('  Tone %d/%d done, %d left, about %s to go\n', trial, ...
            nTrials, nTrials - trial, two_tones_format_duration( ...
            max(0, round(t0 + derived.totalSeconds - GetSecs()))));

        if mod(trial, cfg.autosaveEveryTrials) == 0 && trial < nTrials && ...
                schedule.planned_onset_vbl(trial + 1) - GetSecs() > ...
                cfg.audioScheduleLeadSeconds + 0.4
            two_tones_write_outputs(paths, 'running', collectState());
        end
    end

    % ---- Run end (KIT 229) after the last SOA ----------------------------
    runEndTarget = t0 + plannedFrameRel(end) * ifi;
    waitUntilWithAbort(runEndTarget - 3 * ifi);
    drawFrame(window, bgColor, fixRect, cfg.fixationColor, trigRect, ...
        triggerMap.runEnd.rgb);
    runInfo.run_end_vbl = flipAt(window, runEndTarget, ifi);
    runInfo.run_end_drawn = true;
    runInfo.run_end_emitted = hardwareInfo.pixel_mode_enabled;
    drawFrame(window, bgColor, fixRect, cfg.fixationColor, trigRect, ...
        triggerMap.offRgb);
    runInfo.run_end_pulse_duration = flipAt(window, runInfo.run_end_vbl + ...
        ifi, ifi) - runInfo.run_end_vbl;
    runInfo.run_end_pulse_ok = withinFrames(runInfo.run_end_pulse_duration, ...
        ifi, ifi, 0.5);
    checkSoa(nTrials, runInfo.run_end_vbl, false);   % logged, not enforced
    runInfo.actual_total_seconds = runInfo.run_end_vbl - t0;

    if cfg.useDataPixx
        Datapixx('DisablePixelMode');
        Datapixx('RegWr');
        hardwareInfo.pixel_mode_enabled = false;
        fprintf('DataPixx pixel mode disabled.\n');
    end
    two_tones_write_outputs(paths, 'completed', collectState());

    nBad = sum(~schedule.soa_timing_ok) + sum(~schedule.trigger_pulse_timing_ok) ...
        + sum(~schedule.offset_trigger_pulse_timing_ok) + ...
        sum(~schedule.audio_sync_ok) + double(~runInfo.run_start_pulse_ok) + ...
        double(~runInfo.run_end_pulse_ok);
    showEndScreen(window, cfg, bgColor, trigRect, triggerMap.offRgb, nBad, ...
        schedule);
    WaitSecs(cfg.endScreenSeconds);
    fadeToBlack(window, cfg, bgColor);
    cleanupExperiment(window, pahandle, displayInfo, cfg, keyboardCleanupRequired);

    fprintf('\nTwo-tone localizer finished: %s\n', paths.base);
    fprintf('  Tones: %d (low %d, high %d)\n', nTrials, ...
        sum(schedule.condition_index == 1), sum(schedule.condition_index == 2));
    fprintf('  Run length: %.3f s (planned %.3f s)\n', ...
        runInfo.actual_total_seconds, derived.totalSeconds);
    fprintf('  Audio start - trigger: median %.3f ms, max |.| %.3f ms\n', ...
        median(schedule.audio_start_minus_trigger_ms), ...
        max(abs(schedule.audio_start_minus_trigger_ms)));
    fprintf('  Timing checks outside tolerance: %d\n', nBad);
    fprintf('  Timestamp anomalies (logged, not fatal): %d\n', ...
        runInfo.n_timestamp_anomalies);
    fprintf('  Events: %s\n  Beh:    %s\n\n', paths.events, paths.beh);
    diary('off');
catch ME
    hardwareInfo = emergencyQuiesce(window, cfg, hardwareInfo, bgColor);
    % Let a tone that is already playing (or scheduled) finish with its
    % ramp instead of cutting it off with a click (at most ~1 s).
    stopAudio(pahandle, true);
    fadeToBlack(window, cfg, bgColor);
    try
        errorReport = getReport(ME, 'extended', 'hyperlinks', 'off');
    catch
        errorReport = sprintf('%s: %s', ME.identifier, ME.message);
    end
    if strcmp(ME.identifier, 'TwoTones:UserAbort')
        status = 'aborted';
    else
        status = 'crashed';
    end
    try
        two_tones_write_outputs(paths, status, collectState());
        saved = true;
    catch saveError
        saved = false;
        fprintf(2, 'Could not write %s outputs: %s\n', status, saveError.message);
    end
    cleanupExperiment(window, pahandle, displayInfo, cfg, keyboardCleanupRequired);
    if strcmp(status, 'aborted')
        if saved
            fprintf(['\nRun aborted by the operator after %d of %d tones. ' ...
                'Partial data saved:\n  %s\n\n'], sum(schedule.presented), ...
                numel(schedule.presented), paths.events);
        else
            fprintf(2, '\nRun aborted; partial data could not be saved.\n');
        end
        diary('off');
        return
    end
    fprintf(2, '\nTwo-tone localizer crashed:\n%s\n', errorReport);
    diary('off');
    rethrow(ME)
end

    function pulseOkOut = checkPulse(pulseName, pulseRef, pulseDuration, pulseExpected)
        % A pulse can't really measure half a frame shorter than drawn: that
        % value is a broken flip timestamp (e.g. a beamposition glitch on the
        % stimulus PC), not a broken pulse. It is counted separately in
        % runInfo.n_timestamp_anomalies. Nothing here stops the run.
        if ~(isfinite(pulseDuration) && pulseDuration > pulseExpected - 0.5 * ifi)
            runInfo.n_timestamp_anomalies = runInfo.n_timestamp_anomalies + 1;
            fprintf(2, ['WARNING: %s %d: flip timestamps give %.6f s for a ' ...
                '%.6f s pulse (impossible; timestamp anomaly, logged). ' ...
                'Run continues.\n'], pulseName, pulseRef, pulseDuration, ...
                pulseExpected);
            pulseOkOut = false;
            return;
        end
        pulseOkOut = pulseDuration < pulseExpected + 0.5 * ifi;
        warnTiming(pulseOkOut, pulseName, pulseRef, pulseDuration, ...
            pulseExpected, 0.5 * ifi);
    end

    function checkSoa(k, nextVbl, enforce)
        schedule.actual_soa(k) = nextVbl - schedule.actual_onset_vbl(k);
        expected = (plannedFrameRel(k + 1) - plannedFrameRel(k)) * ifi;
        schedule.soa_timing_ok(k) = withinFrames(schedule.actual_soa(k), ...
            expected, ifi, cfg.timingToleranceFrames);
        if enforce
            warnTiming(schedule.soa_timing_ok(k), 'SOA', k, ...
                schedule.actual_soa(k), expected, cfg.timingToleranceFrames * ifi);
        end
    end

    function state = collectState()
        state = struct();
        state.cfg = cfg;
        state.params = params;
        state.derived = derived;
        state.runInfo = runInfo;
        state.displayInfo = displayInfo;
        state.audioInfo = audioInfo;
        state.hardwareInfo = hardwareInfo;
        state.triggerMap = triggerMap;
        state.soundInfo = soundInfo;
        state.schedule = schedule;
        state.rngStateBeforeSchedule = rngStateBeforeSchedule;
        state.rngStateAfterSchedule = rngStateAfterSchedule;
        state.currentTrial = currentTrial;
        state.errorReport = errorReport;
    end
end

%% =======================================================================
%  Audio
%  =======================================================================
function [pahandle, buffers, audioInfo] = openAudio(cfg, sounds)
% Same device route as the lab's other KIT auditory tasks: default output,
% low-latency class, 48 kHz stereo.
InitializePsychSound(1);
pahandle = PsychPortAudio('Open', cfg.audioDevice, 1, cfg.audioLatencyClass, ...
    cfg.audioSampleRate, cfg.audioChannels);
buffers = zeros(1, numel(sounds));
for k = 1:numel(sounds)
    buffers(k) = PsychPortAudio('CreateBuffer', pahandle, sounds{k});
end
% Warm-up: play a short silence so the first real tone is not delayed.
PsychPortAudio('FillBuffer', pahandle, zeros(cfg.audioChannels, 480));
PsychPortAudio('Start', pahandle, 1, 0, 1);
PsychPortAudio('Stop', pahandle, 1);
status = PsychPortAudio('GetStatus', pahandle);
audioInfo = struct();
audioInfo.sample_rate = status.SampleRate;
audioInfo.predicted_latency_s = status.PredictedLatency;
audioInfo.latency_class = cfg.audioLatencyClass;
audioInfo.channels = cfg.audioChannels;
try
    devices = PsychPortAudio('GetDevices');
    match = [devices.DeviceIndex] == status.OutDeviceIndex;
    if any(match)
        audioInfo.device_name = devices(find(match, 1)).DeviceName;
        audioInfo.host_api = devices(find(match, 1)).HostAudioAPIName;
    end
catch
end
if abs(status.SampleRate - cfg.audioSampleRate) > 0.5
    error('TwoTones:SampleRate', ...
        'Audio device runs at %.1f Hz, expected %.1f Hz.', ...
        status.SampleRate, cfg.audioSampleRate);
end
fprintf('Audio output: %s (%s), %.0f Hz, predicted latency %.2f ms.\n', ...
    getOr(audioInfo, 'device_name', 'default device'), ...
    getOr(audioInfo, 'host_api', 'unknown API'), audioInfo.sample_rate, ...
    1000 * audioInfo.predicted_latency_s);
end

function stopAudio(pahandle, waitForEnd)
if nargin < 2
    waitForEnd = false;
end
if ~isempty(pahandle)
    try
        PsychPortAudio('Stop', pahandle, double(waitForEnd));
    catch
    end
end
end

function names = saveStimulusSounds(paths, sounds, info, params)
names = cell(2, 1);
labels = {'low', 'high'};
for k = 1:2
    % Readable (rounded) values plus a hash of the exact samples, so two
    % different sounds can never share a file name.
    fileName = sprintf('tone-%s_freq-%dHz_dur-%dms_level-m%02ddBFS_h-%s.wav', ...
        labels{k}, round(info.frequenciesHz(k)), round(1000 * params.toneSeconds), ...
        round(-params.levelDbfs), contentHash(sounds{k}));
    fullPath = fullfile(paths.stimDir, fileName);
    if exist(fullPath, 'file') ~= 2
        audiowrite(fullPath, sounds{k}', info.sampleRate, 'BitsPerSample', 24);
    end
    names{k} = [paths.stimRelDir '/' fileName];
end
end

%% =======================================================================
%  Drawing, flipping, timing
%  =======================================================================
function drawFrame(window, bgColor, fixRect, fixColor, trigRect, trigRgb)
Screen('FillRect', window, bgColor);
Screen('FillOval', window, fixColor, fixRect);
Screen('FillRect', window, trigRgb, trigRect);
Screen('DrawingFinished', window);
end

function [vbl, missed] = flipAt(window, target, ifi)
if target > 0
    when = target - 0.5 * ifi;
else
    when = 0;
end
[vbl, ~, ~, missed] = Screen('Flip', window, when);
end

function waitUntilWithAbort(targetTime)
while GetSecs() < targetTime
    checkForAbort();
    WaitSecs(min(0.01, max(0, targetTime - GetSecs())));
end
checkForAbort();
end

function checkForAbort()
[pressed, firstPress] = KbQueueCheck();
if pressed && (firstPress(KbName('ESCAPE')) > 0 || firstPress(KbName('q')) > 0)
    error('TwoTones:UserAbort', 'Operator pressed ESC or Q.');
end
end

function okay = withinFrames(measured, expected, ifi, toleranceFrames)
okay = isfinite(measured) && abs(measured - expected) <= toleranceFrames * ifi + 1e-9;
end

function warnTiming(okay, name, trial, measured, expected, tolerance)
% Timing is measured and logged (the *_ok columns, beh.json), never enforced:
% a run is never stopped for timing. Out-of-tolerance intervals are printed
% so the operator sees them.
if ~okay
    fprintf(2, ['WARNING: timing outside tolerance (logged, run continues): ' ...
        'Tone %d %s: %.6f s; expected %.6f s (+/- %.6f s).\n'], trial, name, measured, expected, tolerance);
end
end

function showStartScreen(window, cfg, params, derived, bgColor, trigRect, ...
        offRgb, fixRect)
Screen('FillRect', window, bgColor);
Screen('TextFont', window, 'Arial');
Screen('TextSize', window, cfg.textSize);
message = sprintf([ ...
    'Please keep your eyes on the red dot and listen.\n' ...
    'You will hear short tones. No response is needed.\n\n\n' ...
    'Operator: confirm KIT recording is running and the participant is ready.\n' ...
    '%d tones, about %s.  SPACE = start,  ESC / Q = stop at any time.'], ...
    params.nTrials, two_tones_format_duration(derived.totalSeconds));
[~, cy] = RectCenter(Screen('Rect', window));
DrawFormattedText(window, message, 'center', cy - 4 * cfg.textSize, ...
    cfg.textColor, 90, [], [], 1.4);
Screen('FillOval', window, cfg.fixationColor, fixRect);
Screen('FillRect', window, offRgb, trigRect);
Screen('Flip', window);
end

function waitForOperatorStartOrAbort()
KbQueueFlush();
while true
    [pressed, firstPress] = KbQueueCheck();
    if pressed
        if firstPress(KbName('ESCAPE')) > 0 || firstPress(KbName('q')) > 0
            error('TwoTones:UserAbort', 'Operator pressed ESC or Q.');
        end
        if firstPress(KbName('space')) > 0
            KbReleaseWait();
            KbQueueFlush();
            return
        end
    end
    WaitSecs(0.01);
end
end

function showEndScreen(window, cfg, bgColor, trigRect, offRgb, nBad, schedule)
Screen('FillRect', window, bgColor);
Screen('TextFont', window, 'Arial');
Screen('TextSize', window, cfg.textSize);
message = sprintf(['Finished. Thank you!\n\n\n' ...
    'Timing checks outside tolerance: %d\n' ...
    'Audio start - trigger: max %.3f ms'], nBad, ...
    max(abs(schedule.audio_start_minus_trigger_ms)));
DrawFormattedText(window, message, 'center', 'center', cfg.textColor, 80, ...
    [], [], 1.4);
Screen('FillRect', window, offRgb, trigRect);
Screen('Flip', window);
end

%% =======================================================================
%  Psychtoolbox / DataPixx setup and cleanup
%  =======================================================================
function assertPsychtoolboxAvailable(cfg)
required = {'Screen', 'PsychDefaultSetup', 'GetSecs', 'WaitSecs', ...
    'KbQueueCreate', 'KbQueueCheck', 'DrawFormattedText', 'PsychPortAudio', ...
    'InitializePsychSound'};
for k = 1:numel(required)
    if isempty(which(required{k}))
        error('TwoTones:MissingPsychtoolbox', ...
            'Psychtoolbox function %s is not on the MATLAB path.', required{k});
    end
end
if cfg.useDataPixx && isempty(which('Datapixx'))
    error('TwoTones:MissingDataPixx', 'Production requires Datapixx.');
end
end

function configureKeyboard()
KbName('UnifyKeyNames');
allowed = unique([KbName('space'), KbName('ESCAPE'), KbName('q')]);
RestrictKeysForKbCheck(allowed);
try
    KbQueueRelease();
catch
end
keyList = zeros(1, 256);
keyList(allowed) = 1;
KbQueueCreate([], keyList);
KbQueueStart();
KbQueueFlush();
end

function hardwareInfo = initialHardwareInfo(cfg)
hardwareInfo = struct('requested', logical(cfg.useDataPixx), 'opened', false, ...
    'pixel_mode_enabled', false, 'pixel_mode_was_enabled', false, ...
    'dlp_sequence_program', NaN, 'trigger_mode', 'single_channel_pixel_mode', ...
    'emergency_quiesce_attempted', false, 'emergency_quiesce_succeeded', false);
end

function hardwareInfo = initializeDataPixx(hardwareInfo)
Datapixx('Open');
hardwareInfo.opened = true;
Datapixx('SetPropixxDlpSequenceProgram', 0);
Datapixx('DisablePixelMode');
Datapixx('RegWr');
hardwareInfo.dlp_sequence_program = 0;
fprintf('DataPixx opened with pixel mode disabled for instructions.\n');
end

function [window, windowRect, displayInfo] = openExperimentWindow(cfg, bgColor)
previousSkipSyncTests = Screen('Preference', 'SkipSyncTests');
previousVisualDebugLevel = Screen('Preference', 'VisualDebugLevel');
try
    Screen('Preference', 'SkipSyncTests', double(cfg.skipSyncTests));
    Screen('Preference', 'VisualDebugLevel', 1);   % no bright splash screens
    screenNumber = max(Screen('Screens'));
    screenRect = Screen('Rect', screenNumber);
    if cfg.fullScreen
        requestedRect = [];
    else
        w = min(cfg.windowSizePx(1), screenRect(3) - 100);
        h = min(cfg.windowSizePx(2), screenRect(4) - 100);
        requestedRect = CenterRectOnPointd([0 0 w h], screenRect(3) / 2, ...
            screenRect(4) / 2);
    end
    PsychImaging('PrepareConfiguration');
    [window, windowRect] = PsychImaging('OpenWindow', screenNumber, bgColor, ...
        requestedRect);
    Priority(MaxPriority(window));
    ifi = Screen('GetFlipInterval', window);
    displayInfo = struct();
    displayInfo.screen_number = screenNumber;
    displayInfo.screen_rect = screenRect;
    displayInfo.screen_width_px = screenRect(3) - screenRect(1);
    displayInfo.window_rect = windowRect;
    displayInfo.ifi = ifi;
    displayInfo.measured_fps = 1 / ifi;
    displayInfo.expected_refresh_hz = cfg.expectedRefreshHz;
    displayInfo.full_screen = cfg.fullScreen;
    displayInfo.skip_sync_tests = cfg.skipSyncTests;
    displayInfo.previous_skip_sync_tests = previousSkipSyncTests;
    displayInfo.previous_visual_debug_level = previousVisualDebugLevel;
    if cfg.requireExpectedRefresh && abs(displayInfo.measured_fps - ...
            cfg.expectedRefreshHz) > cfg.refreshToleranceHz
        error('TwoTones:WrongRefreshRate', ['Production requires %.1f Hz ' ...
            'but Psychtoolbox measured %.3f Hz.'], cfg.expectedRefreshHz, ...
            displayInfo.measured_fps);
    end
catch ME
    try Screen('CloseAll'); catch, end
    try Screen('Preference', 'SkipSyncTests', previousSkipSyncTests); catch, end
    try Screen('Preference', 'VisualDebugLevel', previousVisualDebugLevel); catch, end
    rethrow(ME)
end
end

function fadeToBlack(window, cfg, bgColor)
% Slow grey -> black fade before the window closes (no luminance step).
if isempty(window)
    return
end
try
    ifi = Screen('GetFlipInterval', window);
    nFrames = max(1, round(cfg.fadeOutSeconds / ifi));
    for k = 1:nFrames
        Screen('FillRect', window, round(bgColor * (1 - k / nFrames)));
        Screen('FillRect', window, [0 0 0], ...
            [0 0 cfg.triggerRectSizePx cfg.triggerRectSizePx]);
        Screen('Flip', window);
    end
catch
end
end

function hardwareInfo = emergencyQuiesce(window, cfg, hardwareInfo, bgColor)
hardwareInfo.emergency_quiesce_attempted = true;
screenCleared = isempty(window);
pixelModeDisabled = ~cfg.useDataPixx;
if ~isempty(window)
    try
        Screen('FillRect', window, bgColor);
        Screen('FillRect', window, [0 0 0], ...
            [0 0 cfg.triggerRectSizePx cfg.triggerRectSizePx]);
        Screen('Flip', window);
        screenCleared = true;
    catch
    end
end
if cfg.useDataPixx
    try
        Datapixx('DisablePixelMode');
        Datapixx('RegWr');
        hardwareInfo.pixel_mode_enabled = false;
        pixelModeDisabled = true;
    catch
    end
end
hardwareInfo.emergency_quiesce_succeeded = screenCleared && pixelModeDisabled;
end

function cleanupExperiment(window, pahandle, displayInfo, cfg, keyboardCleanupRequired)
stopAudio(pahandle);
if ~isempty(pahandle)
    try PsychPortAudio('Close', pahandle); catch, end
end
if cfg.useDataPixx
    try
        if ~isempty(window)
            Screen('FillRect', window, [0 0 0]);
            Screen('Flip', window);
        end
    catch
    end
    try Datapixx('DisablePixelMode'); Datapixx('RegWr'); catch, end
    try Datapixx('Close'); catch, end
end
try Screen('CloseAll'); catch, end
try Priority(0); catch, end
if keyboardCleanupRequired
    try RestrictKeysForKbCheck([]); catch, end
    try KbQueueStop(); KbQueueRelease(); catch, end
    try ListenChar(0); catch, end
end
try ShowCursor(); catch, end
try
    if isfield(displayInfo, 'previous_skip_sync_tests')
        Screen('Preference', 'SkipSyncTests', displayInfo.previous_skip_sync_tests);
        Screen('Preference', 'VisualDebugLevel', displayInfo.previous_visual_debug_level);
    end
catch
end
end

%% =======================================================================
%  Files
%  =======================================================================
function h = contentHash(x)
v = round(double(x(:)) * 1e6);
w = mod((1:numel(v))', 65521) + 1;
h = sprintf('%08x', mod(sum(mod(v .* w, 4294967291)), 4294967291));
end

function exists = runOutputExists(paths)
exists = exist(paths.events, 'file') == 2 || exist(paths.beh, 'file') == 2 || ...
    exist(paths.snapshot, 'file') == 2 || exist(paths.consoleLog, 'file') == 2;
end

function reserveConsoleLog(filePath)
if exist(filePath, 'file') == 2
    error('TwoTones:ConsoleLogCollision', ...
        'Refusing to append to an existing console log: %s', filePath);
end
fid = fopen(filePath, 'w', 'n', 'UTF-8');
if fid == -1
    error('TwoTones:CannotCreateConsoleLog', 'Could not create %s', filePath);
end
fclose(fid);
end

function schedule = emptySchedule()
schedule = struct('presentation_index', zeros(0, 1), ...
    'condition_index', zeros(0, 1), 'trial_type', {cell(0, 1)}, ...
    'frequency_hz', zeros(0, 1), 'trigger_channel', zeros(0, 1), ...
    'trigger_rgb_r', zeros(0, 1), 'trigger_rgb_g', zeros(0, 1), ...
    'trigger_rgb_b', zeros(0, 1), 'stim_file', {cell(0, 1)}, ...
    'soa_seconds', zeros(0, 1), 'planned_onset_from_run_start', zeros(0, 1));
end

function value = getOr(s, name, default)
if isstruct(s) && isfield(s, name) && ~isempty(s.(name))
    value = s.(name);
else
    value = default;
end
end

%% =======================================================================
%  Launcher window
%  =======================================================================
function spec = launchSetupWindow()
spec = [];
modeValues = {'production', 'nohardware', 'debug'};
modeLabels = { ...
    'Production:  DataPixx triggers ON,  full screen,  120 Hz required', ...
    'Full rehearsal:  DataPixx OFF,  full screen', ...
    'Debug:  DataPixx OFF,  windowed,  visible 50 px trigger patch'};
projectRoot = fileparts(mfilename('fullpath'));
cfg0 = two_tones_config('production');
s = cfg0.safety;
bg = [0.94 0.94 0.94];
runManuallyEdited = false;
accepted = false;

fig = figure('Name', 'MEG Two-Tone Auditory Localizer', 'NumberTitle', 'off', ...
    'MenuBar', 'none', 'ToolBar', 'none', 'Resize', 'off', 'Visible', 'off', ...
    'Color', bg, 'Units', 'pixels', 'Position', [100 100 860 790], ...
    'CloseRequestFcn', @onCancel, 'KeyPressFcn', @onKey);
movegui(fig, 'center');

uiLabel(fig, [30 742 800 34], cfg0.taskLongName, 17, 'bold', 'center');
uiLabel(fig, [30 718 800 22], ['Passive listening. Suitable for participants ' ...
    'with epilepsy: static screen, ramped tones, capped level.'], 10, ...
    'normal', 'center');
uiLabel(fig, [30 670 70 24], 'Subject', 11, 'normal', 'left');
subjectEdit = uiEdit(fig, [100 670 150 28], '', @onIdentityChanged);
uiLabel(fig, [275 670 70 24], 'Session', 11, 'normal', 'left');
sessionEdit = uiEdit(fig, [345 670 70 28], '01', @onIdentityChanged);
uiLabel(fig, [440 670 40 24], 'Run', 11, 'normal', 'left');
runEdit = uiEdit(fig, [480 670 60 28], '1', @onRunEdited);
runHint = uiLabel(fig, [550 670 290 24], '(next free run suggested)', 9, ...
    'normal', 'left');
uiLabel(fig, [30 628 70 24], 'Preset', 11, 'normal', 'left');
modePopup = uicontrol(fig, 'Style', 'popupmenu', 'Units', 'pixels', ...
    'Position', [100 628 730 28], 'String', modeLabels, 'Value', 1, ...
    'FontName', 'Arial', 'FontSize', 10, 'BackgroundColor', [1 1 1], ...
    'Callback', @onIdentityChanged);

paramPanel = uipanel(fig, 'Title', 'Run parameters', 'Units', 'pixels', ...
    'Position', [30 300 430 315], 'BackgroundColor', bg, 'FontName', 'Arial', ...
    'FontSize', 10, 'FontWeight', 'bold');
fields = { ...
    'nTrials',       'Number of tones',         sprintf('even, %d-%d', s.minTrials, s.maxTrials); ...
    'lowFreqHz',     'Low tone (Hz)',           sprintf('%d-%d', s.minFreqHz, s.maxFreqHz); ...
    'highFreqHz',    'High tone (Hz)',          sprintf('%d-%d', s.minFreqHz, s.maxFreqHz); ...
    'toneSeconds',   'Tone duration (s)',       sprintf('%.2f-%.2f', s.minToneSeconds, s.maxToneSeconds); ...
    'rampSeconds',   'On/off ramp (s)',         sprintf('>= %.3f', s.minRampSeconds); ...
    'levelDbfs',     'Level (dBFS)',            sprintf('%d to %d', s.minLevelDbfs, s.maxLevelDbfs); ...
    'soaMinSeconds', 'SOA min (s)',             sprintf('>= %.2f', s.minSoaSeconds); ...
    'soaMaxSeconds', 'SOA max (s)',             sprintf('<= %.1f', s.maxSoaSeconds)};
paramEdits = struct();
for k = 1:size(fields, 1)
    y = 255 - (k - 1) * 32;
    uiLabel(paramPanel, [12 y 190 24], fields{k, 2}, 10, 'normal', 'left');
    paramEdits.(fields{k, 1}) = uiEdit(paramPanel, [205 y 80 28], ...
        num2str(cfg0.defaults.(fields{k, 1})), @onParamChanged);
    uiLabel(paramPanel, [295 y 125 24], fields{k, 3}, 9, 'normal', 'left');
end

summaryPanel = uipanel(fig, 'Title', 'Planned run', 'Units', 'pixels', ...
    'Position', [475 300 355 315], 'BackgroundColor', bg, 'FontName', 'Arial', ...
    'FontSize', 10, 'FontWeight', 'bold');
durationText = uiLabel(summaryPanel, [10 250 335 40], '', 20, 'bold', 'center');
detailsText = uiLabel(summaryPanel, [10 8 335 236], '', 9, 'normal', 'left');
set(detailsText, 'FontName', 'Consolas');

statusPanel = uipanel(fig, 'Title', 'Checks', 'Units', 'pixels', ...
    'Position', [30 95 800 195], 'BackgroundColor', bg, 'FontName', 'Arial', ...
    'FontSize', 10, 'FontWeight', 'bold');
statusText = uiLabel(statusPanel, [12 8 776 162], '', 10, 'normal', 'left');
uiLabel(fig, [30 68 800 20], ['Operator keys: SPACE starts; ESC or Q stops ' ...
    'immediately and saves partial data. Check comfort with "Play test tones".'], ...
    9, 'normal', 'center');
uicontrol(fig, 'Style', 'pushbutton', 'Units', 'pixels', 'Position', ...
    [30 20 150 38], 'String', 'Play test tones', 'FontName', 'Arial', ...
    'FontSize', 10, 'Callback', @onTestTones);
uicontrol(fig, 'Style', 'pushbutton', 'Units', 'pixels', 'Position', ...
    [190 20 150 38], 'String', 'Restore defaults', 'FontName', 'Arial', ...
    'FontSize', 10, 'Callback', @onDefaults);
startButton = uicontrol(fig, 'Style', 'pushbutton', 'Units', 'pixels', ...
    'Position', [530 20 190 38], 'String', 'Start', 'FontName', 'Arial', ...
    'FontSize', 11, 'FontWeight', 'bold', 'Callback', @onStart);
uicontrol(fig, 'Style', 'pushbutton', 'Units', 'pixels', 'Position', ...
    [730 20 100 38], 'String', 'Cancel', 'FontName', 'Arial', 'FontSize', 10, ...
    'Callback', @onCancel);

suggestRun();
refresh();
set(fig, 'Visible', 'on');
drawnow;
uicontrol(subjectEdit);
uiwait(fig);
if isgraphics(fig, 'figure')
    delete(fig);
end
if ~accepted
    spec = [];
end

    function onIdentityChanged(varargin)
        suggestRun();
        refresh();
    end

    function onRunEdited(varargin)
        runManuallyEdited = true;
        set(runHint, 'String', '(manual)');
        refresh();
    end

    function onParamChanged(varargin)
        refresh();
    end

    function onDefaults(varargin)
        for kk = 1:size(fields, 1)
            set(paramEdits.(fields{kk, 1}), 'String', ...
                num2str(cfg0.defaults.(fields{kk, 1})));
        end
        refresh();
    end

    function onKey(~, event)
        if strcmp(event.Key, 'escape')
            onCancel();
        end
    end

    function onCancel(varargin)
        accepted = false;
        if isgraphics(fig, 'figure')
            uiresume(fig);
        end
    end

    function onStart(varargin)
        [ok, ~, ~, cfgSel, params, identity] = evaluate();
        if ~ok
            return
        end
        if strcmp(cfgSel.mode, 'production')
            answer = questdlg(sprintf(['Start PRODUCTION run %s?\n\n' ...
                'DataPixx triggers will be sent. Confirm the KIT recording ' ...
                'is running.'], identity.base), 'Confirm production run', ...
                'Start', 'Back', 'Back');
            if ~strcmp(answer, 'Start')
                return
            end
        end
        spec = struct('subject', identity.subject, 'session', identity.session, ...
            'run', identity.run, 'mode', cfgSel.mode, 'params', params);
        accepted = true;
        set(startButton, 'Enable', 'off');
        uiresume(fig);
    end

    function onTestTones(varargin)
        % Plays low then high tone through the default output at the
        % entered level so the operator can check comfort with the
        % participant before starting.  Only safe values are played.
        cfgSel = two_tones_config(modeValues{get(modePopup, 'Value')});
        params = readParams();
        if ~two_tones_check_params(params, cfgSel)
            errordlg(['Fix the run parameters first: only values inside ' ...
                'the safety limits are played.'], 'Cannot play', 'modal');
            return
        end
        sounds = two_tones_make_sounds(params, cfgSel);
        gap = zeros(cfgSel.audioChannels, round(0.5 * cfgSel.audioSampleRate));
        y = [sounds{1}, gap, sounds{2}, gap, sounds{1}, gap, sounds{2}];
        % Play through EXACTLY the run's audio path (PsychPortAudio, same
        % device and latency class): in low-latency mode Windows may bypass
        % the system mixer/volume, so MATLAB's own player could sound
        % quieter than the run.
        try
            InitializePsychSound(1);
            pa = PsychPortAudio('Open', cfgSel.audioDevice, 1, ...
                cfgSel.audioLatencyClass, cfgSel.audioSampleRate, ...
                cfgSel.audioChannels);
            closer = onCleanup(@() PsychPortAudio('Close', pa));
            PsychPortAudio('FillBuffer', pa, y);
            PsychPortAudio('Start', pa, 1, 0, 1);
            PsychPortAudio('Stop', pa, 1);
            clear closer
        catch err
            errordlg(sprintf(['Could not play through PsychPortAudio (%s). ' ...
                'The comfort check must use the run''s audio path; fix ' ...
                'Psychtoolbox audio before testing.'], err.message), ...
                'Audio playback failed', 'modal');
        end
    end

    function suggestRun()
        if runManuallyEdited
            return
        end
        cfgSel = two_tones_config(modeValues{get(modePopup, 'Value')});
        try
            sub = two_tones_bids_label(get(subjectEdit, 'String'), 'sub');
            ses = two_tones_bids_label(get(sessionEdit, 'String'), 'ses');
            nextRun = two_tones_next_run(fullfile(projectRoot, ...
                cfgSel.outputRootName), sub, ses, cfgSel);
        catch
            nextRun = 1;
        end
        set(runEdit, 'String', num2str(nextRun));
        set(runHint, 'String', '(next free run suggested)');
    end

    function params = readParams()
        params = struct();
        for kk = 1:size(fields, 1)
            params.(fields{kk, 1}) = str2double(get(paramEdits.(fields{kk, 1}), ...
                'String'));
        end
    end

    function [ok, problems, derived, cfgSel, params, identity] = evaluate()
        cfgSel = two_tones_config(modeValues{get(modePopup, 'Value')});
        params = readParams();
        [ok, problems, derived] = two_tones_check_params(params, cfgSel);
        identity = struct('subject', '', 'session', '', 'run', NaN, 'base', '');
        try
            identity.subject = two_tones_bids_label(get(subjectEdit, 'String'), 'sub');
        catch err
            problems{end + 1} = err.message;
        end
        try
            identity.session = two_tones_bids_label(get(sessionEdit, 'String'), 'ses');
        catch err
            problems{end + 1} = err.message;
        end
        identity.run = str2double(get(runEdit, 'String'));
        if ~(isfinite(identity.run) && identity.run == round(identity.run) && ...
                identity.run >= 1 && identity.run <= 99)
            problems{end + 1} = 'Run must be a whole number 1-99.';
        elseif ~isempty(identity.subject) && ~isempty(identity.session)
            p = two_tones_bids_paths(fullfile(projectRoot, cfgSel.outputRootName), ...
                identity.subject, identity.session, identity.run, cfgSel, false);
            identity.base = p.base;
            if runOutputExists(p)
                problems{end + 1} = sprintf('%s already exists; use run %d.', ...
                    p.base, two_tones_next_run(p.root, identity.subject, ...
                    identity.session, cfgSel));
            end
        end
        ok = isempty(problems);
    end

    function refresh()
        [ok, problems, derived, cfgSel, params, identity] = evaluate();
        if isfield(derived, 'totalSeconds')
            set(durationText, 'String', ['Run length: ' ...
                two_tones_format_duration(derived.totalSeconds)]);
            tm = two_tones_trigger_map();
            set(detailsText, 'String', sprintf([ ...
                '%d tones x mean SOA %.2f s = %s\n' ...
                '+ %.1f s silent baseline at start\n\n' ...
                'Low  %5g Hz: %g x  (KIT %d)\n' ...
                'High %5g Hz: %g x  (KIT %d)\n' ...
                'Tone offsets:       (KIT %d)\n' ...
                'Run start / end:    (KIT %d / %d)\n\n' ...
                'Tones/s:    %.2f\n' ...
                'Min silence: %.2f s\n' ...
                'Peak level: %g dBFS (x%.3f)\n' ...
                'Output:     %s/'], ...
                params.nTrials, derived.soaMeanSeconds, ...
                two_tones_format_duration(derived.sequenceSeconds), ...
                cfgSel.preRunBaselineSeconds, params.lowFreqHz, ...
                derived.nPerTone, tm.channels(1), params.highFreqHz, ...
                derived.nPerTone, tm.channels(2), tm.offset.channel, ...
                tm.runStart.channel, tm.runEnd.channel, derived.tonesPerSecond, ...
                derived.minSilenceSeconds, params.levelDbfs, ...
                derived.peakAmplitude, cfgSel.outputRootName));
        else
            set(durationText, 'String', 'Run length: -');
            set(detailsText, 'String', 'Enter a number in every field.');
        end
        if ok
            set(statusText, 'ForegroundColor', [0 0.45 0], 'String', ...
                sprintf(['OK. All values are inside the safety limits.\n\n' ...
                'Will save %s in %s/ (BIDS).'], identity.base, ...
                cfgSel.outputRootName));
            set(startButton, 'Enable', 'on');
        else
            set(statusText, 'ForegroundColor', [0.75 0 0], 'String', ...
                strjoin(cellfun(@(t) ['- ' t], problems, 'UniformOutput', ...
                false), sprintf('\n')));
            set(startButton, 'Enable', 'off');
        end
        modeNames = {'Start production run', 'Start full rehearsal', ...
            'Start debug run'};
        set(startButton, 'String', modeNames{get(modePopup, 'Value')});
    end
end

function h = uiLabel(parent, position, text, fontSize, weight, align)
if isprop(parent, 'BackgroundColor')
    background = get(parent, 'BackgroundColor');
else
    background = get(parent, 'Color');
end
h = uicontrol(parent, 'Style', 'text', 'Units', 'pixels', 'Position', position, ...
    'String', text, 'FontName', 'Arial', 'FontSize', fontSize, ...
    'FontWeight', weight, 'HorizontalAlignment', align, ...
    'BackgroundColor', background);
end

function h = uiEdit(parent, position, text, callback)
h = uicontrol(parent, 'Style', 'edit', 'Units', 'pixels', 'Position', position, ...
    'String', text, 'FontName', 'Arial', 'FontSize', 11, ...
    'HorizontalAlignment', 'left', 'BackgroundColor', [1 1 1], ...
    'Callback', callback);
end
