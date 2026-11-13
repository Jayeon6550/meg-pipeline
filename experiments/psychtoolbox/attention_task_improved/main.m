function main(varargin)
%MAIN Sustained visuospatial attention task for the KIT MEG (improved version).
%
%   main              opens the launcher (subject, preset, test settings)
%   main(spec)        scripted run; spec has fields subject, session, run
%                     (optional) and opts (see attention_config)
%   main('validate')  headless self-test, no Psychtoolbox or devices needed
%
% What the participant sees and does is the same as in
% experiments/psychtoolbox/attention/meg_attention_task.m: a grey screen
% with a white fixation cross, an arrow cue at the start of each 10-minute
% block, and a faint disc every 1.3 s on the left or right.  No response.
%
% Operator keys: SPACE starts the run and continues after a block; ESC or Q
% stops at once and saves what was shown; ESC closes the final screen.

if nargin >= 1 && ischar(varargin{1}) && strcmpi(varargin{1}, 'validate')
    self_test();
    return
end
if nargin == 0 || isempty(varargin{1})
    spec = attention_launcher();
    if isempty(spec)
        fprintf('Attention task cancelled before start-up.\n');
        return
    end
else
    spec = varargin{1};
    if ~isstruct(spec) || ~isfield(spec, 'subject')
        error('Attention:InvalidSpec', ...
            'Pass a struct with fields subject, session, run and opts.');
    end
end
runExperiment(spec);
end

%% =======================================================================
function runExperiment(spec)
cfg = attention_config(getOr(spec, 'opts', struct()));
opts = cfg.opts;
triggerMap = attention_trigger_map();
projectRoot = fileparts(mfilename('fullpath'));
bidsRoot = fullfile(projectRoot, cfg.outputRootName);
subject = attention_bids_label(spec.subject, 'sub');
session = attention_bids_label(getOr(spec, 'session', '01'), 'ses');
runNumber = getOr(spec, 'run', []);
if isempty(runNumber) || ~isfinite(runNumber)
    runNumber = attention_next_run(bidsRoot, subject, session, cfg);
end
paths = attention_bids_paths(bidsRoot, subject, session, runNumber, cfg, true);
if exist(paths.events, 'file') == 2 || exist(paths.snapshot, 'file') == 2
    error('Attention:RunExists', ['Output for %s already exists. Use run %d ' ...
        '(recorded data are never overwritten).'], paths.base, ...
        attention_next_run(bidsRoot, subject, session, cfg));
end
for k = 1:numel(cfg.stimulus.cueFiles)      % keep the exact images shown
    target = fullfile(paths.stimDir, cfg.stimulus.cueFiles{k});
    if exist(target, 'file') ~= 2
        copyfile(fullfile(projectRoot, cfg.stimulus.cueFiles{k}), target);
    end
end

S = struct();
S.cfg = cfg;
S.triggerMap = triggerMap;
S.schedule = struct();
S.runInfo = struct('subject', subject, 'session', session, 'run', runNumber, ...
    'base_name', paths.base, 'code_version', cfg.codeVersion, ...
    'production', cfg.isProduction, ...
    'created_at', datestr(now, 'yyyy-mm-ddTHH:MM:SS'), ...
    'operating_system', computer(), 'matlab_version', version(), ...
    'psychtoolbox_version', 'n/a', 'run_start_vbl', NaN, ...
    'run_end_vbl', NaN, 'blocks_completed', 0, 'n_missed_flips', 0);
S.displayInfo = struct();
S.hardwareInfo = struct('datapixx_requested', opts.useDataPixx, ...
    'datapixx_opened', false, 'pixel_mode_enabled', false, ...
    'trigger_rect_px', cfg.triggerRectSizePx);
S.eyeInfo = struct('mode', opts.eyeTracker);
S.rngState = [];
S.errorReport = '';
window = [];
ptbStarted = false;
oldSync = [];
oldDebug = [];

diary(paths.consoleLog);
diaryGuard = onCleanup(@() diary('off')); %#ok<NASGU>
try
    fprintf('\n%s\n', cfg.taskLongName);
    fprintf('  Started:    %s\n', datestr(now, 'yyyy-mm-dd HH:MM:SS'));
    fprintf('  Run:        %s (%s)\n', paths.base, onOff(cfg.isProduction, 'PRODUCTION', 'TEST'));
    fprintf('  DataPixx:   %s    Eye tracker: %s\n', onOff(opts.useDataPixx, 'on', 'off'), opts.eyeTracker);
    fprintf('  Blocks:     %s, %d targets each, %.1f min in total\n', opts.blocks, ...
        cfg.design.nTargetsPerBlock, cfg.design.totalSeconds / 60);
    fprintf('  Output:     %s\n\n', bidsRoot);

    rng('shuffle');
    S.rngState = rng;
    S.schedule = attention_build_schedule(cfg, triggerMap);
    attention_write_outputs(paths, 'initialized', S);

    % ---- Psychtoolbox -----------------------------------------------------
    AssertOpenGL;
    try S.runInfo.psychtoolbox_version = PsychtoolboxVersion; catch, end
    PsychDefaultSetup(2);
    ptbStarted = true;
    oldSync = Screen('Preference', 'SkipSyncTests', 2 * double(opts.skipSyncTests));
    oldDebug = Screen('Preference', 'VisualDebugLevel', 1);
    KbName('UnifyKeyNames');
    keys.space = KbName('space');
    keys.escape = KbName('ESCAPE');
    keys.q = KbName('q');
    keyList = zeros(1, 256);
    keyList([keys.space keys.escape keys.q]) = 1;
    KbQueueCreate([], keyList);
    KbQueueStart();
    ListenChar(-1);

    % ---- DataPixx: open with pixel mode OFF --------------------------------
    % Pixel mode is switched on only once a black trigger pixel is on
    % screen.  The original task enabled it while the bare grey window was
    % showing, which raised several trigger lines at once (the stray pulse
    % on KIT 225 and 226 at the start of the 2024 recording).
    if opts.useDataPixx
        Datapixx('Open');
        S.hardwareInfo.datapixx_opened = true;
        Datapixx('SetPropixxDlpSequenceProgram', 0);
        Datapixx('DisablePixelMode');
        Datapixx('RegWr');
    end

    % ---- Window (same calls as the original task) ---------------------------
    screenNumber = opts.screenNumber;
    if isempty(screenNumber)
        screenNumber = max(Screen('Screens'));
    end
    st = cfg.stimulus;
    if opts.fullScreen
        winRect = [];
    else
        sr = Screen('Rect', screenNumber);
        w = min(cfg.windowSizePx(1), sr(3) - 100);
        h = min(cfg.windowSizePx(2), sr(4) - 100);
        winRect = CenterRectOnPointd([0 0 w h], sr(3) / 2, sr(4) / 2);
    end
    [window, windowRect] = Screen('OpenWindow', screenNumber, st.backgroundRgb, winRect);
    Screen('BlendFunction', window, 'GL_SRC_ALPHA', 'GL_ONE_MINUS_SRC_ALPHA');
    Screen('TextSize', window, st.textSize);
    Priority(MaxPriority(window));
    HideCursor(screenNumber);    % a cursor on the top-left pixel would raise triggers
    [xCenter, yCenter] = RectCenter(windowRect);
    try SetMouse(round(xCenter), round(yCenter), window); catch, end
    ifi = Screen('GetFlipInterval', window);

    % Geometry: identical formulas to the original task.
    G = struct();
    G.window = window;
    G.xCenter = xCenter;
    G.yCenter = yCenter;
    G.stimulus = st;
    ecc = xCenter * st.targetEccentricityFraction;
    targetRect = [xCenter - st.targetSizePx / 2, yCenter - st.targetSizePx / 2, ...
        xCenter + st.targetSizePx / 2, yCenter + st.targetSizePx / 2];
    G.targetPosition = [CenterRectOnPointd(targetRect, xCenter - ecc, yCenter); ...
        CenterRectOnPointd(targetRect, xCenter + ecc, yCenter)];
    cueRect = [xCenter, yCenter, xCenter + st.cueSizePx, yCenter + st.cueSizePx];
    G.cueRect = CenterRectOnPointd(cueRect, xCenter, yCenter);
    G.cueTexture = [Screen('MakeTexture', window, imread(fullfile(projectRoot, st.cueFiles{1}))), ...
        Screen('MakeTexture', window, imread(fullfile(projectRoot, st.cueFiles{2})))];
    G.trigRect = [0 0 cfg.triggerRectSizePx cfg.triggerRectSizePx];
    G.offRgb = triggerMap.offRgb;

    d = cfg.design;
    F = struct();                         % durations in whole frames
    F.fix = round(d.initialCenterFixation / ifi);
    F.cue = round(d.cueDuration / ifi);
    F.delay = round(d.delay / ifi);
    F.target = round(d.targetDuration / ifi);
    F.isi = round(d.delayInBetween / ifi);

    S.displayInfo = struct('screen_number', screenNumber, 'window_rect', windowRect, ...
        'full_screen', opts.fullScreen, 'skip_sync_tests', opts.skipSyncTests, ...
        'ifi', ifi, 'measured_fps', 1 / ifi, 'nominal_fps', Screen('FrameRate', window), ...
        'frames', F, 'target_rects', G.targetPosition, 'cue_rect', G.cueRect, ...
        'trigger_rect', G.trigRect, 'target_duration_s', F.target * ifi, ...
        'soa_s', (F.target + F.isi) * ifi);
    fprintf('Refresh %.3f Hz; target %d frames (%.4f s), SOA %d frames (%.4f s).\n', ...
        1 / ifi, F.target, F.target * ifi, F.target + F.isi, (F.target + F.isi) * ifi);
    if abs(1 / ifi - cfg.expectedRefreshHz) > cfg.refreshToleranceHz
        fprintf(2, ['WARNING: the display runs at %.2f Hz, not %d Hz. Durations ' ...
            'are rounded to whole frames of this display.\n'], 1 / ifi, cfg.expectedRefreshHz);
        if cfg.isProduction
            error('Attention:WrongRefreshRate', ['A production run needs the ' ...
                'PROPixx at %d Hz (measured %.2f Hz). Fix the display, or tick ' ...
                'a test option to run anyway.'], cfg.expectedRefreshHz, 1 / ifi);
        end
    end

    % ---- Eye tracker: set-up and calibration (pixel mode still off) -----------
    useEye = ~strcmp(opts.eyeTracker, 'off');
    if useEye
        S.eyeInfo = attention_eyelink('init', opts.eyeTracker, window, cfg, paths.edfHostName);
        Screen('BlendFunction', window, 'GL_SRC_ALPHA', 'GL_ONE_MINUS_SRC_ALPHA');
        Screen('TextSize', window, st.textSize);
        Screen('FillRect', window, st.backgroundRgb);
    end
    attention_write_outputs(paths, 'initialized', S);

    % ---- Welcome screen, then pixel mode on -----------------------------------
    DrawFormattedText(window, st.welcomeText, 'center', 'center');
    Screen('FillRect', window, G.offRgb, G.trigRect);
    Screen('Flip', window);
    if opts.useDataPixx
        Datapixx('EnablePixelMode');
        Datapixx('RegWrRd');
        S.hardwareInfo.pixel_mode_enabled = true;
        fprintf('DataPixx pixel mode enabled (trigger pixel is black).\n');
    end
    fprintf('Start the KIT acquisition, then press SPACE.\n');
    waitForKey(keys, 'space');
    if useEye
        attention_eyelink('start', cfg);
        S.eyeInfo.recording = true;
    end

    % ---- Blocks ------------------------------------------------------------
    sch = S.schedule;
    blockIds = unique(sch.block)';
    nBlocks = numel(blockIds);
    emitted = S.hardwareInfo.pixel_mode_enabled;
    for b = blockIds
        rows = find(sch.block == b);
        cueRow = rows(1);
        endRow = rows(end);
        targetRows = rows(2:end - 1);
        nT = numel(targetRows);
        attended = find(strcmp({'left', 'right'}, sch.attended_side{cueRow}));
        fprintf('Block %d of %d: attend %s.\n', b, nBlocks, sch.attended_side{cueRow});

        % initial central fixation
        drawFixation(G);
        Screen('FillRect', window, G.offRgb, G.trigRect);
        tBlock = Screen('Flip', window);
        sch.block_start_vbl(rows) = tBlock;
        if b == blockIds(1)
            S.runInfo.run_start_vbl = tBlock;
        end

        % cue (arrow only, as in the original), trigger on its first frame
        tCue = tBlock + F.fix * ifi;
        waitUntil(tCue - 3 * ifi, keys);
        Screen('DrawTexture', window, G.cueTexture(attended), [], G.cueRect);
        Screen('FillRect', window, rgbOf(sch, cueRow), G.trigRect);
        [vblOn, m1] = flipAt(window, tCue, ifi);
        if useEye, attention_eyelink('message', sch.eyelink_xdat(cueRow)); end
        Screen('DrawTexture', window, G.cueTexture(attended), [], G.cueRect);
        Screen('FillRect', window, G.offRgb, G.trigRect);
        [vblOff, m2] = flipAt(window, vblOn + ifi, ifi);
        drawFixation(G);
        Screen('FillRect', window, G.offRgb, G.trigRect);
        waitUntil(vblOn + F.cue * ifi - 3 * ifi, keys);
        [vblEnd, m3] = flipAt(window, vblOn + F.cue * ifi, ifi);
        sch = logEvent(sch, cueRow, vblOn, vblOff, vblEnd, [m1 m2 m3], emitted);
        if useEye
            attention_eyelink('status', sprintf('BLOCK %d/%d attend %s', b, nBlocks, sch.attended_side{cueRow}));
        end

        % targets
        firstTarget = vblOn + (F.cue + F.delay) * ifi;
        soaFrames = F.target + F.isi;
        for k = 1:nT
            r = targetRows(k);
            side = find(strcmp({'left', 'right'}, sch.target_side{r}));
            tOn = firstTarget + (k - 1) * soaFrames * ifi;
            waitUntil(tOn - 3 * ifi, keys);
            drawFixation(G);
            Screen('FillOval', window, st.targetColorRgba, G.targetPosition(side, :));
            Screen('FillRect', window, rgbOf(sch, r), G.trigRect);
            [vblOn, m1] = flipAt(window, tOn, ifi);
            if useEye, attention_eyelink('message', sch.eyelink_xdat(r)); end
            drawFixation(G);
            Screen('FillOval', window, st.targetColorRgba, G.targetPosition(side, :));
            Screen('FillRect', window, G.offRgb, G.trigRect);
            [vblOff, m2] = flipAt(window, vblOn + ifi, ifi);
            drawFixation(G);
            Screen('FillRect', window, G.offRgb, G.trigRect);
            [vblEnd, m3] = flipAt(window, vblOn + F.target * ifi, ifi);
            sch = logEvent(sch, r, vblOn, vblOff, vblEnd, [m1 m2 m3], emitted);
            if useEye
                attention_eyelink('status', sprintf('BLOCK %d/%d TRIAL %d/%d', b, nBlocks, k, nT));
            end
            if mod(k, cfg.progressEveryTrials) == 0
                fprintf('  block %d: target %d of %d\n', b, k, nT);
            end
        end

        % end of block: text screen, block_end trigger on its first frame
        isLast = (b == blockIds(end));
        if isLast
            endText = st.endSessionText;
        else
            endText = sprintf(st.endBlockText, num2str(b));
        end
        tEnd = firstTarget + nT * soaFrames * ifi;
        waitUntil(tEnd - 3 * ifi, keys);
        DrawFormattedText(window, endText, 'center', 'center');
        Screen('FillRect', window, rgbOf(sch, endRow), G.trigRect);
        [vblOn, m1] = flipAt(window, tEnd, ifi);
        if useEye, attention_eyelink('message', sch.eyelink_xdat(endRow)); end
        DrawFormattedText(window, endText, 'center', 'center');
        Screen('FillRect', window, G.offRgb, G.trigRect);
        [vblOff, m2] = flipAt(window, vblOn + ifi, ifi);
        sch = logEvent(sch, endRow, vblOn, vblOff, vblOn, [m1 m2], emitted);

        S.schedule = sch;
        S.runInfo.blocks_completed = S.runInfo.blocks_completed + 1;
        S.runInfo.n_missed_flips = sum(sch.n_missed_flips);
        S.runInfo.run_end_vbl = vblOn;
        reportTiming(sch, rows, ifi, b);
        if ~isLast
            attention_write_outputs(paths, 'running', S);
            fprintf('Block %d finished. Press SPACE for the next block.\n', b);
            waitForKey(keys, 'space');
        end
    end

    % ---- End: save first, then wait for the operator ---------------------------
    if useEye
        S.eyeInfo = attention_eyelink('stop', cfg, S.eyeInfo, paths.edf);
    end
    attention_write_outputs(paths, 'completed', S);
    fprintf('\nRun completed and saved:\n  %s\nPress ESC to close the window.\n', paths.events);
    waitForKey(keys, 'escape-only');
    cleanup();
catch err
    if strcmp(err.identifier, 'Attention:UserAbort')
        status = 'aborted';
    else
        status = 'crashed';
    end
    S.errorReport = getReport(err, 'extended', 'hyperlinks', 'off');
    try
        if exist('sch', 'var')
            S.schedule = sch;
            S.runInfo.n_missed_flips = sum(sch.n_missed_flips);
        end
    catch
    end
    try   % clear the trigger lines before anything else
        if ~isempty(window)
            Screen('FillRect', window, [0 0 0], [0 0 cfg.triggerRectSizePx cfg.triggerRectSizePx]);
            Screen('Flip', window);
        end
    catch
    end
    try
        if isfield(S.eyeInfo, 'connected') && S.eyeInfo.connected
            S.eyeInfo = attention_eyelink('stop', cfg, S.eyeInfo, paths.edf);
        end
    catch
    end
    try
        if isfield(S.schedule, 'presented')
            attention_write_outputs(paths, status, S);
            fprintf(2, '\nRun %s. Partial data saved under %s\n', status, bidsRoot);
        end
    catch saveErr
        fprintf(2, 'Could not save partial data: %s\n', saveErr.message);
    end
    cleanup();
    if strcmp(status, 'crashed')
        rethrow(err);
    end
end

    function cleanup()
        try
            if S.hardwareInfo.datapixx_opened
                Datapixx('DisablePixelMode');
                Datapixx('RegWr');
                Datapixx('Close');
                S.hardwareInfo.datapixx_opened = false;
            end
        catch
        end
        if ptbStarted
            try KbQueueStop(); KbQueueRelease(); catch, end
            try ListenChar(0); catch, end
            try Priority(0); catch, end
            try ShowCursor(); catch, end
            try Screen('CloseAll'); catch, end
            try
                if ~isempty(oldSync), Screen('Preference', 'SkipSyncTests', oldSync); end
                if ~isempty(oldDebug), Screen('Preference', 'VisualDebugLevel', oldDebug); end
            catch
            end
        end
    end
end

%% =======================================================================
function drawFixation(G)
% Same cross as DrawFixation.m of the original task.
s = G.stimulus;
Screen('DrawLine', G.window, s.fixationColor, G.xCenter - s.fixationSizePx, ...
    G.yCenter, G.xCenter + s.fixationSizePx, G.yCenter, s.fixationWidthPx);
Screen('DrawLine', G.window, s.fixationColor, G.xCenter, ...
    G.yCenter - s.fixationSizePx, G.xCenter, G.yCenter + s.fixationSizePx, ...
    s.fixationWidthPx);
end

function rgb = rgbOf(sch, row)
rgb = [sch.trigger_rgb_r(row), sch.trigger_rgb_g(row), sch.trigger_rgb_b(row)];
end

function [vbl, missed] = flipAt(window, target, ifi)
[vbl, ~, ~, miss] = Screen('Flip', window, target - 0.5 * ifi);
missed = double(miss > 0);
end

function sch = logEvent(sch, row, vblOn, vblOff, vblEnd, missed, emitted)
sch.presented(row) = true;
sch.trigger_emitted(row) = emitted;
sch.onset_vbl(row) = vblOn;
sch.trigger_off_vbl(row) = vblOff;
sch.offset_vbl(row) = vblEnd;
sch.n_missed_flips(row) = sum(missed);
sch.status{row} = 'completed';
end

function waitUntil(targetTime, keys)
% Sleep in short slices so that ESC or Q is honoured within about 10 ms.
while true
    checkAbort(keys);
    remaining = targetTime - GetSecs();
    if remaining <= 0
        break
    end
    WaitSecs(min(0.01, remaining));
end
end

function checkAbort(keys)
[pressed, firstPress] = KbQueueCheck();
if pressed && (firstPress(keys.escape) > 0 || firstPress(keys.q) > 0)
    error('Attention:UserAbort', 'Operator pressed ESC or Q.');
end
end

function waitForKey(keys, which)
% 'space': SPACE continues, ESC or Q aborts.  'escape-only': ESC returns.
KbQueueFlush();
while true
    [pressed, firstPress] = KbQueueCheck();
    if pressed
        if strcmp(which, 'space')
            if firstPress(keys.escape) > 0 || firstPress(keys.q) > 0
                error('Attention:UserAbort', 'Operator pressed ESC or Q.');
            elseif firstPress(keys.space) > 0
                break
            end
        elseif firstPress(keys.escape) > 0
            break
        end
    end
    WaitSecs(0.01);
end
KbQueueFlush();
end

function reportTiming(sch, rows, ifi, b)
err = 1000 * (sch.onset_vbl(rows) - sch.block_start_vbl(rows) - ...
    sch.planned_onset_from_block_start(rows));
pulse = 1000 * (sch.trigger_off_vbl(rows) - sch.onset_vbl(rows));
fprintf(['Block %d timing: onset error max %.2f ms; trigger pulse %.2f to %.2f ms ' ...
    '(nominal %.2f); %d missed flips.\n'], b, max(abs(err)), min(pulse), max(pulse), ...
    1000 * ifi, sum(sch.n_missed_flips(rows)));
end

function text = onOff(flag, a, b)
if flag
    text = a;
else
    text = b;
end
end

function value = getOr(s, name, default)
if isstruct(s) && isfield(s, name) && ~isempty(s.(name))
    value = s.(name);
else
    value = default;
end
end
