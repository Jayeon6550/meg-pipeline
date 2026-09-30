function main(subjectId)
% MAIN Run the production Arabic SEEG language localizer.
%
% In MATLAB, change into this folder and enter:
%   main
%
% The experiment prompts for the subject ID, requires the Arduino trigger
% box, presents all 80 stimuli twice (160 trials; 5 minutes 20 seconds),
% and saves MAT/CSV files into data/. ESC or Q aborts safely and saves the
% partial run. An ID may also be supplied directly, for example main('P001').

if nargin < 1
    subjectId = [];
end
run_arabic_language_localizer(subjectId, 'production');
end

function run_arabic_language_localizer(subjectId, mode)
% Run the passive Arabic word/nonword/face/house SEEG localizer.
%
% Production (default):
%   run_arabic_language_localizer('P001', 'production')
%
% Full 5:20 run without Arduino:
%   run_arabic_language_localizer('TEST', 'noarduino')
%
% Short full-screen test without Arduino (production timing):
%   run_arabic_language_localizer('TEST', 'debug')

if nargin < 2 || isempty(mode)
    mode = "production";
end
mode = lower(string(mode));
if ~isscalar(mode) || ~ismember(mode, ["production", "noarduino", "debug"])
    error('ArabicLanguageLocalizer:InvalidMode', ...
        'mode must be "production", "noarduino", or "debug".');
end
assertSupportedMatlabRuntime();
assertCompatiblePsychtoolbox();

if nargin < 1 || isempty(subjectId)
    answer = inputdlg({'Subject ID'}, 'Arabic Language Localizer', 1, {'P001'});
    if isempty(answer)
        fprintf('Arabic Language Localizer cancelled before startup.\n');
        return
    end
    subjectId = answer{1};
end
subjectId = strtrim(string(subjectId));
if ~isscalar(subjectId) || strlength(subjectId) == 0
    error('ArabicLanguageLocalizer:InvalidSubjectId', ...
        'subjectId must be one nonblank value.');
end
safeSubjectId = regexprep(subjectId, '[^A-Za-z0-9_-]', '_');
if strlength(safeSubjectId) == 0
    error('ArabicLanguageLocalizer:InvalidSubjectId', ...
        'subjectId must contain at least one filename-safe character.');
end

projectRoot = fileparts(mfilename('fullpath'));
manifestPath = fullfile(projectRoot, 'stimuli', 'stimulus_manifest.csv');
outputDir = fullfile(projectRoot, 'data');
if exist(outputDir, 'dir') ~= 7
    mkdir(outputDir);
end

CFG = arabic_language_localizer_config(mode);
manifest = readtable(manifestPath, 'TextType', 'string', ...
    'Encoding', 'UTF-8', 'VariableNamingRule', 'preserve');
validate_language_localizer_manifest(manifest, projectRoot);

rng('shuffle');
rngState = rng;
schedule = build_language_localizer_schedule(manifest, CFG.nPasses, ...
    CFG.maxConditionRun, CFG.itemsPerCondition);
schedule = initializeResultColumns(schedule, CFG);

runTimestamp = char(datetime('now', 'Format', 'yyyyMMdd_HHmmss'));
switch mode
    case "production"
        runLabel = 'LANG';
    case "noarduino"
        runLabel = 'LANG_NO_ARDUINO';
    otherwise
        runLabel = 'LANG_DEBUG';
end
runBaseName = sprintf('%s_%s_%s', char(safeSubjectId), runLabel, runTimestamp);
files = outputFiles(outputDir, runBaseName);

runInfo = struct();
runInfo.subject_id = char(subjectId);
runInfo.safe_subject_id = char(safeSubjectId);
runInfo.mode = char(mode);
runInfo.run_timestamp = runTimestamp;
runInfo.run_base_name = runBaseName;
runInfo.code_version = CFG.codeVersion;
runInfo.flip_timestamp_source = CFG.flipTimestampSource;
runInfo.project_root = projectRoot;
runInfo.manifest_path = manifestPath;
runInfo.planned_presentations = height(schedule);
runInfo.planned_sequence_seconds = height(schedule) * ...
    (CFG.stimulusSeconds + CFG.blankSeconds);
runInfo.created_at = datetime('now');
runInfo.experiment_start = NaN;
runInfo.first_planned_stimulus_onset = NaN;
runInfo.experiment_end = NaN;

displayInfo = struct();
serialInfo = struct();
window = [];
serialObject = [];
textureHandles = [];
currentTrial = 0;

saveExperimentSnapshot(files, 'initialized', CFG, runInfo, displayInfo, ...
    serialInfo, manifest, schedule, rngState, currentTrial, '');

try
    configureKeyboard();
    ListenChar(-1);
    HideCursor();

    if CFG.useArduino
        [serialObject, serialInfo] = openArduino();
    else
        serialInfo.enabled = false;
        serialInfo.port = '';
        serialInfo.command = '';
        serialInfo.expected_response = '';
        serialInfo.pre_run_pulse_sent = false;
    end

    [window, windowRect, displayInfo] = openExperimentWindow(CFG);
    textureHandles = preloadTextures(window, manifest, projectRoot);
    destinationRect = centeredTextureRect(windowRect, CFG.textureSizePx);

    showStartScreen(window, CFG, height(schedule));
    waitForSpaceOrAbort(CFG);

    Screen('FillRect', window, CFG.backgroundColor);
    [preRunBlankOnset, ~, ~] = flipAtTarget(window, 0, ...
        displayInfo.ifi, CFG);
    runInfo.experiment_start = preRunBlankOnset;
    runInfo.first_planned_stimulus_onset = ...
        preRunBlankOnset + CFG.preRunBlankSeconds;

    presentationOffsets = (0:(height(schedule) - 1))' * ...
        (CFG.stimulusSeconds + CFG.blankSeconds);
    schedule.nominal_stimulus_onset = ...
        runInfo.first_planned_stimulus_onset + presentationOffsets;
    schedule.nominal_blank_onset = ...
        schedule.nominal_stimulus_onset + CFG.stimulusSeconds;
    schedule.planned_stimulus_onset = schedule.nominal_stimulus_onset;
    schedule.planned_blank_onset = schedule.nominal_blank_onset;

    % This overwrites the initialized snapshot with the exact randomized,
    % absolute schedule before the first stimulus is presented.
    saveExperimentSnapshot(files, 'initialized', CFG, runInfo, displayInfo, ...
        serialInfo, manifest, schedule, rngState, currentTrial, '');

    nextStimulusOnsetTarget = runInfo.first_planned_stimulus_onset;
    for trial = 1:height(schedule)
        currentTrial = trial;
        schedule.status(trial) = "running";
        schedule.planned_stimulus_onset(trial) = nextStimulusOnsetTarget;

        Screen('DrawTexture', window, ...
            textureHandles(schedule.manifest_index(trial)), [], destinationRect);
        Screen('DrawingFinished', window);
        [stimulusOnset, stimulusFlipCall, stimulusFlipReturn] = ...
            flipAtTarget(window, schedule.planned_stimulus_onset(trial), ...
            displayInfo.ifi, CFG);
        schedule.actual_stimulus_onset(trial) = stimulusOnset;
        schedule.stimulus_flip_call_time(trial) = stimulusFlipCall;
        schedule.stimulus_flip_return_time(trial) = stimulusFlipReturn;
        schedule.stimulus_onset_error_ms(trial) = 1000 * ...
            (stimulusOnset - schedule.planned_stimulus_onset(trial));
        schedule.presented(trial) = true;

        if CFG.useArduino
            schedule.trigger_command_time(trial) = GetSecs();
            writeline(serialObject, "M");
            schedule.trigger_send_time(trial) = GetSecs();
            schedule.trigger_sent(trial) = true;
        end

        % Check once per visual interval. The keyboard queue retains brief
        % presses, so ESC or Q exits within about one second.
        checkForAbort();

        if trial > 1
            schedule.actual_blank_duration(trial - 1) = stimulusOnset - ...
                schedule.actual_blank_onset(trial - 1);
            schedule.blank_timing_ok(trial - 1) = ...
                abs(schedule.actual_blank_duration(trial - 1) - CFG.blankSeconds) ...
                <= displayInfo.ifi;
            enforceTimingOrAbort(CFG, schedule.blank_timing_ok(trial - 1), ...
                'blank', trial - 1, schedule.actual_blank_duration(trial - 1), ...
                displayInfo.ifi);
        end

        % Keep every stimulus and blank on the precomputed fixed schedule.
        % The scheduled onset targets are exactly one second apart and the
        % fixed 60 Hz display therefore allocates exactly 60 refreshes each.
        schedule.planned_blank_onset(trial) = ...
            schedule.planned_stimulus_onset(trial) + CFG.stimulusSeconds;
        Screen('FillRect', window, CFG.backgroundColor);
        [blankOnset, blankFlipCall, blankFlipReturn] = ...
            flipAtTarget(window, schedule.planned_blank_onset(trial), ...
            displayInfo.ifi, CFG);
        schedule.actual_blank_onset(trial) = blankOnset;
        schedule.blank_flip_call_time(trial) = blankFlipCall;
        schedule.blank_flip_return_time(trial) = blankFlipReturn;
        schedule.blank_onset_error_ms(trial) = 1000 * ...
            (blankOnset - schedule.planned_blank_onset(trial));
        schedule.actual_stimulus_duration(trial) = blankOnset - stimulusOnset;
        schedule.stimulus_timing_ok(trial) = ...
            abs(schedule.actual_stimulus_duration(trial) - CFG.stimulusSeconds) ...
            <= displayInfo.ifi;

        if CFG.useArduino
            [acknowledged, response, acknowledgementTime] = ...
                collectArduinoAcknowledgement(serialObject);
            schedule.trigger_acknowledged(trial) = acknowledged;
            schedule.trigger_response(trial) = response;
            schedule.trigger_ack_time(trial) = acknowledgementTime;
        end

        enforceTimingOrAbort(CFG, schedule.stimulus_timing_ok(trial), ...
            'stimulus', trial, schedule.actual_stimulus_duration(trial), ...
            displayInfo.ifi);

        schedule.status(trial) = "completed";
        if shouldAutosave(trial, schedule, CFG)
            saveExperimentSnapshot(files, 'autosave', CFG, runInfo, ...
                displayInfo, serialInfo, manifest, schedule, rngState, ...
                currentTrial, '');
        end
        checkForAbort();
        nextStimulusOnsetTarget = schedule.planned_blank_onset(trial) + ...
            CFG.blankSeconds;
    end

    finalPlannedBlankEnd = schedule.planned_blank_onset(end) + CFG.blankSeconds;
    WaitSecs('UntilTime', finalPlannedBlankEnd);
    finalBlankEnd = GetSecs();
    schedule.actual_blank_duration(end) = finalBlankEnd - ...
        schedule.actual_blank_onset(end);
    schedule.blank_timing_ok(end) = ...
        abs(schedule.actual_blank_duration(end) - CFG.blankSeconds) <= displayInfo.ifi;
    enforceTimingOrAbort(CFG, schedule.blank_timing_ok(end), 'blank', ...
        height(schedule), schedule.actual_blank_duration(end), displayInfo.ifi);
    runInfo.experiment_end = finalBlankEnd;
    runInfo.actual_sequence_seconds = finalBlankEnd - ...
        schedule.actual_stimulus_onset(1);

    saveExperimentSnapshot(files, 'final', CFG, runInfo, displayInfo, ...
        serialInfo, manifest, schedule, rngState, currentTrial, '');

    showEndScreen(window, schedule, displayInfo, CFG);
    WaitSecs(CFG.endScreenSeconds);
    cleanupExperiment(window, serialObject, textureHandles, displayInfo);

    timingMisses = sum(~schedule.stimulus_timing_ok) + ...
        sum(~schedule.blank_timing_ok);
    fprintf('\nArabic Language Localizer finished.\n');
    fprintf('  Presentations: %d\n', height(schedule));
    fprintf('  Planned sequence: %.1f seconds\n', runInfo.planned_sequence_seconds);
    fprintf('  Timing intervals outside one frame: %d\n', timingMisses);
    fprintf('  MAT: %s\n', files.finalMat);
    fprintf('  CSV: %s\n\n', files.finalCsv);
catch ME
    errorReport = getReport(ME, 'extended', 'hyperlinks', 'off');
    if strcmp(ME.identifier, 'ArabicLanguageLocalizer:UserAbort')
        saveKind = 'abort';
    else
        saveKind = 'crash';
    end
    try
        saveExperimentSnapshot(files, saveKind, CFG, runInfo, displayInfo, ...
            serialInfo, manifest, schedule, rngState, currentTrial, errorReport);
    catch saveError
        fprintf(2, 'Could not write %s recovery snapshot: %s\n', ...
            saveKind, saveError.message);
    end
    cleanupExperiment(window, serialObject, textureHandles, displayInfo);
    if strcmp(ME.identifier, 'ArabicLanguageLocalizer:UserAbort')
        fprintf('\nArabic Language Localizer aborted by ESC or Q. Recovery data saved.\n\n');
        return
    end
    fprintf(2, '\nArabic Language Localizer crashed:\n%s\n', errorReport);
    rethrow(ME)
end
end

function assertSupportedMatlabRuntime()
% Intel MATLAB under Rosetta produced invalid Vulkan/Metal flip timestamps
% on the target Apple Silicon Mac. Require the installed native R2025b.
if ismac && strcmp(computer('arch'), 'maci64')
    error('ArabicLanguageLocalizer:NativeMatlabRequired', [ ...
        'This is Intel MATLAB running under Rosetta on an Apple Silicon Mac. ' ...
        'That combination produced invalid Psychtoolbox Vulkan timestamps. ' ...
        'Close MATLAB R2024b and run the experiment in MATLAB R2025b ' ...
        '(native Apple Silicon; computer(''arch'') must report ''maca64'').']);
end
end

function assertCompatiblePsychtoolbox()
% The current Apple-Silicon backend is installed separately from the older
% MATLAB Add-On build that produced PsychPresent timestamp timeouts here.
activeBackend = which('PsychVulkanCore');
requiredFolder = [filesep 'Psychtoolbox-3.0.22.2' filesep];
if isempty(activeBackend) || ~contains(activeBackend, requiredFolder)
    error('ArabicLanguageLocalizer:PsychtoolboxUpdateRequired', [ ...
        'This MATLAB session is still using the older Psychtoolbox backend. ' ...
        'Close MATLAB completely, reopen MATLAB R2025b, return to this folder, ' ...
        'and run main again. The installed compatible backend is ' ...
        '/Users/tarek__nabih/Documents/MATLAB/Psychtoolbox-3.0.22.2.']);
end
end

function schedule = initializeResultColumns(schedule, CFG)
nTrials = height(schedule);
schedule.status = repmat("pending", nTrials, 1);
schedule.presented = false(nTrials, 1);
schedule.nominal_stimulus_onset = NaN(nTrials, 1);
schedule.nominal_blank_onset = NaN(nTrials, 1);
schedule.planned_stimulus_onset = NaN(nTrials, 1);
schedule.actual_stimulus_onset = NaN(nTrials, 1);
schedule.stimulus_flip_call_time = NaN(nTrials, 1);
schedule.stimulus_flip_return_time = NaN(nTrials, 1);
schedule.stimulus_onset_error_ms = NaN(nTrials, 1);
schedule.planned_blank_onset = NaN(nTrials, 1);
schedule.actual_blank_onset = NaN(nTrials, 1);
schedule.blank_flip_call_time = NaN(nTrials, 1);
schedule.blank_flip_return_time = NaN(nTrials, 1);
schedule.blank_onset_error_ms = NaN(nTrials, 1);
schedule.actual_stimulus_duration = NaN(nTrials, 1);
schedule.actual_blank_duration = NaN(nTrials, 1);
schedule.stimulus_timing_ok = false(nTrials, 1);
schedule.blank_timing_ok = false(nTrials, 1);
schedule.trigger_expected = repmat(logical(CFG.useArduino), nTrials, 1);
schedule.trigger_command_time = NaN(nTrials, 1);
schedule.trigger_send_time = NaN(nTrials, 1);
schedule.trigger_sent = false(nTrials, 1);
schedule.trigger_acknowledged = false(nTrials, 1);
schedule.trigger_ack_time = NaN(nTrials, 1);
schedule.trigger_response = strings(nTrials, 1);
schedule.flip_timestamp_source = repmat(string(CFG.flipTimestampSource), nTrials, 1);
end

function files = outputFiles(outputDir, runBaseName)
files = struct();
files.finalMat = fullfile(outputDir, [runBaseName '.mat']);
files.finalCsv = fullfile(outputDir, [runBaseName '.csv']);
files.autosaveMat = fullfile(outputDir, [runBaseName '_autosave.mat']);
files.autosaveCsv = fullfile(outputDir, [runBaseName '_autosave.csv']);
files.abortMat = fullfile(outputDir, [runBaseName '_abort.mat']);
files.abortCsv = fullfile(outputDir, [runBaseName '_abort.csv']);
files.crashMat = fullfile(outputDir, [runBaseName '_crash.mat']);
files.crashCsv = fullfile(outputDir, [runBaseName '_crash.csv']);
end

function configureKeyboard()
KbName('UnifyKeyNames');
allowedKeys = [KbName('space'), KbName('ESCAPE'), KbName('q')];
RestrictKeysForKbCheck(unique(allowedKeys));

% Use the asynchronous keyboard queue so a short ESC or Q press is not
% missed while Screen('Flip') is waiting for the next scheduled onset.
try
    KbQueueRelease();
catch
end
keyList = zeros(1, 256);
keyList(unique(allowedKeys)) = 1;
KbQueueCreate([], keyList);
KbQueueStart();
KbQueueFlush();
end

function [serialObject, serialInfo] = openArduino()
ports = string(serialportlist('available'));
usbPorts = ports(contains(lower(ports), 'usbmodem'));
if isempty(usbPorts)
    error('ArabicLanguageLocalizer:ArduinoNotFound', ...
        ['Production mode requires the Leonardo/Arduino. No available ' ...
        'usbmodem serial port was found.']);
end
cuPorts = usbPorts(contains(usbPorts, '/dev/cu.'));
if ~isempty(cuPorts)
    selectedPort = cuPorts(1);
else
    selectedPort = usbPorts(1);
end

serialObject = serialport(selectedPort, 115200, 'Timeout', 1.0);
configureTerminator(serialObject, 'LF');
pause(1.5);
flush(serialObject);

serialInfo = struct();
serialInfo.enabled = true;
serialInfo.port = char(selectedPort);
serialInfo.baud = 115200;
serialInfo.command = 'M';
serialInfo.expected_response = 'R';
serialInfo.pre_run_pulse_sent = false;
fprintf('Arduino ready on %s.\n', selectedPort);
end

function [window, windowRect, displayInfo] = openExperimentWindow(CFG)
Screen('Preference', 'SkipSyncTests', double(CFG.skipSyncTests));
Screen('Preference', 'VisualDebugLevel', 3);
AssertOpenGL;
screenNumber = max(Screen('Screens'));

originalResolution = Screen('Resolution', screenNumber);
refreshRateChanged = false;
if CFG.requestRefreshRate
    availableModes = Screen('Resolutions', screenNumber);
    sameSize = [availableModes.width] == originalResolution.width & ...
        [availableModes.height] == originalResolution.height;
    availableHz = unique([availableModes(sameSize).hz]);
    if ~any(abs(availableHz - CFG.requestedHz) < 0.1)
        error('ArabicLanguageLocalizer:RefreshRateUnavailable', [ ...
            'The display cannot use the required fixed %.0f Hz mode at ' ...
            '%dx%d. Available rates at this size: %s Hz.'], ...
            CFG.requestedHz, originalResolution.width, ...
            originalResolution.height, strjoin(string(availableHz), ', '));
    end
    % Same display-mode call used by PB_gabor_no_catch_main.m.
    Screen('Resolution', screenNumber, [], [], CFG.requestedHz);
    refreshRateChanged = true;
end

try
    PsychImaging('PrepareConfiguration');
    if CFG.useRetinaResolution
        PsychImaging('AddTask', 'General', 'UseRetinaResolution');
    end
    if CFG.fullScreen
        requestedRect = [];
    else
        screenRect = Screen('Rect', screenNumber);
        windowWidth = min(1000, screenRect(3) - 100);
        windowHeight = min(700, screenRect(4) - 100);
        requestedRect = CenterRectOnPointd([0 0 windowWidth windowHeight], ...
            screenRect(3) / 2, screenRect(4) / 2);
    end
    [window, windowRect] = PsychImaging('OpenWindow', screenNumber, ...
        CFG.backgroundColor, requestedRect);
catch windowError
    if refreshRateChanged
        Screen('Resolution', screenNumber, originalResolution.width, ...
            originalResolution.height, originalResolution.hz, ...
            originalResolution.pixelSize);
    end
    rethrow(windowError)
end
Priority(MaxPriority(window));

% The optional FTGL plugin is not installed on this laptop. The legacy
% renderer is fully sufficient for the English start/end screens; all Arabic
% is pre-rendered into textures and never depends on Screen('DrawText').
originalTextRenderer = Screen('Preference', 'TextRenderer');
Screen('Preference', 'TextRenderer', 0);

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
displayInfo.requested_refresh_hz = CFG.requestedHz;
displayInfo.original_refresh_hz = originalResolution.hz;
displayInfo.fixed_refresh_requested = CFG.requestRefreshRate;
displayInfo.refresh_rate_changed = refreshRateChanged;
displayInfo.flip_dont_sync = CFG.flipDontSync;
displayInfo.flip_timestamp_source = CFG.flipTimestampSource;
displayInfo.original_text_renderer = originalTextRenderer;
displayInfo.active_text_renderer = 0;
displayInfo.full_screen = CFG.fullScreen;
displayInfo.retina_resolution = CFG.useRetinaResolution;
displayInfo.skip_sync_tests = CFG.skipSyncTests;
if CFG.requestRefreshRate && abs(displayInfo.measured_fps - CFG.requestedHz) > 0.5
    Screen('CloseAll');
    error('ArabicLanguageLocalizer:WrongRefreshRate', ...
        'Requested fixed %.0f Hz, but Psychtoolbox measured %.3f Hz.', ...
        CFG.requestedHz, displayInfo.measured_fps);
end
end

function textureHandles = preloadTextures(window, manifest, projectRoot)
textureHandles = zeros(height(manifest), 1);
for row = 1:height(manifest)
    assetPath = fullfile(projectRoot, char(manifest.asset_file(row)));
    imageData = imread(assetPath);
    if ismatrix(imageData)
        imageData = repmat(imageData, 1, 1, 3);
    elseif size(imageData, 3) == 4
        imageData = imageData(:, :, 1:3);
    end
    textureHandles(row) = Screen('MakeTexture', window, imageData);
end
end

function destinationRect = centeredTextureRect(windowRect, textureSize)
[centerX, centerY] = RectCenter(windowRect);
destinationRect = CenterRectOnPointd([0 0 textureSize textureSize], centerX, centerY);
end

function [onsetProxy, flipCallTime, flipReturnTime] = ...
        flipAtTarget(window, targetOnset, ifi, CFG)
% Skip only Vulkan's broken optional timestamp retrieval. With dontsync=1,
% Screen still schedules the swap on vertical retrace. The explicit wait is
% harmless on the current blocking backend and also protects timing if a
% future backend returns immediately after queueing the swap.
if targetOnset > 0
    flipWhen = targetOnset - 0.5 * ifi;
else
    flipWhen = 0;
end

flipCallTime = GetSecs();
if CFG.flipDontSync == 1
    Screen('Flip', window, flipWhen, 0, 1);
    if targetOnset > 0
        WaitSecs('UntilTime', targetOnset);
    end
    flipReturnTime = GetSecs();
    onsetProxy = flipReturnTime;
else
    onsetProxy = Screen('Flip', window, flipWhen);
    flipReturnTime = GetSecs();
end
end

function showStartScreen(window, CFG, nPresentations)
Screen('FillRect', window, CFG.backgroundColor);
Screen('TextFont', window, 'Arial');
Screen('TextSize', window, 34);
switch CFG.mode
    case 'production'
        heading = 'PASSIVE LANGUAGE LOCALIZER';
    case 'noarduino'
        heading = 'FULL RUN - NO ARDUINO';
    otherwise
        heading = 'DEBUG MODE - NO ARDUINO';
end
message = sprintf([ ...
    '%s\n\nKeep your eyes on the center of the screen.\n' ...
    'Simply watch each stimulus. No response is required.\n\n' ...
    '%d presentations\n\nPress SPACE to start. ESC or Q aborts safely.'], ...
    heading, nPresentations);
DrawFormattedText(window, message, 'center', 'center', CFG.textColor, 80, [], [], 1.3);
Screen('Flip', window, 0, 0, CFG.flipDontSync);
end

function showEndScreen(window, schedule, displayInfo, CFG)
stimulusMisses = sum(~schedule.stimulus_timing_ok);
blankMisses = sum(~schedule.blank_timing_ok);
Screen('FillRect', window, CFG.backgroundColor);
Screen('TextFont', window, 'Arial');
Screen('TextSize', window, 34);
message = sprintf([ ...
    'FINISHED\n\nThank you.\n\n' ...
    'Timing intervals outside one frame: %d stimulus, %d blank\n' ...
    'Measured refresh: %.2f Hz'], ...
    stimulusMisses, blankMisses, displayInfo.measured_fps);
DrawFormattedText(window, message, 'center', 'center', CFG.textColor, 80, [], [], 1.3);
Screen('Flip', window, 0, 0, CFG.flipDontSync);
end

function waitForSpaceOrAbort(CFG)
% Test automation is opt-in through a process-local environment variable;
% normal debug and experimental runs always wait for the operator's SPACE.
if strcmp(CFG.mode, 'debug') && ...
        strcmp(getenv('ARABIC_LOCALIZER_AUTOSTART'), '1')
    WaitSecs(0.5);
    KbQueueFlush();
    return
end
KbQueueFlush();
while true
    [pressed, firstPress] = KbQueueCheck();
    if pressed
        if firstPress(KbName('ESCAPE')) > 0 || firstPress(KbName('q')) > 0
            error('ArabicLanguageLocalizer:UserAbort', ...
                'User pressed ESC or Q.');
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

function checkForAbort()
[pressed, firstPress] = KbQueueCheck();
if pressed && (firstPress(KbName('ESCAPE')) > 0 || ...
        firstPress(KbName('q')) > 0)
    error('ArabicLanguageLocalizer:UserAbort', 'User pressed ESC or Q.');
end
end

function enforceTimingOrAbort(CFG, timingOkay, intervalName, trial, ...
        measuredDuration, ifi)
if CFG.abortOnTimingViolation && ~timingOkay
    error('ArabicLanguageLocalizer:TimingViolation', ...
        ['Trial %d %s lasted %.6f seconds; required %.6f +/- one ' ...
        'display frame (%.6f seconds). Run aborted to prevent invalid data.'], ...
        trial, intervalName, measuredDuration, ...
        intervalDuration(CFG, intervalName), ifi);
end
end

function duration = intervalDuration(CFG, intervalName)
if strcmp(intervalName, 'stimulus')
    duration = CFG.stimulusSeconds;
else
    duration = CFG.blankSeconds;
end
end

function [acknowledged, response, acknowledgementTime] = ...
        collectArduinoAcknowledgement(serialObject)
acknowledged = false;
response = "";
acknowledgementTime = NaN;
if serialObject.NumBytesAvailable > 0
    response = strtrim(string(readline(serialObject)));
    acknowledgementTime = GetSecs();
    acknowledged = response == "R";
end
end

function tf = shouldAutosave(trial, schedule, CFG)
tf = mod(trial, CFG.autosaveEveryTrials) == 0 || trial == height(schedule);
if trial < height(schedule)
    tf = tf || schedule.pass_number(trial) ~= schedule.pass_number(trial + 1);
end
end

function saveExperimentSnapshot(files, saveKind, CFG, runInfo, displayInfo, ...
        serialInfo, manifest, schedule, rngState, currentTrial, errorReport)
switch lower(saveKind)
    case {'initialized', 'final'}
        matPath = files.finalMat;
        csvPath = files.finalCsv;
    case 'autosave'
        matPath = files.autosaveMat;
        csvPath = files.autosaveCsv;
    case 'abort'
        matPath = files.abortMat;
        csvPath = files.abortCsv;
    case 'crash'
        matPath = files.crashMat;
        csvPath = files.crashCsv;
    otherwise
        error('ArabicLanguageLocalizer:UnknownSaveKind', ...
            'Unknown save kind: %s', saveKind);
end

snapshot = struct();
snapshot.save_kind = saveKind;
snapshot.saved_at = datetime('now');
snapshot.current_trial = currentTrial;
snapshot.error_report = errorReport;
snapshot.config = CFG;
snapshot.run_info = runInfo;
snapshot.display_info = displayInfo;
snapshot.serial_info = serialInfo;
snapshot.rng_state = rngState;
snapshot.manifest = manifest;
snapshot.schedule = schedule;
save(matPath, 'snapshot');
writetable(schedule, csvPath, 'Encoding', 'UTF-8');
end

function cleanupExperiment(window, serialObject, textureHandles, displayInfo)
try
    if ~isempty(textureHandles)
        Screen('Close', textureHandles);
    end
catch
end
try
    if ~isempty(window)
        Screen('CloseAll');
    else
        sca;
    end
catch
end
try
    Priority(0);
catch
end
try
    ShowCursor();
catch
end
try
    ListenChar(0);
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
    if isstruct(displayInfo) && isfield(displayInfo, 'original_text_renderer')
        Screen('Preference', 'TextRenderer', displayInfo.original_text_renderer);
    end
catch
end
try
    if ~isempty(serialObject)
        delete(serialObject);
    end
catch
end
end

function CFG = arabic_language_localizer_config(mode)
% Return validated run settings for the Arabic language localizer.

if nargin < 1 || isempty(mode)
    mode = "production";
end
mode = lower(string(mode));
if ~isscalar(mode) || ~ismember(mode, ["production", "noarduino", "debug"])
    error('ArabicLanguageLocalizer:InvalidMode', ...
        'mode must be "production", "noarduino", or "debug".');
end

CFG = struct();
CFG.codeVersion = 'arabic_language_localizer_minimal_v1';
CFG.mode = char(mode);
CFG.nPasses = 2;
CFG.maxConditionRun = 3;
CFG.textureSizePx = 500;
CFG.backgroundColor = [0 0 0];
CFG.textColor = [255 255 255];
CFG.preRunBlankSeconds = 2.0;
CFG.endScreenSeconds = 2.0;

% Presentation is identical in every mode. Modes may change only hardware
% use and the number of stimuli included in a test run.
CFG.fullScreen = true;
CFG.useRetinaResolution = true;
CFG.skipSyncTests = false;
CFG.requestRefreshRate = true;
CFG.requestedHz = 60;
CFG.flipDontSync = 1;
CFG.flipTimestampSource = 'scheduled_vbl_plus_post_flip_GetSecs';
CFG.stimulusSeconds = 1.0;
CFG.blankSeconds = 1.0;
CFG.abortOnTimingViolation = true;

switch mode
    case "production"
        CFG.useArduino = true;
        CFG.itemsPerCondition = Inf;
        CFG.autosaveEveryTrials = 10;
    case "noarduino"
        CFG.useArduino = false;
        CFG.itemsPerCondition = Inf;
        CFG.autosaveEveryTrials = 10;
    otherwise
        CFG.useArduino = false;
        CFG.itemsPerCondition = 2;
        CFG.autosaveEveryTrials = 4;
end
end

function schedule = build_language_localizer_schedule(manifest, nPasses, maxConditionRun, itemsPerCondition)
% Create independently randomized passes with balanced condition constraints.

if nargin < 2 || isempty(nPasses)
    nPasses = 2;
end
if nargin < 3 || isempty(maxConditionRun)
    maxConditionRun = 3;
end
if nargin < 4 || isempty(itemsPerCondition)
    itemsPerCondition = Inf;
end
if ~istable(manifest)
    error('ArabicLanguageLocalizer:ScheduleNeedsTable', ...
        'manifest must be a MATLAB table.');
end
if nPasses < 1 || nPasses ~= round(nPasses)
    error('ArabicLanguageLocalizer:InvalidPassCount', ...
        'nPasses must be a positive integer.');
end
if maxConditionRun < 1 || maxConditionRun ~= round(maxConditionRun)
    error('ArabicLanguageLocalizer:InvalidRunConstraint', ...
        'maxConditionRun must be a positive integer.');
end

expectedConditions = ["arabic_word"; "arabic_nonword"; "face"; "house"];
conditions = string(manifest.condition);
selectedManifestRows = zeros(0, 1);
for conditionIndex = 1:numel(expectedConditions)
    matchingRows = find(conditions == expectedConditions(conditionIndex));
    if isfinite(itemsPerCondition)
        if itemsPerCondition < 1 || itemsPerCondition ~= round(itemsPerCondition)
            error('ArabicLanguageLocalizer:InvalidDebugItemCount', ...
                'itemsPerCondition must be a positive integer or Inf.');
        end
        if numel(matchingRows) < itemsPerCondition
            error('ArabicLanguageLocalizer:InsufficientConditionItems', ...
                'Condition %s has fewer than %d items.', ...
                expectedConditions(conditionIndex), itemsPerCondition);
        end
        matchingRows = matchingRows(1:itemsPerCondition);
    end
    selectedManifestRows = [selectedManifestRows; matchingRows(:)]; %#ok<AGROW>
end

baseManifest = manifest(selectedManifestRows, :);
nItemsPerPass = height(baseManifest);
allManifestRows = zeros(nItemsPerPass * nPasses, 1);
passNumbers = zeros(nItemsPerPass * nPasses, 1);
passTrials = zeros(nItemsPerPass * nPasses, 1);

previousConditionTail = strings(0, 1);
previousLastStimulus = "";
writeIndex = 0;
for passNumber = 1:nPasses
    foundOrder = false;
    for attempt = 1:10000
        candidateOrder = randperm(nItemsPerPass);
        candidateConditions = string(baseManifest.condition(candidateOrder));
        candidateStimuli = string(baseManifest.stimulus_id(candidateOrder));
        if previousLastStimulus ~= "" && candidateStimuli(1) == previousLastStimulus
            continue
        end
        if ~conditionSequenceIsValid(previousConditionTail, ...
                candidateConditions, maxConditionRun)
            continue
        end
        foundOrder = true;
        break
    end
    if ~foundOrder
        error('ArabicLanguageLocalizer:RandomizationFailed', ...
            'Could not create pass %d after 10,000 constrained shuffles.', passNumber);
    end

    passRows = selectedManifestRows(candidateOrder);
    targetRows = writeIndex + (1:nItemsPerPass);
    allManifestRows(targetRows) = passRows;
    passNumbers(targetRows) = passNumber;
    passTrials(targetRows) = (1:nItemsPerPass)';
    writeIndex = writeIndex + nItemsPerPass;

    tailLength = min(maxConditionRun, numel(candidateConditions));
    previousConditionTail = candidateConditions((end - tailLength + 1):end);
    previousLastStimulus = candidateStimuli(end);
end

schedule = manifest(allManifestRows, :);
presentationIndex = (1:height(schedule))';
repeatNumber = passNumbers;
manifestIndex = allManifestRows;
schedule = addvars(schedule, presentationIndex, passNumbers, passTrials, ...
    repeatNumber, manifestIndex, 'Before', 1, 'NewVariableNames', ...
    {'presentation_index', 'pass_number', 'pass_trial', ...
    'repeat_number', 'manifest_index'});

if ~conditionSequenceIsValid(strings(0, 1), string(schedule.condition), maxConditionRun)
    error('ArabicLanguageLocalizer:InternalScheduleError', ...
        'Final schedule violates the maximum condition-run constraint.');
end
for passNumber = 1:nPasses
    passRows = schedule.pass_number == passNumber;
    if numel(unique(string(schedule.stimulus_id(passRows)))) ~= nItemsPerPass
        error('ArabicLanguageLocalizer:DuplicateWithinPass', ...
            'Pass %d does not contain every selected stimulus exactly once.', passNumber);
    end
end
end

function isValid = conditionSequenceIsValid(previousTail, candidateConditions, maxRun)
sequence = [string(previousTail(:)); string(candidateConditions(:))];
if isempty(sequence)
    isValid = true;
    return
end
currentRun = 1;
isValid = true;
for index = 2:numel(sequence)
    if sequence(index) == sequence(index - 1)
        currentRun = currentRun + 1;
        if currentRun > maxRun
            isValid = false;
            return
        end
    else
        currentRun = 1;
    end
end
end

function report = validate_language_localizer_manifest(manifestInput, projectRoot)
% Validate manifest composition and every referenced 255x255 asset.

if nargin < 1 || isempty(manifestInput)
    projectRoot = fileparts(mfilename('fullpath'));
    manifestInput = fullfile(projectRoot, 'stimuli', 'stimulus_manifest.csv');
end

if istable(manifestInput)
    manifest = manifestInput;
    if nargin < 2 || isempty(projectRoot)
        projectRoot = fileparts(mfilename('fullpath'));
    end
else
    manifestPath = char(manifestInput);
    if exist(manifestPath, 'file') ~= 2
        error('ArabicLanguageLocalizer:MissingManifest', ...
            'Stimulus manifest does not exist: %s', manifestPath);
    end
    manifest = readtable(manifestPath, 'TextType', 'string', ...
        'Encoding', 'UTF-8', 'VariableNamingRule', 'preserve');
    if nargin < 2 || isempty(projectRoot)
        projectRoot = fileparts(fileparts(manifestPath));
    end
end

requiredColumns = {'stimulus_id', 'condition', 'source_id', 'arabic_text', ...
    'source_category', 'length', 'asset_file'};
missingColumns = setdiff(requiredColumns, manifest.Properties.VariableNames);
if ~isempty(missingColumns)
    error('ArabicLanguageLocalizer:InvalidManifestColumns', ...
        'Manifest is missing columns: %s', strjoin(missingColumns, ', '));
end
if height(manifest) ~= 80
    error('ArabicLanguageLocalizer:WrongManifestSize', ...
        'Manifest must contain 80 unique stimuli; found %d.', height(manifest));
end

stimulusIds = string(manifest.stimulus_id);
if any(ismissing(stimulusIds) | strlength(strtrim(stimulusIds)) == 0)
    error('ArabicLanguageLocalizer:BlankStimulusId', ...
        'Every stimulus_id must be nonblank.');
end
if numel(unique(stimulusIds)) ~= height(manifest)
    error('ArabicLanguageLocalizer:DuplicateStimulusId', ...
        'Every stimulus_id must be unique.');
end

expectedConditions = ["arabic_word"; "arabic_nonword"; "face"; "house"];
conditions = string(manifest.condition);
unexpectedConditions = setdiff(unique(conditions), expectedConditions);
if ~isempty(unexpectedConditions)
    error('ArabicLanguageLocalizer:UnexpectedCondition', ...
        'Unexpected condition labels: %s', ...
        strjoin(cellstr(unexpectedConditions), ', '));
end
conditionCounts = zeros(numel(expectedConditions), 1);
for conditionIndex = 1:numel(expectedConditions)
    conditionCounts(conditionIndex) = ...
        sum(conditions == expectedConditions(conditionIndex));
    if conditionCounts(conditionIndex) ~= 20
        error('ArabicLanguageLocalizer:UnbalancedConditions', ...
            'Condition %s must contain 20 stimuli; found %d.', ...
            expectedConditions(conditionIndex), conditionCounts(conditionIndex));
    end
end

arabicText = string(manifest.arabic_text);
arabicText(ismissing(arabicText)) = "";
arabicRows = ismember(conditions, ["arabic_word", "arabic_nonword"]);
if any(strlength(strtrim(arabicText(arabicRows))) == 0)
    error('ArabicLanguageLocalizer:BlankArabicText', ...
        'Every Arabic word and nonword row must contain arabic_text.');
end
if any(strlength(strtrim(arabicText(~arabicRows))) > 0)
    error('ArabicLanguageLocalizer:UnexpectedImageText', ...
        'Face and house rows must not contain arabic_text.');
end

sourceCategories = string(manifest.source_category);
stimulusLengths = manifest.length;
for category = ["Artificial", "Natural"]
    for requestedLength = [4 5]
        cellCount = sum(conditions == "arabic_word" & ...
            sourceCategories == category & stimulusLengths == requestedLength);
        if cellCount ~= 5
            error('ArabicLanguageLocalizer:UnbalancedWordCells', ...
                'Need 5 %s length-%d words; found %d.', ...
                category, requestedLength, cellCount);
        end
    end
end
for requestedLength = [4 5]
    cellCount = sum(conditions == "arabic_nonword" & ...
        stimulusLengths == requestedLength);
    if cellCount ~= 10
        error('ArabicLanguageLocalizer:UnbalancedNonwordLengths', ...
            'Need 10 length-%d nonwords; found %d.', requestedLength, cellCount);
    end
end

assetFiles = string(manifest.asset_file);
if numel(unique(assetFiles)) ~= height(manifest)
    error('ArabicLanguageLocalizer:DuplicateAssetPath', ...
        'Every manifest row must reference a distinct asset_file.');
end
for row = 1:height(manifest)
    assetPath = fullfile(projectRoot, char(assetFiles(row)));
    if exist(assetPath, 'file') ~= 2
        error('ArabicLanguageLocalizer:MissingAsset', ...
            'Missing asset for %s: %s', stimulusIds(row), assetPath);
    end
    imageInfo = imfinfo(assetPath);
    if imageInfo.Width ~= 255 || imageInfo.Height ~= 255
        error('ArabicLanguageLocalizer:WrongAssetDimensions', ...
            'Asset %s must be 255x255; found %dx%d.', ...
            assetPath, imageInfo.Width, imageInfo.Height);
    end
    if arabicRows(row)
        imageData = imread(assetPath);
        if ismatrix(imageData)
            imageData = repmat(imageData, 1, 1, 3);
        elseif size(imageData, 3) == 4
            imageData = imageData(:, :, 1:3);
        end
        cornerPixels = [reshape(imageData(1, 1, :), 1, []), ...
            reshape(imageData(1, end, :), 1, []), ...
            reshape(imageData(end, 1, :), 1, []), ...
            reshape(imageData(end, end, :), 1, [])];
        if any(cornerPixels ~= 0)
            error('ArabicLanguageLocalizer:ArabicBackgroundNotBlack', ...
                'Arabic asset %s must have a black background.', assetPath);
        end
        if max(imageData(:)) < 250
            error('ArabicLanguageLocalizer:ArabicForegroundNotWhite', ...
                'Arabic asset %s does not contain white lettering.', assetPath);
        end
    end
end

report = struct();
report.validated_at = datetime('now');
report.total_stimuli = height(manifest);
report.condition_counts = table(expectedConditions, conditionCounts, ...
    'VariableNames', {'condition', 'count'});
report.unique_asset_count = numel(unique(assetFiles));
report.arabic_white_on_black = true;
report.project_root = projectRoot;
end
