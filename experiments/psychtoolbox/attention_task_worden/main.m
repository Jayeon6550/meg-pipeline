function main(varargin)
%MAIN Spatial cueing task of Worden et al. (2000) for the KIT MEG.
%
%   main              opens the launcher (subject, preset, test settings,
%                     red/green flicker calibration)
%   main(spec)        scripted run; spec has fields subject, session, run
%                     (optional) and opts (see worden_config)
%   main('validate')  headless self-test, no Psychtoolbox or devices needed
%
% Each trial: a 35 ms red/green arrow cue at fixation (left or right), a
% 1000 ms delay, then a T (85 ms) or a pair of dots in apparent motion at
% the left or right location marker, then 1.5 to 3 s before the next cue.
% The participant presses a right-hand button only when the target of the
% block appears at the cued location.  Blocks of 16 trials; in different
% blocks the markers are in the upper or lower visual field and the
% stimuli are Ts or moving dots.
%
% Participant: any response-box button continues an instruction screen;
% the RIGHT box is the response.  Operator: SPACE also continues, ESC or Q
% stops at once and saves what was shown, ESC closes the final screen.

if nargin >= 1 && ischar(varargin{1}) && strcmpi(varargin{1}, 'validate')
    self_test();
    return
end
if nargin == 0 || isempty(varargin{1})
    spec = worden_launcher();
    if isempty(spec)
        fprintf('Worden task cancelled before start-up.\n');
        return
    end
else
    spec = varargin{1};
    if ~isstruct(spec) || ~isfield(spec, 'subject')
        error('Worden:InvalidSpec', ...
            'Pass a struct with fields subject, session, run and opts.');
    end
end
runExperiment(spec);
end

%% =======================================================================
function runExperiment(spec)
cfg = worden_config(getOr(spec, 'opts', struct()));
opts = cfg.opts;
d = cfg.design;
tm = worden_trigger_map();
projectRoot = fileparts(mfilename('fullpath'));
bidsRoot = fullfile(projectRoot, cfg.outputRootName);
subject = worden_bids_label(spec.subject, 'sub');
session = worden_bids_label(getOr(spec, 'session', '01'), 'ses');
runNumber = getOr(spec, 'run', []);
if isempty(runNumber) || ~isfinite(runNumber)
    runNumber = worden_next_run(bidsRoot, subject, session, cfg);
end
paths = worden_bids_paths(bidsRoot, subject, session, runNumber, cfg, true);
if exist(paths.events, 'file') == 2 || exist(paths.snapshot, 'file') == 2
    error('Worden:RunExists', ['Output for %s already exists. Use run %d ' ...
        '(recorded data are never overwritten).'], paths.base, ...
        worden_next_run(bidsRoot, subject, session, cfg));
end

% Cue green: option > this participant's flicker calibration > nominal default.
calibration = worden_calibration('load', projectRoot, subject, session);
if ~isempty(opts.greenValue)
    green = opts.greenValue;
    greenSource = 'option greenValue';
elseif ~isempty(calibration.greenValue)
    green = calibration.greenValue;
    greenSource = 'flicker photometry';
else
    green = cfg.stimulus.defaultGreenValue;
    greenSource = 'nominal default (no flicker calibration)';
end

S = struct();
S.cfg = cfg;
S.triggerMap = tm;
S.trials = struct();
S.blocks = struct();
S.presses = struct('press_index', zeros(0, 1), 'time', zeros(0, 1), ...
    'block', zeros(0, 1), 'trial', zeros(0, 1), 'box', {cell(0, 1)}, ...
    'button', {cell(0, 1)}, 'response_type', {cell(0, 1)}, 'rt', zeros(0, 1), ...
    'trigger_vbl', zeros(0, 1), 'trigger_emitted', false(0, 1));
S.runInfo = struct('subject', subject, 'session', session, 'run', runNumber, ...
    'base_name', paths.base, 'code_version', cfg.codeVersion, ...
    'production', cfg.isProduction, ...
    'created_at', datestr(now, 'yyyy-mm-ddTHH:MM:SS'), ...
    'operating_system', computer(), 'matlab_version', version(), ...
    'psychtoolbox_version', 'n/a', 'run_start_vbl', NaN, 'blocks_completed', 0, ...
    'cue_colors', struct('RedRgb', cfg.stimulus.redRgb, 'GreenRgb', [0 green 0], ...
    'GreenSource', greenSource), 'response_clock', 'n/a');
S.displayInfo = struct();
S.hardwareInfo = struct('datapixx_requested', opts.useDataPixx, ...
    'datapixx_opened', false, 'pixel_mode_enabled', false, ...
    'din_method', 'n/a', 'trigger_rect_px', cfg.triggerRectSizePx);
S.eyeInfo = struct('mode', opts.eyeTracker);
S.rngState = [];
S.errorReport = '';

% State shared with the nested functions below.
window = [];
D = struct('oldSync', [], 'oldDebug', []);
G = struct();
T = struct();
B = struct();
P = S.presses;
keys = struct();
ifi = NaN;
ptbStarted = false;
useEye = ~strcmp(opts.eyeTracker, 'off');
emitted = false;
dpOffset = 0;
lastDin = 0;
dinMethod = 'log';
pendingTrig = [];
synth = [];
currentBlock = 0;
spacePressed = false;
nB = d.nBlocks;
snapDir = '';                 % automatic testing: screenshots of key frames
if opts.autopilot
    snapDir = getenv('WORDEN_SNAPSHOT_DIR');
end
if opts.useDataPixx
    buttonName = 'Press a button';
else
    buttonName = sprintf('Press the %s key', upper(cfg.response.keyboardKey));
end

diary(paths.consoleLog);
diaryGuard = onCleanup(@() diary('off')); %#ok<NASGU>
try
    fprintf('\n%s\n', cfg.taskLongName);
    fprintf('  Started:    %s\n', datestr(now, 'yyyy-mm-dd HH:MM:SS'));
    fprintf('  Run:        %s (%s)\n', paths.base, onOff(cfg.isProduction, 'PRODUCTION', 'TEST'));
    fprintf('  DataPixx:   %s    Eye tracker: %s\n', onOff(opts.useDataPixx, 'on', 'off'), opts.eyeTracker);
    fprintf('  Blocks:     %d x %d trials, about %.0f min plus instruction screens\n', ...
        nB, d.trialsPerBlock, d.totalSeconds / 60);
    fprintf('  Cue green:  %d of 255 (%s)\n', round(green), greenSource);
    fprintf('  Output:     %s\n\n', bidsRoot);

    rng('shuffle');
    S.rngState = rng;
    [T, B] = worden_build_schedule(cfg);
    syncState();
    worden_write_outputs(paths, 'initialized', S);

    % ---- Psychtoolbox -----------------------------------------------------
    AssertOpenGL;
    try S.runInfo.psychtoolbox_version = PsychtoolboxVersion; catch, end
    PsychDefaultSetup(1);
    ptbStarted = true;
    keys.space = KbName('space');
    keys.escape = KbName('ESCAPE');
    keys.q = KbName('q');
    keys.resp = KbName(cfg.response.keyboardKey);
    keyList = zeros(1, 256);
    keyList([keys.space keys.escape keys.q keys.resp]) = 1;
    KbQueueCreate([], keyList);
    KbQueueStart();
    ListenChar(-1);

    % ---- DataPixx: open with pixel mode OFF, start the button log ----------
    if opts.useDataPixx
        Datapixx('Open');
        S.hardwareInfo.datapixx_opened = true;
        Datapixx('SetPropixxDlpSequenceProgram', 0);
        Datapixx('DisablePixelMode');
        Datapixx('RegWr');
        try
            Datapixx('SetDinLog');
            Datapixx('StartDinLog');
            if cfg.response.useDinDebounce
                Datapixx('EnableDinDebounce');
            end
            Datapixx('RegWrRd');
        catch dinErr
            dinMethod = 'poll';
            fprintf(2, 'WARNING: DIN log unavailable (%s); reading buttons by polling.\n', dinErr.message);
        end
        Datapixx('RegWrRd');
        lastDin = double(Datapixx('GetDinValues'));
        S.hardwareInfo.din_method = dinMethod;
        S.runInfo.response_clock = 'DataPixx DIN timestamps mapped to GetSecs at each block start';
    else
        S.runInfo.response_clock = 'Psychtoolbox GetSecs (KbQueue)';
    end

    % ---- Window and geometry ------------------------------------------------
    D = worden_open_window(cfg);
    window = D.window;
    ifi = D.ifi;
    G = worden_geometry(cfg, D.windowRect, D.screenWidthPx, green);
    G.window = window;
    F = struct();                         % durations in whole frames
    F.cue = max(2, round(d.cueDuration / ifi));
    F.delay = round(d.delay / ifi);
    F.ori = max(2, round(d.orientationDuration / ifi));
    F.dot = max(2, round(d.dotDuration / ifi));
    F.gap = max(1, round(d.dotGap / ifi));
    planned = struct('cue', F.cue * ifi, 'delay', F.delay * ifi, ...
        'soa', (F.cue + F.delay) * ifi, 'orientation', F.ori * ifi, ...
        'dot', F.dot * ifi, 'gap', F.gap * ifi);
    S.displayInfo = struct('screen_number', D.screenNumber, 'window_rect', D.windowRect, ...
        'full_screen', opts.fullScreen, 'skip_sync_tests', opts.skipSyncTests, ...
        'ifi', ifi, 'measured_fps', 1 / ifi, 'frames', F, 'planned', planned, ...
        'viewing_distance_cm', cfg.viewingDistanceCm, 'screen_width_cm', cfg.screenWidthCm, ...
        'px_per_cm', G.pxPerCm, 'marker_offset_px', [G.markerX G.markerY], ...
        'marker_half_px', G.markerHalf, 'cue_radius_px', G.cueRadius, ...
        't_half_px', G.tHalf, 'dot_radius_px', G.dotRadius, 'dot_step_px', G.dotStep);
    fprintf(['Refresh %.3f Hz. Realized: cue %.1f ms (paper 35), cue-stimulus delay %.1f ms ' ...
        '(1000), T %.1f ms (85), dots %.1f / %.1f / %.1f ms (30 / 15 / 30).\n'], 1 / ifi, ...
        1000 * planned.cue, 1000 * planned.delay, 1000 * planned.orientation, ...
        1000 * planned.dot, 1000 * planned.gap, 1000 * planned.dot);
    if abs(1 / ifi - cfg.expectedRefreshHz) > cfg.refreshToleranceHz
        fprintf(2, 'WARNING: the display runs at %.2f Hz, not %d Hz.\n', 1 / ifi, cfg.expectedRefreshHz);
        if cfg.isProduction
            error('Worden:WrongRefreshRate', ['A production run needs the PROPixx at ' ...
                '%d Hz (measured %.2f Hz). Fix the display, or tick a test option.'], ...
                cfg.expectedRefreshHz, 1 / ifi);
        end
    end

    % ---- Eye tracker: set-up and calibration (pixel mode still off) -----------
    if useEye
        S.eyeInfo = worden_eyelink('init', opts.eyeTracker, window, cfg, paths.edfHostName);
        Screen('BlendFunction', window, 'GL_SRC_ALPHA', 'GL_ONE_MINUS_SRC_ALPHA');
        Screen('TextSize', window, cfg.stimulus.textSize);
        Screen('FillRect', window, cfg.stimulus.backgroundRgb);
    end
    syncState();
    worden_write_outputs(paths, 'initialized', S);

    % ---- Instructions; pixel mode on once a black trigger pixel is shown -------
    pages = worden_instructions('intro', buttonName);
    for p = 1:numel(pages)
        showPage(pages{p});
        snap(sprintf('intro_%d', p));
        if p == 1 && opts.useDataPixx
            Datapixx('EnablePixelMode');
            Datapixx('RegWrRd');
            S.hardwareInfo.pixel_mode_enabled = true;
            emitted = true;
            fprintf('DataPixx pixel mode enabled (trigger pixel is black).\n');
        end
        waitAdvance(false);
    end
    showPage('Please wait for the experimenter.');
    fprintf('Participant has read the instructions. Start the KIT acquisition, then press SPACE.\n');
    waitAdvance(true);
    if useEye
        worden_eyelink('start', cfg);
        S.eyeInfo.recording = true;
    end

    % ---- Blocks ------------------------------------------------------------
    blank = struct('field', '', 'center', 'fixation', 'cueSide', '', ...
        'cueArrowColor', '', 'item', 'none', 'side', '', 'identity', '');
    for b = 1:nB
        showBlockScreen(b);
        snap(sprintf('block_%d_instructions', b));
        waitAdvance(false);
        syncClock(b);
        currentBlock = b;
        pendingTrig = [];
        synth = [];
        base = blank;
        base.field = B.visual_field{b};
        fprintf('Block %d of %d: %s, %s field, target %s, %d targets.\n', b, nB, ...
            B.task{b}, B.visual_field{b}, B.target_identity{b}, B.n_targets(b));

        % block start: fixation dot and location markers
        v0 = flipFrame(base, tm.rgb(5, :), 0);
        eyeMessage(5);
        B.start_trigger_off_vbl(b) = flipFrame(base, G.offRgb, v0 + ifi);
        B.start_vbl(b) = v0;
        B.trigger_emitted(b) = emitted;
        B.status{b} = 'running';
        if ~isfinite(S.runInfo.run_start_vbl)
            S.runInfo.run_start_vbl = v0;
        end
        eyeStatus(sprintf('BLOCK %d/%d %s %s', b, nB, B.task{b}, B.visual_field{b}));
        nextCue = v0 + round(B.lead_in_planned(b) / ifi) * ifi;

        for k = find(T.block == b)'
            cueSpec = base;
            cueSpec.center = 'cue';
            cueSpec.cueSide = T.cue_side{k};
            cueSpec.cueArrowColor = T.cue_arrow_color{k};
            stimSpec = base;
            stimSpec.side = T.stimulus_side{k};
            stimSpec.identity = T.stimulus_identity{k};
            isMotion = strcmp(T.task{k}, 'motion');
            if isMotion
                stimSpec.item = 'dot1';
            else
                stimSpec.item = 'T';
            end
            cueType = 1 + strcmp(T.cue_side{k}, 'right');
            stimType = 3 + strcmp(T.stimulus_side{k}, 'right');

            % cue: replaces the fixation dot
            waitAndPoll(nextCue - 3 * ifi, base);
            [vc, m1] = flipFrame(cueSpec, tm.rgb(cueType, :), nextCue);
            T.cue_vbl(k) = vc;
            eyeMessage(cueType);
            [T.cue_trigger_off_vbl(k), m2] = flipFrame(cueSpec, G.offRgb, vc + ifi);
            if T.trial_in_block(k) <= 2, snap(sprintf('block_%d_trial_%d_cue', b, T.trial_in_block(k))); end
            [T.cue_off_vbl(k), m3] = flipFrame(base, G.offRgb, vc + F.cue * ifi);

            % delay, then the stimulus at one of the two markers
            tStim = vc + (F.cue + F.delay) * ifi;
            waitAndPoll(tStim - 3 * ifi, base);
            [vs, m4] = flipFrame(stimSpec, tm.rgb(stimType, :), tStim);
            T.stim_vbl(k) = vs;
            eyeMessage(stimType);
            [T.stim_trigger_off_vbl(k), m5] = flipFrame(stimSpec, G.offRgb, vs + ifi);
            if T.trial_in_block(k) <= 2, snap(sprintf('block_%d_trial_%d_stimulus', b, T.trial_in_block(k))); end
            if isMotion
                [~, m6] = flipFrame(base, G.offRgb, vs + F.dot * ifi);
                stimSpec.item = 'dot2';
                [~, m7] = flipFrame(stimSpec, G.offRgb, vs + (F.dot + F.gap) * ifi);
                [vso, m8] = flipFrame(base, G.offRgb, vs + (2 * F.dot + F.gap) * ifi);
                missed = m1 + m2 + m3 + m4 + m5 + m6 + m7 + m8;
            else
                [vso, m6] = flipFrame(base, G.offRgb, vs + F.ori * ifi);
                missed = m1 + m2 + m3 + m4 + m5 + m6;
            end
            T.stim_off_vbl(k) = vso;
            T.n_missed_flips(k) = missed;
            T.trigger_emitted(k) = emitted;
            T.status{k} = 'completed';
            if opts.autopilot && ((T.is_target(k) && rand < 0.8) || rand < 0.05)
                synth(end + 1) = vs + 0.35 + 0.15 * rand; %#ok<AGROW>
            end
            nextCue = vso + round(T.iti_planned(k) / ifi) * ifi;
            eyeStatus(sprintf('BLOCK %d/%d TRIAL %d/%d', b, nB, T.trial_in_block(k), d.trialsPerBlock));
        end

        % response window of the last trial, then block end
        waitAndPoll(nextCue - 3 * ifi, base);
        ve = flipFrame(base, tm.rgb(6, :), nextCue);
        eyeMessage(6);
        B.end_trigger_off_vbl(b) = flipFrame(base, G.offRgb, ve + ifi);
        B.end_vbl(b) = ve;
        poll();
        pendingTrig = [];
        B.status{b} = 'completed';
        scoreBlock(b);
        S.runInfo.blocks_completed = b;
        syncState();
        if b < nB
            worden_write_outputs(paths, 'running', S);
        end
        if opts.practice
            showPage(sprintf(['End of block %d.\n\nTargets in this block:  %d\n' ...
                'Correct presses:  %d\nMissed targets:  %d\n' ...
                'Presses that were not needed:  %d\n\n\n%s to continue.'], b, ...
                B.n_targets(b), B.n_hits(b), B.n_misses(b), B.n_false_alarms(b), buttonName));
            waitAdvance(false);
        end
    end

    % ---- End: save first, then wait for the operator ---------------------------
    showPage('This is the end of this part.\n\nThank you! Please wait for the experimenter.');
    if useEye
        S.eyeInfo = worden_eyelink('stop', cfg, S.eyeInfo, paths.edf);
    end
    syncState();
    worden_write_outputs(paths, 'completed', S);
    printSummary();
    fprintf('\nRun completed and saved:\n  %s\nPress ESC to close the window.\n', paths.events);
    if ~opts.autopilot
        KbQueueFlush();
        while true
            [pressed, first] = KbQueueCheck();
            if pressed && first(keys.escape) > 0
                break
            end
            WaitSecs(0.01);
        end
    end
    cleanup();
catch err
    if strcmp(err.identifier, 'Worden:UserAbort')
        status = 'aborted';
    else
        status = 'crashed';
    end
    S.errorReport = getReport(err, 'extended', 'hyperlinks', 'off');
    try   % clear the trigger lines before anything else
        if ~isempty(window)
            Screen('FillRect', window, [0 0 0]);
            Screen('Flip', window);
        end
    catch
    end
    try
        if currentBlock > 0
            scoreBlock(currentBlock);
        end
        syncState();
    catch
    end
    try
        if isfield(S.eyeInfo, 'connected') && S.eyeInfo.connected
            S.eyeInfo = worden_eyelink('stop', cfg, S.eyeInfo, paths.edf);
        end
    catch
    end
    try
        if isfield(S.trials, 'status')
            worden_write_outputs(paths, status, S);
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

    % ---- drawing and flipping --------------------------------------------------
    function [vbl, missed] = flipFrame(spec, rgb, when)
        worden_draw('frame', G, spec, rgb);
        if when > 0
            [vbl, ~, ~, miss] = Screen('Flip', window, when - 0.5 * ifi);
            missed = double(miss > 0);
        else
            vbl = Screen('Flip', window);
            missed = 0;
        end
    end

    function showPage(text)
        left = max(G.windowRect(1) + 40, G.cx - 470);
        DrawFormattedText(window, text, left, 'center', G.textColor, [], [], [], 1.35);
        Screen('FillRect', window, G.offRgb, G.trigRect);
        Screen('Flip', window);
    end

    function snap(name)
        if ~isempty(snapDir)
            try imwrite(Screen('GetImage', window), fullfile(snapDir, [name '.png'])); catch, end
        end
    end

    function showBlockScreen(b)
        txt = worden_instructions('block', b, nB, B.task{b}, B.visual_field{b}, buttonName);
        top = G.windowRect(2);
        h = G.windowRect(4) - G.windowRect(2);
        left = max(G.windowRect(1) + 40, G.cx - 470);
        ids = d.identities.(B.task{b});
        others = ids(~strcmp(ids, B.target_identity{b}));
        DrawFormattedText(window, txt{1}, left, top + 0.07 * h, G.textColor, [], [], [], 1.35);
        ty = top + 0.40 * h;
        DrawFormattedText(window, 'YOUR TARGET:', left, ty - 14, G.textColor);
        worden_draw('glyph', G, B.target_identity{b}, G.cx - 110, ty, 3);
        DrawFormattedText(window, worden_instructions('name', B.target_identity{b}), ...
            G.cx - 20, ty - 14, G.textColor);
        ny = top + 0.58 * h;
        DrawFormattedText(window, 'NOT targets:', left, ny - 14, [160 160 160]);
        for i = 1:numel(others)
            worden_draw('glyph', G, others{i}, G.cx - 110 + (i - 1) * 130, ny, 2);
        end
        DrawFormattedText(window, txt{2}, left, top + 0.72 * h, G.textColor, [], [], [], 1.35);
        Screen('FillRect', window, G.offRgb, G.trigRect);
        Screen('Flip', window);
    end

    % ---- responses -------------------------------------------------------------
    function list = readPresses()
        % Presses since the last call, times on the GetSecs clock.
        list = struct('time', {}, 'box', {}, 'button', {});
        [pressed, first] = KbQueueCheck();
        if pressed
            if first(keys.escape) > 0 || first(keys.q) > 0
                error('Worden:UserAbort', 'Operator pressed ESC or Q.');
            end
            if first(keys.space) > 0
                spacePressed = true;
            end
            if ~opts.useDataPixx && first(keys.resp) > 0
                list(end + 1) = struct('time', first(keys.resp), 'box', 'right', ...
                    'button', ['keyboard ' cfg.response.keyboardKey]);
            end
        end
        if opts.useDataPixx
            Datapixx('RegWrRd');
            if strcmp(dinMethod, 'log')
                st = Datapixx('GetDinStatus');
                if st.newLogFrames > 0
                    [vals, times] = Datapixx('ReadDinLog', st.newLogFrames);
                else
                    vals = [];
                    times = [];
                end
            else
                vals = Datapixx('GetDinValues');
                times = Datapixx('GetTime');
            end
            for i = 1:numel(vals)
                v = double(vals(i));
                for bb = 1:numel(cfg.response.dinBits)
                    bit = cfg.response.dinBits(bb);
                    was = bitand(floor(lastDin / 2 ^ bit), 1) == 1;
                    is = bitand(floor(v / 2 ^ bit), 1) == 1;
                    if ~cfg.response.buttonActiveHigh
                        was = ~was;
                        is = ~is;
                    end
                    if is && ~was
                        list(end + 1) = struct('time', times(i) - dpOffset, ...
                            'box', cfg.response.dinBox{bb}, ...
                            'button', cfg.response.dinButton{bb}); %#ok<AGROW>
                    end
                end
                lastDin = v;
            end
        end
        if opts.autopilot && ~isempty(synth) && GetSecs() >= synth(1)
            list(end + 1) = struct('time', synth(1), 'box', 'right', 'button', 'autopilot');
            synth(1) = [];
        end
    end

    function poll()
        list = readPresses();
        for i = 1:numel(list)
            addPress(list(i));
        end
    end

    function addPress(pr)
        % A right-box press belongs to the latest stimulus of the block shown
        % before it, unless the next cue has already appeared.
        j = numel(P.press_index) + 1;
        trial = 0;
        type = 'outside';
        rt = NaN;
        if strcmp(pr.box, 'right')
            shown = find(T.block == currentBlock & isfinite(T.stim_vbl) & T.stim_vbl <= pr.time);
            if ~isempty(shown)
                kk = shown(end);
                next = kk + 1;
                cuedAgain = next <= numel(T.block) && T.block(next) == currentBlock && ...
                    isfinite(T.cue_vbl(next)) && T.cue_vbl(next) <= pr.time;
                if ~cuedAgain
                    trial = kk;
                    rt = pr.time - T.stim_vbl(kk);
                    if T.responded(kk)
                        type = 'extra';
                    else
                        type = 'first';
                        T.responded(kk) = true;
                        T.response_time(kk) = rt;
                    end
                end
            end
            pendingTrig(end + 1) = j;
        else
            type = 'left_box';
        end
        P.press_index(j, 1) = j;
        P.time(j, 1) = pr.time;
        P.block(j, 1) = currentBlock;
        P.trial(j, 1) = trial;
        P.box{j, 1} = pr.box;
        P.button{j, 1} = pr.button;
        P.response_type{j, 1} = type;
        P.rt(j, 1) = rt;
        P.trigger_vbl(j, 1) = NaN;
        P.trigger_emitted(j, 1) = false;
    end

    function waitAndPoll(targetTime, spec)
        % Wait until TARGETTIME while reading the buttons.  Each response gets
        % a one-frame trigger (KIT 230) on the first free frame, well clear
        % of the next scheduled flip; SPEC is the display to redraw for it.
        while true
            poll();
            remaining = targetTime - GetSecs();
            if ~isempty(pendingTrig) && remaining > 6 * ifi
                j = pendingTrig(1);
                pendingTrig(1) = [];
                v = flipFrame(spec, tm.rgb(7, :), 0);
                eyeMessage(7);
                flipFrame(spec, G.offRgb, v + ifi);
                P.trigger_vbl(j) = v;
                P.trigger_emitted(j) = emitted;
                continue
            end
            if remaining <= 0
                break
            end
            WaitSecs(min(0.004, remaining));
        end
    end

    function waitAdvance(operatorOnly)
        % Instruction screens.  Any button (or SPACE) continues; with
        % OPERATORONLY only SPACE does.  ESC or Q aborts.
        if opts.autopilot
            WaitSecs(0.4);
            return
        end
        WaitSecs(0.3);
        KbQueueFlush();
        readPresses();
        spacePressed = false;
        while true
            list = readPresses();
            if spacePressed || (~operatorOnly && ~isempty(list))
                break
            end
            WaitSecs(0.01);
        end
        spacePressed = false;
    end

    function syncClock(b)
        % DataPixx clock minus GetSecs clock, from the tightest of 10 reads.
        if ~opts.useDataPixx
            return
        end
        best = inf;
        for i = 1:10
            t1 = GetSecs();
            Datapixx('RegWrRd');
            td = Datapixx('GetTime');
            t2 = GetSecs();
            if t2 - t1 < best
                best = t2 - t1;
                dpOffset = td - (t1 + t2) / 2;
            end
        end
        B.clock_offset(b) = dpOffset;
        B.clock_offset_uncertainty(b) = best / 2;
    end

    % ---- eye tracker, scoring, state --------------------------------------------
    function eyeMessage(type)
        if useEye
            worden_eyelink('message', tm.xdat(type));
        end
    end

    function eyeStatus(text)
        if useEye
            worden_eyelink('status', text);
        end
    end

    function scoreBlock(b)
        rows = find(T.block == b & strcmp(T.status, 'completed'));
        for kk = rows'
            if T.is_target(kk) && T.responded(kk)
                T.outcome{kk} = 'hit';
            elseif T.is_target(kk)
                T.outcome{kk} = 'miss';
            elseif T.responded(kk)
                T.outcome{kk} = 'false_alarm';
            else
                T.outcome{kk} = 'correct_rejection';
            end
        end
        B.n_hits(b) = sum(strcmp(T.outcome(rows), 'hit'));
        B.n_misses(b) = sum(strcmp(T.outcome(rows), 'miss'));
        B.n_false_alarms(b) = sum(strcmp(T.outcome(rows), 'false_alarm'));
        B.accuracy(b) = (B.n_hits(b) - B.n_false_alarms(b)) / max(1, B.n_hits(b) + B.n_misses(b));
        fprintf(['  block %d done: %d hits, %d misses, %d false alarms; accuracy %.2f; ' ...
            '%d missed flips.\n'], b, B.n_hits(b), B.n_misses(b), B.n_false_alarms(b), ...
            B.accuracy(b), sum(T.n_missed_flips(rows)));
    end

    function printSummary()
        hits = sum(strcmp(T.outcome, 'hit'));
        misses = sum(strcmp(T.outcome, 'miss'));
        fas = sum(strcmp(T.outcome, 'false_alarm'));
        fprintf(['\nRun summary: %d trials, %d targets, %d hits, %d misses, %d false alarms.\n' ...
            'Accuracy (hits - false alarms) / (hits + misses) = %.2f (paper: about 0.80).\n' ...
            'Median hit response time %.0f ms. Missed flips: %d.\n'], numel(T.block), ...
            sum(T.is_target), hits, misses, fas, (hits - fas) / max(1, hits + misses), ...
            1000 * median(T.response_time(strcmp(T.outcome, 'hit'))), sum(T.n_missed_flips));
    end

    function syncState()
        S.trials = T;
        S.blocks = B;
        S.presses = P;
    end

    function cleanup()
        try
            if S.hardwareInfo.datapixx_opened
                try Datapixx('StopDinLog'); catch, end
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
                if ~isempty(D.oldSync), Screen('Preference', 'SkipSyncTests', D.oldSync); end
                if ~isempty(D.oldDebug), Screen('Preference', 'VisualDebugLevel', D.oldDebug); end
            catch
            end
        end
    end
end

%% =======================================================================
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
