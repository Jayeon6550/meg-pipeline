function main(varargin)
%MAIN Cued left/right button-press task for the KIT MEG system.
%
%   main                 % launcher (production preset selected)
%   main('validate')     % headless self-test, no Psychtoolbox needed
%   spec = struct('subject', 'P01', 'session', '01', 'mode', 'debug');
%   spec.params = struct('nTrials', 10);
%   main(spec)           % scripted; safety limits still enforced
%
% A small low-contrast arrow at fixation tells the participant which hand
% to press with (left box = left hand, right box = right hand).  Triggers
% (DataPixx pixel mode): cue_left 224, cue_right 225, press_left 226,
% press_right 227, run_start 228, run_end 229.  Presses are read from the
% DataPixx DIN log with hardware timestamps; every press gets its own
% trigger on the next free frame and the press-to-trigger delay is logged.
% Rehearsal/debug presets use the keyboard (F = left, J = right).
%
% Operator keys: SPACE starts; ESC or Q stops at once (partial data saved).

if nargin >= 1 && ischar(varargin{1}) && strcmpi(varargin{1}, 'validate')
    self_test();
    return
end
if nargin == 0 || isempty(varargin{1})
    spec = launchSetupWindow();
    if isempty(spec)
        fprintf('Button-press task cancelled before start-up.\n');
        return
    end
else
    spec = varargin{1};
    if ~isstruct(spec)
        error('ButtonLR:InvalidSpec', ...
            'Pass a struct with fields subject, session, run, mode, params.');
    end
end
runExperiment(spec);
end

%% =======================================================================
%  Run
%  =======================================================================
function runExperiment(spec)
cfg = button_lr_config(getOr(spec, 'mode', 'production'));
params = cfg.defaults;
if isfield(spec, 'params') && isstruct(spec.params)
    names = fieldnames(spec.params);
    for k = 1:numel(names)
        if ~isfield(params, names{k})
            error('ButtonLR:UnknownParameter', 'Unknown parameter %s.', names{k});
        end
        params.(names{k}) = spec.params.(names{k});
    end
end
[paramsOk, problems, derived] = button_lr_check_params(params, cfg);
if ~paramsOk
    error('ButtonLR:ParametersRefused', 'Run refused:\n  - %s', ...
        strjoin(problems, sprintf('\n  - ')));
end
triggerMap = button_lr_trigger_map();
projectRoot = fileparts(mfilename('fullpath'));
bidsRoot = fullfile(projectRoot, cfg.outputRootName);
if ~isfield(spec, 'subject')
    error('ButtonLR:MissingSubject', 'spec.subject is required.');
end
subject = button_lr_bids_label(spec.subject, 'sub');
session = button_lr_bids_label(getOr(spec, 'session', '01'), 'ses');
runNumber = getOr(spec, 'run', []);
if isempty(runNumber)
    runNumber = button_lr_next_run(bidsRoot, subject, session, cfg);
end
paths = button_lr_bids_paths(bidsRoot, subject, session, runNumber, cfg, true);
if runOutputExists(paths)
    error('ButtonLR:RunExists', 'Output for %s exists. Choose run %d instead.', ...
        paths.base, button_lr_next_run(bidsRoot, subject, session, cfg));
end
reserveConsoleLog(paths.consoleLog);
bgColor = cfg.backgroundGrey * [1 1 1];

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
if cfg.useDataPixx
    runInfo.response_device = 'RESPONSEPixx boxes via DataPixx DIN';
    runInfo.response_clock = 'DataPixx hardware clock';
else
    runInfo.response_device = sprintf('Keyboard (%s = left, %s = right)', ...
        upper(cfg.keyboardLeftKey), upper(cfg.keyboardRightKey));
    runInfo.response_clock = 'Psychtoolbox GetSecs (KbQueue)';
end
runInfo.din_method = 'n/a';
runInfo.run_start_drawn = false;
runInfo.run_start_emitted = false;
runInfo.run_start_vbl = NaN;
runInfo.run_start_marker = NaN;
runInfo.run_start_response_clock = NaN;
runInfo.run_start_pulse_duration = NaN;
runInfo.run_end_drawn = false;
runInfo.run_end_emitted = false;
runInfo.run_end_vbl = NaN;
runInfo.run_end_pulse_duration = NaN;
runInfo.n_missed_flips = 0;
runInfo.n_press_triggers_not_drawn = 0;
runInfo.actual_total_seconds = NaN;
runInfo.n_timestamp_anomalies = 0;   % impossible flip timestamps (logged, not fatal)

[schedule, presses] = button_lr_init_results(emptySchedule(), cfg);
cueInfo = struct();
displayInfo = struct();
hardwareInfo = initialHardwareInfo(cfg);
rngStateBeforeSchedule = [];
rngStateAfterSchedule = [];
currentTrial = 0;
errorReport = '';
window = [];
keyboardCleanupRequired = false;

try
    diary(paths.consoleLog);
    consoleLogGuard = onCleanup(@() diary('off')); %#ok<NASGU>
    fprintf('\n%s\n  Run: %s\n  Mode: %s (DataPixx %d)\n', cfg.taskLongName, ...
        paths.base, cfg.mode, cfg.useDataPixx);
    fprintf('  Trials: %d, SOA %.2f-%.2f s, planned run length %s\n\n', ...
        params.nTrials, params.soaMinSeconds, params.soaMaxSeconds, ...
        button_lr_format_duration(derived.totalSeconds));
    rng('shuffle');
    rngStateBeforeSchedule = rng;
    schedule = button_lr_build_schedule(params, cfg, triggerMap);
    rngStateAfterSchedule = rng;
    [schedule, presses] = button_lr_init_results(schedule, cfg);
    button_lr_write_outputs(paths, 'initialized', collectState());

    % ---- Psychtoolbox / DataPixx ------------------------------------------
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
    keys = configureKeyboard(cfg);
    ListenChar(-1);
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
    pxPerDeg = 2 * cfg.viewingDistanceCm * tand(0.5) * pxPerCm;
    [polys, cueColor, cueImages, cueInfo] = button_lr_make_cue(params, cfg, pxPerDeg);
    schedule.stim_file = saveCueImages(paths, cueImages, cueInfo, params);
    schedule.stim_file = schedule.stim_file(schedule.condition_index);
    fixPx = max(cfg.fixationMinDiameterPx, round(cfg.fixationDiameterDeg * pxPerDeg));
    fixRect = CenterRectOnPointd([0 0 fixPx fixPx], cx, cy);
    trigRect = [0 0 cfg.triggerRectSizePx cfg.triggerRectSizePx];
    cueFrames = round(params.cueSeconds / ifi);
    displayInfo.px_per_deg = pxPerDeg;
    displayInfo.fixation_rect = fixRect;
    displayInfo.trigger_rect = trigRect;
    displayInfo.cue_frames = cueFrames;
    button_lr_write_outputs(paths, 'initialized', collectState());

    showStartScreen(window, cfg, params, derived, bgColor, trigRect, ...
        triggerMap.offRgb, fixRect);
    waitForOperatorStartOrAbort(keys);
    if cfg.useDataPixx
        [lastDin, runInfo.din_method] = startDinCapture(cfg);
        Datapixx('EnablePixelMode');
        Datapixx('RegWrRd');
        hardwareInfo.pixel_mode_enabled = true;
        hardwareInfo.pixel_mode_was_enabled = true;
        fprintf('DataPixx pixel mode enabled; DIN capture: %s.\n', runInfo.din_method);
        WaitSecs(0.1);
    end

    % ---- Warm-up flips (no trigger) ---------------------------------------
    % The first flips after the start screen can return a bad timestamp on
    % the stimulus PC (PTB "beamposition timestamping computed an impossible
    % stimulus onset"). Absorb that on frames that carry no trigger.
    for warm = 1:cfg.warmupFrames
        drawFrame(false, triggerMap.offRgb);
        flipAt(window, 0, ifi);
    end
    if cfg.useDataPixx
        Datapixx('RegWrRd');
        readDin();   % discard anything logged before the run
    end

    % ---- Run start (KIT 228) ---------------------------------------------
    drawFrame(false, triggerMap.runStart.rgb);
    armMarker(true);
    t0 = flipAt(window, 0, ifi);
    runInfo.run_start_vbl = t0;
    runInfo.run_start_drawn = true;
    runInfo.run_start_emitted = hardwareInfo.pixel_mode_enabled;
    runInfo.run_start_marker = readMarker(true);
    clockOffset = runInfo.run_start_marker - t0;   % DataPixx - GetSecs
    runInfo.n_marker_mismatches = 0;
    runInfo.run_start_response_clock = responseClockTime(t0, runInfo.run_start_marker);
    prevVbl = t0;
    lastTrig = struct('active', true, 'kind', 'run_start', 'ref', 0, 'vbl', t0);
    lastTrigFrame = 0;

    nTrials = numel(schedule.presentation_index);
    plannedFrame = round(schedule.planned_onset_from_run_start / ifi);
    schedule.planned_onset_frame = plannedFrame;
    endFrame = round((schedule.planned_onset_from_run_start(end) + ...
        schedule.soa_seconds(end)) / ifi);
    responded = false(nTrials, 1);
    cueClock = NaN(nTrials, 1);
    nextCue = 1;
    activeCue = 0;
    activeCueStart = NaN;
    queue = [];
    runEndDone = false;
    windowFrames = round(params.responseWindowSeconds / ifi);
    lastProgressTrial = 0;

    % ---- Frame loop --------------------------------------------------------
    while true
        fIdx = round((prevVbl + ifi - t0) / ifi);
        trigKind = 'none';
        trigRef = 0;
        trigRgb = triggerMap.offRgb;
        if nextCue <= nTrials && fIdx >= plannedFrame(nextCue)
            trigKind = 'cue';
            trigRef = nextCue;
            trigRgb = [schedule.trigger_rgb_r(nextCue), ...
                schedule.trigger_rgb_g(nextCue), schedule.trigger_rgb_b(nextCue)];
            activeCue = nextCue;
            activeCueStart = fIdx;
            currentTrial = nextCue;
            nextCue = nextCue + 1;
        elseif nextCue > nTrials && ~runEndDone && fIdx >= endFrame
            trigKind = 'run_end';
            trigRgb = triggerMap.runEnd.rgb;
        elseif ~runEndDone && ~isempty(queue) && lastTrigFrame < fIdx - 1 && ...
                ~isReserved(fIdx + 1)
            trigKind = 'press';
            trigRef = queue(1);
            queue(1) = [];
            handIdx = find(strcmp(triggerMap.press.hand, presses.hand{trigRef}), 1);
            trigRgb = triggerMap.press.rgb(handIdx, :);
        end
        cueVisible = activeCue > 0 && fIdx < activeCueStart + cueFrames;
        drawFrame(cueVisible, trigRgb);
        hasTrig = ~strcmp(trigKind, 'none');
        armMarker(hasTrig);
        [vbl, missed] = flipAt(window, prevVbl + ifi, ifi);
        runInfo.n_missed_flips = runInfo.n_missed_flips + double(missed > 0);
        marker = readMarker(hasTrig);
        marker = checkMarker(marker, vbl, hasTrig);
        actualFrame = round((vbl - t0) / ifi);
        pendingPulse = lastTrig;   % closed AFTER this frame's bookkeeping

        switch trigKind
            case 'cue'
                k = trigRef;
                schedule.presented(k) = true;
                schedule.status{k} = 'running';
                schedule.trigger_emitted(k) = hardwareInfo.pixel_mode_enabled;
                schedule.cue_onset_vbl(k) = vbl;
                schedule.cue_onset_marker(k) = marker;
                schedule.marker_minus_vbl(k) = marker - vbl;
                cueClock(k) = responseClockTime(vbl, marker);
                schedule.cue_onset_response_clock(k) = cueClock(k);
                schedule.actual_onset_from_run_start(k) = vbl - t0;
                schedule.onset_error_ms(k) = 1000 * (vbl - (t0 + plannedFrame(k) * ifi));
            case 'press'
                j = trigRef;
                presses.trigger_drawn(j) = true;
                presses.trigger_emitted(j) = hardwareInfo.pixel_mode_enabled;
                presses.trigger_vbl(j) = vbl;
                presses.trigger_marker(j) = marker;
                presses.trigger_delay(j) = responseClockTime(vbl, marker) - ...
                    presses.press_time(j);
            case 'run_end'
                runEndDone = true;
                runInfo.run_end_drawn = true;
                runInfo.run_end_emitted = hardwareInfo.pixel_mode_enabled;
                runInfo.run_end_vbl = vbl;
                runInfo.actual_total_seconds = vbl - t0;
        end
        if hasTrig
            lastTrig = struct('active', true, 'kind', trigKind, 'ref', trigRef, ...
                'vbl', vbl);
            lastTrigFrame = actualFrame;
        elseif pendingPulse.active
            lastTrig.active = false;
        end
        % Close the previous pulse only now, so a timing abort can never
        % leave this frame's trigger without its log entry.
        if pendingPulse.active
            closePulse(pendingPulse, vbl - pendingPulse.vbl);
        end

        % First frame without the arrow ends the cue.
        if activeCue > 0 && ~cueVisible && isnan(schedule.cue_offset_vbl(activeCue))
            k = activeCue;
            schedule.cue_offset_vbl(k) = vbl;
            schedule.actual_cue_duration(k) = vbl - schedule.cue_onset_vbl(k);
            schedule.cue_timing_ok(k) = withinFrames(schedule.actual_cue_duration(k), ...
                cueFrames * ifi, ifi, cfg.timingToleranceFrames);
            schedule.status{k} = 'completed';
            warnTiming(schedule.cue_timing_ok(k), 'cue duration', k, ...
                schedule.actual_cue_duration(k), cueFrames * ifi, ifi);
        end

        % Progress for the operator, printed once the response window has
        % closed (no cue or response is due for > 1 s, so no frame is lost).
        if activeCue > lastProgressTrial && fIdx >= activeCueStart + windowFrames
            lastProgressTrial = activeCue;
            fprintf('  Trial %d/%d done, %d left, about %s to go\n', ...
                activeCue, nTrials, nTrials - activeCue, ...
                button_lr_format_duration(max(0, round(t0 + ...
                derived.totalSeconds - vbl))));
        end

        % Responses and operator keys.
        [newPresses, abortPressed] = pollResponses();
        for p = 1:numel(newPresses)
            addPress(newPresses(p));
        end
        if abortPressed
            error('ButtonLR:UserAbort', 'Operator pressed ESC or Q.');
        end
        prevVbl = vbl;
        if runEndDone && ~lastTrig.active
            break
        end
    end
    runInfo.n_press_triggers_not_drawn = sum(~presses.trigger_drawn);

    if cfg.useDataPixx
        stopDinCapture();
        Datapixx('DisablePixelMode');
        Datapixx('RegWr');
        hardwareInfo.pixel_mode_enabled = false;
        fprintf('DataPixx pixel mode disabled.\n');
    end
    button_lr_write_outputs(paths, 'completed', collectState());
    nBad = sum(~schedule.cue_timing_ok) + sum(~schedule.trigger_pulse_timing_ok);
    showEndScreen(window, cfg, bgColor, trigRect, triggerMap.offRgb, schedule, nBad);
    WaitSecs(cfg.endScreenSeconds);
    fadeToBlack(window, cfg, bgColor);
    cleanupExperiment(window, displayInfo, cfg, keyboardCleanupRequired);
    fprintf('\nButton-press task finished: %s\n', paths.base);
    fprintf('  Cues %d; responses %d (correct %d, wrong hand %d, missed %d); presses %d\n', ...
        nTrials, sum(isfinite(schedule.correct)), sum(schedule.correct == 1), ...
        sum(schedule.correct == 0), sum(~isfinite(schedule.correct)), ...
        numel(presses.press_index));
    fprintf('  Run length %.3f s (planned %.3f s); missed flips %d\n', ...
        runInfo.actual_total_seconds, derived.totalSeconds, runInfo.n_missed_flips);
    fprintf('  Timestamp anomalies (logged, not fatal): %d\n', ...
        runInfo.n_timestamp_anomalies);
    fprintf('  Events: %s\n\n', paths.events);
    diary('off');
catch ME
    hardwareInfo = emergencyQuiesce(window, cfg, hardwareInfo, bgColor);
    fadeToBlack(window, cfg, bgColor);
    try
        errorReport = getReport(ME, 'extended', 'hyperlinks', 'off');
    catch
        errorReport = sprintf('%s: %s', ME.identifier, ME.message);
    end
    if strcmp(ME.identifier, 'ButtonLR:UserAbort')
        status = 'aborted';
    else
        status = 'crashed';
    end
    runInfo.n_press_triggers_not_drawn = sum(~presses.trigger_drawn);
    try
        button_lr_write_outputs(paths, status, collectState());
        saved = true;
    catch saveError
        saved = false;
        fprintf(2, 'Could not write %s outputs: %s\n', status, saveError.message);
    end
    if cfg.useDataPixx
        try stopDinCapture(); catch, end
    end
    cleanupExperiment(window, displayInfo, cfg, keyboardCleanupRequired);
    if strcmp(status, 'aborted')
        if saved
            fprintf(['\nRun aborted by the operator after %d of %d cues. ' ...
                'Partial data saved:\n  %s\n\n'], sum(schedule.presented), ...
                numel(schedule.presented), paths.events);
        else
            fprintf(2, '\nRun aborted; partial data could not be saved.\n');
        end
        diary('off');
        return
    end
    fprintf(2, '\nButton-press task crashed:\n%s\n', errorReport);
    diary('off');
    rethrow(ME)
end

    % ---- nested helpers (share the run's variables) ---------------------
    function drawFrame(showCue, trigColor)
        Screen('FillRect', window, bgColor);
        if showCue
            xy = polys{schedule.condition_index(activeCue)} + ...
                repmat([cx cy], size(polys{1}, 1), 1);
            Screen('FillPoly', window, cueColor, xy, 0);
        end
        Screen('FillOval', window, cfg.fixationColor, fixRect);
        Screen('FillRect', window, trigColor, trigRect);
        Screen('DrawingFinished', window);
    end

    function armMarker(flag)
        % Latch the DataPixx clock at the vertical sync of this flip.
        if flag && cfg.useDataPixx
            Datapixx('SetMarker');
            Datapixx('RegWrVideoSync');
        end
    end

    function m = readMarker(flag)
        m = NaN;
        if cfg.useDataPixx
            Datapixx('RegWrRd');
            if flag
                m = Datapixx('GetMarker');
            end
        end
    end

    function t = responseClockTime(vblTime, markerTime)
        if cfg.useDataPixx
            t = markerTime;
        else
            t = vblTime;
        end
    end

    function reserved = isReserved(frame)
        if nextCue <= nTrials
            reserved = frame >= plannedFrame(nextCue);
        else
            reserved = frame >= endFrame;
        end
    end

    function closePulse(pulse, duration)
        pulseOk = checkPulse([pulse.kind ' trigger pulse'], pulse.ref, ...
            duration, ifi);
        switch pulse.kind
            case 'cue'
                schedule.actual_trigger_pulse_duration(pulse.ref) = duration;
                schedule.trigger_pulse_timing_ok(pulse.ref) = pulseOk;
            case 'press'
                presses.trigger_pulse_duration(pulse.ref) = duration;
            case 'run_start'
                runInfo.run_start_pulse_duration = duration;
            case 'run_end'
                runInfo.run_end_pulse_duration = duration;
        end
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

    function m = checkMarker(m, vblTime, flag)
        % A marker latched one vsync early (the flip missed the vsync at
        % which RegWrVideoSync fired) shifts marker - vbl by a whole frame.
        % Detect that against the running DataPixx - GetSecs offset and use
        % vbl + offset instead, so RTs and trigger delays stay correct.
        if ~(flag && cfg.useDataPixx)
            return
        end
        if abs((m - vblTime) - clockOffset) < 0.5 * ifi
            clockOffset = m - vblTime;     % track slow clock drift
        else
            runInfo.n_marker_mismatches = runInfo.n_marker_mismatches + 1;
            m = vblTime + clockOffset;
        end
    end

    function found = readDin()
        if strcmp(runInfo.din_method, 'log')
            dinStatus = Datapixx('GetDinStatus');
            if dinStatus.newLogFrames > 0
                [dinValues, dinTimes] = Datapixx('ReadDinLog', dinStatus.newLogFrames);
            else
                dinValues = [];
                dinTimes = [];
            end
        else
            dinValues = Datapixx('GetDinValues');
            dinTimes = Datapixx('GetTime');
        end
        [found, lastDin] = button_lr_decode_din(lastDin, dinValues, dinTimes, cfg);
    end

    function [newPresses, abortPressed] = pollResponses()
        [pressed, firstPress] = KbQueueCheck();
        abortPressed = pressed && (firstPress(keys.escape) > 0 || ...
            firstPress(keys.q) > 0);
        if cfg.useDataPixx
            newPresses = readDin();
        else
            newPresses = struct('time', {}, 'bit', {}, 'hand', {}, 'button', {});
            if pressed
                kbKeys = [keys.left, keys.right];
                kbHands = {'left', 'right'};
                kbNames = {sprintf('keyboard %s', upper(cfg.keyboardLeftKey)), ...
                    sprintf('keyboard %s', upper(cfg.keyboardRightKey))};
                for hh = 1:2
                    if firstPress(kbKeys(hh)) > 0
                        newPresses(end + 1) = struct('time', firstPress(kbKeys(hh)), ...
                            'bit', NaN, 'hand', kbHands{hh}, 'button', kbNames{hh}); %#ok<AGROW>
                    end
                end
                if numel(newPresses) == 2 && newPresses(2).time < newPresses(1).time
                    newPresses = newPresses([2 1]);
                end
            end
        end
    end

    function addPress(pr)
        jj = numel(presses.press_index) + 1;
        [pTrial, pType, pCorrect, pRt] = button_lr_classify_press(pr.time, pr.hand, ...
            cueClock, schedule.cue_hand, params.responseWindowSeconds, responded);
        pressHand = find(strcmp(triggerMap.press.hand, pr.hand), 1);
        presses.press_index(jj, 1) = jj;
        presses.press_time(jj, 1) = pr.time;
        presses.press_from_run_start(jj, 1) = pr.time - runInfo.run_start_response_clock;
        presses.hand{jj, 1} = pr.hand;
        presses.button{jj, 1} = pr.button;
        presses.din_bit(jj, 1) = pr.bit;
        presses.presentation_index(jj, 1) = pTrial;
        presses.response_type{jj, 1} = pType;
        presses.correct(jj, 1) = pCorrect;
        presses.response_time(jj, 1) = pRt;
        presses.trigger_channel(jj, 1) = triggerMap.press.channel(pressHand);
        presses.trigger_drawn(jj, 1) = false;
        presses.trigger_emitted(jj, 1) = false;
        presses.trigger_vbl(jj, 1) = NaN;
        presses.trigger_marker(jj, 1) = NaN;
        presses.trigger_delay(jj, 1) = NaN;
        presses.trigger_pulse_duration(jj, 1) = NaN;
        if pTrial > 0
            schedule.n_presses_in_window(pTrial) = schedule.n_presses_in_window(pTrial) + 1;
            if strcmp(pType, 'first')
                responded(pTrial) = true;
                schedule.response_hand{pTrial} = pr.hand;
                schedule.response_button{pTrial} = pr.button;
                schedule.response_time(pTrial) = pRt;
                schedule.correct(pTrial) = pCorrect;
                schedule.response_press_index(pTrial) = jj;
            end
        end
        queue(end + 1) = jj;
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
        state.cueInfo = cueInfo;
        state.schedule = schedule;
        state.presses = presses;
        state.rngStateBeforeSchedule = rngStateBeforeSchedule;
        state.rngStateAfterSchedule = rngStateAfterSchedule;
        state.currentTrial = currentTrial;
        state.errorReport = errorReport;
    end
end

%% =======================================================================
%  DataPixx DIN capture
%  =======================================================================
function [lastDin, method] = startDinCapture(cfg)
% Prefer the hardware DIN log (each transition timestamped on the DataPixx
% clock).  If the log cannot be configured, fall back to reading the DIN
% word once per frame (timestamp = DataPixx time of that read).
method = 'log';
try
    Datapixx('SetDinLog');
    Datapixx('StartDinLog');
    if cfg.useDinDebounce
        Datapixx('EnableDinDebounce');
    end
    Datapixx('RegWrRd');
catch err
    method = 'poll';
    warning('ButtonLR:DinLog', 'DIN log unavailable (%s); polling DIN per frame.', ...
        err.message);
end
Datapixx('RegWrRd');
lastDin = Datapixx('GetDinValues');
end

function stopDinCapture()
try
    Datapixx('StopDinLog');
    Datapixx('RegWr');
catch
end
end

%% =======================================================================
%  Drawing, timing, screens
%  =======================================================================
function [vbl, missed] = flipAt(window, target, ifi)
if target > 0
    when = target - 0.5 * ifi;
else
    when = 0;
end
[vbl, ~, ~, missed] = Screen('Flip', window, when);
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
        'Trial %d %s: %.6f s; expected %.6f s (+/- %.6f s).\n'], trial, name, measured, expected, tolerance);
end
end

function showStartScreen(window, cfg, params, derived, bgColor, trigRect, offRgb, fixRect)
Screen('FillRect', window, bgColor);
Screen('TextFont', window, 'Arial');
Screen('TextSize', window, cfg.textSize);
if cfg.useDataPixx
    device = 'Left box = LEFT hand, right box = RIGHT hand (any button).';
else
    device = sprintf('Rehearsal: %s = left hand, %s = right hand.', ...
        upper(cfg.keyboardLeftKey), upper(cfg.keyboardRightKey));
end
message = sprintf([ ...
    'Keep your eyes on the red dot.\n' ...
    'When an arrow appears, press a button with the hand it points to,\n' ...
    'as quickly as you can.  %s\n\n\n' ...
    'Operator: confirm KIT recording is running and the participant is ready.\n' ...
    '%d cues, about %s.  SPACE = start,  ESC / Q = stop at any time.'], ...
    device, params.nTrials, button_lr_format_duration(derived.totalSeconds));
[~, cy] = RectCenter(Screen('Rect', window));
DrawFormattedText(window, message, 'center', cy - 5 * cfg.textSize, ...
    cfg.textColor, 90, [], [], 1.4);
Screen('FillOval', window, cfg.fixationColor, fixRect);
Screen('FillRect', window, offRgb, trigRect);
Screen('Flip', window);
end

function waitForOperatorStartOrAbort(keys)
KbQueueFlush();
while true
    [pressed, firstPress] = KbQueueCheck();
    if pressed
        if firstPress(keys.escape) > 0 || firstPress(keys.q) > 0
            error('ButtonLR:UserAbort', 'Operator pressed ESC or Q.');
        end
        if firstPress(keys.space) > 0
            KbReleaseWait();
            KbQueueFlush();
            return
        end
    end
    WaitSecs(0.01);
end
end

function showEndScreen(window, cfg, bgColor, trigRect, offRgb, schedule, nBad)
Screen('FillRect', window, bgColor);
Screen('TextFont', window, 'Arial');
Screen('TextSize', window, cfg.textSize);
ok = schedule.correct == 1;
message = sprintf(['Finished. Thank you!\n\n\n' ...
    'Correct %d / %d, wrong hand %d, no response %d\n' ...
    'Median RT (correct): %.0f ms   Timing checks outside tolerance: %d'], ...
    sum(ok), numel(ok), sum(schedule.correct == 0), ...
    sum(~isfinite(schedule.correct)), 1000 * median(schedule.response_time(ok)), nBad);
DrawFormattedText(window, message, 'center', 'center', cfg.textColor, 80, [], [], 1.4);
Screen('FillRect', window, offRgb, trigRect);
Screen('Flip', window);
end

%% =======================================================================
%  Psychtoolbox / DataPixx setup and cleanup
%  =======================================================================
function assertPsychtoolboxAvailable(cfg)
required = {'Screen', 'PsychDefaultSetup', 'GetSecs', 'WaitSecs', ...
    'KbQueueCreate', 'KbQueueCheck', 'DrawFormattedText'};
for k = 1:numel(required)
    if isempty(which(required{k}))
        error('ButtonLR:MissingPsychtoolbox', ...
            'Psychtoolbox function %s is not on the MATLAB path.', required{k});
    end
end
if cfg.useDataPixx && isempty(which('Datapixx'))
    error('ButtonLR:MissingDataPixx', 'Production requires Datapixx.');
end
end

function keys = configureKeyboard(cfg)
KbName('UnifyKeyNames');
keys = struct('space', KbName('space'), 'escape', KbName('ESCAPE'), ...
    'q', KbName('q'), 'left', KbName(cfg.keyboardLeftKey), ...
    'right', KbName(cfg.keyboardRightKey));
allowed = [keys.space, keys.escape, keys.q];
if ~cfg.useDataPixx
    allowed = [allowed, keys.left, keys.right];
end
allowed = unique(allowed);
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
    Screen('Preference', 'VisualDebugLevel', 1);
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
    displayInfo = struct('screen_number', screenNumber, 'screen_rect', screenRect, ...
        'screen_width_px', screenRect(3) - screenRect(1), 'window_rect', windowRect, ...
        'ifi', ifi, 'measured_fps', 1 / ifi, ...
        'expected_refresh_hz', cfg.expectedRefreshHz, 'full_screen', cfg.fullScreen, ...
        'skip_sync_tests', cfg.skipSyncTests, ...
        'previous_skip_sync_tests', previousSkipSyncTests, ...
        'previous_visual_debug_level', previousVisualDebugLevel);
    if cfg.requireExpectedRefresh && abs(displayInfo.measured_fps - ...
            cfg.expectedRefreshHz) > cfg.refreshToleranceHz
        error('ButtonLR:WrongRefreshRate', ['Production requires %.1f Hz but ' ...
            'Psychtoolbox measured %.3f Hz.'], cfg.expectedRefreshHz, ...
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

function cleanupExperiment(window, displayInfo, cfg, keyboardCleanupRequired)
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
function names = saveCueImages(paths, images, info, params)
names = cell(2, 1);
labels = {'left', 'right'};
for k = 1:2
    v = double(images{k}(:));
    w = mod((1:numel(v))', 65521) + 1;
    hash = sprintf('%08x', mod(sum(mod(v .* w, 4294967291)), 4294967291));
    fileName = sprintf('cue-%s_size-%03ddeg_contrast-%03d_h-%s.png', labels{k}, ...
        round(100 * params.cueSizeDeg), round(100 * params.cueContrast), hash);
    fullPath = fullfile(paths.stimDir, fileName);
    if exist(fullPath, 'file') ~= 2
        imwrite(images{k}, fullPath);
    end
    names{k} = [paths.stimRelDir '/' fileName];
end
end

function exists = runOutputExists(paths)
exists = exist(paths.events, 'file') == 2 || exist(paths.beh, 'file') == 2 || ...
    exist(paths.snapshot, 'file') == 2 || exist(paths.consoleLog, 'file') == 2;
end

function reserveConsoleLog(filePath)
if exist(filePath, 'file') == 2
    error('ButtonLR:ConsoleLogCollision', 'Refusing to append to %s', filePath);
end
fid = fopen(filePath, 'w', 'n', 'UTF-8');
if fid == -1
    error('ButtonLR:CannotCreateConsoleLog', 'Could not create %s', filePath);
end
fclose(fid);
end

function schedule = emptySchedule()
schedule = struct('presentation_index', zeros(0, 1), ...
    'condition_index', zeros(0, 1), 'trial_type', {cell(0, 1)}, ...
    'cue_hand', {cell(0, 1)}, 'trigger_channel', zeros(0, 1), ...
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
    'Production:  DataPixx triggers + response boxes,  full screen,  120 Hz', ...
    'Full rehearsal:  no DataPixx,  keyboard F / J,  full screen', ...
    'Debug:  no DataPixx,  keyboard F / J,  windowed,  50 px trigger patch'};
projectRoot = fileparts(mfilename('fullpath'));
cfg0 = button_lr_config('production');
s = cfg0.safety;
bg = [0.94 0.94 0.94];
runManuallyEdited = false;
accepted = false;

fig = figure('Name', 'MEG Cued Left/Right Button Press', 'NumberTitle', 'off', ...
    'MenuBar', 'none', 'ToolBar', 'none', 'Resize', 'off', 'Visible', 'off', ...
    'Color', bg, 'Units', 'pixels', 'Position', [100 100 860 760], ...
    'CloseRequestFcn', @onCancel, 'KeyPressFcn', @onKey);
movegui(fig, 'center');
uiLabel(fig, [30 712 800 34], cfg0.taskLongName, 17, 'bold', 'center');
uiLabel(fig, [30 688 800 22], ['Left box = left hand, right box = right hand. ' ...
    'Small low-contrast arrow cue: suitable for participants with epilepsy.'], ...
    10, 'normal', 'center');
uiLabel(fig, [30 640 70 24], 'Subject', 11, 'normal', 'left');
subjectEdit = uiEdit(fig, [100 640 150 28], '', @onIdentityChanged);
uiLabel(fig, [275 640 70 24], 'Session', 11, 'normal', 'left');
sessionEdit = uiEdit(fig, [345 640 70 28], '01', @onIdentityChanged);
uiLabel(fig, [440 640 40 24], 'Run', 11, 'normal', 'left');
runEdit = uiEdit(fig, [480 640 60 28], '1', @onRunEdited);
runHint = uiLabel(fig, [550 640 290 24], '(next free run suggested)', 9, ...
    'normal', 'left');
uiLabel(fig, [30 598 70 24], 'Preset', 11, 'normal', 'left');
modePopup = uicontrol(fig, 'Style', 'popupmenu', 'Units', 'pixels', ...
    'Position', [100 598 730 28], 'String', modeLabels, 'Value', 1, ...
    'FontName', 'Arial', 'FontSize', 10, 'BackgroundColor', [1 1 1], ...
    'Callback', @onIdentityChanged);
paramPanel = uipanel(fig, 'Title', 'Run parameters', 'Units', 'pixels', ...
    'Position', [30 300 430 285], 'BackgroundColor', bg, 'FontName', 'Arial', ...
    'FontSize', 10, 'FontWeight', 'bold');
fields = { ...
    'nTrials',               'Number of cues',          sprintf('even, %d-%d', s.minTrials, s.maxTrials); ...
    'cueSeconds',            'Cue duration (s)',        sprintf('%.1f-%.1f', s.minCueSeconds, s.maxCueSeconds); ...
    'responseWindowSeconds', 'Response window (s)',     sprintf('>= %.1f', s.minResponseWindowSeconds); ...
    'soaMinSeconds',         'SOA min (s)',             sprintf('>= %.1f', s.minSoaSeconds); ...
    'soaMaxSeconds',         'SOA max (s)',             sprintf('<= %.0f', s.maxSoaSeconds); ...
    'cueSizeDeg',            'Arrow size (deg)',        sprintf('%.1f-%.1f', s.minCueSizeDeg, s.maxCueSizeDeg); ...
    'cueContrast',           'Arrow contrast (0-1)',    sprintf('%.2f-%.2f', s.minCueContrast, s.maxCueContrast)};
paramEdits = struct();
for k = 1:size(fields, 1)
    y = 225 - (k - 1) * 33;
    uiLabel(paramPanel, [12 y 190 24], fields{k, 2}, 10, 'normal', 'left');
    paramEdits.(fields{k, 1}) = uiEdit(paramPanel, [205 y 80 28], ...
        num2str(cfg0.defaults.(fields{k, 1})), @onParamChanged);
    uiLabel(paramPanel, [295 y 125 24], fields{k, 3}, 9, 'normal', 'left');
end
summaryPanel = uipanel(fig, 'Title', 'Planned run', 'Units', 'pixels', ...
    'Position', [475 300 355 285], 'BackgroundColor', bg, 'FontName', 'Arial', ...
    'FontSize', 10, 'FontWeight', 'bold');
durationText = uiLabel(summaryPanel, [10 220 335 40], '', 20, 'bold', 'center');
detailsText = uiLabel(summaryPanel, [10 8 335 208], '', 9, 'normal', 'left');
set(detailsText, 'FontName', 'Consolas');
statusPanel = uipanel(fig, 'Title', 'Checks', 'Units', 'pixels', ...
    'Position', [30 95 800 195], 'BackgroundColor', bg, 'FontName', 'Arial', ...
    'FontSize', 10, 'FontWeight', 'bold');
statusText = uiLabel(statusPanel, [12 8 776 162], '', 10, 'normal', 'left');
uiLabel(fig, [30 68 800 20], ['Operator keys: SPACE starts; ESC or Q stops ' ...
    'immediately and saves partial data.'], 9, 'normal', 'center');
uicontrol(fig, 'Style', 'pushbutton', 'Units', 'pixels', 'Position', ...
    [30 20 150 38], 'String', 'Preview cues', 'FontName', 'Arial', ...
    'FontSize', 10, 'Callback', @onPreview);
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
            answer = questdlg(sprintf(['Start PRODUCTION run %s?\n\nDataPixx ' ...
                'triggers will be sent. Confirm the KIT recording is running ' ...
                'and both response boxes are connected.'], identity.base), ...
                'Confirm production run', 'Start', 'Back', 'Back');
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

    function onPreview(varargin)
        cfgSel = button_lr_config(modeValues{get(modePopup, 'Value')});
        params = readParams();
        if ~button_lr_check_params(params, cfgSel)
            errordlg('Fix the run parameters first (only safe values are shown).', ...
                'Cannot preview', 'modal');
            return
        end
        pxPerDeg = 2 * cfgSel.viewingDistanceCm * tand(0.5) * 1920 / cfgSel.screenWidthCm;
        [~, ~, imgs] = button_lr_make_cue(params, cfgSel, pxPerDeg);
        sq = size(imgs{1}, 1);
        figW = max(520, 2 * sq + 200);
        pv = figure('Name', 'Cue preview', 'NumberTitle', 'off', 'MenuBar', 'none', ...
            'ToolBar', 'none', 'Color', cfgSel.backgroundGrey * [1 1 1] / 255, ...
            'Units', 'pixels', 'Position', [150 150 figW sq + 120]);
        titles = {'cue_left (KIT 224)', 'cue_right (KIT 225)'};
        for kk = 1:2
            ax = axes('Parent', pv, 'Units', 'pixels', 'Position', ...
                [(figW - 2 * sq) / 3 * kk + (kk - 1) * sq, 40, sq, sq]); %#ok<LAXES>
            image(ax, imgs{kk});
            axis(ax, 'image', 'off');
            title(ax, titles{kk}, 'Interpreter', 'none', 'Color', [0 0 0]);
        end
    end

    function suggestRun()
        if runManuallyEdited
            return
        end
        cfgSel = button_lr_config(modeValues{get(modePopup, 'Value')});
        try
            sub = button_lr_bids_label(get(subjectEdit, 'String'), 'sub');
            ses = button_lr_bids_label(get(sessionEdit, 'String'), 'ses');
            nextRun = button_lr_next_run(fullfile(projectRoot, ...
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
        cfgSel = button_lr_config(modeValues{get(modePopup, 'Value')});
        params = readParams();
        [ok, problems, derived] = button_lr_check_params(params, cfgSel);
        identity = struct('subject', '', 'session', '', 'run', NaN, 'base', '');
        try
            identity.subject = button_lr_bids_label(get(subjectEdit, 'String'), 'sub');
        catch err
            problems{end + 1} = err.message;
        end
        try
            identity.session = button_lr_bids_label(get(sessionEdit, 'String'), 'ses');
        catch err
            problems{end + 1} = err.message;
        end
        identity.run = str2double(get(runEdit, 'String'));
        if ~(isfinite(identity.run) && identity.run == round(identity.run) && ...
                identity.run >= 1 && identity.run <= 99)
            problems{end + 1} = 'Run must be a whole number 1-99.';
        elseif ~isempty(identity.subject) && ~isempty(identity.session)
            p = button_lr_bids_paths(fullfile(projectRoot, cfgSel.outputRootName), ...
                identity.subject, identity.session, identity.run, cfgSel, false);
            identity.base = p.base;
            if runOutputExists(p)
                problems{end + 1} = sprintf('%s already exists; use run %d.', ...
                    p.base, button_lr_next_run(p.root, identity.subject, ...
                    identity.session, cfgSel));
            end
        end
        ok = isempty(problems);
    end

    function refresh()
        [ok, problems, derived, cfgSel, params, identity] = evaluate();
        if isfield(derived, 'totalSeconds')
            set(durationText, 'String', ['Run length: ' ...
                button_lr_format_duration(derived.totalSeconds)]);
            set(detailsText, 'String', sprintf([ ...
                '%d cues x mean SOA %.2f s = %s\n' ...
                '+ %.1f s baseline at start\n\n' ...
                'Left-hand cues:  %g  (KIT 224)\n' ...
                'Right-hand cues: %g  (KIT 225)\n' ...
                'Presses: left 226, right 227\n' ...
                'Run start / end: 228 / 229\n\n' ...
                'Cues/s:        %.2f\n' ...
                'Window ends    %.2f s before next cue\n' ...
                'Output:        %s/'], params.nTrials, derived.soaMeanSeconds, ...
                button_lr_format_duration(derived.sequenceSeconds), ...
                cfgSel.preRunBaselineSeconds, derived.nPerHand, derived.nPerHand, ...
                derived.cuesPerSecond, derived.postWindowSeconds, ...
                cfgSel.outputRootName));
        else
            set(durationText, 'String', 'Run length: -');
            set(detailsText, 'String', 'Enter a number in every field.');
        end
        if ok
            set(statusText, 'ForegroundColor', [0 0.45 0], 'String', ...
                sprintf(['OK. All values are inside the safety limits.\n\n' ...
                'Will save %s in %s/ (BIDS).'], identity.base, cfgSel.outputRootName));
            set(startButton, 'Enable', 'on');
        else
            set(statusText, 'ForegroundColor', [0.75 0 0], 'String', ...
                strjoin(cellfun(@(t) ['- ' t], problems, 'UniformOutput', false), ...
                sprintf('\n')));
            set(startButton, 'Enable', 'off');
        end
        modeNames = {'Start production run', 'Start full rehearsal', 'Start debug run'};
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
    'HorizontalAlignment', 'left', 'BackgroundColor', [1 1 1], 'Callback', callback);
end
