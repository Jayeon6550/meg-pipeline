function main(varargin)
%MAIN Flipped squares: photosensitivity-safe pattern reversal for KIT MEG.
%
% Interactive launcher (recommended; production preset selected):
%   main
%
% Scripted launch (bypasses the launcher; safety limits still enforced):
%   spec = struct('subject', 'P01', 'session', '01', 'mode', 'debug');
%   spec.params = struct('nReversals', 20);    % optional overrides
%   main(spec)                                 % run number = next free
%
% Headless self-test (no Psychtoolbox / DataPixx needed):
%   main('validate')
%
% The participant passively fixates a red dot.  After a grey baseline a
% low-contrast checkerboard fades in and then reverses polarity
% continuously (A <-> B, abrupt, 2 reversals/s by default) for the whole
% block, then fades out.  The mean luminance never changes.  By default
% (epilepsySafe = 1) every photosensitivity limit in flipped_squares_config.m
% applies and the pattern is a small central square.  For a participant
% WITHOUT epilepsy the launcher allows a full-screen checkerboard.
%
% Operator keys during the run: SPACE starts, ESC or Q aborts at once
% (the stimulus is replaced by grey and partial data are saved).

if nargin >= 1 && ischar(varargin{1}) && strcmpi(varargin{1}, 'validate')
    self_test();
    return
end
if nargin == 0 || isempty(varargin{1})
    spec = launchSetupWindow();
    if isempty(spec)
        fprintf('Flipped squares cancelled before start-up.\n');
        return
    end
else
    spec = varargin{1};
    if ~isstruct(spec)
        error('FlippedSquares:InvalidSpec', ...
            'Pass a struct with fields subject, session, run, mode, params.');
    end
end
runExperiment(spec);
end

%% =======================================================================
%  Run
%  =======================================================================
function runExperiment(spec)
mode = getOr(spec, 'mode', 'production');
cfg = flipped_squares_config(mode);
params = cfg.defaults;
if isfield(spec, 'params') && isstruct(spec.params)
    names = fieldnames(spec.params);
    for k = 1:numel(names)
        if ~isfield(params, names{k})
            error('FlippedSquares:UnknownParameter', ...
                'Unknown parameter %s.', names{k});
        end
        params.(names{k}) = spec.params.(names{k});
    end
end
[paramsOk, problems, derived] = flipped_squares_check_params(params, cfg);
if ~paramsOk
    error('FlippedSquares:ParametersRefused', ...
        'Run refused:\n  - %s', strjoin(problems, sprintf('\n  - ')));
end

triggerMap = flipped_squares_trigger_map();
projectRoot = fileparts(mfilename('fullpath'));
bidsRoot = fullfile(projectRoot, cfg.outputRootName);
if ~isfield(spec, 'subject')
    error('FlippedSquares:MissingSubject', 'spec.subject is required.');
end
subject = flipped_squares_bids_label(spec.subject, 'sub');
session = flipped_squares_bids_label(getOr(spec, 'session', '01'), 'ses');
runNumber = getOr(spec, 'run', []);
if isempty(runNumber)
    runNumber = flipped_squares_next_run(bidsRoot, subject, session, cfg);
end
paths = flipped_squares_bids_paths(bidsRoot, subject, session, ...
    runNumber, cfg, true);
if runOutputExists(paths)
    error('FlippedSquares:RunExists', ...
        ['Output for %s already exists in %s. Choose run %d instead ' ...
        '(never overwrite recorded data).'], paths.base, bidsRoot, ...
        flipped_squares_next_run(bidsRoot, subject, session, cfg));
end
reserveConsoleLog(paths.consoleLog);

bgValue = round(255 * cfg.backgroundLuminance ^ (1 / cfg.displayGamma));
bgColor = [bgValue bgValue bgValue];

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
runInfo.run_start_off_vbl = NaN;
runInfo.run_start_pulse_duration = NaN;
runInfo.run_start_pulse_ok = false;
runInfo.fade_in_drawn = false;
runInfo.fade_in_emitted = false;
runInfo.fade_in_vbl = NaN;
runInfo.fade_in_off_vbl = NaN;
runInfo.fade_in_pulse_ok = false;
runInfo.full_contrast_vbl = NaN;
runInfo.fade_out_drawn = false;
runInfo.fade_out_emitted = false;
runInfo.fade_out_vbl = NaN;
runInfo.fade_out_off_vbl = NaN;
runInfo.fade_out_pulse_ok = false;
runInfo.pattern_off_vbl = NaN;
runInfo.actual_block_seconds = NaN;
runInfo.n_missed_flips = 0;
runInfo.run_end_drawn = false;
runInfo.run_end_emitted = false;
runInfo.run_end_vbl = NaN;
runInfo.run_end_off_vbl = NaN;
runInfo.run_end_pulse_duration = NaN;
runInfo.run_end_pulse_ok = false;
runInfo.actual_total_seconds = NaN;
runInfo.n_timestamp_anomalies = 0;   % impossible flip timestamps (logged, not fatal)

schedule = flipped_squares_init_results(emptySchedule(), cfg);
imageInfo = struct();
displayInfo = struct();
hardwareInfo = initialHardwareInfo(cfg);
rngStateBeforeSchedule = [];
rngStateAfterSchedule = [];
currentTrial = 0;
errorReport = '';
window = [];
textures = [];
keyboardCleanupRequired = false;

try
    diary(paths.consoleLog);
    consoleLogGuard = onCleanup(@() diary('off')); %#ok<NASGU>
    fprintf('\n%s\n', cfg.taskLongName);
    fprintf('  Started:  %s\n', datestr(now, 'yyyy-mm-dd HH:MM:SS'));
    fprintf('  Run:      %s\n', paths.base);
    fprintf('  Mode:     %s (DataPixx %d)\n', cfg.mode, cfg.useDataPixx);
    fprintf('  Code:     %s\n', cfg.codeVersion);
    fprintf('  Reversals: %d at %g /s (abrupt), fade in/out %g s\n', ...
        params.nReversals, params.reversalRateHz, params.rampSeconds);
    if params.epilepsySafe == 1
        fprintf('  Profile:  EPILEPSY-SAFE (all photosensitivity limits)\n');
    else
        fprintf('  Profile:  participant without epilepsy\n');
    end
    if params.fullScreen == 1
        fprintf('  Pattern:  FULL SCREEN, %.2f deg checks, contrast %.2f\n', ...
            params.checkSizeDeg, params.contrast);
    else
        fprintf('  Pattern:  %d x %d checks, %.1f deg square, contrast %.2f\n', ...
            params.checksPerSide, params.checksPerSide, ...
            params.squareSizeDeg, params.contrast);
    end
    fprintf('  Planned run length: %s\n', ...
        flipped_squares_format_duration(derived.totalSeconds));
    fprintf('  BIDS root: %s\n\n', bidsRoot);

    rng('shuffle');
    rngStateBeforeSchedule = rng;
    schedule = flipped_squares_build_schedule(params, cfg, triggerMap);
    rngStateAfterSchedule = rng;
    schedule = flipped_squares_init_results(schedule, cfg);
    flipped_squares_write_outputs(paths, 'initialized', collectState());

    % ---- Psychtoolbox / DataPixx ---------------------------------------
    preparePsychtoolboxRuntime();
    assertPsychtoolboxAvailable(cfg);
    try
        runInfo.psychtoolbox_version = PsychtoolboxVersion;
    catch
    end
    PsychDefaultSetup(1);           % 0-255 colour range, unified key names
    keyboardCleanupRequired = true;
    configureKeyboard();
    ListenChar(-1);
    HideCursor();
    if cfg.useDataPixx
        hardwareInfo = initializeDataPixx(hardwareInfo);
    end
    [window, windowRect, displayInfo] = openExperimentWindow(cfg, bgColor);
    ifi = displayInfo.ifi;
    % A visible cursor at the projector's top-left pixel would raise
    % trigger lines: hide it on the stimulus screen and park it centrally.
    HideCursor(displayInfo.screen_number);
    try
        [mx, my] = RectCenter(windowRect);
        SetMouse(round(mx), round(my), window);
    catch
    end

    % ---- Geometry and stimuli ------------------------------------------
    pxPerCm = displayInfo.screen_width_px / cfg.screenWidthCm;
    deg2px = @(deg) 2 * cfg.viewingDistanceCm * tand(deg / 2) * pxPerCm;
    px2deg = @(px) 2 * atand(px / pxPerCm / 2 / cfg.viewingDistanceCm);
    if params.fullScreen == 1
        % The board fills the stimulus window (the whole screen in
        % production), centred on the fixation dot.
        windowSizePx = [windowRect(3) - windowRect(1), ...
            windowRect(4) - windowRect(2)];
        [imageA, imageB, imageInfo] = flipped_squares_make_images(params, ...
            cfg, windowSizePx, round(deg2px(params.checkSizeDeg)));
        imageInfo.squareDeg = NaN;
        imageInfo.fieldDeg = [px2deg(imageInfo.widthPx), ...
            px2deg(imageInfo.heightPx)];
    else
        [imageA, imageB, imageInfo] = flipped_squares_make_images(params, ...
            cfg, round(deg2px(params.squareSizeDeg)));
        imageInfo.squareDeg = px2deg(imageInfo.squarePx);
        imageInfo.fieldDeg = imageInfo.squareDeg * [1 1];
    end
    imageInfo.checkDeg = px2deg(imageInfo.checkPx);
    stimNames = saveStimulusImages(paths, imageA, imageB, imageInfo);
    schedule.stim_file = stimNames(schedule.condition_index);
    textures = [Screen('MakeTexture', window, imageA), ...
        Screen('MakeTexture', window, imageB)];

    [cx, cy] = RectCenter(windowRect);
    if params.fullScreen == 1
        stimRect = windowRect;
    else
        stimRect = CenterRectOnPointd([0 0 imageInfo.squarePx ...
            imageInfo.squarePx], cx, cy);
    end
    fixPx = max(cfg.fixationMinDiameterPx, ...
        round(deg2px(cfg.fixationDiameterDeg)));
    fixRect = CenterRectOnPointd([0 0 fixPx fixPx], cx, cy);
    trigRect = [0 0 cfg.triggerRectSizePx cfg.triggerRectSizePx];

    nRamp = round(params.rampSeconds / ifi);
    rampAlphas = 0.5 * (1 - cos(pi * (1:nRamp) / (nRamp + 1)));
    if nRamp > 0
        onAlphas = [rampAlphas, 1];
    else
        onAlphas = [1, 1];  % 2nd frame = same image with trigger cleared
    end
    offAlphas = fliplr(rampAlphas);
    imageInfo.actualRampSeconds = nRamp * ifi;
    imageInfo.rampFrames = nRamp;
    periodFrames = round(derived.periodSeconds / ifi);

    displayInfo.px_per_cm = pxPerCm;
    displayInfo.px_per_deg_center = deg2px(1);
    displayInfo.stimulus_rect = stimRect;
    displayInfo.fixation_rect = fixRect;
    displayInfo.fixation_diameter_px = fixPx;
    displayInfo.trigger_rect = trigRect;
    displayInfo.background_rgb = bgColor;
    displayInfo.ramp_frames = nRamp;
    displayInfo.ramp_alphas = rampAlphas;
    displayInfo.nominal_reversal_period_frames = periodFrames;
    displayInfo.nominal_trigger_pulse_ms = 1000 * cfg.triggerPulseFrames * ifi;
    flipped_squares_write_outputs(paths, 'initialized', collectState());

    showStartScreen(window, cfg, params, derived, bgColor, trigRect, ...
        triggerMap.offRgb, fixRect);
    waitForOperatorStartOrAbort();

    % The trigger pixel on screen is black, so enabling pixel mode now
    % cannot create a false event.
    if cfg.useDataPixx
        enableDataPixxPixelMode();
        hardwareInfo.pixel_mode_enabled = true;
        hardwareInfo.pixel_mode_was_enabled = true;
        WaitSecs(0.1);
    end

    % ---- Warm-up flips (no trigger) -------------------------------------
    % The first flips after the start screen can return a bad timestamp on
    % the stimulus PC (PTB "beamposition timestamping computed an impossible
    % stimulus onset"). Absorb that on frames that carry no trigger.
    drawFrame(window, [], 0, stimRect, fixRect, cfg.fixationColor, ...
        trigRect, triggerMap.offRgb, bgColor);
    for warm = 1:cfg.warmupFrames
        flipAt(window, 0, ifi);
        drawFrame(window, [], 0, stimRect, fixRect, cfg.fixationColor, ...
            trigRect, triggerMap.offRgb, bgColor);
    end

    % ---- Run start (channel 228) + grey baseline ------------------------
    drawFrame(window, [], 0, stimRect, fixRect, cfg.fixationColor, ...
        trigRect, triggerMap.runStart.rgb, bgColor);
    [t0, missed] = flipAt(window, 0, ifi); %#ok<ASGLU>
    runInfo.run_start_vbl = t0;
    runInfo.run_start_drawn = true;
    runInfo.run_start_emitted = hardwareInfo.pixel_mode_enabled;
    drawFrame(window, [], 0, stimRect, fixRect, cfg.fixationColor, ...
        trigRect, triggerMap.offRgb, bgColor);
    runInfo.run_start_off_vbl = flipAt(window, t0 + ifi, ifi);
    runInfo.run_start_pulse_duration = runInfo.run_start_off_vbl - t0;
    runInfo.run_start_pulse_ok = checkPulse('run-start pulse', 0, ...
        runInfo.run_start_pulse_duration, cfg.triggerPulseFrames * ifi);

    block = schedule.block;
    schedule.planned_onset_vbl = t0 + schedule.planned_onset_from_run_start;
    nReversals = numel(schedule.presentation_index);
    nMissedTotal = 0;

    % ---- Fade-in of pattern A (channel 227 on its first frame) -----------
    fadeInTarget = t0 + block.fade_in_from_run_start;
    waitUntilWithAbort(fadeInTarget - 3 * ifi);
    prevVbl = NaN;
    for j = 1:numel(onAlphas)
        if j == 1
            frameTrig = triggerMap.fadeIn.rgb;
            target = fadeInTarget;
        else
            frameTrig = triggerMap.offRgb;
            target = prevVbl + ifi;
        end
        drawFrame(window, textures(1), onAlphas(j), stimRect, fixRect, ...
            cfg.fixationColor, trigRect, frameTrig, bgColor);
        [prevVbl, missed] = flipAt(window, target, ifi);
        nMissedTotal = nMissedTotal + double(missed > 0);
        if j == 1
            runInfo.fade_in_vbl = prevVbl;
            runInfo.fade_in_drawn = true;
            runInfo.fade_in_emitted = hardwareInfo.pixel_mode_enabled;
        elseif j == 2
            runInfo.fade_in_off_vbl = prevVbl;
        end
        checkForAbort();
    end
    runInfo.full_contrast_vbl = prevVbl;
    runInfo.fade_in_pulse_ok = checkPulse('fade-in pulse', 0, ...
        runInfo.fade_in_off_vbl - runInfo.fade_in_vbl, ...
        cfg.triggerPulseFrames * ifi);

    % ---- Continuous reversals (abrupt; trigger on the new polarity) ------
    % Reversal k is planned on a fixed grid from the run-start frame, so
    % timing errors never accumulate.  Between reversals nothing is
    % redrawn: the pattern simply stays on screen.
    prevOnset = NaN;
    for k = 1:nReversals
        currentTrial = k;
        schedule.status{k} = 'running';
        tex = textures(schedule.condition_index(k));
        trigRgb = [schedule.trigger_rgb_r(k), schedule.trigger_rgb_g(k), ...
            schedule.trigger_rgb_b(k)];
        planned = schedule.planned_onset_vbl(k);
        waitUntilWithAbort(planned - 3 * ifi);

        drawFrame(window, tex, 1, stimRect, fixRect, cfg.fixationColor, ...
            trigRect, trigRgb, bgColor);
        [onsetVbl, missedOn] = flipAt(window, planned, ifi);
        schedule.actual_onset_vbl(k) = onsetVbl;
        schedule.presented(k) = true;
        schedule.trigger_emitted(k) = hardwareInfo.pixel_mode_enabled;
        drawFrame(window, tex, 1, stimRect, fixRect, cfg.fixationColor, ...
            trigRect, triggerMap.offRgb, bgColor);
        [offVbl, missedOff] = flipAt(window, onsetVbl + ifi, ifi);

        % Bookkeeping after both flips (off the time-critical path).
        schedule.actual_onset_from_run_start(k) = onsetVbl - t0;
        schedule.onset_error_ms(k) = 1000 * (onsetVbl - planned);
        schedule.trigger_off_vbl(k) = offVbl;
        schedule.actual_trigger_pulse_duration(k) = offVbl - onsetVbl;
        schedule.n_missed_flips(k) = double(missedOn > 0) + ...
            double(missedOff > 0);
        nMissedTotal = nMissedTotal + schedule.n_missed_flips(k);
        schedule.trigger_pulse_timing_ok(k) = checkPulse( ...
            'reversal trigger pulse', k, ...
            schedule.actual_trigger_pulse_duration(k), ...
            cfg.triggerPulseFrames * ifi);
        if k > 1
            schedule.actual_interval(k - 1) = onsetVbl - prevOnset;
            schedule.interval_timing_ok(k - 1) = withinFrames( ...
                schedule.actual_interval(k - 1), derived.periodSeconds, ...
                ifi, cfg.timingToleranceFrames);
            warnTiming(schedule.interval_timing_ok(k - 1), ...
                'reversal interval', k - 1, ...
                schedule.actual_interval(k - 1), derived.periodSeconds, ...
                cfg.timingToleranceFrames * ifi);
        end
        prevOnset = onsetVbl;
        schedule.status{k} = 'completed';
        if mod(k, cfg.progressEveryReversals) == 0 || k == nReversals
            fprintf('  Reversal %d/%d, about %s to go\n', k, nReversals, ...
                flipped_squares_format_duration(max(0, round(t0 + ...
                derived.totalSeconds - GetSecs()))));
        end
    end

    % ---- Fade-out (channel 226 on its first frame), then grey -----------
    fadeOutTarget = t0 + block.fade_out_from_run_start;
    waitUntilWithAbort(fadeOutTarget - 3 * ifi);
    lastTex = textures(schedule.condition_index(end));
    fadeFrames = [offAlphas, 0];   % last entry = first grey frame
    for j = 1:numel(fadeFrames)
        if j == 1
            frameTrig = triggerMap.fadeOut.rgb;
            target = fadeOutTarget;
        else
            frameTrig = triggerMap.offRgb;
            target = prevVbl + ifi;
        end
        if fadeFrames(j) > 0
            drawFrame(window, lastTex, fadeFrames(j), stimRect, fixRect, ...
                cfg.fixationColor, trigRect, frameTrig, bgColor);
        else
            drawFrame(window, [], 0, stimRect, fixRect, ...
                cfg.fixationColor, trigRect, frameTrig, bgColor);
        end
        [prevVbl, missed] = flipAt(window, target, ifi);
        nMissedTotal = nMissedTotal + double(missed > 0);
        if j == 1
            runInfo.fade_out_vbl = prevVbl;
            runInfo.fade_out_drawn = true;
            runInfo.fade_out_emitted = hardwareInfo.pixel_mode_enabled;
            schedule.actual_interval(end) = prevVbl - prevOnset;
            schedule.interval_timing_ok(end) = withinFrames( ...
                schedule.actual_interval(end), derived.periodSeconds, ...
                ifi, cfg.timingToleranceFrames);
        elseif j == 2
            runInfo.fade_out_off_vbl = prevVbl;
        end
    end
    if nRamp == 0
        % Abrupt: the trigger rode on the grey frame; clear it next frame.
        drawFrame(window, [], 0, stimRect, fixRect, cfg.fixationColor, ...
            trigRect, triggerMap.offRgb, bgColor);
        runInfo.fade_out_off_vbl = flipAt(window, prevVbl + ifi, ifi);
    end
    runInfo.pattern_off_vbl = prevVbl;
    runInfo.fade_out_pulse_ok = checkPulse('fade-out pulse', 0, ...
        runInfo.fade_out_off_vbl - runInfo.fade_out_vbl, ...
        cfg.triggerPulseFrames * ifi);
    runInfo.actual_block_seconds = runInfo.pattern_off_vbl - ...
        runInfo.fade_in_vbl;

    % ---- Post-run grey baseline, then run-end trigger (channel 229) -------
    % Every reversal has been shown, so ESC no longer turns this into an
    % aborted run: just wait out the baseline.
    runEndTarget = runInfo.pattern_off_vbl + cfg.postRunBaselineSeconds;
    WaitSecs('UntilTime', runEndTarget - 3 * ifi);
    drawFrame(window, [], 0, stimRect, fixRect, cfg.fixationColor, ...
        trigRect, triggerMap.runEnd.rgb, bgColor);
    runInfo.run_end_vbl = flipAt(window, runEndTarget, ifi);
    runInfo.run_end_drawn = true;
    runInfo.run_end_emitted = hardwareInfo.pixel_mode_enabled;
    drawFrame(window, [], 0, stimRect, fixRect, cfg.fixationColor, ...
        trigRect, triggerMap.offRgb, bgColor);
    runInfo.run_end_off_vbl = flipAt(window, runInfo.run_end_vbl + ifi, ifi);
    runInfo.run_end_pulse_duration = runInfo.run_end_off_vbl - ...
        runInfo.run_end_vbl;
    runInfo.run_end_pulse_ok = withinFrames(runInfo.run_end_pulse_duration, ...
        cfg.triggerPulseFrames * ifi, ifi, 0.5);
    runInfo.actual_total_seconds = runInfo.run_end_vbl - t0;
    runInfo.n_missed_flips = nMissedTotal;

    % The frame on screen is grey with a black trigger pixel.  Disable
    % pixel mode before any text is drawn.
    if cfg.useDataPixx
        disableDataPixxPixelMode();
        hardwareInfo.pixel_mode_enabled = false;
    end
    flipped_squares_write_outputs(paths, 'completed', collectState());

    nBad = sum(~schedule.interval_timing_ok) + ...
        sum(~schedule.trigger_pulse_timing_ok) + ...
        double(~runInfo.run_start_pulse_ok) + ...
        double(~runInfo.fade_in_pulse_ok) + ...
        double(~runInfo.fade_out_pulse_ok) + double(~runInfo.run_end_pulse_ok);
    showEndScreen(window, cfg, bgColor, trigRect, triggerMap.offRgb, ...
        nBad, nMissedTotal, displayInfo);
    WaitSecs(cfg.endScreenSeconds);
    fadeToBlack(window, cfg, bgColor);
    cleanupExperiment(window, textures, displayInfo, cfg, ...
        keyboardCleanupRequired, bgColor);

    fprintf('\nFlipped squares finished: %s\n', paths.base);
    fprintf('  Reversals: %d (to A %d, to B %d) at %.2f /s\n', nReversals, ...
        sum(schedule.condition_index == 1), ...
        sum(schedule.condition_index == 2), params.reversalRateHz);
    fprintf('  Run length: %.3f s (planned %.3f s)\n', ...
        runInfo.actual_total_seconds, derived.totalSeconds);
    fprintf('  Timing checks outside tolerance: %d; missed flips: %d\n', ...
        nBad, nMissedTotal);
    fprintf('  Timestamp anomalies (logged, not fatal): %d\n', ...
        runInfo.n_timestamp_anomalies);
    fprintf('  Events:  %s\n', paths.events);
    fprintf('  Beh:     %s\n', paths.beh);
    fprintf('  Snapshot: %s\n', paths.snapshot);
    fprintf('  Console: %s\n\n', paths.consoleLog);
    diary('off');
catch ME
    % Clear the stimulus and any asserted trigger line BEFORE disk I/O.
    hardwareInfo = emergencyQuiesce(window, cfg, hardwareInfo, bgColor);
    fadeToBlack(window, cfg, bgColor);
    try
        errorReport = getReport(ME, 'extended', 'hyperlinks', 'off');
    catch
        errorReport = sprintf('%s: %s', ME.identifier, ME.message);
    end
    if strcmp(ME.identifier, 'FlippedSquares:UserAbort')
        status = 'aborted';
    else
        status = 'crashed';
    end
    try
        flipped_squares_write_outputs(paths, status, collectState());
        saved = true;
    catch saveError
        saved = false;
        fprintf(2, 'Could not write %s outputs: %s\n', status, ...
            saveError.message);
    end
    cleanupExperiment(window, textures, displayInfo, cfg, ...
        keyboardCleanupRequired, bgColor);
    if strcmp(status, 'aborted')
        if saved
            fprintf(['\nRun aborted by the operator after %d of %d ' ...
                'reversals. Partial data saved:\n  %s\n\n'], ...
                sum(schedule.presented), numel(schedule.presented), ...
                paths.events);
        else
            fprintf(2, ['\nRun aborted, but the partial data could not ' ...
                'be saved (see message above).\n\n']);
        end
        diary('off');
        return
    end
    fprintf(2, '\nFlipped squares crashed:\n%s\n', errorReport);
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

    function state = collectState()
        state = struct();
        state.cfg = cfg;
        state.params = params;
        state.derived = derived;
        state.runInfo = runInfo;
        state.displayInfo = displayInfo;
        state.hardwareInfo = hardwareInfo;
        state.triggerMap = triggerMap;
        state.imageInfo = imageInfo;
        state.schedule = schedule;
        state.rngStateBeforeSchedule = rngStateBeforeSchedule;
        state.rngStateAfterSchedule = rngStateAfterSchedule;
        state.currentTrial = currentTrial;
        state.errorReport = errorReport;
    end
end

%% =======================================================================
%  Drawing, flipping, timing
%  =======================================================================
function drawFrame(window, texture, alpha, stimRect, fixRect, fixColor, ...
        trigRect, trigRgb, bgColor)
% Every frame: grey background, optional pattern (alpha = contrast scale),
% fixation dot, and an explicit trigger rectangle (black = no event).
Screen('FillRect', window, bgColor);
if ~isempty(texture) && alpha > 0
    % filterMode 0 (nearest neighbour) keeps check edges crisp.  With
    % alpha blending, displayed = bg + alpha * (pattern - bg), i.e. the
    % contrast is scaled while the mean luminance stays at the background.
    Screen('DrawTexture', window, texture, [], stimRect, 0, 0, alpha);
end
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
% Sleep in short slices so ESC/Q is honoured within ~10 ms.
while GetSecs() < targetTime
    checkForAbort();
    WaitSecs(min(0.01, max(0, targetTime - GetSecs())));
end
checkForAbort();
end

function checkForAbort()
[pressed, firstPress] = KbQueueCheck();
if pressed && (firstPress(KbName('ESCAPE')) > 0 || ...
        firstPress(KbName('q')) > 0)
    error('FlippedSquares:UserAbort', 'Operator pressed ESC or Q.');
end
end

function okay = withinFrames(measured, expected, ifi, toleranceFrames)
okay = isfinite(measured) && abs(measured - expected) <= toleranceFrames * ifi;
end

function warnTiming(okay, name, trial, measured, expected, tolerance)
% Timing is measured and logged (the *_ok columns, beh.json), never enforced:
% a run is never stopped for timing. Out-of-tolerance intervals are printed
% so the operator sees them.
if ~okay
    fprintf(2, ['WARNING: timing outside tolerance (logged, run continues): ' ...
        'Trial %d %s lasted %.6f s; expected %.6f s (+/- %.6f s).\n'], trial, name, measured, expected, tolerance);
end
end

function showStartScreen(window, cfg, params, derived, bgColor, trigRect, ...
        offRgb, fixRect)
Screen('FillRect', window, bgColor);
Screen('TextFont', window, 'Arial');
Screen('TextSize', window, cfg.textSize);
if params.fullScreen == 1
    what = 'A checkerboard will fill the screen and keep flipping.';
else
    what = 'A checkered square will appear around it and keep flipping.';
end
message = sprintf([ ...
    'Please keep your eyes on the red dot.\n' ...
    '%s\n' ...
    'No response is needed.\n\n\n' ...
    'Operator: confirm KIT recording is running and the participant is ready.\n' ...
    '%d reversals at %g per second, about %s.  SPACE = start,  ESC / Q = stop at any time.'], ...
    what, params.nReversals, params.reversalRateHz, ...
    flipped_squares_format_duration(derived.totalSeconds));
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
            error('FlippedSquares:UserAbort', 'Operator pressed ESC or Q.');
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

function showEndScreen(window, cfg, bgColor, trigRect, offRgb, nBad, ...
        nMissed, displayInfo)
Screen('FillRect', window, bgColor);
Screen('TextFont', window, 'Arial');
Screen('TextSize', window, cfg.textSize);
message = sprintf(['Finished. Thank you!\n\n\n' ...
    'Timing checks outside tolerance: %d   Missed flips: %d\n' ...
    'Measured refresh: %.3f Hz'], nBad, nMissed, displayInfo.measured_fps);
DrawFormattedText(window, message, 'center', 'center', cfg.textColor, ...
    80, [], [], 1.4);
Screen('FillRect', window, offRgb, trigRect);
Screen('Flip', window);
end

%% =======================================================================
%  Psychtoolbox / DataPixx setup and cleanup
%  =======================================================================
function preparePsychtoolboxRuntime()
% Make GStreamer/libusb visible to the PTB MEX loader on Windows when the
% user's startup.m omitted PsychStartup (same as arabic_localizer).
if ~isempty(which('PsychStartup'))
    PsychStartup();
end
end

function assertPsychtoolboxAvailable(cfg)
required = {'Screen', 'PsychDefaultSetup', 'GetSecs', 'WaitSecs', ...
    'KbQueueCreate', 'KbQueueCheck', 'KbQueueFlush', 'DrawFormattedText'};
for k = 1:numel(required)
    if isempty(which(required{k}))
        error('FlippedSquares:MissingPsychtoolbox', ...
            'Psychtoolbox function %s is not on the MATLAB path.', ...
            required{k});
    end
end
if cfg.useDataPixx && isempty(which('Datapixx'))
    error('FlippedSquares:MissingDataPixx', ...
        'Production mode requires the Datapixx MATLAB function.');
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
hardwareInfo = struct();
hardwareInfo.requested = logical(cfg.useDataPixx);
hardwareInfo.opened = false;
hardwareInfo.pixel_mode_enabled = false;
hardwareInfo.pixel_mode_was_enabled = false;
hardwareInfo.dlp_sequence_program = NaN;
hardwareInfo.trigger_mode = 'single_channel_pixel_mode';
hardwareInfo.emergency_quiesce_attempted = false;
hardwareInfo.emergency_quiesce_succeeded = false;
end

function hardwareInfo = initializeDataPixx(hardwareInfo)
% Pixel mode stays DISABLED while the instruction screen is visible.
Datapixx('Open');
hardwareInfo.opened = true;
Datapixx('SetPropixxDlpSequenceProgram', 0);
Datapixx('DisablePixelMode');
Datapixx('RegWr');
hardwareInfo.dlp_sequence_program = 0;
fprintf('DataPixx opened with pixel mode disabled for instructions.\n');
end

function enableDataPixxPixelMode()
Datapixx('EnablePixelMode');
Datapixx('RegWrRd');
fprintf('DataPixx pixel mode enabled.\n');
end

function disableDataPixxPixelMode()
Datapixx('DisablePixelMode');
Datapixx('RegWr');
fprintf('DataPixx pixel mode disabled.\n');
end

function [window, windowRect, displayInfo] = openExperimentWindow(cfg, bgColor)
previousSkipSyncTests = Screen('Preference', 'SkipSyncTests');
previousVisualDebugLevel = Screen('Preference', 'VisualDebugLevel');
try
    Screen('Preference', 'SkipSyncTests', double(cfg.skipSyncTests));
    % Level 1: no Psychtoolbox splash/test screens on the projector (a
    % bright start-up screen is a luminance step); warnings still print.
    Screen('Preference', 'VisualDebugLevel', 1);
    screenNumber = max(Screen('Screens'));
    screenRect = Screen('Rect', screenNumber);
    if cfg.fullScreen
        requestedRect = [];
    else
        w = min(cfg.windowSizePx(1), screenRect(3) - 100);
        h = min(cfg.windowSizePx(2), screenRect(4) - 100);
        requestedRect = CenterRectOnPointd([0 0 w h], ...
            screenRect(3) / 2, screenRect(4) / 2);
    end
    PsychImaging('PrepareConfiguration');
    [window, windowRect] = PsychImaging('OpenWindow', screenNumber, ...
        bgColor, requestedRect);
    Screen('BlendFunction', window, 'GL_SRC_ALPHA', 'GL_ONE_MINUS_SRC_ALPHA');
    Priority(MaxPriority(window));

    ifi = Screen('GetFlipInterval', window);
    displayInfo = struct();
    displayInfo.screen_number = screenNumber;
    displayInfo.screen_rect = screenRect;
    % Degrees are converted with the FULL screen width so debug windows
    % show the same pixel sizes as production.
    displayInfo.screen_width_px = screenRect(3) - screenRect(1);
    displayInfo.window_rect = windowRect;
    displayInfo.ifi = ifi;
    displayInfo.measured_fps = 1 / ifi;
    displayInfo.nominal_fps = Screen('FrameRate', window);
    displayInfo.expected_refresh_hz = cfg.expectedRefreshHz;
    displayInfo.full_screen = cfg.fullScreen;
    displayInfo.skip_sync_tests = cfg.skipSyncTests;
    displayInfo.viewing_distance_cm = cfg.viewingDistanceCm;
    displayInfo.screen_width_cm = cfg.screenWidthCm;
    displayInfo.display_gamma = cfg.displayGamma;
    displayInfo.previous_skip_sync_tests = previousSkipSyncTests;
    displayInfo.previous_visual_debug_level = previousVisualDebugLevel;

    if cfg.requireExpectedRefresh && abs(displayInfo.measured_fps - ...
            cfg.expectedRefreshHz) > cfg.refreshToleranceHz
        error('FlippedSquares:WrongRefreshRate', ...
            ['Production requires %.1f Hz (+/- %.1f) but Psychtoolbox ' ...
            'measured %.3f Hz. Configure the PROPixx, then restart.'], ...
            cfg.expectedRefreshHz, cfg.refreshToleranceHz, ...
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
% Slowly lower the whole screen from grey to black before the window
% closes, so closing never produces an abrupt full-field luminance step.
% Set the projector's desktop background to black (see README).
if isempty(window)
    return
end
try
    ifi = Screen('GetFlipInterval', window);
    nFrames = max(1, round(cfg.fadeOutSeconds / ifi));
    for k = 1:nFrames
        level = round(bgColor * (1 - k / nFrames));
        Screen('FillRect', window, level);
        Screen('FillRect', window, [0 0 0], ...
            [0 0 cfg.triggerRectSizePx cfg.triggerRectSizePx]);
        Screen('Flip', window);
    end
catch
end
end

function hardwareInfo = emergencyQuiesce(window, cfg, hardwareInfo, bgColor)
% Remove the pattern and clear the trigger pixel immediately.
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

function cleanupExperiment(window, textures, displayInfo, cfg, ...
        keyboardCleanupRequired, ~)
% Idempotent best-effort cleanup for success, abort, and crash.
if cfg.useDataPixx
    try
        if ~isempty(window)
            % Black (not grey): the screen has already faded to black, and
            % a black frame also clears the trigger pixel.
            Screen('FillRect', window, [0 0 0]);
            Screen('Flip', window);
        end
    catch
    end
    try
        Datapixx('DisablePixelMode');
        Datapixx('RegWr');
    catch
    end
    try
        Datapixx('Close');
    catch
    end
end
try
    if ~isempty(textures)
        Screen('Close', textures);
    end
catch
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
        Screen('Preference', 'SkipSyncTests', ...
            displayInfo.previous_skip_sync_tests);
        Screen('Preference', 'VisualDebugLevel', ...
            displayInfo.previous_visual_debug_level);
    end
catch
end
end

%% =======================================================================
%  Files
%  =======================================================================
function names = saveStimulusImages(paths, imageA, imageB, info)
% Save the exact images shown into <bids>/stimuli/task-flippedsquares/.
% The name encodes every property, so identical settings share one file.
if info.fullScreen
    stem = sprintf('fullscreen_check-%dpx_contrast-%03d_px-%dx%d_gamma-%03d', ...
        info.checkPx, round(1000 * info.actualContrast), info.widthPx, ...
        info.heightPx, round(100 * info.displayGamma));
else
    stem = sprintf('checks-%d_contrast-%03d_px-%d_gamma-%03d', ...
        info.checksPerSide, round(1000 * info.actualContrast), ...
        info.squarePx, round(100 * info.displayGamma));
end
names = cell(2, 1);
images = {imageA, imageB};
letters = {'a', 'b'};
for k = 1:2
    fileName = sprintf('%s_pattern-%s.png', stem, letters{k});
    fullPath = fullfile(paths.stimDir, fileName);
    if exist(fullPath, 'file') ~= 2
        imwrite(images{k}, fullPath);
    end
    names{k} = [paths.stimRelDir '/' fileName];
end
end

function exists = runOutputExists(paths)
exists = exist(paths.events, 'file') == 2 || ...
    exist(paths.beh, 'file') == 2 || ...
    exist(paths.snapshot, 'file') == 2 || ...
    exist(paths.consoleLog, 'file') == 2;
end

function reserveConsoleLog(filePath)
if exist(filePath, 'file') == 2
    error('FlippedSquares:ConsoleLogCollision', ...
        'Refusing to append to an existing console log: %s', filePath);
end
fid = fopen(filePath, 'w', 'n', 'UTF-8');
if fid == -1
    error('FlippedSquares:CannotCreateConsoleLog', ...
        'Could not create the console log: %s', filePath);
end
fclose(fid);
end

function schedule = emptySchedule()
schedule = struct();
schedule.presentation_index = zeros(0, 1);
schedule.condition_index = zeros(0, 1);
schedule.trial_type = cell(0, 1);
schedule.trigger_channel = zeros(0, 1);
schedule.trigger_rgb_r = zeros(0, 1);
schedule.trigger_rgb_g = zeros(0, 1);
schedule.trigger_rgb_b = zeros(0, 1);
schedule.stim_file = cell(0, 1);
schedule.planned_onset_from_run_start = zeros(0, 1);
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
% Setup window: subject/session/run, preset, and run parameters.  The run
% length is recomputed and shown every time a value changes; Start stays
% disabled while any value is invalid or outside the safety limits.
spec = [];
modeValues = {'production', 'nohardware', 'debug'};
modeLabels = { ...
    'Production:  DataPixx triggers ON,  full screen,  120 Hz required', ...
    'Full rehearsal:  DataPixx OFF,  full screen', ...
    'Debug:  DataPixx OFF,  windowed,  visible 50 px trigger patch'};
projectRoot = fileparts(mfilename('fullpath'));
cfg0 = flipped_squares_config('production');
s = cfg0.safety;
bg = [0.94 0.94 0.94];
runManuallyEdited = false;
accepted = false;

fig = figure('Name', 'MEG Flipped Squares', 'NumberTitle', 'off', ...
    'MenuBar', 'none', 'ToolBar', 'none', 'Resize', 'off', ...
    'Visible', 'off', 'Color', bg, 'Units', 'pixels', ...
    'Position', [100 100 860 850], 'WindowStyle', 'normal', ...
    'CloseRequestFcn', @onCancel, 'KeyPressFcn', @onKey);
movegui(fig, 'center');

uiLabel(fig, [30 802 800 34], cfg0.taskLongName, 17, 'bold', 'center');
uiLabel(fig, [30 778 800 22], ['Passive viewing. Values outside the ' ...
    'limits cannot be started.'], 10, 'normal', 'center');

% --- Identity row --------------------------------------------------------
uiLabel(fig, [30 730 70 24], 'Subject', 11, 'normal', 'left');
subjectEdit = uiEdit(fig, [100 730 150 28], '', @onIdentityChanged);
uiLabel(fig, [275 730 70 24], 'Session', 11, 'normal', 'left');
sessionEdit = uiEdit(fig, [345 730 70 28], '01', @onIdentityChanged);
uiLabel(fig, [440 730 40 24], 'Run', 11, 'normal', 'left');
runEdit = uiEdit(fig, [480 730 60 28], '1', @onRunEdited);
runHint = uiLabel(fig, [550 730 290 24], '(next free run suggested)', 9, ...
    'normal', 'left');

uiLabel(fig, [30 688 70 24], 'Preset', 11, 'normal', 'left');
modePopup = uicontrol(fig, 'Style', 'popupmenu', 'Units', 'pixels', ...
    'Position', [100 688 730 28], 'String', modeLabels, 'Value', 1, ...
    'FontName', 'Arial', 'FontSize', 10, 'BackgroundColor', [1 1 1], ...
    'Callback', @onIdentityChanged);

% --- Participant profile ---------------------------------------------------
% Epilepsy-safe is the default.  Full screen can only be ticked after the
% operator has confirmed the participant does not have epilepsy.
profilePanel = uipanel(fig, 'Title', 'Participant', 'Units', 'pixels', ...
    'Position', [30 595 800 82], 'BackgroundColor', bg, ...
    'FontName', 'Arial', 'FontSize', 10, 'FontWeight', 'bold');
epilepsyBox = uicontrol(profilePanel, 'Style', 'checkbox', ...
    'Units', 'pixels', 'Position', [12 34 776 24], 'Value', ...
    cfg0.defaults.epilepsySafe, 'BackgroundColor', bg, ...
    'FontName', 'Arial', 'FontSize', 10, 'String', ['Participant has ' ...
    '(or may have) photosensitive epilepsy: all safety limits, small ' ...
    'central square'], 'Callback', @onEpilepsyToggled);
fullScreenBox = uicontrol(profilePanel, 'Style', 'checkbox', ...
    'Units', 'pixels', 'Position', [12 8 776 24], 'Value', ...
    cfg0.defaults.fullScreen, 'BackgroundColor', bg, ...
    'FontName', 'Arial', 'FontSize', 10, 'String', ['Full-screen ' ...
    'checkerboard (only for participants WITHOUT epilepsy)'], ...
    'Callback', @onParamChanged);

% --- Parameters ----------------------------------------------------------
paramPanel = uipanel(fig, 'Title', 'Run parameters', 'Units', 'pixels', ...
    'Position', [30 300 430 285], 'BackgroundColor', bg, ...
    'FontName', 'Arial', 'FontSize', 10, 'FontWeight', 'bold');
fields = { ...
    'nReversals',      'Number of reversals',     sprintf('even, %d-%d', s.minReversals, s.maxReversals); ...
    'reversalRateHz',  'Reversals per second',    sprintf('%.1f-%.1f', s.minReversalRateHz, s.maxReversalRateHz); ...
    'contrast',        'Contrast (0-1)',          sprintf('%.2f-%.2f', s.minContrast, s.maxContrast); ...
    'squareSizeDeg',   'Square size (deg)',       sprintf('<= %.1f', s.maxSquareSizeDeg); ...
    'checksPerSide',   'Checks per side',         sprintf('even, 2-%d', s.maxChecksPerSide); ...
    'checkSizeDeg',    'Check size, full screen (deg)', sprintf('%.1f-%.0f', s.minCheckSizeDeg, s.maxCheckSizeDeg); ...
    'rampSeconds',     'Fade in / out (s)',       sprintf('0-%.1f', s.maxRampSeconds)};
paramEdits = struct();
for k = 1:size(fields, 1)
    y = 225 - (k - 1) * 33;
    uiLabel(paramPanel, [12 y 190 24], fields{k, 2}, 10, 'normal', 'left');
    paramEdits.(fields{k, 1}) = uiEdit(paramPanel, [205 y 80 28], ...
        num2str(cfg0.defaults.(fields{k, 1})), @onParamChanged);
    uiLabel(paramPanel, [295 y 125 24], fields{k, 3}, 9, 'normal', 'left');
end

% --- Run length summary ----------------------------------------------------
summaryPanel = uipanel(fig, 'Title', 'Planned run', 'Units', 'pixels', ...
    'Position', [475 300 355 285], 'BackgroundColor', bg, ...
    'FontName', 'Arial', 'FontSize', 10, 'FontWeight', 'bold');
durationText = uiLabel(summaryPanel, [10 220 335 40], '', 20, 'bold', 'center');
detailsText = uiLabel(summaryPanel, [10 8 335 208], '', 9, 'normal', 'left');
set(detailsText, 'FontName', 'Consolas');

% --- Validation messages ---------------------------------------------------
statusPanel = uipanel(fig, 'Title', 'Checks', 'Units', 'pixels', ...
    'Position', [30 95 800 195], 'BackgroundColor', bg, ...
    'FontName', 'Arial', 'FontSize', 10, 'FontWeight', 'bold');
statusText = uiLabel(statusPanel, [12 8 776 162], '', 10, 'normal', 'left');

uiLabel(fig, [30 68 800 20], ['Operator keys: SPACE starts; ESC or Q stops ' ...
    'immediately (grey screen) and saves partial data.'], 9, 'normal', 'center');

uicontrol(fig, 'Style', 'pushbutton', 'Units', 'pixels', ...
    'Position', [30 20 150 38], 'String', 'Preview stimuli', ...
    'FontName', 'Arial', 'FontSize', 10, 'Callback', @onPreview);
uicontrol(fig, 'Style', 'pushbutton', 'Units', 'pixels', ...
    'Position', [190 20 150 38], 'String', 'Restore defaults', ...
    'FontName', 'Arial', 'FontSize', 10, 'Callback', @onDefaults);
startButton = uicontrol(fig, 'Style', 'pushbutton', 'Units', 'pixels', ...
    'Position', [530 20 190 38], 'String', 'Start', ...
    'FontName', 'Arial', 'FontSize', 11, 'FontWeight', 'bold', ...
    'Callback', @onStart);
uicontrol(fig, 'Style', 'pushbutton', 'Units', 'pixels', ...
    'Position', [730 20 100 38], 'String', 'Cancel', ...
    'FontName', 'Arial', 'FontSize', 10, 'Callback', @onCancel);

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

    % ---- callbacks ----------------------------------------------------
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
        set(epilepsyBox, 'Value', cfg0.defaults.epilepsySafe);
        set(fullScreenBox, 'Value', cfg0.defaults.fullScreen);
        refresh();
    end

    function onEpilepsyToggled(varargin)
        if get(epilepsyBox, 'Value') == 0
            answer = questdlg(['Confirm that this participant does NOT ' ...
                'have epilepsy or a history of photosensitivity.' ...
                sprintf('\n\n') 'This removes the small-square limit and ' ...
                'allows the full-screen checkerboard.'], ...
                'Participant without epilepsy', 'Confirm', 'Cancel', ...
                'Cancel');
            if ~strcmp(answer, 'Confirm')
                set(epilepsyBox, 'Value', 1);
            end
        end
        if get(epilepsyBox, 'Value') == 1
            set(fullScreenBox, 'Value', 0);
        end
        refresh();
    end

    function updateEnables()
        epilepsySafe = get(epilepsyBox, 'Value') == 1;
        full = get(fullScreenBox, 'Value') == 1;
        set(fullScreenBox, 'Enable', onOff(~epilepsySafe));
        set(paramEdits.squareSizeDeg, 'Enable', onOff(~full));
        set(paramEdits.checksPerSide, 'Enable', onOff(~full));
        set(paramEdits.checkSizeDeg, 'Enable', onOff(full));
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
                'Participant: %s\nPattern: %s\n\n' ...
                'DataPixx triggers will be sent. Confirm the KIT ' ...
                'recording is running.'], identity.base, ...
                profileText(params), patternText(params)), ...
                'Confirm production run', 'Start', 'Back', 'Back');
            if ~strcmp(answer, 'Start')
                return
            end
        end
        spec = struct('subject', identity.subject, 'session', ...
            identity.session, 'run', identity.run, 'mode', cfgSel.mode, ...
            'params', params);
        accepted = true;
        set(startButton, 'Enable', 'off');
        uiresume(fig);
    end

    function onPreview(varargin)
        cfgSel = flipped_squares_config(modeValues{get(modePopup, 'Value')});
        params = readParams();
        [safeOk, ~, derived] = flipped_squares_check_params(params, cfgSel);
        if ~safeOk
            errordlg(['Fix the run parameters first: the preview only ' ...
                'shows stimuli that are inside the safety limits.'], ...
                'Cannot preview', 'modal');
            return
        end
        try
            if derived.fullScreen
                % Whole projector screen, shown scaled down.
                screenPx = [cfgSel.nominalScreenWidthPx, round( ...
                    cfgSel.nominalScreenWidthPx * cfgSel.screenHeightCm / ...
                    cfgSel.screenWidthCm)];
                [imgA, imgB, info] = flipped_squares_make_images(params, ...
                    cfgSel, screenPx, derived.checkPxEstimate);
                boxW = 480;
                boxH = round(boxW * info.heightPx / info.widthPx);
            else
                [imgA, imgB, info] = flipped_squares_make_images(params, ...
                    cfgSel, max(8, derived.squarePxEstimate));
                boxW = info.squarePx;
                boxH = info.squarePx;
            end
        catch err
            errordlg(err.message, 'Cannot preview', 'modal');
            return
        end
        bgRgb = info.backgroundValue * [1 1 1] / 255;
        figW = max(640, 2 * boxW + 240);
        gap = (figW - 2 * boxW) / 3;
        pv = figure('Name', 'Flipped squares - stimulus preview', ...
            'NumberTitle', 'off', 'MenuBar', 'none', 'ToolBar', 'none', ...
            'Color', bgRgb, 'Units', 'pixels', ...
            'Position', [150 150 figW, boxH + 180]);
        tm = flipped_squares_trigger_map();
        imgs = {imgA, imgB};
        for kk = 1:2
            ax = axes('Parent', pv, 'Units', 'pixels', 'Position', ...
                [gap + (kk - 1) * (boxW + gap), 100, boxW, boxH]); %#ok<LAXES>
            image(ax, imgs{kk});
            axis(ax, 'image', 'off');
            hold(ax, 'on');
            plot(ax, info.widthPx / 2 + 0.5, info.heightPx / 2 + 0.5, 'o', ...
                'MarkerSize', 5, 'MarkerFaceColor', ...
                cfgSel.fixationColor / 255, 'MarkerEdgeColor', 'none');
            title(ax, sprintf('%s  (KIT %d)', tm.conditions{kk}, ...
                tm.channels(kk)), 'Interpreter', 'none', 'Color', [0 0 0]);
        end
        uicontrol(pv, 'Style', 'text', 'Units', 'pixels', 'Position', ...
            [10 8 figW - 20, 58], 'BackgroundColor', bgRgb, ...
            'FontName', 'Arial', 'FontSize', 9, 'String', sprintf([ ...
            'Pixel values: background %d, light %d, dark %d (contrast %.3f)\n' ...
            '%s at the KIT projector geometry\nThis monitor''s ' ...
            'size and luminance differ from the PROPixx'], ...
            info.backgroundValue, info.lightValue, info.darkValue, ...
            info.actualContrast, patternText(params)));
    end

    % ---- helpers --------------------------------------------------------
    function suggestRun()
        if runManuallyEdited
            return
        end
        cfgSel = flipped_squares_config(modeValues{get(modePopup, 'Value')});
        try
            sub = flipped_squares_bids_label(get(subjectEdit, 'String'), 'sub');
            ses = flipped_squares_bids_label(get(sessionEdit, 'String'), 'ses');
            nextRun = flipped_squares_next_run(fullfile(projectRoot, ...
                cfgSel.outputRootName), sub, ses, cfgSel);
        catch
            nextRun = 1;
        end
        set(runEdit, 'String', num2str(nextRun));
        set(runHint, 'String', '(next free run suggested)');
    end

    function params = readParams()
        params = struct();
        params.epilepsySafe = double(get(epilepsyBox, 'Value') == 1);
        params.fullScreen = double(get(fullScreenBox, 'Value') == 1);
        for kk = 1:size(fields, 1)
            params.(fields{kk, 1}) = str2double( ...
                get(paramEdits.(fields{kk, 1}), 'String'));
        end
    end

    function [ok, problems, derived, cfgSel, params, identity] = evaluate()
        cfgSel = flipped_squares_config(modeValues{get(modePopup, 'Value')});
        params = readParams();
        [ok, problems, derived] = flipped_squares_check_params(params, cfgSel);
        identity = struct('subject', '', 'session', '', 'run', NaN, 'base', '');
        try
            identity.subject = flipped_squares_bids_label( ...
                get(subjectEdit, 'String'), 'sub');
        catch err
            problems{end + 1} = err.message;
        end
        try
            identity.session = flipped_squares_bids_label( ...
                get(sessionEdit, 'String'), 'ses');
        catch err
            problems{end + 1} = err.message;
        end
        identity.run = str2double(get(runEdit, 'String'));
        if ~(isfinite(identity.run) && identity.run == round(identity.run) ...
                && identity.run >= 1 && identity.run <= 99)
            problems{end + 1} = 'Run must be a whole number 1-99.';
        elseif ~isempty(identity.subject) && ~isempty(identity.session)
            p = flipped_squares_bids_paths(fullfile(projectRoot, ...
                cfgSel.outputRootName), identity.subject, ...
                identity.session, identity.run, cfgSel, false);
            identity.base = p.base;
            if runOutputExists(p)
                problems{end + 1} = sprintf(['%s already exists; use run ' ...
                    '%d.'], p.base, flipped_squares_next_run( ...
                    p.root, identity.subject, identity.session, cfgSel));
            end
        end
        ok = isempty(problems);
    end

    function refresh()
        updateEnables();
        [ok, problems, derived, cfgSel, params, identity] = evaluate();
        if isfield(derived, 'totalSeconds')
            set(durationText, 'String', ['Run length: ' ...
                flipped_squares_format_duration(derived.totalSeconds)]);
            tm = flipped_squares_trigger_map();
            if derived.fullScreen
                fieldLine = sprintf('Pattern:    FULL SCREEN, %.0f x %.0f deg', ...
                    derived.fieldDeg(1), derived.fieldDeg(2));
            else
                fieldLine = sprintf('Square:     ~%d px, %.1f cm, %.1f%% screen', ...
                    derived.squarePxEstimate, derived.squareCm, ...
                    100 * derived.fractionOfScreenArea);
            end
            checkLine = sprintf('Check size: %.2f deg (~%d px) = %.2f c/deg', ...
                derived.checkSizeDeg, derived.checkPxEstimate, ...
                derived.cyclesPerDeg);
            set(detailsText, 'String', sprintf([ ...
                '%d reversals at %g /s, abrupt\n' ...
                '%.1f s grey + %.2f s fade in\n' ...
                '... %s reversing ...\n' ...
                '%.2f s fade out + %.1f s grey\n\n' ...
                'To A:   %4d x  (KIT %d)\n' ...
                'To B:   %4d x  (KIT %d)\n' ...
                'Fade in/out:  KIT %d / %d\n' ...
                'Run start/end: KIT %d / %d\n\n' ...
                'Changes/s:  %.2f per check (limit %.1f)\n' ...
                '%s\n' ...
                '%s\n' ...
                'Output:     %s/'], ...
                params.nReversals, params.reversalRateHz, ...
                cfgSel.preRunBaselineSeconds, params.rampSeconds, ...
                flipped_squares_format_duration((params.nReversals + 1) ...
                * derived.periodSeconds), params.rampSeconds, ...
                cfgSel.postRunBaselineSeconds, derived.nToA, ...
                tm.channels(1), derived.nToB, tm.channels(2), ...
                tm.fadeIn.channel, tm.fadeOut.channel, ...
                tm.runStart.channel, tm.runEnd.channel, ...
                derived.transitionsPerSecond, ...
                cfgSel.safety.maxReversalRateHz, fieldLine, checkLine, ...
                cfgSel.outputRootName));
        else
            set(durationText, 'String', 'Run length: -');
            set(detailsText, 'String', 'Enter a number in every field.');
        end
        if ok
            set(statusText, 'ForegroundColor', [0 0.45 0], 'String', ...
                sprintf(['OK. All values are inside the limits.\n' ...
                'Participant: %s\nPattern: %s\n\nWill save %s in %s/ ' ...
                '(BIDS).'], profileText(params), patternText(params), ...
                identity.base, cfgSel.outputRootName));
            set(startButton, 'Enable', 'on');
        else
            set(statusText, 'ForegroundColor', [0.75 0 0], 'String', ...
                strjoin(cellfun(@(t) ['- ' t], problems, ...
                'UniformOutput', false), sprintf('\n')));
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
h = uicontrol(parent, 'Style', 'text', 'Units', 'pixels', ...
    'Position', position, 'String', text, 'FontName', 'Arial', ...
    'FontSize', fontSize, 'FontWeight', weight, ...
    'HorizontalAlignment', align, 'BackgroundColor', background);
end

function h = uiEdit(parent, position, text, callback)
h = uicontrol(parent, 'Style', 'edit', 'Units', 'pixels', ...
    'Position', position, 'String', text, 'FontName', 'Arial', ...
    'FontSize', 11, 'HorizontalAlignment', 'left', ...
    'BackgroundColor', [1 1 1], 'Callback', callback);
end

function value = onOff(enabled)
if enabled
    value = 'on';
else
    value = 'off';
end
end

function text = profileText(params)
if params.epilepsySafe == 1
    text = 'epilepsy-safe (all photosensitivity limits)';
else
    text = 'without epilepsy (confirmed by operator)';
end
end

function text = patternText(params)
if params.fullScreen == 1
    text = sprintf('full screen, %.2f deg checks', params.checkSizeDeg);
else
    text = sprintf('%.1f deg square, %d x %d checks', ...
        params.squareSizeDeg, params.checksPerSide, params.checksPerSide);
end
end
