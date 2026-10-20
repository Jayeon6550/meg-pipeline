function main(varargin)
%MAIN Run the Arabic language localizer in the KIT MEG laboratory.
%
% Interactive launcher (recommended; production preset selected):
%   main
%   main([], 'debug')            % launcher with another preset selected
%
% Scripted launch (bypasses the launcher; the limits are still enforced):
%   spec = struct('subject', 'P01', 'session', '01', 'mode', 'debug');
%   spec.params = struct('nPasses', 1);   % optional overrides
%   main(spec)                            % run number = next free
%
% Short forms (session 01, next free run):
%   main('P01')                  % production: DataPixx + 120 Hz
%   main('P01', 'nohardware')    % full rehearsal without DataPixx
%   main('P01', 'debug')         % windowed 16-presentation rehearsal
%   main('P01', 'visual')        % MATLAB figure; no DataPixx or PTB MEX
%
% Headless manifest/randomization test:
%   main('validate')   or   main([], 'validate')
%
% The participant passively views Arabic words, Arabic nonwords, faces, and
% houses.  No participant response is required.  Interactive modes use SPACE
% to start and ESC/Q to abort.  Visual mode auto-starts without keyboard I/O.
% Output is BIDS (sub/ses/task/run) below data/ (production) or
% data_rehearsal/ (all other presets).

if nargin >= 1 && isstruct(varargin{1})
    runExperiment(varargin{1});
    return
end
subjectArg = [];
if nargin >= 1
    subjectArg = varargin{1};
end
presetMode = "production";
if nargin >= 2 && ~isempty(varargin{2})
    presetMode = normalizeMode(varargin{2});
elseif nargin == 1 && (ischar(subjectArg) || isstring(subjectArg)) && ...
        strcmpi(strtrim(char(subjectArg)), 'validate')
    presetMode = "validate";
    subjectArg = [];
end
if presetMode == "validate"
    self_test();
    return
end
if isempty(subjectArg)
    spec = launchSetupWindow(char(presetMode));
    if isempty(spec)
        fprintf('Arabic language localizer cancelled before startup.\n');
        return
    end
else
    spec = struct('subject', subjectArg, 'session', '01', ...
        'mode', char(presetMode));
end
runExperiment(spec);
end

function runExperiment(spec)
if ~isfield(spec, 'mode') || isempty(spec.mode)
    spec.mode = 'production';
end
mode = normalizeMode(spec.mode);
if mode == "validate"
    error('ArabicLocalizer:InvalidMode', ...
        'Use main(''validate'') for the self-test.');
end
cfg = arabic_localizer_config(mode);
triggerMap = meg_trigger_map();
projectRoot = fileparts(mfilename('fullpath'));
manifestPath = fullfile(projectRoot, 'stimuli', 'stimulus_manifest.csv');

% Run parameters: defaults, overridden by the launcher or spec.params, then
% checked against cfg.safety before anything is created on disk.
params = cfg.defaults;
if isfield(spec, 'params') && isstruct(spec.params)
    names = fieldnames(spec.params);
    for k = 1:numel(names)
        if ~isfield(params, names{k})
            error('ArabicLocalizer:UnknownParameter', ...
                'Unknown run parameter "%s".', names{k});
        end
        params.(names{k}) = spec.params.(names{k});
    end
end
[paramsOk, problems] = arabic_localizer_check_params(params, cfg, ...
    countItemsPerCondition(manifestPath));
if ~paramsOk
    error('ArabicLocalizer:InvalidParameters', ...
        'Run refused:\n  - %s', strjoin(problems, sprintf('\n  - ')));
end
cfg.nPasses = params.nPasses;
cfg.stimulusSeconds = params.stimulusSeconds;
cfg.blankSeconds = params.blankSeconds;
cfg.rampSeconds = params.rampSeconds;

% BIDS identity and output paths.
if ~isfield(spec, 'subject') || isempty(spec.subject)
    error('ArabicLocalizer:MissingSubject', 'spec.subject is required.');
end
subject = arabic_localizer_bids_label(spec.subject, 'sub');
session = '01';
if isfield(spec, 'session') && ~isempty(spec.session)
    session = spec.session;
end
session = arabic_localizer_bids_label(session, 'ses');
bidsRoot = fullfile(projectRoot, cfg.outputRootName);
if isfield(spec, 'run') && ~isempty(spec.run)
    runNumber = spec.run;
else
    runNumber = arabic_localizer_next_run(bidsRoot, subject, session, cfg);
end
paths = arabic_localizer_bids_paths(bidsRoot, subject, session, ...
    runNumber, cfg, false);
if runOutputExists(paths)
    error('ArabicLocalizer:RunExists', ...
        '%s already exists. Use run %d.', paths.base, ...
        arabic_localizer_next_run(bidsRoot, subject, session, cfg));
end
paths = arabic_localizer_bids_paths(bidsRoot, subject, session, ...
    runNumber, cfg, true, projectRoot);
files = paths.files;
subjectId = subject;
runTimestamp = char(datetime('now', 'Format', 'yyyy-MM-dd''T''HH:mm:ss'));
reserveConsoleLog(files.consoleLog);

% These placeholders let a schedule-generation failure still write a crash
% snapshot, a header-only event table/sidecar, and the per-run console log.
manifest = table();
manifestReport = struct();
schedule = emptyRecoverySchedule();
rngStateBeforeSchedule = rng;
rngStateAfterSchedule = rng;

runInfo = struct();
runInfo.subject_id = subject;
runInfo.session_id = session;
runInfo.run_number = runNumber;
runInfo.mode = cfg.mode;
runInfo.run_timestamp = runTimestamp;
runInfo.run_base_name = paths.base;
runInfo.bids_root = bidsRoot;
runInfo.params = params;
runInfo.code_version = cfg.codeVersion;
runInfo.project_root = projectRoot;
runInfo.manifest_path = manifestPath;
runInfo.console_log_path = files.consoleLog;
runInfo.planned_presentations = NaN;
runInfo.planned_stimulus_sequence_seconds = NaN;
runInfo.planned_total_seconds = NaN;
runInfo.created_at = datetime('now');
runInfo.run_start_trigger_onset = NaN;
runInfo.run_start_trigger_off = NaN;
runInfo.run_start_trigger_pulse_duration = NaN;
runInfo.run_start_trigger_pulse_timing_ok = false;
runInfo.run_start_trigger_drawn = false;
runInfo.run_start_trigger_emitted = false;
runInfo.first_planned_stimulus_onset = NaN;
runInfo.first_actual_stimulus_onset = NaN;
runInfo.experiment_end = NaN;
runInfo.actual_stimulus_sequence_seconds = NaN;

displayInfo = struct();
hardwareInfo = initialHardwareInfo(cfg);
window = [];
textureHandles = [];
currentTrial = 0;
lastTriggeredTrial = 0;   % last trial whose trigger frame was flipped
errorReport = '';
keyboardCleanupRequired = false;

try
    diary(files.consoleLog);
    % onCleanup guarantees the diary is flushed and closed even if a later
    % recovery or cleanup operation itself throws unexpectedly.
    consoleLogGuard = onCleanup(@() diary('off'));
    fprintf('\nArabic language localizer\n');
    fprintf('  Started: %s\n', ...
        char(datetime('now', 'Format', 'yyyy-MM-dd HH:mm:ss')));
    fprintf('  Subject: %s   Session: %s   Run: %02d\n', subjectId, ...
        session, runNumber);
    fprintf('  Mode: %s\n', cfg.mode);
    fprintf('  Code version: %s\n', cfg.codeVersion);
    fprintf('  Passes: %d   Image: %.2f s   Blank: %.2f s   Fade: %.2f s\n', ...
        cfg.nPasses, cfg.stimulusSeconds, cfg.blankSeconds, cfg.rampSeconds);
    fprintf('  Output: %s (%s)\n', bidsRoot, paths.base);

    manifest = readtable(manifestPath, 'TextType', 'string', ...
        'Encoding', 'UTF-8', 'VariableNamingRule', 'preserve');
    manifestReport = validate_arabic_localizer_manifest( ...
        manifest, projectRoot);

    % Save the RNG state immediately before schedule generation.  Together
    % with the realized schedule, this makes randomization auditable.  This
    % work is inside the diary-protected try block so setup failures are logged.
    rng('shuffle');
    rngStateBeforeSchedule = rng;
    schedule = build_arabic_localizer_schedule(manifest, cfg, triggerMap);
    rngStateAfterSchedule = rng;
    schedule = initializeResultColumns(schedule, cfg);
    runInfo.planned_presentations = height(schedule);
    runInfo.planned_stimulus_sequence_seconds = height(schedule) * ...
        (cfg.stimulusSeconds + cfg.blankSeconds);
    runInfo.planned_total_seconds = cfg.preRunBlankSeconds + ...
        runInfo.planned_stimulus_sequence_seconds;

    fprintf('  Presentations: %d\n', height(schedule));
    fprintf('  DataPixx requested: %d\n', cfg.useDataPixx);
    fprintf('  Psychtoolbox Screen requested: %d\n', ...
        cfg.usePsychtoolboxScreen);
    fprintf('  PsychHID keyboard queue: %d\n', ...
        cfg.usePsychHIDKeyboardQueue);
    fprintf('  Console log: %s\n\n', files.consoleLog);

    saveExperimentSnapshot(files, 'initialized', cfg, runInfo, displayInfo, ...
        hardwareInfo, triggerMap, manifestReport, manifest, schedule, ...
        rngStateBeforeSchedule, rngStateAfterSchedule, currentTrial, ...
        errorReport);

    if ~cfg.usePsychtoolboxScreen
        % The local visual preview deliberately stays outside Psychtoolbox.
        % This makes it usable on development computers where Screen or
        % PsychHID cannot load because their native dependencies are absent.
        [schedule, displayInfo, runInfo, currentTrial, previewError] = ...
            runMatlabFigurePreview(schedule, projectRoot, cfg, ...
            triggerMap, runInfo);
        if ~isempty(previewError)
            throw(previewError);
        end

        saveExperimentSnapshot(files, 'final', cfg, runInfo, displayInfo, ...
            hardwareInfo, triggerMap, manifestReport, manifest, schedule, ...
            rngStateBeforeSchedule, rngStateAfterSchedule, currentTrial, '');

        fprintf('\nArabic language localizer visual preview finished.\n');
        fprintf('  Presentations: %d\n', height(schedule));
        fprintf('  Timing: illustrative MATLAB-figure timing only\n');
        fprintf('  MAT snapshot: %s\n', files.final.mat);
        fprintf('  Trial TSV: %s\n', files.final.trials);
        fprintf('  Events TSV: %s\n', files.final.events);
        fprintf('  Events JSON: %s\n', files.final.eventsJson);
        fprintf('  Console log: %s\n\n', files.consoleLog);
        clear consoleLogGuard
        return
    end

    preparePsychtoolboxRuntime(cfg);
    assertPsychtoolboxAvailable(cfg);
    if cfg.usePsychHIDKeyboardQueue
        % Level 1 unifies key names while retaining the 0--255 RGB range.
        PsychDefaultSetup(1);
        % From this point onward, cleanup may safely call PsychHID helpers.
        % Keeping this false when AssertOpenGL fails avoids misleading
        % secondary libusb warnings during recovery from a Screen failure.
        keyboardCleanupRequired = true;
        configureKeyboard();
        ListenChar(-1);
    else
        % Level 0 validates Screen/OpenGL without touching keyboard helpers.
        PsychDefaultSetup(0);
        fprintf(['PsychHID keyboard input disabled; visual preview will ' ...
            'auto-start after %.1f s.\n'], cfg.autoStartDelaySeconds);
    end
    HideCursor();

    if cfg.useDataPixx
        hardwareInfo = initializeDataPixx(hardwareInfo);
    end

    [window, windowRect, displayInfo] = openExperimentWindow(cfg);
    % A visible cursor at the projector's top-left pixel would raise
    % trigger lines: hide it on the stimulus screen and park it centrally.
    HideCursor(displayInfo.screen_number);
    try
        [mouseX, mouseY] = RectCenter(windowRect);
        SetMouse(round(mouseX), round(mouseY), window);
    catch
    end
    fprintf('Stimulus display: PTB Screen %d, %d x %d at %.3f Hz.\n', ...
        displayInfo.screen_number, displayInfo.width_px, ...
        displayInfo.height_px, displayInfo.measured_fps);
    fixationRects = fixationCrossRects(windowRect, cfg);
    displayInfo.fixation_rects = fixationRects;
    triggerRect = [0 0 cfg.triggerRectSizePx cfg.triggerRectSizePx];
    displayInfo.trigger_rect = triggerRect;
    textureHandles = preloadTextures(window, manifest, projectRoot, cfg);
    destinationRect = centeredTextureRect(windowRect, cfg.textureSizePx);
    displayInfo.stimulus_rect = destinationRect;

    % Raised-cosine onset/offset ramps (see cfg.rampSeconds).
    nRamp = round(cfg.rampSeconds / displayInfo.ifi);
    rampAlphas = 0.5 * (1 - cos(pi * (1:nRamp) / (nRamp + 1)));
    if nRamp > 0
        onAlphas = [rampAlphas, 1];
    else
        onAlphas = [1, 1];  % 2nd frame = same image with trigger cleared
    end
    offAlphas = fliplr(rampAlphas);
    if round(cfg.stimulusSeconds / displayInfo.ifi) < 2 * nRamp + 2
        error('ArabicLocalizer:RampTooLong', ...
            ['cfg.rampSeconds = %.3f s (%d frames) does not fit twice in ' ...
            'the %.3f s stimulus.'], cfg.rampSeconds, nRamp, ...
            cfg.stimulusSeconds);
    end
    displayInfo.ramp_frames = nRamp;
    displayInfo.actual_ramp_seconds = nRamp * displayInfo.ifi;
    displayInfo.ramp_alphas = rampAlphas;

    startMessage = startScreenMessage(cfg, height(schedule));
    fadeTextScreen(window, startMessage, 90, 0, 1, triggerRect, cfg, ...
        displayInfo.ifi);
    waitForOperatorStartOrAbort(cfg);
    fadeTextScreen(window, startMessage, 90, 1, 0, triggerRect, cfg, ...
        displayInfo.ifi);
    drawBlankFrame(window, triggerRect, triggerMap.offRgb, ...
        fixationRects, cfg);
    Screen('Flip', window);

    % The introduction is always shown with pixel mode disabled.  The pixel
    % currently on screen is black, so enabling pixel mode cannot create a
    % false event before the first intentional trigger.
    if cfg.useDataPixx
        enableDataPixxPixelMode();
        hardwareInfo.pixel_mode_enabled = true;
        hardwareInfo.pixel_mode_was_enabled = true;
        WaitSecs(0.1);
    end

    % Trigger-free warm-up frames (fixation, black trigger pixel).  The
    % first flips after the start screen can return a bad timestamp on the
    % stimulus PC (PTB "beamposition timestamping computed an impossible
    % stimulus onset"); these frames absorb it before the run-start pulse.
    for warmupFrame = 1:cfg.warmupFrames
        drawBlankFrame(window, triggerRect, triggerMap.offRgb, ...
            fixationRects, cfg);
        flipAtTarget(window, 0, displayInfo.ifi);
    end

    % Mark the start of the two-second pre-run fixation baseline on channel 228.
    drawBlankFrame(window, triggerRect, triggerMap.runStart.rgb, ...
        fixationRects, cfg);
    [runStartVbl, ~, ~, ~, ~, ~] = flipAtTarget(window, 0, ...
        displayInfo.ifi);
    drawBlankFrame(window, triggerRect, triggerMap.offRgb, ...
        fixationRects, cfg);
    runStartOffTarget = runStartVbl + ...
        cfg.triggerPulseFrames * displayInfo.ifi;
    [runStartOffVbl, ~, ~, ~, ~, ~] = flipAtTarget(window, ...
        runStartOffTarget, displayInfo.ifi);
    runInfo.run_start_trigger_onset = runStartVbl;
    runInfo.run_start_trigger_drawn = true;
    runInfo.run_start_trigger_emitted = cfg.useDataPixx;
    runInfo.run_start_trigger_off = runStartOffVbl;
    runInfo.run_start_trigger_pulse_duration = runStartOffVbl - runStartVbl;
    runInfo.run_start_trigger_pulse_timing_ok = timingWithinFrames( ...
        runInfo.run_start_trigger_pulse_duration, ...
        cfg.triggerPulseFrames * displayInfo.ifi, displayInfo.ifi, 0.5);
    warnTiming(runInfo.run_start_trigger_pulse_timing_ok, ...
        'run-start trigger pulse', 0, ...
        runInfo.run_start_trigger_pulse_duration, ...
        cfg.triggerPulseFrames * displayInfo.ifi, ...
        0.5 * displayInfo.ifi);
    runInfo.first_planned_stimulus_onset = ...
        runStartVbl + cfg.preRunBlankSeconds;

    presentationOffsets = (0:height(schedule) - 1)' * ...
        (cfg.stimulusSeconds + cfg.blankSeconds);
    schedule.planned_stimulus_onset = ...
        runInfo.first_planned_stimulus_onset + presentationOffsets;
    schedule.planned_blank_onset = ...
        schedule.planned_stimulus_onset + cfg.stimulusSeconds;

    % Overwrite the early snapshot with the exact absolute schedule before
    % the first stimulus.  This remains useful if startup later fails.
    saveExperimentSnapshot(files, 'initialized', cfg, runInfo, displayInfo, ...
        hardwareInfo, triggerMap, manifestReport, manifest, schedule, ...
        rngStateBeforeSchedule, rngStateAfterSchedule, currentTrial, '');

    for trial = 1:height(schedule)
        currentTrial = trial;
        schedule.status(trial) = "running";
        checkForAbort(cfg);

        triggerRgb = [schedule.trigger_rgb_r(trial), ...
            schedule.trigger_rgb_g(trial), schedule.trigger_rgb_b(trial)];
        trialTexture = textureHandles(schedule.manifest_index(trial));
        plannedStimulusOnset = schedule.planned_stimulus_onset(trial);
        % Onset ramp: the trigger is on the first (faint) ramp frame only.
        drawStimulusFrame(window, ...
            trialTexture, ...
            destinationRect, triggerRect, triggerRgb, cfg, ...
            onAlphas(1), fixationRects);
        Screen('DrawingFinished', window);
        [stimulusVbl, stimulusOnsetTime, stimulusFlipTime, missed, ...
                stimulusFlipCall, stimulusFlipReturn] = ...
            flipAtTarget(window, plannedStimulusOnset, ...
            displayInfo.ifi);
        lastTriggeredTrial = trial;   % trigger is out: must be logged

        % Clear the trigger on the next refresh before updating the MATLAB
        % trial table. Table assignments and timing checks can take longer
        % than the 8.33 ms available for a one-frame pulse.
        triggerOffDrawStart = GetSecs();
        drawStimulusFrame(window, trialTexture, ...
            destinationRect, triggerRect, triggerMap.offRgb, cfg, ...
            onAlphas(2), fixationRects);
        Screen('DrawingFinished', window);
        triggerOffDrawingFinished = GetSecs();
        triggerOffTarget = stimulusVbl + ...
            cfg.triggerPulseFrames * displayInfo.ifi;
        [triggerOffVbl, ~, ~, triggerOffMissed, ...
                triggerOffFlipCall, triggerOffFlipReturn] = ...
            flipAtTarget(window, triggerOffTarget, displayInfo.ifi);
        % Rest of the onset ramp on consecutive frames, before the slower
        % table bookkeeping below.
        rampVbl = triggerOffVbl;
        for rampFrame = 3:numel(onAlphas)
            drawStimulusFrame(window, trialTexture, destinationRect, ...
                triggerRect, triggerMap.offRgb, cfg, ...
                onAlphas(rampFrame), fixationRects);
            Screen('DrawingFinished', window);
            rampVbl = flipAtTarget(window, rampVbl + displayInfo.ifi, ...
                displayInfo.ifi);
        end
        schedule.full_contrast_onset(trial) = rampVbl;

        schedule.actual_stimulus_onset(trial) = stimulusVbl;
        schedule.stimulus_onset_time(trial) = stimulusOnsetTime;
        schedule.stimulus_flip_time(trial) = stimulusFlipTime;
        schedule.stimulus_flip_call_time(trial) = stimulusFlipCall;
        schedule.stimulus_flip_return_time(trial) = stimulusFlipReturn;
        schedule.stimulus_flip_missed(trial) = missed;
        schedule.stimulus_onset_error_ms(trial) = 1000 * ...
            (stimulusVbl - schedule.planned_stimulus_onset(trial));
        schedule.presented(trial) = true;
        schedule.trigger_drawn(trial) = true;
        schedule.trigger_emitted(trial) = cfg.useDataPixx;
        if trial == 1
            runInfo.first_actual_stimulus_onset = stimulusVbl;
        end
        schedule.actual_relative_stimulus_onset(trial) = ...
            stimulusVbl - runInfo.first_actual_stimulus_onset;

        schedule.trigger_off_draw_start_time(trial) = triggerOffDrawStart;
        schedule.trigger_off_drawing_finished_time(trial) = ...
            triggerOffDrawingFinished;
        schedule.trigger_off_flip_call_time(trial) = triggerOffFlipCall;
        schedule.trigger_off_flip_return_time(trial) = triggerOffFlipReturn;
        schedule.trigger_off_onset(trial) = triggerOffVbl;
        schedule.trigger_off_flip_missed(trial) = triggerOffMissed;
        schedule.actual_trigger_pulse_duration(trial) = ...
            triggerOffVbl - stimulusVbl;
        schedule.trigger_pulse_timing_ok(trial) = timingWithinFrames( ...
            schedule.actual_trigger_pulse_duration(trial), ...
            cfg.triggerPulseFrames * displayInfo.ifi, ...
            displayInfo.ifi, 0.5);
        if ~schedule.trigger_pulse_timing_ok(trial)
            fprintf(2, ['Trigger-off diagnostic: redraw %.3f ms; ' ...
                'off Flip called %.3f ms after stimulus onset ' ...
                '(%.3f ms after on Flip returned); missed %.3f ms.\n'], ...
                1000 * (triggerOffDrawingFinished - ...
                triggerOffDrawStart), ...
                1000 * (triggerOffFlipCall - stimulusVbl), ...
                1000 * (triggerOffFlipCall - stimulusFlipReturn), ...
                1000 * triggerOffMissed);
        end
        warnTiming( ...
            schedule.trigger_pulse_timing_ok(trial), 'trigger pulse', trial, ...
            schedule.actual_trigger_pulse_duration(trial), ...
            cfg.triggerPulseFrames * displayInfo.ifi, ...
            0.5 * displayInfo.ifi);

        if trial > 1
            schedule.actual_blank_duration(trial - 1) = stimulusVbl - ...
                schedule.actual_blank_onset(trial - 1);
            schedule.blank_timing_ok(trial - 1) = timingWithinFrames( ...
                schedule.actual_blank_duration(trial - 1), ...
                cfg.blankSeconds, displayInfo.ifi, ...
                cfg.timingToleranceFrames);
            warnTiming(schedule.blank_timing_ok(trial - 1), ...
                'blank', trial - 1, ...
                schedule.actual_blank_duration(trial - 1), ...
                cfg.blankSeconds, displayInfo.ifi);
        end

        % Offset ramp: the last nRamp frames of the stimulus fade out, so
        % the first fully blank frame is still at planned_blank_onset.
        rampVbl = schedule.planned_blank_onset(trial) - ...
            (nRamp + 1) * displayInfo.ifi;
        for rampFrame = 1:nRamp
            drawStimulusFrame(window, trialTexture, destinationRect, ...
                triggerRect, triggerMap.offRgb, cfg, ...
                offAlphas(rampFrame), fixationRects);
            Screen('DrawingFinished', window);
            rampVbl = flipAtTarget(window, rampVbl + displayInfo.ifi, ...
                displayInfo.ifi);
            if rampFrame == 1
                schedule.offset_ramp_onset(trial) = rampVbl;
            end
        end

        drawBlankFrame(window, triggerRect, triggerMap.offRgb, ...
            fixationRects, cfg);
        [blankVbl, blankOnsetTime, blankFlipTime, blankMissed, ...
                blankFlipCall, blankFlipReturn] = ...
            flipAtTarget(window, schedule.planned_blank_onset(trial), ...
            displayInfo.ifi);
        schedule.actual_blank_onset(trial) = blankVbl;
        schedule.blank_onset_time(trial) = blankOnsetTime;
        schedule.blank_flip_time(trial) = blankFlipTime;
        schedule.blank_flip_call_time(trial) = blankFlipCall;
        schedule.blank_flip_return_time(trial) = blankFlipReturn;
        schedule.blank_flip_missed(trial) = blankMissed;
        schedule.blank_onset_error_ms(trial) = 1000 * ...
            (blankVbl - schedule.planned_blank_onset(trial));
        schedule.actual_stimulus_duration(trial) = blankVbl - stimulusVbl;
        schedule.stimulus_timing_ok(trial) = timingWithinFrames( ...
            schedule.actual_stimulus_duration(trial), ...
            cfg.stimulusSeconds, displayInfo.ifi, ...
            cfg.timingToleranceFrames);
        warnTiming(schedule.stimulus_timing_ok(trial), ...
            'stimulus', trial, schedule.actual_stimulus_duration(trial), ...
            cfg.stimulusSeconds, displayInfo.ifi);

        schedule.status(trial) = "completed";
        % Progress for the operator (printed in the blank, off the flip path).
        secondsLeft = max(0, round(schedule.planned_blank_onset(end) + ...
            cfg.blankSeconds - GetSecs()));
        fprintf('  Trial %d/%d done, %d left, about %d min %02d s to go\n', ...
            trial, height(schedule), height(schedule) - trial, ...
            floor(secondsLeft / 60), mod(secondsLeft, 60));
        if shouldAutosave(trial, schedule, cfg)
            saveExperimentSnapshot(files, 'autosave', cfg, runInfo, ...
                displayInfo, hardwareInfo, triggerMap, manifestReport, ...
                manifest, schedule, rngStateBeforeSchedule, ...
                rngStateAfterSchedule, currentTrial, '');
        end
        checkForAbort(cfg);
    end

    finalBlankEndTarget = schedule.planned_blank_onset(end) + ...
        cfg.blankSeconds;
    WaitSecs('UntilTime', finalBlankEndTarget);
    finalBlankEnd = GetSecs();
    schedule.actual_blank_duration(end) = finalBlankEnd - ...
        schedule.actual_blank_onset(end);
    schedule.blank_timing_ok(end) = timingWithinFrames( ...
        schedule.actual_blank_duration(end), cfg.blankSeconds, ...
        displayInfo.ifi, cfg.timingToleranceFrames);
    warnTiming(schedule.blank_timing_ok(end), 'blank', ...
        height(schedule), schedule.actual_blank_duration(end), ...
        cfg.blankSeconds, displayInfo.ifi);
    runInfo.experiment_end = finalBlankEnd;
    runInfo.actual_stimulus_sequence_seconds = finalBlankEnd - ...
        schedule.actual_stimulus_onset(1);

    % The final visual frame is already black.  Disable pixel mode before
    % showing any end text so text rendering can never create a false event.
    if cfg.useDataPixx
        disableDataPixxPixelMode();
        hardwareInfo.pixel_mode_enabled = false;
    end

    saveExperimentSnapshot(files, 'final', cfg, runInfo, displayInfo, ...
        hardwareInfo, triggerMap, manifestReport, manifest, schedule, ...
        rngStateBeforeSchedule, rngStateAfterSchedule, currentTrial, '');

    endMessage = endScreenMessage(schedule, runInfo, displayInfo);
    fadeTextScreen(window, endMessage, 80, 0, 1, triggerRect, cfg, ...
        displayInfo.ifi);
    WaitSecs(cfg.endScreenSeconds);
    fadeTextScreen(window, endMessage, 80, 1, 0, triggerRect, cfg, ...
        displayInfo.ifi);
    cleanupExperiment(window, textureHandles, displayInfo, cfg, ...
        keyboardCleanupRequired);

    timingMisses = sum(~schedule.stimulus_timing_ok) + ...
        sum(~schedule.blank_timing_ok) + ...
        sum(~schedule.trigger_pulse_timing_ok) + ...
        double(~runInfo.run_start_trigger_pulse_timing_ok);
    fprintf('\nArabic language localizer finished.\n');
    fprintf('  Presentations: %d\n', height(schedule));
    fprintf('  Timing checks outside tolerance: %d\n', timingMisses);
    fprintf('  MAT snapshot: %s\n', files.final.mat);
    fprintf('  Trial TSV: %s\n', files.final.trials);
    fprintf('  Events TSV: %s\n', files.final.events);
    fprintf('  Events JSON: %s\n', files.final.eventsJson);
    fprintf('  Console log: %s\n\n', files.consoleLog);
    clear consoleLogGuard
catch ME
    % A failed off-flip can otherwise leave a KIT trigger line high while
    % recovery files are written.  Quiesce pixel mode before any disk I/O.
    hardwareInfo = emergencyQuiesceTriggers(window, cfg, hardwareInfo);
    % If the run stopped between a trial's trigger frame and its
    % bookkeeping (e.g. during the fade-in), still log that trial: its
    % pulse is in the MEG recording, so events.tsv must have its row for
    % onsets to be filled one-to-one.  Its duration stays n/a.
    try
        if lastTriggeredTrial > 0 && ...
                ~schedule.presented(lastTriggeredTrial)
            schedule.presented(lastTriggeredTrial) = true;
            schedule.trigger_drawn(lastTriggeredTrial) = true;
            schedule.trigger_emitted(lastTriggeredTrial) = cfg.useDataPixx;
            schedule.status(lastTriggeredTrial) = "interrupted";
        end
    catch
    end
    errorReport = getReport(ME, 'extended', 'hyperlinks', 'off');
    if strcmp(ME.identifier, 'ArabicLocalizer:UserAbort')
        saveKind = 'abort';
    else
        saveKind = 'crash';
    end
    recoverySaved = false;
    try
        saveExperimentSnapshot(files, saveKind, cfg, runInfo, ...
            displayInfo, hardwareInfo, triggerMap, manifestReport, ...
            manifest, schedule, rngStateBeforeSchedule, ...
            rngStateAfterSchedule, currentTrial, errorReport);
        recoverySaved = true;
    catch saveError
        fprintf(2, 'Could not write %s recovery snapshot: %s\n', ...
            saveKind, saveError.message);
    end
    cleanupExperiment(window, textureHandles, displayInfo, cfg, ...
        keyboardCleanupRequired);
    if strcmp(ME.identifier, 'ArabicLocalizer:UserAbort')
        if recoverySaved
            if cfg.usePsychtoolboxScreen
                abortReason = 'ESC or Q';
            else
                abortReason = 'closing the visual preview window';
            end
            fprintf(['\nRun aborted by %s. Recovery data saved ' ...
                'to:\n  %s\n\n'], abortReason, files.abort.mat);
        else
            fprintf(2, ['\nRun aborted, but the recovery snapshot ' ...
                'could not be saved.\n\n']);
        end
        clear consoleLogGuard
        return
    end
    fprintf(2, '\nArabic language localizer crashed:\n%s\n', errorReport);
    clear consoleLogGuard
    rethrow(ME)
end
end

function mode = normalizeMode(mode)
mode = lower(strtrim(string(mode)));
validModes = ["production", "nohardware", "debug", "visual", "validate"];
if ~isscalar(mode) || ~ismember(mode, validModes)
    error('ArabicLocalizer:InvalidMode', ...
        ['Mode must be production, nohardware, debug, visual, ' ...
        'or validate.']);
end
end

function spec = launchSetupWindow(defaultMode)
% Setup window: subject/session/run, preset, and run parameters.  The run
% length is recomputed and shown every time a value changes; Start stays
% disabled while any value is invalid or outside cfg.safety.  Nothing is
% initialized (DataPixx, Psychtoolbox, files) until Start is pressed.
spec = [];
if ~usejava('desktop')
    error('ArabicLocalizer:InteractiveLauncherUnavailable', ...
        ['The setup window requires interactive desktop MATLAB. For an ' ...
        'automated or headless run, pass a spec struct, for example ' ...
        'main(struct(''subject'', ''TEST'', ''mode'', ''visual'')).']);
end
modeValues = {'production', 'nohardware', 'debug', 'visual'};
modeLabels = { ...
    'Production:  DataPixx triggers ON,  full screen,  120 Hz required', ...
    'Full rehearsal:  DataPixx OFF,  full screen', ...
    'Debug:  DataPixx OFF,  windowed,  16 images,  visible 50 px trigger patch', ...
    'Visual preview:  no DataPixx or Psychtoolbox,  MATLAB figure,  16 images'};
modeNames = {'Start production run', 'Start full rehearsal', ...
    'Start debug run', 'Start visual preview'};
defaultIndex = find(strcmp(modeValues, defaultMode), 1);
if isempty(defaultIndex)
    defaultIndex = 1;
end
projectRoot = fileparts(mfilename('fullpath'));
manifestPath = fullfile(projectRoot, 'stimuli', 'stimulus_manifest.csv');
nItems = countItemsPerCondition(manifestPath);
cfg0 = arabic_localizer_config('production');
s = cfg0.safety;
triggerMap = meg_trigger_map();
bg = [0.94 0.94 0.94];
runManuallyEdited = false;
accepted = false;

fig = figure('Name', 'MEG Arabic Language Localizer', 'NumberTitle', 'off', ...
    'MenuBar', 'none', 'ToolBar', 'none', 'Resize', 'off', ...
    'Visible', 'off', 'Color', bg, 'Units', 'pixels', ...
    'Position', [100 100 860 700], 'WindowStyle', 'normal', ...
    'CloseRequestFcn', @onCancel, 'KeyPressFcn', @onKey);
movegui(fig, 'center');

uiLabel(fig, [30 652 800 34], cfg0.taskLongName, 17, 'bold', 'center');
uiLabel(fig, [30 628 800 22], ['Passive viewing of Arabic words, ' ...
    'nonwords, faces and houses. No participant response.'], ...
    10, 'normal', 'center');

% --- Identity row --------------------------------------------------------
uiLabel(fig, [30 580 70 24], 'Subject', 11, 'normal', 'left');
subjectEdit = uiEdit(fig, [100 580 150 28], '', @onIdentityChanged);
uiLabel(fig, [275 580 70 24], 'Session', 11, 'normal', 'left');
sessionEdit = uiEdit(fig, [345 580 70 28], '01', @onIdentityChanged);
uiLabel(fig, [440 580 40 24], 'Run', 11, 'normal', 'left');
runEdit = uiEdit(fig, [480 580 60 28], '1', @onRunEdited);
runHint = uiLabel(fig, [550 580 290 24], '(next free run suggested)', 9, ...
    'normal', 'left');

uiLabel(fig, [30 538 70 24], 'Preset', 11, 'normal', 'left');
modePopup = uicontrol(fig, 'Style', 'popupmenu', 'Units', 'pixels', ...
    'Position', [100 538 730 28], 'String', modeLabels, ...
    'Value', defaultIndex, 'FontName', 'Arial', 'FontSize', 10, ...
    'BackgroundColor', [1 1 1], 'Callback', @onIdentityChanged);

% --- Parameters ----------------------------------------------------------
paramPanel = uipanel(fig, 'Title', 'Run parameters', 'Units', 'pixels', ...
    'Position', [30 285 430 240], 'BackgroundColor', bg, ...
    'FontName', 'Arial', 'FontSize', 10, 'FontWeight', 'bold');
fields = { ...
    'nPasses',         'Passes (every image once)', sprintf('%d-%d', s.minPasses, s.maxPasses); ...
    'stimulusSeconds', 'Image duration (s)',        sprintf('%.1f-%.1f', s.minStimulusSeconds, s.maxStimulusSeconds); ...
    'blankSeconds',    'Blank + cross (s)',         sprintf('%.1f-%.1f', s.minBlankSeconds, s.maxBlankSeconds); ...
    'rampSeconds',     'Fade in / fade out (s)',    sprintf('0-%.2f', s.maxRampSeconds)};
paramEdits = struct();
for k = 1:size(fields, 1)
    y = 180 - (k - 1) * 38;
    uiLabel(paramPanel, [12 y 190 24], fields{k, 2}, 10, 'normal', 'left');
    paramEdits.(fields{k, 1}) = uiEdit(paramPanel, [205 y 80 28], ...
        num2str(cfg0.defaults.(fields{k, 1})), @onParamChanged);
    uiLabel(paramPanel, [295 y 125 24], fields{k, 3}, 9, 'normal', 'left');
end
uiLabel(paramPanel, [12 8 406 22], ['Image duration includes both fades; ' ...
    'the trigger is on the first fade frame.'], 9, 'normal', 'left');

% --- Run length summary ----------------------------------------------------
summaryPanel = uipanel(fig, 'Title', 'Planned run', 'Units', 'pixels', ...
    'Position', [475 285 355 240], 'BackgroundColor', bg, ...
    'FontName', 'Arial', 'FontSize', 10, 'FontWeight', 'bold');
durationText = uiLabel(summaryPanel, [10 178 335 36], '', 20, 'bold', 'center');
detailsText = uiLabel(summaryPanel, [10 6 335 170], '', 9, 'normal', 'left');
set(detailsText, 'FontName', 'Consolas');

% --- Validation messages ---------------------------------------------------
statusPanel = uipanel(fig, 'Title', 'Checks', 'Units', 'pixels', ...
    'Position', [30 95 800 180], 'BackgroundColor', bg, ...
    'FontName', 'Arial', 'FontSize', 10, 'FontWeight', 'bold');
statusText = uiLabel(statusPanel, [12 8 776 147], '', 10, 'normal', 'left');

uiLabel(fig, [30 68 800 20], ['Operator keys: SPACE starts; ESC or Q stops ' ...
    'immediately and saves partial data.'], 9, 'normal', 'center');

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
                'DataPixx triggers will be sent. Confirm the KIT ' ...
                'recording is running.'], identity.base), ...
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
        % One example image per condition, as on the projector: the
        % image square on black (this monitor's size differs).
        try
            manifest = readtable(manifestPath, 'TextType', 'string', ...
                'Encoding', 'UTF-8', 'VariableNamingRule', 'preserve');
        catch err
            errordlg(err.message, 'Cannot preview', 'modal');
            return
        end
        conditions = triggerMap.conditions;
        side = 220;
        gap = 30;
        figW = 4 * side + 5 * gap;
        pv = figure('Name', 'Arabic localizer - stimulus preview', ...
            'NumberTitle', 'off', 'MenuBar', 'none', 'ToolBar', 'none', ...
            'Color', [0 0 0], 'Units', 'pixels', ...
            'Position', [120 200 figW side + 110]);
        for kk = 1:height(conditions)
            rows = find(manifest.condition == conditions.condition(kk), 1);
            ax = axes('Parent', pv, 'Units', 'pixels', 'Position', ...
                [gap + (kk - 1) * (side + gap), 50, side, side]); %#ok<LAXES>
            if ~isempty(rows)
                img = imread(fullfile(projectRoot, ...
                    char(manifest.asset_file(rows))));
                if size(img, 3) == 1
                    img = repmat(img, 1, 1, 3);
                end
                image(ax, img(:, :, 1:3));
            end
            axis(ax, 'image', 'off');
            title(ax, sprintf('%s  (KIT %d)', ...
                strrep(char(conditions.condition(kk)), '_', ' '), ...
                conditions.channel(kk)), 'Color', [1 1 1], ...
                'Interpreter', 'none');
        end
        uicontrol(pv, 'Style', 'text', 'Units', 'pixels', 'Position', ...
            [10 8 figW - 20 24], 'BackgroundColor', [0 0 0], ...
            'ForegroundColor', [0.8 0.8 0.8], 'FontName', 'Arial', ...
            'FontSize', 9, 'String', sprintf(['First item of each ' ...
            'condition; shown %d x %d px on the projector.'], ...
            cfg0.textureSizePx, cfg0.textureSizePx));
    end

    % ---- helpers --------------------------------------------------------
    function suggestRun()
        if runManuallyEdited
            return
        end
        cfgSel = arabic_localizer_config(modeValues{get(modePopup, 'Value')});
        try
            sub = arabic_localizer_bids_label(get(subjectEdit, 'String'), 'sub');
            ses = arabic_localizer_bids_label(get(sessionEdit, 'String'), 'ses');
            nextRun = arabic_localizer_next_run(fullfile(projectRoot, ...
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
            params.(fields{kk, 1}) = str2double( ...
                get(paramEdits.(fields{kk, 1}), 'String'));
        end
    end

    function [ok, problems, derived, cfgSel, params, identity] = evaluate()
        cfgSel = arabic_localizer_config(modeValues{get(modePopup, 'Value')});
        params = readParams();
        [ok, problems, derived] = arabic_localizer_check_params(params, ...
            cfgSel, nItems);
        identity = struct('subject', '', 'session', '', 'run', NaN, 'base', '');
        try
            identity.subject = arabic_localizer_bids_label( ...
                get(subjectEdit, 'String'), 'sub');
        catch err
            problems{end + 1} = err.message;
        end
        try
            identity.session = arabic_localizer_bids_label( ...
                get(sessionEdit, 'String'), 'ses');
        catch err
            problems{end + 1} = err.message;
        end
        identity.run = str2double(get(runEdit, 'String'));
        if ~(isfinite(identity.run) && identity.run == round(identity.run) ...
                && identity.run >= 1 && identity.run <= 99)
            problems{end + 1} = 'Run must be a whole number 1-99.';
        elseif ~isempty(identity.subject) && ~isempty(identity.session)
            p = arabic_localizer_bids_paths(fullfile(projectRoot, ...
                cfgSel.outputRootName), identity.subject, ...
                identity.session, identity.run, cfgSel, false);
            identity.base = p.base;
            if runOutputExists(p)
                problems{end + 1} = sprintf(['%s already exists; use run ' ...
                    '%d.'], p.base, arabic_localizer_next_run( ...
                    p.root, identity.subject, identity.session, cfgSel));
            end
        end
        ok = isempty(problems);
    end

    function refresh()
        [ok, problems, derived, cfgSel, params, identity] = evaluate();
        if isfield(derived, 'totalSeconds')
            set(durationText, 'String', ['Run length: ' ...
                arabic_localizer_format_duration(derived.totalSeconds)]);
            c = triggerMap.conditions;
            set(detailsText, 'String', sprintf([ ...
                '%d x (%.2f + %.2f s) = %s\n' ...
                '+ %.2f s start (warm-up + baseline)\n\n' ...
                'Words:     %3d x  (KIT %d)\n' ...
                'Nonwords:  %3d x  (KIT %d)\n' ...
                'Faces:     %3d x  (KIT %d)\n' ...
                'Houses:    %3d x  (KIT %d)\n' ...
                'Run start:   1 x  (KIT %d)\n\n' ...
                'Fade:      %d frames in, %d out\n' ...
                'Full image:%5.2f s of %.2f s\n' ...
                'Output:    %s/'], ...
                derived.nPresentations, params.stimulusSeconds, ...
                params.blankSeconds, arabic_localizer_format_duration( ...
                derived.sequenceSeconds), derived.startSeconds, ...
                derived.nPerCondition, c.channel(1), ...
                derived.nPerCondition, c.channel(2), ...
                derived.nPerCondition, c.channel(3), ...
                derived.nPerCondition, c.channel(4), ...
                triggerMap.runStart.channel, derived.rampFrames, ...
                derived.rampFrames, max(0, derived.fullContrastSeconds), ...
                params.stimulusSeconds, cfgSel.outputRootName));
        else
            set(durationText, 'String', 'Run length: -');
            set(detailsText, 'String', 'Enter a number in every field.');
        end
        if ok
            set(statusText, 'ForegroundColor', [0 0.45 0], 'String', ...
                sprintf(['OK. All values are inside the limits.\n\n' ...
                'Will save %s in %s/ (BIDS).'], identity.base, ...
                cfgSel.outputRootName));
            set(startButton, 'Enable', 'on');
        else
            set(statusText, 'ForegroundColor', [0.75 0 0], 'String', ...
                strjoin(cellfun(@(t) ['- ' t], problems, ...
                'UniformOutput', false), sprintf('\n')));
            set(startButton, 'Enable', 'off');
        end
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

function n = countItemsPerCondition(manifestPath)
% Images per condition in the manifest (smallest condition); 20 if the
% manifest cannot be read here (the run validates it fully later).
n = 20;
try
    manifest = readtable(manifestPath, 'TextType', 'string', ...
        'Encoding', 'UTF-8', 'VariableNamingRule', 'preserve');
    conditions = meg_trigger_map().conditions.condition;
    counts = arrayfun(@(c) nnz(manifest.condition == c), conditions);
    if all(counts > 0)
        n = min(counts);
    end
catch
end
end

function exists = runOutputExists(paths)
% True when any file of this run (meg/, beh/ or sourcedata/) exists.
exists = false;
dirsToScan = {paths.megDir, paths.behDir, paths.sourceDir};
for k = 1:numel(dirsToScan)
    if exist(dirsToScan{k}, 'dir') == 7 && ...
            ~isempty(dir(fullfile(dirsToScan{k}, [paths.base '_*'])))
        exists = true;
        return
    end
end
end

function reserveConsoleLog(filePath)
% Pre-create a fresh diary target so runs never append to an older log.
if exist(filePath, 'file') == 2
    error('ArabicLocalizer:ConsoleLogCollision', ...
        'Refusing to append to an existing console log: %s', filePath);
end
fileId = fopen(filePath, 'w', 'n', 'UTF-8');
if fileId == -1
    error('ArabicLocalizer:CannotCreateConsoleLog', ...
        'Could not create the per-run console log: %s', filePath);
end
fclose(fileId);
end

function schedule = emptyRecoverySchedule()
% Minimal typed table accepted by both recovery CSV and event exporters.
schedule = table(false(0, 1), false(0, 1), zeros(0, 1), ...
    strings(0, 1), zeros(0, 1), strings(0, 1), strings(0, 1), ...
    zeros(0, 1), ...
    'VariableNames', {'presented', 'trigger_emitted', ...
    'presentation_index', 'condition', 'trigger_channel', ...
    'stimulus_id', 'asset_file', 'actual_stimulus_duration'});
end

function assertPsychtoolboxAvailable(cfg)
requiredFunctions = {'Screen', 'PsychDefaultSetup', 'GetSecs', 'WaitSecs'};
if cfg.usePsychHIDKeyboardQueue
    requiredFunctions = [requiredFunctions, ...
        {'KbQueueCreate', 'KbQueueCheck', 'KbQueueFlush'}];
end
for index = 1:numel(requiredFunctions)
    if isempty(which(requiredFunctions{index}))
        error('ArabicLocalizer:MissingPsychtoolbox', ...
            'Psychtoolbox function %s is not on the MATLAB path.', ...
            requiredFunctions{index});
    end
end
if cfg.useDataPixx && isempty(which('Datapixx'))
    error('ArabicLocalizer:MissingDataPixx', ...
        'Production mode requires the Datapixx MATLAB function.');
end
end

function preparePsychtoolboxRuntime(cfg)
% Make native GStreamer/libusb dependencies visible to the PTB MEX loader.
%
% Psychtoolbox normally calls PsychStartup from the user's MATLAB startup.m.
% Some otherwise valid installations omit that hook.  Calling it here is
% safe and avoids requiring a machine-wide DLL copy: on Windows it prepends
% the installed GStreamer bin directory and PTB's bundled 64-bit libusb
% directory to this MATLAB process's PATH.  The pure figure preview returns
% before this function, so visual mode remains independent of Psychtoolbox.
if ~cfg.usePsychtoolboxScreen
    return
end
if isempty(which('PsychStartup'))
    error('ArabicLocalizer:MissingPsychtoolboxStartup', ...
        ['Psychtoolbox Screen was requested, but PsychStartup is not on ' ...
        'the MATLAB path. Repair the Psychtoolbox installation.']);
end
PsychStartup();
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
hardwareInfo.emergency_quiesce_time = NaN;
end

function hardwareInfo = initializeDataPixx(hardwareInfo)
% Reset pixel mode before the instruction screen, as required by the lab.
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

function schedule = initializeResultColumns(schedule, cfg)
nTrials = height(schedule);
schedule.status = repmat("pending", nTrials, 1);
schedule.presented = false(nTrials, 1);
schedule.planned_relative_stimulus_onset = (0:nTrials - 1)' * ...
    (cfg.stimulusSeconds + cfg.blankSeconds);
schedule.planned_stimulus_onset = NaN(nTrials, 1);
schedule.actual_stimulus_onset = NaN(nTrials, 1);
schedule.actual_relative_stimulus_onset = NaN(nTrials, 1);
schedule.stimulus_onset_time = NaN(nTrials, 1);
schedule.stimulus_flip_time = NaN(nTrials, 1);
schedule.stimulus_flip_call_time = NaN(nTrials, 1);
schedule.stimulus_flip_return_time = NaN(nTrials, 1);
schedule.stimulus_flip_missed = NaN(nTrials, 1);
schedule.stimulus_onset_error_ms = NaN(nTrials, 1);
schedule.trigger_expected = repmat(logical(cfg.useDataPixx), nTrials, 1);
schedule.trigger_drawn = false(nTrials, 1);
schedule.trigger_emitted = false(nTrials, 1);
schedule.trigger_off_draw_start_time = NaN(nTrials, 1);
schedule.trigger_off_drawing_finished_time = NaN(nTrials, 1);
schedule.trigger_off_flip_call_time = NaN(nTrials, 1);
schedule.trigger_off_flip_return_time = NaN(nTrials, 1);
schedule.trigger_off_onset = NaN(nTrials, 1);
schedule.full_contrast_onset = NaN(nTrials, 1);   % last onset-ramp frame
schedule.offset_ramp_onset = NaN(nTrials, 1);     % first offset-ramp frame
schedule.trigger_off_flip_missed = NaN(nTrials, 1);
schedule.actual_trigger_pulse_duration = NaN(nTrials, 1);
schedule.trigger_pulse_timing_ok = false(nTrials, 1);
schedule.planned_blank_onset = NaN(nTrials, 1);
schedule.actual_blank_onset = NaN(nTrials, 1);
schedule.blank_onset_time = NaN(nTrials, 1);
schedule.blank_flip_time = NaN(nTrials, 1);
schedule.blank_flip_call_time = NaN(nTrials, 1);
schedule.blank_flip_return_time = NaN(nTrials, 1);
schedule.blank_flip_missed = NaN(nTrials, 1);
schedule.blank_onset_error_ms = NaN(nTrials, 1);
schedule.actual_stimulus_duration = NaN(nTrials, 1);
schedule.actual_blank_duration = NaN(nTrials, 1);
schedule.stimulus_timing_ok = false(nTrials, 1);
schedule.blank_timing_ok = false(nTrials, 1);
end

function hardwareInfo = emergencyQuiesceTriggers(window, cfg, hardwareInfo)
% Clear a possibly asserted trigger before slower recovery-file writes.
hardwareInfo.emergency_quiesce_attempted = true;
if ~cfg.usePsychtoolboxScreen
    % A MATLAB-figure preview never asserted a hardware or pixel trigger.
    % Avoid touching even GetSecs/Screen here: their MEX dependencies may be
    % the reason this preview mode was selected in the first place.
    hardwareInfo.emergency_quiesce_time = NaN;
    hardwareInfo.emergency_quiesce_succeeded = true;
    return
end
try
    hardwareInfo.emergency_quiesce_time = GetSecs();
catch
    hardwareInfo.emergency_quiesce_time = NaN;
end
screenCleared = isempty(window);
pixelModeDisabled = ~cfg.useDataPixx;

if ~isempty(window)
    try
        Screen('FillRect', window, cfg.backgroundColor);
        Screen('FillRect', window, cfg.backgroundColor, ...
            [0 0 cfg.triggerRectSizePx cfg.triggerRectSizePx]);
        Screen('Flip', window);
        screenCleared = true;
    catch
        screenCleared = false;
    end
end

if cfg.useDataPixx
    try
        Datapixx('DisablePixelMode');
        Datapixx('RegWr');
        hardwareInfo.pixel_mode_enabled = false;
        pixelModeDisabled = true;
    catch
        pixelModeDisabled = false;
    end
end

hardwareInfo.emergency_quiesce_succeeded = ...
    screenCleared && pixelModeDisabled;
end

function configureKeyboard()
KbName('UnifyKeyNames');
allowedKeys = unique([KbName('space'), KbName('ESCAPE'), KbName('q')]);
RestrictKeysForKbCheck(allowedKeys);
try
    KbQueueRelease();
catch
end
keyList = zeros(1, 256);
keyList(allowedKeys) = 1;
KbQueueCreate([], keyList);
KbQueueStart();
KbQueueFlush();
end

function [window, windowRect, displayInfo] = openExperimentWindow(cfg)
% Read both global preferences before mutating either one.  Once mutation
% begins, every setup call is guarded so an error cannot leak PTB state.
previousSkipSyncTests = Screen('Preference', 'SkipSyncTests');
previousVisualDebugLevel = Screen('Preference', 'VisualDebugLevel');

try
    Screen('Preference', 'SkipSyncTests', double(cfg.skipSyncTests));
    % Level 1: no Psychtoolbox splash/test screens on the projector (a
    % bright start-up screen is a luminance step); warnings still print.
    Screen('Preference', 'VisualDebugLevel', 1);
    screens = Screen('Screens');
    screenNumber = max(screens);

    if cfg.fullScreen
        requestedRect = [];
    else
        screenRect = Screen('Rect', screenNumber);
        windowWidth = min(cfg.windowSizePx(1), screenRect(3) - 100);
        windowHeight = min(cfg.windowSizePx(2), screenRect(4) - 100);
        requestedRect = CenterRectOnPointd([0 0 windowWidth windowHeight], ...
            screenRect(3) / 2, screenRect(4) / 2);
    end

    PsychImaging('PrepareConfiguration');
    [window, windowRect] = PsychImaging('OpenWindow', screenNumber, ...
        cfg.backgroundColor, requestedRect);
    % Alpha blending lets DrawTexture's global alpha fade images in and out
    % (on the black background, alpha scales the image luminance).
    Screen('BlendFunction', window, 'GL_SRC_ALPHA', 'GL_ONE_MINUS_SRC_ALPHA');
    Priority(MaxPriority(window));

    ifi = Screen('GetFlipInterval', window);
    [width, height] = Screen('WindowSize', window);
    nominalFps = Screen('FrameRate', window);
    if nominalFps <= 0
        nominalFps = 1 / ifi;
    end

    displayInfo = struct();
    displayInfo.screen_number = screenNumber;
    displayInfo.window_rect = windowRect;
    displayInfo.width_px = width;
    displayInfo.height_px = height;
    displayInfo.ifi = ifi;
    displayInfo.measured_fps = 1 / ifi;
    displayInfo.nominal_fps = nominalFps;
    displayInfo.expected_refresh_hz = cfg.expectedRefreshHz;
    displayInfo.nominal_stimulus_frames = round( ...
        cfg.stimulusSeconds / ifi);
    displayInfo.nominal_blank_frames = round(cfg.blankSeconds / ifi);
    displayInfo.nominal_pre_run_frames = round( ...
        cfg.preRunBlankSeconds / ifi);
    displayInfo.nominal_trigger_pulse_ms = 1000 * ...
        cfg.triggerPulseFrames * ifi;
    displayInfo.full_screen = cfg.fullScreen;
    displayInfo.skip_sync_tests = cfg.skipSyncTests;
    displayInfo.previous_skip_sync_tests = previousSkipSyncTests;
    displayInfo.previous_visual_debug_level = previousVisualDebugLevel;

    if cfg.requireExpectedRefresh && ...
            abs(displayInfo.measured_fps - cfg.expectedRefreshHz) > ...
            cfg.refreshToleranceHz
        error('ArabicLocalizer:WrongRefreshRate', ...
            ['Production requires %.1f Hz (+/- %.1f), but Psychtoolbox ' ...
            'measured %.3f Hz. Configure the PROPixx display, then restart.'], ...
            cfg.expectedRefreshHz, cfg.refreshToleranceHz, ...
            displayInfo.measured_fps);
    end
catch ME
    % If window creation or refresh validation fails, the caller has not yet
    % received a window/displayInfo value.  Restore global PTB state here.
    try
        Screen('CloseAll');
    catch
    end
    try
        Screen('Preference', 'SkipSyncTests', previousSkipSyncTests);
    catch
    end
    try
        Screen('Preference', 'VisualDebugLevel', previousVisualDebugLevel);
    catch
    end
    rethrow(ME)
end
end

function textureHandles = preloadTextures(window, manifest, projectRoot, cfg)
textureHandles = zeros(height(manifest), 1);
for row = 1:height(manifest)
    assetPath = fullfile(projectRoot, char(manifest.asset_file(row)));
    imageData = readStimulusImage(assetPath, cfg);
    textureHandles(row) = Screen('MakeTexture', window, imageData);
end
end

function imageData = readStimulusImage(assetPath, cfg)
% Load the RGB values shared by the MEG run and local figure preview.
imageData = imread(assetPath);
if ismatrix(imageData)
    imageData = repmat(imageData, 1, 1, 3);
elseif size(imageData, 3) == 4
    if ~cfg.ignoreImageAlpha
        error('ArabicLocalizer:UnsupportedAlphaMask', ...
            ['Alpha-mask presentation has not been validated for this ' ...
            'protocol. Set ignoreImageAlpha=true to preserve the ' ...
            'confirmed SEEG behavior.']);
    end
    % The confirmed protocol matches the SEEG task: ignore alpha and use
    % only the stored RGB channels, so face/house images remain square.
    imageData = imageData(:, :, 1:3);
end
end

function [schedule, displayInfo, runInfo, currentTrial, previewError] = ...
        runMatlabFigurePreview(schedule, projectRoot, cfg, triggerMap, runInfo)
% Show a timing-relaxed preview using only standard MATLAB graphics.
%
% This path intentionally avoids every Psychtoolbox and DataPixx function.
% It is for checking stimulus content, order, scaling, fixation intervals, and
% trigger-patch placement on a development computer.  A MATLAB figure is not
% synchronized to vertical blanking, so none of its timing flags are marked
% valid and its saved output must never be treated as MEG acquisition data.

displayInfo = struct();
displayInfo.backend = 'matlab_figure_preview';
displayInfo.timing_valid = false;
displayInfo.measured_fps = NaN;
displayInfo.nominal_fps = NaN;
displayInfo.ifi = NaN;
displayInfo.expected_refresh_hz = cfg.expectedRefreshHz;
displayInfo.full_screen = false;
displayInfo.skip_sync_tests = true;
displayInfo.trigger_preview_seconds = cfg.visualTriggerPreviewSeconds;

runInfo.preview_backend = displayInfo.backend;
runInfo.preview_timing_valid = false;
currentTrial = 0;
previewError = [];

try
    % Read every selected stimulus before starting the preview clock.  Disk
    % access therefore cannot lengthen an otherwise regular image/blank cycle.
    previewImages = cell(height(schedule), 1);
    for trial = 1:height(schedule)
        assetPath = fullfile(projectRoot, ...
            char(schedule.asset_file(trial)));
        previewImages{trial} = readStimulusImage(assetPath, cfg);
    end

    screenSize = get(groot, 'ScreenSize');
    figureWidth = min(cfg.windowSizePx(1), max(640, screenSize(3) - 100));
    figureHeight = min(cfg.windowSizePx(2), max(480, screenSize(4) - 100));
    figureLeft = screenSize(1) + max(0, floor( ...
        (screenSize(3) - figureWidth) / 2));
    figureBottom = screenSize(2) + max(0, floor( ...
        (screenSize(4) - figureHeight) / 2));

    previewFigure = figure( ...
        'Name', 'Arabic language localizer | local visual preview', ...
        'NumberTitle', 'off', ...
        'MenuBar', 'none', ...
        'ToolBar', 'none', ...
        'WindowStyle', 'normal', ...
        'Resize', 'off', ...
        'Color', double(cfg.backgroundColor) / 255, ...
        'Units', 'pixels', ...
        'Position', [figureLeft figureBottom figureWidth figureHeight], ...
        'CloseRequestFcn', @(source, ~) delete(source));
    figureGuard = onCleanup(@() closeMatlabPreview(previewFigure));

    displayedTextureSize = min([cfg.textureSizePx, ...
        figureWidth - 2 * cfg.triggerRectSizePx, figureHeight - 100]);
    stimulusLeft = floor((figureWidth - displayedTextureSize) / 2);
    stimulusBottom = floor((figureHeight - displayedTextureSize) / 2);
    stimulusAxes = axes('Parent', previewFigure, ...
        'Units', 'pixels', ...
        'Position', [stimulusLeft stimulusBottom ...
        displayedTextureSize displayedTextureSize], ...
        'Visible', 'off', ...
        'YDir', 'reverse', ...
        'DataAspectRatio', [1 1 1]);
    stimulusImage = image(stimulusAxes, previewImages{1});
    set(stimulusAxes, 'XLim', [0.5 size(previewImages{1}, 2) + 0.5], ...
        'YLim', [0.5 size(previewImages{1}, 1) + 0.5]);
    set(stimulusImage, 'Visible', 'off');

    instructionText = uicontrol(previewFigure, ...
        'Style', 'text', ...
        'Units', 'pixels', ...
        'Position', [75 floor(figureHeight / 2) - 145 ...
        figureWidth - 150 290], ...
        'BackgroundColor', double(cfg.backgroundColor) / 255, ...
        'ForegroundColor', double(cfg.textColor) / 255, ...
        'FontName', 'Arial', ...
        'FontSize', 18, ...
        'HorizontalAlignment', 'center', ...
        'String', sprintf([ ...
        'ARABIC LANGUAGE LOCALIZER\n\n' ...
        'LOCAL VISUAL PREVIEW\n' ...
        'No DataPixx, PsychHID, or Psychtoolbox Screen is used.\n\n' ...
        '%d presentations; starting automatically in %.1f seconds.\n' ...
        'Close this window to stop and save an abort snapshot.\n\n' ...
        'Timing in this MATLAB figure is illustrative only.'], ...
        height(schedule), cfg.autoStartDelaySeconds));

    triggerPatch = uipanel(previewFigure, ...
        'Units', 'pixels', ...
        'Position', [1 figureHeight - cfg.triggerRectSizePx ...
        cfg.triggerRectSizePx cfg.triggerRectSizePx], ...
        'BorderType', 'none', ...
        'BackgroundColor', double(triggerMap.offRgb) / 255);
    fixationHorizontal = uipanel(previewFigure, ...
        'Units', 'pixels', ...
        'Position', [(figureWidth - cfg.fixationCrossSizePx) / 2 ...
        (figureHeight - cfg.fixationCrossThicknessPx) / 2 ...
        cfg.fixationCrossSizePx cfg.fixationCrossThicknessPx], ...
        'BorderType', 'none', ...
        'BackgroundColor', double(cfg.fixationColor) / 255, ...
        'Visible', 'off');
    fixationVertical = uipanel(previewFigure, ...
        'Units', 'pixels', ...
        'Position', [(figureWidth - cfg.fixationCrossThicknessPx) / 2 ...
        (figureHeight - cfg.fixationCrossSizePx) / 2 ...
        cfg.fixationCrossThicknessPx cfg.fixationCrossSizePx], ...
        'BorderType', 'none', ...
        'BackgroundColor', double(cfg.fixationColor) / 255, ...
        'Visible', 'off');
    fixationPanels = [fixationHorizontal fixationVertical];

    displayInfo.window_rect = [figureLeft figureBottom ...
        figureLeft + figureWidth figureBottom + figureHeight];
    displayInfo.width_px = figureWidth;
    displayInfo.height_px = figureHeight;
    displayInfo.stimulus_rect = [stimulusLeft stimulusBottom ...
        stimulusLeft + displayedTextureSize ...
        stimulusBottom + displayedTextureSize];
    displayInfo.trigger_rect = [0 0 cfg.triggerRectSizePx ...
        cfg.triggerRectSizePx];
    displayInfo.source_texture_size_px = [size(previewImages{1}, 2), ...
        size(previewImages{1}, 1)];
    displayInfo.displayed_texture_size_px = displayedTextureSize;

    drawnow;
    previewWait(previewFigure, cfg.autoStartDelaySeconds);
    set(instructionText, 'Visible', 'off');

    % Start the two-second fixation baseline with the same channel-228 RGB used
    % by production.  Only the preview duration of the visible square is
    % exaggerated; the baseline and trial cadence retain protocol durations.
    previewClock = tic;
    set(fixationPanels, 'Visible', 'on');
    setPreviewPatch(triggerPatch, triggerMap.runStart.rgb);
    drawnow;
    runInfo.run_start_trigger_onset = toc(previewClock);
    runInfo.run_start_trigger_drawn = true;
    runInfo.run_start_trigger_emitted = false;
    previewWaitUntil(previewFigure, previewClock, ...
        runInfo.run_start_trigger_onset + cfg.visualTriggerPreviewSeconds);
    setPreviewPatch(triggerPatch, triggerMap.offRgb);
    drawnow;
    runInfo.run_start_trigger_off = toc(previewClock);
    runInfo.run_start_trigger_pulse_duration = ...
        runInfo.run_start_trigger_off - runInfo.run_start_trigger_onset;
    runInfo.run_start_trigger_pulse_timing_ok = false;
    runInfo.first_planned_stimulus_onset = ...
        runInfo.run_start_trigger_onset + cfg.preRunBlankSeconds;

    presentationOffsets = (0:height(schedule) - 1)' * ...
        (cfg.stimulusSeconds + cfg.blankSeconds);
    schedule.planned_stimulus_onset = ...
        runInfo.first_planned_stimulus_onset + presentationOffsets;
    schedule.planned_blank_onset = ...
        schedule.planned_stimulus_onset + cfg.stimulusSeconds;

    for trial = 1:height(schedule)
        currentTrial = trial;
        schedule.status(trial) = "running";
        if trial == 1
            previewStimulusTarget = ...
                schedule.planned_stimulus_onset(trial);
        else
            % Preserve a full one-second fixation interval even when ordinary
            % MATLAB graphics take longer than a vertical-blanked PTB flip.
            previewStimulusTarget = ...
                schedule.actual_blank_onset(trial - 1) + cfg.blankSeconds;
        end
        previewWaitUntil(previewFigure, previewClock, previewStimulusTarget);

        triggerRgb = [schedule.trigger_rgb_r(trial), ...
            schedule.trigger_rgb_g(trial), schedule.trigger_rgb_b(trial)];
        set(fixationPanels, 'Visible', 'off');
        set(stimulusImage, 'CData', previewImages{trial}, 'Visible', 'on');
        setPreviewPatch(triggerPatch, triggerRgb);
        set(previewFigure, 'Name', sprintf([ ...
            'Arabic localizer preview | %d/%d | %s | channel %d | ' ...
            'RGB [%d %d %d]'], trial, height(schedule), ...
            char(schedule.condition(trial)), ...
            schedule.trigger_channel(trial), triggerRgb));
        drawnow;

        stimulusOnset = toc(previewClock);
        schedule.actual_stimulus_onset(trial) = stimulusOnset;
        schedule.actual_relative_stimulus_onset(trial) = ...
            stimulusOnset - schedule.actual_stimulus_onset(1);
        schedule.stimulus_onset_error_ms(trial) = 1000 * ...
            (stimulusOnset - schedule.planned_stimulus_onset(trial));
        schedule.presented(trial) = true;
        schedule.trigger_drawn(trial) = true;
        schedule.trigger_emitted(trial) = false;
        if trial == 1
            runInfo.first_actual_stimulus_onset = stimulusOnset;
        else
            schedule.actual_blank_duration(trial - 1) = stimulusOnset - ...
                schedule.actual_blank_onset(trial - 1);
        end

        previewWaitUntil(previewFigure, previewClock, ...
            stimulusOnset + cfg.visualTriggerPreviewSeconds);
        setPreviewPatch(triggerPatch, triggerMap.offRgb);
        drawnow;
        schedule.trigger_off_onset(trial) = toc(previewClock);
        schedule.actual_trigger_pulse_duration(trial) = ...
            schedule.trigger_off_onset(trial) - stimulusOnset;

        % Likewise, count stimulus duration from when the figure actually
        % rendered instead of shortening it to catch up with an ideal clock.
        previewWaitUntil(previewFigure, previewClock, ...
            stimulusOnset + cfg.stimulusSeconds);
        set(stimulusImage, 'Visible', 'off');
        set(fixationPanels, 'Visible', 'on');
        setPreviewPatch(triggerPatch, triggerMap.offRgb);
        set(previewFigure, 'Name', sprintf( ...
            'Arabic localizer preview | %d/%d | blank', ...
            trial, height(schedule)));
        drawnow;
        blankOnset = toc(previewClock);
        schedule.actual_blank_onset(trial) = blankOnset;
        schedule.blank_onset_error_ms(trial) = 1000 * ...
            (blankOnset - schedule.planned_blank_onset(trial));
        schedule.actual_stimulus_duration(trial) = ...
            blankOnset - stimulusOnset;
        schedule.status(trial) = "completed";
    end

    finalBlankEndTarget = schedule.actual_blank_onset(end) + ...
        cfg.blankSeconds;
    previewWaitUntil(previewFigure, previewClock, finalBlankEndTarget);
    finalBlankEnd = toc(previewClock);
    schedule.actual_blank_duration(end) = finalBlankEnd - ...
        schedule.actual_blank_onset(end);
    runInfo.experiment_end = finalBlankEnd;
    runInfo.actual_stimulus_sequence_seconds = finalBlankEnd - ...
        schedule.actual_stimulus_onset(1);

    set(previewFigure, 'Name', ...
        'Arabic language localizer | visual preview finished');
    set(instructionText, 'String', sprintf([ ...
        'PREVIEW FINISHED\n\n' ...
        '%d presentations were shown.\n\n' ...
        'This checked content and layout only; timing was not validated.'], ...
        height(schedule)), ...
        'Visible', 'on');
    set(fixationPanels, 'Visible', 'off');
    setPreviewPatch(triggerPatch, triggerMap.offRgb);
    drawnow;
    previewWait(previewFigure, cfg.endScreenSeconds, true);
    clear figureGuard
catch ME
    % Return partial state to the caller before it writes the normal abort or
    % crash artifacts.  Throwing inside this helper would discard its outputs.
    previewError = ME;
end
end

function setPreviewPatch(triggerPatch, rgb)
if ~isgraphics(triggerPatch)
    error('ArabicLocalizer:UserAbort', ...
        'The local visual preview window was closed.');
end
set(triggerPatch, 'BackgroundColor', double(rgb) / 255);
end

function previewWait(previewFigure, waitSeconds, closeMeansComplete)
if nargin < 3
    closeMeansComplete = false;
end
waitClock = tic;
while toc(waitClock) < waitSeconds
    if ~isgraphics(previewFigure, 'figure')
        if closeMeansComplete
            return
        end
        assertPreviewOpen(previewFigure);
    end
    pause(min(0.01, max(0, waitSeconds - toc(waitClock))));
    drawnow;
    if ~isgraphics(previewFigure, 'figure') && closeMeansComplete
        return
    end
    assertPreviewOpen(previewFigure);
end
if ~closeMeansComplete
    assertPreviewOpen(previewFigure);
end
end

function previewWaitUntil(previewFigure, previewClock, targetSeconds)
while toc(previewClock) < targetSeconds
    assertPreviewOpen(previewFigure);
    pause(min(0.01, max(0, targetSeconds - toc(previewClock))));
    drawnow;
    assertPreviewOpen(previewFigure);
end
assertPreviewOpen(previewFigure);
end

function assertPreviewOpen(previewFigure)
if ~isgraphics(previewFigure, 'figure')
    error('ArabicLocalizer:UserAbort', ...
        'The local visual preview window was closed.');
end
end

function closeMatlabPreview(previewFigure)
if ~isempty(previewFigure) && isgraphics(previewFigure, 'figure')
    delete(previewFigure);
end
end

function destinationRect = centeredTextureRect(windowRect, textureSizePx)
[centerX, centerY] = RectCenter(windowRect);
destinationRect = CenterRectOnPointd( ...
    [0 0 textureSizePx textureSizePx], centerX, centerY);
end

function rects = fixationCrossRects(windowRect, cfg)
[centerX, centerY] = RectCenter(windowRect);
halfSize = cfg.fixationCrossSizePx / 2;
halfThickness = cfg.fixationCrossThicknessPx / 2;
% Each column is a rectangle; drawing both uses one Screen call.
rects = [centerX - halfSize, centerX - halfThickness; ...
    centerY - halfThickness, centerY - halfSize; ...
    centerX + halfSize, centerX + halfThickness; ...
    centerY + halfThickness, centerY + halfSize];
end

function message = startScreenMessage(cfg, nPresentations)
if cfg.usePsychHIDKeyboardQueue
    setupMessage = ['Keep your eyes centered on the cross at all times until the experiment is over.'];
    controlMessage = sprintf([ ...
        'Press SPACE on the stimulus computer to start.\n' ...
        'ESC or Q aborts safely.']);
else
    setupMessage = sprintf([ ...
        'LOCAL VISUAL PREVIEW\n' ...
        'DataPixx and PsychHID keyboard input are disabled.']);
    controlMessage = sprintf([ ...
        'Starting automatically in %.1f seconds.\n' ...
        'Use Ctrl+C in MATLAB to stop the preview.'], ...
        cfg.autoStartDelaySeconds);
end
message = sprintf([ ...
    'ARABIC LANGUAGE LOCALIZER\n\n' ...
    '%s\n\n' ...
    'The task is passive; the participant does not press a button.\n' ...
    'Keep your gaze near the center between images.\n' ...
    '%d presentations (%.1f minutes after the pre-run baseline).\n\n' ...
    '%s'], setupMessage, nPresentations, ...
    nPresentations * (cfg.stimulusSeconds + cfg.blankSeconds) / 60, ...
    controlMessage);
end

function waitForOperatorStartOrAbort(cfg)
if ~cfg.usePsychHIDKeyboardQueue
    WaitSecs(cfg.autoStartDelaySeconds);
    return
end

if strcmp(cfg.mode, 'debug') && ...
        strcmp(getenv('ARABIC_LOCALIZER_AUTOSTART'), '1')
    WaitSecs(0.5);
    KbQueueFlush();
    return
end

KbQueueFlush();
while true
    [pressed, firstPress] = KbQueueCheck();
    if pressed
        if firstPress(KbName('ESCAPE')) > 0 || ...
                firstPress(KbName('q')) > 0
            error('ArabicLocalizer:UserAbort', ...
                'Operator pressed ESC or Q.');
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

function drawStimulusFrame(window, texture, destinationRect, ...
        triggerRect, triggerRgb, cfg, alpha, fixationRects)
% ALPHA (0-1) is the ramp level: the image is drawn at that global alpha on
% the black background and the fixation cross at the complementary level,
% so the cross fades out as the image fades in (and back at offset).
Screen('FillRect', window, cfg.backgroundColor);
if alpha < 1
    background = double(cfg.backgroundColor);
    crossColor = round(background + (1 - alpha) * ...
        (double(cfg.fixationColor) - background));
    Screen('FillRect', window, crossColor, fixationRects);
end
Screen('DrawTexture', window, texture, [], destinationRect, [], [], alpha);
Screen('FillRect', window, triggerRgb, triggerRect);
end

function drawBlankFrame(window, triggerRect, triggerRgb, fixationRects, cfg)
Screen('FillRect', window, cfg.backgroundColor);
Screen('FillRect', window, cfg.fixationColor, fixationRects);
Screen('FillRect', window, triggerRgb, triggerRect);
end

function [vbl, stimulusOnset, flipTimestamp, missed, callTime, returnTime] = ...
        flipAtTarget(window, targetOnset, ifi)
if targetOnset > 0
    when = targetOnset - 0.5 * ifi;
else
    when = 0;
end
callTime = GetSecs();
[vbl, stimulusOnset, flipTimestamp, missed] = Screen('Flip', window, when);
returnTime = GetSecs();
end

function checkForAbort(cfg)
if ~cfg.usePsychHIDKeyboardQueue
    return
end
[pressed, firstPress] = KbQueueCheck();
if pressed && (firstPress(KbName('ESCAPE')) > 0 || ...
        firstPress(KbName('q')) > 0)
    error('ArabicLocalizer:UserAbort', 'Operator pressed ESC or Q.');
end
end

function okay = timingWithinFrames(measured, expected, ifi, toleranceFrames)
okay = abs(measured - expected) <= toleranceFrames * ifi;
end

function warnTiming(timingOkay, intervalName, trial, ...
        measuredDuration, expectedDuration, tolerance)
% Timing is measured and logged (the *_timing_ok columns), never enforced:
% a run is never stopped for timing. Out-of-tolerance intervals are printed
% so the operator sees them.
if ~timingOkay
    fprintf(2, ['WARNING: timing outside tolerance (logged, run ' ...
        'continues): Trial %d %s lasted %.6f s; expected %.6f s ' ...
        '(+/- %.6f s).\n'], trial, intervalName, measuredDuration, ...
        expectedDuration, tolerance);
end
end

function tf = shouldAutosave(trial, schedule, cfg)
tf = mod(trial, cfg.autosaveEveryTrials) == 0 || ...
    trial == height(schedule);
if trial < height(schedule)
    tf = tf || schedule.pass_number(trial) ~= ...
        schedule.pass_number(trial + 1);
end
end

function saveExperimentSnapshot(files, saveKind, cfg, runInfo, ...
        displayInfo, hardwareInfo, triggerMap, manifestReport, manifest, ...
        schedule, rngStateBeforeSchedule, rngStateAfterSchedule, ...
        currentTrial, errorReport)
snapshot = struct();
snapshot.save_kind = saveKind;
snapshot.saved_at = datetime('now');
snapshot.current_trial = currentTrial;
snapshot.error_report = errorReport;
snapshot.output_files = files;
snapshot.config = cfg;
snapshot.run_info = runInfo;
snapshot.display_info = displayInfo;
snapshot.hardware_info = hardwareInfo;
snapshot.trigger_map = triggerMap;
snapshot.manifest_validation = manifestReport;
snapshot.rng_state_before_schedule = rngStateBeforeSchedule;
snapshot.rng_state_after_schedule = rngStateAfterSchedule;
snapshot.manifest = manifest;
snapshot.schedule = schedule;
[events, eventsSidecar] = build_arabic_localizer_events( ...
    schedule, runInfo, cfg, triggerMap);
% Say in the sidecar how complete this file is, so partial (abort/crash)
% runs can be reused safely: rows = run_start + every presented image.
statusNames = struct('final', 'completed', 'initialized', 'initialized', ...
    'autosave', 'running', 'abort', 'aborted', 'crash', 'crashed');
eventsSidecar.RunStatus = statusNames.(saveKind);
eventsSidecar.PresentationsPlanned = height(schedule);
eventsSidecar.PresentationsShown = sum(schedule.presented);
eventsSidecar.EventRows = height(events);
if isfield(runInfo, 'params')
    eventsSidecar.TaskParameters = runInfo.params;
end
writeRunFiles(files.(saveKind), snapshot, schedule, events, eventsSidecar);
% An aborted or crashed run that already sent triggers also gets the main
% meg/ and beh/ files (RunStatus says it is partial), so every recorded
% run has its events.tsv next to the MEG data.  The desc-abort/desc-crash
% copies stay in sourcedata/.
if ismember(saveKind, {'abort', 'crash'}) && ...
        isfield(runInfo, 'run_start_trigger_drawn') && ...
        runInfo.run_start_trigger_drawn
    writeRunFiles(files.final, snapshot, schedule, events, eventsSidecar);
end
end

function writeRunFiles(paths, snapshot, schedule, events, eventsSidecar)
save(paths.mat, 'snapshot');
writetable(schedule, paths.trials, 'FileType', 'text', ...
    'Delimiter', 'tab', 'Encoding', 'UTF-8');
write_arabic_localizer_events(events, paths.events);
writeJsonFile(paths.eventsJson, eventsSidecar);
end

function writeJsonFile(filePath, value)
fileId = fopen(filePath, 'w', 'n', 'UTF-8');
if fileId == -1
    error('ArabicLocalizer:CannotWriteJson', ...
        'Could not open JSON output for writing: %s', filePath);
end
fileGuard = onCleanup(@() fclose(fileId));
fprintf(fileId, '%s\n', jsonencode(value, 'PrettyPrint', true));
clear fileGuard
end

function message = endScreenMessage(schedule, runInfo, displayInfo)
stimulusMisses = sum(~schedule.stimulus_timing_ok);
blankMisses = sum(~schedule.blank_timing_ok);
pulseMisses = sum(~schedule.trigger_pulse_timing_ok) + ...
    double(~runInfo.run_start_trigger_pulse_timing_ok);
message = sprintf([ ...
    'FINISHED\n\nThank you.\n\n' ...
    'Timing checks outside tolerance:\n' ...
    '%d stimulus, %d blank, %d trigger pulse\n' ...
    'Measured refresh: %.3f Hz'], stimulusMisses, blankMisses, ...
    pulseMisses, displayInfo.measured_fps);
end

function fadeTextScreen(window, message, wrapAt, fromLevel, toLevel, ...
        triggerRect, cfg, ifi)
% Fade text between the background (level 0) and cfg.textColor (level 1)
% over cfg.textFadeSeconds, so text never appears or vanishes abruptly.
% Pixel mode is off whenever text is shown; the trigger area stays black.
nFrames = max(1, round(cfg.textFadeSeconds / ifi));
background = double(cfg.backgroundColor);
for frame = 1:nFrames
    level = fromLevel + (toLevel - fromLevel) * frame / nFrames;
    Screen('FillRect', window, cfg.backgroundColor);
    if level > 0
        Screen('TextFont', window, 'Arial');
        Screen('TextSize', window, 32);
        textColor = round(background + level * ...
            (double(cfg.textColor) - background));
        DrawFormattedText(window, message, 'center', 'center', ...
            textColor, wrapAt, [], [], 1.25);
    end
    Screen('FillRect', window, cfg.backgroundColor, triggerRect);
    Screen('Flip', window);
end
end

function cleanupExperiment(window, textureHandles, displayInfo, cfg, ...
        keyboardCleanupRequired)
% Idempotent best-effort cleanup used by success, abort, and crash paths.
if ~cfg.usePsychtoolboxScreen
    % The preview figure owns its own onCleanup guard.  Do not call any PTB
    % MEX during recovery on a computer where those MEX files cannot load.
    return
end
if cfg.useDataPixx
    try
        if ~isempty(window)
            Screen('FillRect', window, cfg.backgroundColor);
            Screen('FillRect', window, cfg.backgroundColor, ...
                [0 0 cfg.triggerRectSizePx cfg.triggerRectSizePx]);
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
    if ~isempty(textureHandles)
        Screen('Close', textureHandles);
    end
catch
end
try
    Screen('CloseAll');
catch
end
try
    Priority(0);
catch
end
if cfg.usePsychHIDKeyboardQueue && keyboardCleanupRequired
    try
        RestrictKeysForKbCheck([]);
    catch
    end
    try
        KbQueueStop();
        KbQueueRelease();
    catch
    end
    try
        ListenChar(0);
    catch
    end
end
try
    ShowCursor();
catch
end
try
    if isstruct(displayInfo) && ...
            isfield(displayInfo, 'previous_skip_sync_tests')
        Screen('Preference', 'SkipSyncTests', ...
            displayInfo.previous_skip_sync_tests);
    end
catch
end
try
    if isstruct(displayInfo) && ...
            isfield(displayInfo, 'previous_visual_debug_level')
        Screen('Preference', 'VisualDebugLevel', ...
            displayInfo.previous_visual_debug_level);
    end
catch
end
end
