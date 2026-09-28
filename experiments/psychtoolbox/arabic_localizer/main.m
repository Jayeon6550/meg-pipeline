function main(subjectId, mode)
%MAIN Run the Arabic language localizer in the KIT MEG laboratory.
%
% Production (DataPixx required, full screen, 120 Hz):
%   main
%   main('P001')
%
% Full rehearsal without DataPixx:
%   main('TEST', 'nohardware')
%
% Short windowed rehearsal (16 presentations, visible trigger patch):
%   main('TEST', 'debug')
%
% Headless manifest/randomization test:
%   main([], 'validate')
%
% The participant passively views Arabic words, Arabic nonwords, faces, and
% houses.  No participant response is required.  SPACE is the operator's
% start key; ESC or Q aborts safely and writes a recovery snapshot.

if nargin < 1
    subjectId = [];
end
if nargin < 2 || isempty(mode)
    mode = "production";
end
mode = normalizeMode(mode);

if mode == "validate"
    self_test();
    return
end

cfg = arabic_localizer_config(mode);
triggerMap = meg_trigger_map();
projectRoot = fileparts(mfilename('fullpath'));
manifestPath = fullfile(projectRoot, 'stimuli', 'stimulus_manifest.csv');
dataDir = fullfile(projectRoot, 'data');
logDir = fullfile(projectRoot, 'logs');
ensureDirectory(dataDir);
ensureDirectory(logDir);

manifest = readtable(manifestPath, 'TextType', 'string', ...
    'Encoding', 'UTF-8', 'VariableNamingRule', 'preserve');
manifestReport = validate_arabic_localizer_manifest(manifest, projectRoot);

subjectId = getSubjectId(subjectId);
if isempty(subjectId)
    fprintf('Arabic language localizer cancelled before startup.\n');
    return
end
[subjectId, safeSubjectId] = validateSubjectId(subjectId);

runTimestamp = char(datetime('now', ...
    'Format', 'yyyyMMdd''T''HHmmssSSS'));
[~, runToken] = fileparts(tempname(logDir));
runToken = lower(regexprep(runToken, '[^A-Za-z0-9]', ''));
if numel(runToken) > 8
    runToken = runToken(end - 7:end);
end
filenameSubject = safeSubjectId;
if startsWith(filenameSubject, "sub-", 'IgnoreCase', true)
    filenameSubject = extractAfter(filenameSubject, 4);
end
runBaseName = sprintf('sub-%s_task-arabiclocalizer_mode-%s_%s_%s', ...
    char(filenameSubject), cfg.mode, runTimestamp, runToken);
files = outputFiles(dataDir, logDir, runBaseName);
reserveConsoleLog(files.consoleLog);

% These placeholders let a schedule-generation failure still write a crash
% snapshot, a header-only event table/sidecar, and the per-run console log.
schedule = emptyRecoverySchedule();
rngStateBeforeSchedule = rng;
rngStateAfterSchedule = rng;

runInfo = struct();
runInfo.subject_id = char(subjectId);
runInfo.safe_subject_id = char(safeSubjectId);
runInfo.mode = cfg.mode;
runInfo.run_timestamp = runTimestamp;
runInfo.run_token = runToken;
runInfo.run_base_name = runBaseName;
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
errorReport = '';

try
    diary(files.consoleLog);
    % onCleanup guarantees the diary is flushed and closed even if a later
    % recovery or cleanup operation itself throws unexpectedly.
    consoleLogGuard = onCleanup(@() diary('off'));
    fprintf('\nArabic language localizer\n');
    fprintf('  Started: %s\n', ...
        char(datetime('now', 'Format', 'yyyy-MM-dd HH:mm:ss')));
    fprintf('  Subject: %s\n', subjectId);
    fprintf('  Mode: %s\n', cfg.mode);
    fprintf('  Code version: %s\n', cfg.codeVersion);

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
    fprintf('  Console log: %s\n\n', files.consoleLog);

    saveExperimentSnapshot(files, 'initialized', cfg, runInfo, displayInfo, ...
        hardwareInfo, triggerMap, manifestReport, manifest, schedule, ...
        rngStateBeforeSchedule, rngStateAfterSchedule, currentTrial, ...
        errorReport);

    assertPsychtoolboxAvailable(cfg);
    % Feature level 1 unifies key names but deliberately retains the 0--255
    % RGB range required by the lab's documented pixel-mode trigger values.
    PsychDefaultSetup(1);
    configureKeyboard();
    ListenChar(-1);
    HideCursor();

    if cfg.useDataPixx
        hardwareInfo = initializeDataPixx(hardwareInfo);
    end

    [window, windowRect, displayInfo] = openExperimentWindow(cfg);
    triggerRect = [0 0 cfg.triggerRectSizePx cfg.triggerRectSizePx];
    displayInfo.trigger_rect = triggerRect;
    textureHandles = preloadTextures(window, manifest, projectRoot, cfg);
    destinationRect = centeredTextureRect(windowRect, cfg.textureSizePx);
    displayInfo.stimulus_rect = destinationRect;

    showStartScreen(window, triggerRect, cfg, height(schedule));
    waitForOperatorStartOrAbort(cfg);

    % The introduction is always shown with pixel mode disabled.  The pixel
    % currently on screen is black, so enabling pixel mode cannot create a
    % false event before the first intentional trigger.
    if cfg.useDataPixx
        enableDataPixxPixelMode();
        hardwareInfo.pixel_mode_enabled = true;
        hardwareInfo.pixel_mode_was_enabled = true;
        WaitSecs(0.1);
    end

    % Mark the start of the two-second pre-run black baseline on channel 228.
    drawBlankFrame(window, triggerRect, triggerMap.runStart.rgb, cfg);
    [runStartVbl, ~, ~, ~, ~, ~] = flipAtTarget(window, 0, ...
        displayInfo.ifi);
    runInfo.run_start_trigger_onset = runStartVbl;
    runInfo.run_start_trigger_drawn = true;
    runInfo.run_start_trigger_emitted = cfg.useDataPixx;

    drawBlankFrame(window, triggerRect, triggerMap.offRgb, cfg);
    runStartOffTarget = runStartVbl + ...
        cfg.triggerPulseFrames * displayInfo.ifi;
    [runStartOffVbl, ~, ~, ~, ~, ~] = flipAtTarget(window, ...
        runStartOffTarget, displayInfo.ifi);
    runInfo.run_start_trigger_off = runStartOffVbl;
    runInfo.run_start_trigger_pulse_duration = runStartOffVbl - runStartVbl;
    runInfo.run_start_trigger_pulse_timing_ok = timingWithinFrames( ...
        runInfo.run_start_trigger_pulse_duration, ...
        cfg.triggerPulseFrames * displayInfo.ifi, displayInfo.ifi, 0.5);
    enforceTimingOrAbort(cfg, runInfo.run_start_trigger_pulse_timing_ok, ...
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
        checkForAbort();

        triggerRgb = [schedule.trigger_rgb_r(trial), ...
            schedule.trigger_rgb_g(trial), schedule.trigger_rgb_b(trial)];
        drawStimulusFrame(window, ...
            textureHandles(schedule.manifest_index(trial)), ...
            destinationRect, triggerRect, triggerRgb, cfg);
        Screen('DrawingFinished', window);
        [stimulusVbl, stimulusOnsetTime, stimulusFlipTime, missed, ...
                stimulusFlipCall, stimulusFlipReturn] = ...
            flipAtTarget(window, schedule.planned_stimulus_onset(trial), ...
            displayInfo.ifi);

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

        if trial > 1
            schedule.actual_blank_duration(trial - 1) = stimulusVbl - ...
                schedule.actual_blank_onset(trial - 1);
            schedule.blank_timing_ok(trial - 1) = timingWithinFrames( ...
                schedule.actual_blank_duration(trial - 1), ...
                cfg.blankSeconds, displayInfo.ifi, ...
                cfg.timingToleranceFrames);
            enforceTimingOrAbort(cfg, schedule.blank_timing_ok(trial - 1), ...
                'blank', trial - 1, ...
                schedule.actual_blank_duration(trial - 1), ...
                cfg.blankSeconds, displayInfo.ifi);
        end

        % Schedule the trigger clear for the next 120 Hz refresh while
        % redrawing the same stimulus.  The image stays visible continuously.
        drawStimulusFrame(window, ...
            textureHandles(schedule.manifest_index(trial)), ...
            destinationRect, triggerRect, triggerMap.offRgb, cfg);
        Screen('DrawingFinished', window);
        triggerOffTarget = stimulusVbl + ...
            cfg.triggerPulseFrames * displayInfo.ifi;
        [triggerOffVbl, ~, ~, triggerOffMissed, ~, ~] = ...
            flipAtTarget(window, triggerOffTarget, displayInfo.ifi);
        schedule.trigger_off_onset(trial) = triggerOffVbl;
        schedule.trigger_off_flip_missed(trial) = triggerOffMissed;
        schedule.actual_trigger_pulse_duration(trial) = ...
            triggerOffVbl - stimulusVbl;
        schedule.trigger_pulse_timing_ok(trial) = timingWithinFrames( ...
            schedule.actual_trigger_pulse_duration(trial), ...
            cfg.triggerPulseFrames * displayInfo.ifi, ...
            displayInfo.ifi, 0.5);
        enforceTimingOrAbort(cfg, ...
            schedule.trigger_pulse_timing_ok(trial), 'trigger pulse', trial, ...
            schedule.actual_trigger_pulse_duration(trial), ...
            cfg.triggerPulseFrames * displayInfo.ifi, ...
            0.5 * displayInfo.ifi);

        drawBlankFrame(window, triggerRect, triggerMap.offRgb, cfg);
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
        enforceTimingOrAbort(cfg, schedule.stimulus_timing_ok(trial), ...
            'stimulus', trial, schedule.actual_stimulus_duration(trial), ...
            cfg.stimulusSeconds, displayInfo.ifi);

        schedule.status(trial) = "completed";
        if shouldAutosave(trial, schedule, cfg)
            saveExperimentSnapshot(files, 'autosave', cfg, runInfo, ...
                displayInfo, hardwareInfo, triggerMap, manifestReport, ...
                manifest, schedule, rngStateBeforeSchedule, ...
                rngStateAfterSchedule, currentTrial, '');
        end
        checkForAbort();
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
    enforceTimingOrAbort(cfg, schedule.blank_timing_ok(end), 'blank', ...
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

    showEndScreen(window, triggerRect, schedule, runInfo, displayInfo, cfg);
    WaitSecs(cfg.endScreenSeconds);
    cleanupExperiment(window, textureHandles, displayInfo, cfg);

    timingMisses = sum(~schedule.stimulus_timing_ok) + ...
        sum(~schedule.blank_timing_ok) + ...
        sum(~schedule.trigger_pulse_timing_ok) + ...
        double(~runInfo.run_start_trigger_pulse_timing_ok);
    fprintf('\nArabic language localizer finished.\n');
    fprintf('  Presentations: %d\n', height(schedule));
    fprintf('  Timing checks outside tolerance: %d\n', timingMisses);
    fprintf('  MAT snapshot: %s\n', files.final.mat);
    fprintf('  Trial CSV: %s\n', files.final.trials);
    fprintf('  Events TSV: %s\n', files.final.events);
    fprintf('  Events JSON: %s\n', files.final.eventsJson);
    fprintf('  Console log: %s\n\n', files.consoleLog);
    clear consoleLogGuard
catch ME
    % A failed off-flip can otherwise leave a KIT trigger line high while
    % recovery files are written.  Quiesce pixel mode before any disk I/O.
    hardwareInfo = emergencyQuiesceTriggers(window, cfg, hardwareInfo);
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
    cleanupExperiment(window, textureHandles, displayInfo, cfg);
    if strcmp(ME.identifier, 'ArabicLocalizer:UserAbort')
        if recoverySaved
            fprintf(['\nRun aborted by ESC or Q. Recovery data saved ' ...
                'to:\n  %s\n\n'], files.abort.mat);
        else
            fprintf(2, ['\nRun aborted by ESC or Q, but the recovery ' ...
                'snapshot could not be saved.\n\n']);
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
validModes = ["production", "nohardware", "debug", "validate"];
if ~isscalar(mode) || ~ismember(mode, validModes)
    error('ArabicLocalizer:InvalidMode', ...
        'Mode must be production, nohardware, debug, or validate.');
end
end

function subjectId = getSubjectId(subjectId)
if nargin >= 1 && ~isempty(subjectId)
    return
end
answer = inputdlg({'Subject ID'}, 'MEG Arabic Language Localizer', ...
    1, {'P001'});
if isempty(answer)
    subjectId = [];
else
    subjectId = answer{1};
end
end

function [subjectId, safeSubjectId] = validateSubjectId(subjectId)
subjectId = strtrim(string(subjectId));
if ~isscalar(subjectId) || strlength(subjectId) == 0
    error('ArabicLocalizer:InvalidSubjectId', ...
        'subjectId must be one nonblank value.');
end
safeSubjectId = regexprep(subjectId, '[^A-Za-z0-9_-]', '_');
if strlength(safeSubjectId) == 0
    error('ArabicLocalizer:InvalidSubjectId', ...
        'subjectId must contain a filename-safe character.');
end
end

function ensureDirectory(pathName)
if exist(pathName, 'dir') ~= 7
    mkdir(pathName);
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
requiredFunctions = {'Screen', 'PsychDefaultSetup', 'KbQueueCreate', 'GetSecs'};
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
schedule.trigger_off_onset = NaN(nTrials, 1);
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

function files = outputFiles(dataDir, logDir, runBaseName)
files = struct();
files.final = artifactPaths(dataDir, runBaseName);
files.initialized = artifactPaths(dataDir, ...
    [runBaseName '_desc-initialized']);
files.autosave = artifactPaths(dataDir, ...
    [runBaseName '_desc-autosave']);
files.abort = artifactPaths(dataDir, [runBaseName '_desc-abort']);
files.crash = artifactPaths(dataDir, [runBaseName '_desc-crash']);
files.consoleLog = fullfile(logDir, ...
    [runBaseName '_desc-matlabconsole_log.txt']);
end

function hardwareInfo = emergencyQuiesceTriggers(window, cfg, hardwareInfo)
% Clear a possibly asserted trigger before slower recovery-file writes.
hardwareInfo.emergency_quiesce_attempted = true;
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

function paths = artifactPaths(dataDir, prefix)
paths = struct();
paths.mat = fullfile(dataDir, [prefix '_beh.mat']);
paths.trials = fullfile(dataDir, [prefix '_trials.csv']);
paths.events = fullfile(dataDir, [prefix '_events.tsv']);
paths.eventsJson = fullfile(dataDir, [prefix '_events.json']);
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
    Screen('Preference', 'VisualDebugLevel', 3);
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
    textureHandles(row) = Screen('MakeTexture', window, imageData);
end
end

function destinationRect = centeredTextureRect(windowRect, textureSizePx)
[centerX, centerY] = RectCenter(windowRect);
destinationRect = CenterRectOnPointd( ...
    [0 0 textureSizePx textureSizePx], centerX, centerY);
end

function showStartScreen(window, triggerRect, cfg, nPresentations)
Screen('FillRect', window, cfg.backgroundColor);
Screen('TextFont', window, 'Arial');
Screen('TextSize', window, 32);
message = sprintf([ ...
    'MEG ARABIC LANGUAGE LOCALIZER\n\n' ...
    'Operator: confirm that KIT recording is running and the participant is ready.\n\n' ...
    'The task is passive; the participant does not press a button.\n' ...
    '%d presentations (%.1f minutes after the pre-run baseline).\n\n' ...
    'Press SPACE on the stimulus computer to start.\n' ...
    'ESC or Q aborts safely.'], nPresentations, ...
    nPresentations * (cfg.stimulusSeconds + cfg.blankSeconds) / 60);
DrawFormattedText(window, message, 'center', 'center', cfg.textColor, ...
    90, [], [], 1.25);
Screen('FillRect', window, cfg.backgroundColor, triggerRect);
Screen('Flip', window);
end

function waitForOperatorStartOrAbort(cfg)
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
        triggerRect, triggerRgb, cfg)
Screen('FillRect', window, cfg.backgroundColor);
Screen('DrawTexture', window, texture, [], destinationRect);
Screen('FillRect', window, triggerRgb, triggerRect);
end

function drawBlankFrame(window, triggerRect, triggerRgb, cfg)
Screen('FillRect', window, cfg.backgroundColor);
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

function checkForAbort()
[pressed, firstPress] = KbQueueCheck();
if pressed && (firstPress(KbName('ESCAPE')) > 0 || ...
        firstPress(KbName('q')) > 0)
    error('ArabicLocalizer:UserAbort', 'Operator pressed ESC or Q.');
end
end

function okay = timingWithinFrames(measured, expected, ifi, toleranceFrames)
okay = abs(measured - expected) <= toleranceFrames * ifi;
end

function enforceTimingOrAbort(cfg, timingOkay, intervalName, trial, ...
        measuredDuration, expectedDuration, tolerance)
if cfg.abortOnTimingViolation && ~timingOkay
    error('ArabicLocalizer:TimingViolation', ...
        ['Trial %d %s lasted %.6f s; expected %.6f s (+/- %.6f s). ' ...
        'The run was stopped to protect data quality.'], ...
        trial, intervalName, measuredDuration, expectedDuration, tolerance);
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
paths = files.(saveKind);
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
save(paths.mat, 'snapshot');
writetable(schedule, paths.trials, 'Encoding', 'UTF-8');
[events, eventsSidecar] = build_arabic_localizer_events( ...
    schedule, runInfo, cfg, triggerMap);
writetable(events, paths.events, 'FileType', 'text', ...
    'Delimiter', '\t', 'Encoding', 'UTF-8');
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

function showEndScreen(window, triggerRect, schedule, runInfo, displayInfo, cfg)
stimulusMisses = sum(~schedule.stimulus_timing_ok);
blankMisses = sum(~schedule.blank_timing_ok);
pulseMisses = sum(~schedule.trigger_pulse_timing_ok) + ...
    double(~runInfo.run_start_trigger_pulse_timing_ok);
Screen('FillRect', window, cfg.backgroundColor);
Screen('TextFont', window, 'Arial');
Screen('TextSize', window, 32);
message = sprintf([ ...
    'FINISHED\n\nThank you.\n\n' ...
    'Timing checks outside tolerance:\n' ...
    '%d stimulus, %d blank, %d trigger pulse\n' ...
    'Measured refresh: %.3f Hz'], stimulusMisses, blankMisses, ...
    pulseMisses, displayInfo.measured_fps);
DrawFormattedText(window, message, 'center', 'center', cfg.textColor, ...
    80, [], [], 1.25);
Screen('FillRect', window, cfg.backgroundColor, triggerRect);
Screen('Flip', window);
end

function cleanupExperiment(window, textureHandles, displayInfo, cfg)
% Idempotent best-effort cleanup used by success, abort, and crash paths.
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
