function Intracranial_Entrainment_EXP_GM_NYUAD(internalMode)
%% Visual Entrainment - Intracranial Recording EXP - GM
%
% The CSV and MAT snapshots are written after every presentation. Visual
% timing is locked to a fixed 60 Hz display schedule and is rejected rather
% than silently accepted if it falls outside one display frame.

% Private, hardware-free regression path used to verify the logger itself.
if nargin > 0
    if nargin == 1 && string(internalMode) == "__selftest__"
        runInternalSelfTest();   
        return;
    end
    error('IntracranialEntrainment:InvalidInput', ...
        'Run without inputs for the experiment.');
end

%% Operator settings
% true  = require SPACE exactly twice, after 1/3 and 2/3 of the run.
% false = do not add those two scheduled participant breaks.
useTwoScheduledSpacebarBreaks = true;

% true  = after each presentation, wait for the participant to press SPACE.
% false = show a blank screen for automaticBlankDurationSec, then continue.
useSpacebarBetweenPresentations = false;
automaticBlankDurationSec = 3;

% Manual mode preserves the original minimum 3-second rest, followed by the
% SPACE prompt and a 1-second blank before the next presentation.
minimumManualRestDurationSec = 3;
postSpaceBlankDurationSec = 1;

%% Experiment settings
frequenciesHz = [8, 12];   
% frequenciesHz = [4.5, 8, 10, 12, 23];
trialsPerFrequency = 15;
requestedStimulusDurationSec = 5;
finalRestDurationSec = 3;

% The Arduino currently uses the same command for onset and offset. Exactly
% two commands are sent per completed presentation:
% onset command -> 5 s flicker -> offset command -> blank interval.
triggerCommand = "M";
endTriggerCommand = "M";
expectedTriggerResponse = "R";
triggerResponseWaitSec = 1;
requireTriggerAcknowledgement = true;

%% Timing and data-integrity settings
requiredRefreshHz = 60;
refreshToleranceHz = 0.5;
timingToleranceFrames = 1;
abortOnTimingViolation = true;
displayKeepaliveIntervalSec = 0.5;
preRunDisplayWarmupSec = 1;

% On this macOS/Apple-silicon Psychtoolbox setup, the optional Vulkan flip
% timestamp retrieval can return/block unreliably. dontsync=1 still queues
% the swap for vertical retrace, while the code explicitly waits until every
% absolute target time. Therefore the saved onset is clearly labelled as a
% scheduled-VBL timing proxy, not a photodiode measurement.
flipDontSync = 1;
flipTimestampSource = "scheduled_vbl_plus_post_wait_GetSecs_proxy";
codeVersion = "intracranial_entrainment_nyuad_v4_two_scheduled_breaks";
logSchemaVersion = 4;

validateSettings( ...
    frequenciesHz, trialsPerFrequency, requestedStimulusDurationSec, ...
    automaticBlankDurationSec, minimumManualRestDurationSec, ...
    postSpaceBlankDurationSec, finalRestDurationSec, ...
    requiredRefreshHz, timingToleranceFrames);
expectedPresentations = numel(frequenciesHz) * trialsPerFrequency;
scheduledSpacebarBreakPresentations = ...
    calculateScheduledSpacebarBreakPresentations( ...
        expectedPresentations, useTwoScheduledSpacebarBreaks);

%% Create a unique data location for this invocation
scriptFullPath = mfilename('fullpath');
[scriptFolder, scriptName] = fileparts(scriptFullPath);
if isempty(scriptFolder)
    scriptFolder = pwd;
end

dataFolder = fullfile(scriptFolder, [scriptName '_data']);
if ~isfolder(dataFolder)
    mkdir(dataFolder);
end

invocationStartedAt = localDateTimeNow();
runStamp = char(datetime('now', 'Format', 'yyyyMMdd_HHmmss_SSS'));
baseRunId = sprintf('%s_%s', scriptName, runStamp);
runId = baseRunId;
collisionNumber = 1;

csvPath = fullfile(dataFolder, [runId '.csv']);
matPath = fullfile(dataFolder, [runId '.mat']);
while isfile(csvPath) || isfile(matPath)
    runId = sprintf('%s_%02d', baseRunId, collisionNumber);
    csvPath = fullfile(dataFolder, [runId '.csv']);
    matPath = fullfile(dataFolder, [runId '.mat']);
    collisionNumber = collisionNumber + 1;
end

fprintf('Run ID: %s\n', runId);
fprintf('CSV output: %s\n', csvPath);
fprintf('MAT output: %s\n', matPath);

%% Initialize and immediately save an empty, schema-complete run snapshot
logData = struct();
logData.schemaVersion = logSchemaVersion;
logData.codeVersion = codeVersion;
logData.runId = runId;
logData.scriptName = scriptName;
logData.invocationStartedAtLocal = string(invocationStartedAt);
logData.runStartedAtLocal = "";
logData.runEndedAtLocal = "";
logData.runStatus = "initializing";
logData.runCompleted = false;
logData.runErrorIdentifier = "";
logData.runErrorMessage = "";
logData.experimentStartGetSecs = NaN;
logData.experimentEndSec = NaN;
logData.wallClockAnchorGetSecs = NaN;
logData.wallClockAnchorAtLocal = "";
logData.wallClockAnchorUncertaintySec = NaN;
logData.screenNumber = NaN;
logData.originalDisplayRefreshHz = NaN;
logData.displayRefreshHz = NaN;
logData.interFrameIntervalSec = NaN;
logData.requiredRefreshHz = requiredRefreshHz;
logData.refreshToleranceHz = refreshToleranceHz;
logData.flipDontSync = flipDontSync;
logData.flipTimestampSource = flipTimestampSource;
logData.timingValidationBasis = ...
    "absolute_transition_schedule_and_post_wait_proxy_not_photodiode";
logData.frequencyGenerationMethod = ...
    "phase_accumulator_frame_quantized_square_wave";
logData.timingToleranceFrames = timingToleranceFrames;
logData.abortOnTimingViolation = abortOnTimingViolation;
logData.displayKeepaliveIntervalSec = displayKeepaliveIntervalSec;
logData.preRunDisplayWarmupSec = preRunDisplayWarmupSec;
logData.useTwoScheduledSpacebarBreaks = ...
    useTwoScheduledSpacebarBreaks;
logData.scheduledSpacebarBreakPresentations = ...
    scheduledSpacebarBreakPresentations;
logData.useSpacebarBetweenPresentations = useSpacebarBetweenPresentations;
logData.automaticBlankDurationSec = automaticBlankDurationSec;
logData.minimumManualRestDurationSec = minimumManualRestDurationSec;
logData.postSpaceBlankDurationSec = postSpaceBlankDurationSec;
logData.finalRestDurationSec = finalRestDurationSec;
logData.frequenciesHz = frequenciesHz;
logData.trialsPerFrequency = trialsPerFrequency;
logData.requestedStimulusDurationSec = requestedStimulusDurationSec;
logData.startTriggerCommand = triggerCommand;
logData.endTriggerCommand = endTriggerCommand;
logData.expectedTriggerResponse = expectedTriggerResponse;
logData.triggerResponseWaitSec = triggerResponseWaitSec;
logData.requireTriggerAcknowledgement = requireTriggerAcknowledgement;
logData.expectedPresentations = expectedPresentations;
logData.expectedTriggerCommands = 2 * logData.expectedPresentations;
logData.completedPresentations = 0;
logData.startTriggerCount = 0;
logData.endTriggerCount = 0;
logData.totalTriggerCount = 0;
logData.currentPresentation = 0;
logData.csvPath = csvPath;
logData.matPath = matPath;
logData.saveSequence = 0;
logData.lastSavedAtLocal = "";
logData.trials = repmat(emptyTrialRow(), 0, 1);
logData.frameTiming = repmat(emptyFrameTiming(), 0, 1);
logData = writeRunFiles(logData, csvPath, matPath);

%% Runtime state used for safe recovery
experimentStart = NaN; %#ok<NASGU>
runStartedAt = NaT; %#ok<NASGU>
finalSequenceEnd = NaN;

try
    %% Connect to the Arduino trigger device
    closeStaleArduinoConnections();
    port = selectArduinoPort();
    fprintf('Using Arduino port: %s\n', port);

    s = serialport(port, 115200, "Timeout", 1);
    configureTerminator(s, "LF");
    serialCleanupGuard = onCleanup(@() cleanupSerial(s));

    % Leonardo resets when its serial port opens.
    pause(1.5);
    flush(s);

    %% Configure keyboard input
    configureKeyboardQueue();
    keyboardCleanupGuard = onCleanup(@() cleanupKeyboard());
    ListenChar(-1);
    HideCursor();

    %% Initialize Psychtoolbox in a verified fixed 60 Hz display mode
    Screen('Preference', 'SkipSyncTests', 0);
    PsychDefaultSetup(2);
    AssertOpenGL;
    screenNumber = max(Screen('Screens'));
    originalResolution = Screen('Resolution', screenNumber);
    logData.screenNumber = screenNumber;
    logData.originalDisplayRefreshHz = originalResolution.hz;

    assertRefreshRateAvailable( ...
        screenNumber, originalResolution, requiredRefreshHz);
    Screen('Resolution', screenNumber, [], [], requiredRefreshHz);

    PsychImaging('PrepareConfiguration');
    try
        [window, rect] = PsychImaging( ...
            'OpenWindow', screenNumber, [0 0 0]);
    catch windowError
        cleanupScreen([]);
        restoreResolution(screenNumber, originalResolution);
        rethrow(windowError);
    end
    % One cleanup owns both operations so the onscreen window is always
    % closed before the original display mode is restored.
    displayCleanupGuard = onCleanup(@() cleanupDisplay( ...
        window, screenNumber, originalResolution));
    Priority(MaxPriority(window));

    Screen('TextSize', window, 40);
    Screen('TextFont', window, 'Arial');
    Screen('TextColor', window, [1 1 1]);

    ifi = Screen('GetFlipInterval', window);
    if ~isfinite(ifi) || ifi <= 0
        error('IntracranialEntrainment:InvalidIFI', ...
            'Psychtoolbox did not return a valid display inter-frame interval.');
    end
    refreshHz = 1 / ifi;
    if abs(refreshHz - requiredRefreshHz) > refreshToleranceHz
        error('IntracranialEntrainment:WrongRefreshRate', ...
            ['The experiment requires fixed %.0f Hz, but Psychtoolbox ' ...
            'measured %.3f Hz. No participant data were collected.'], ...
            requiredRefreshHz, refreshHz);
    end

    fprintf('Psychtoolbox measured refresh: %.4f Hz (IFI %.6f s)\n', ...
        refreshHz, ifi);

    logData.displayRefreshHz = refreshHz;
    logData.interFrameIntervalSec = ifi;
    logData.runStatus = "waiting_for_start";
    logData = writeRunFiles(logData, csvPath, matPath);

    [screenX, screenY] = RectCenter(rect);
    circleRadius = min(rect(3), rect(4)) * 0.3;
    circleRect = [screenX - circleRadius, screenY - circleRadius, ...
        screenX + circleRadius, screenY + circleRadius];

    %% Welcome screen
    transitionText = buildWelcomeTransitionText( ...
        useSpacebarBetweenPresentations, ...
        useTwoScheduledSpacebarBreaks, automaticBlankDurationSec);

    DrawFormattedText(window, sprintf([ ...
        'Welcome to the passive visual stimulation experiment.\n\n' ...
        'Focus on the white circle flickering at the center of the screen.\n\n' ...
        '%s\n\n' ...
        'Press SPACEBAR to begin. Press ESCAPE to abort safely.'], ...
        transitionText), 'center', 'center');
    Screen('Flip', window, 0, 0, flipDontSync);
    WaitSecs(ifi);
    waitForSpacePress();

    %% Establish a precise GetSecs-to-local-clock anchor
    anchorBefore = GetSecs();
    wallClockAnchorAt = localDateTimeNow();
    anchorAfter = GetSecs();
    wallClockAnchorGetSecs = (anchorBefore + anchorAfter) / 2;

    % Warm the Apple-silicon display backend with short black keepalive flips
    % before the experiment clock starts. Long gaps between Screen flips are
    % a documented source of stutter on this backend.
    Screen('FillRect', window, [0 0 0]);
    Screen('DrawingFinished', window);
    warmupStartTarget = GetSecs() + (2 * ifi);
    [warmupStart, ~, ~] = flipAtTarget( ...
        window, warmupStartTarget, ifi, flipDontSync);
    warmupEndTarget = warmupStart + preRunDisplayWarmupSec;
    warmupDiagnostics = maintainBlackDisplay( ...
        window, warmupStart, warmupEndTarget, ...
        displayKeepaliveIntervalSec, ifi, flipDontSync);
    Screen('FillRect', window, [0 0 0]);
    Screen('DrawingFinished', window);
    [experimentStart, ~, ~] = flipAtTarget( ...
        window, warmupEndTarget, ifi, flipDontSync);
    runStartedAt = wallClockAnchorAt + ...
        seconds(experimentStart - wallClockAnchorGetSecs);
    runStartedAt.Format = 'yyyy-MM-dd''T''HH:mm:ss.SSSXXX';

    logData.runStartedAtLocal = string(runStartedAt);
    logData.experimentStartGetSecs = experimentStart;
    logData.wallClockAnchorGetSecs = wallClockAnchorGetSecs;
    logData.wallClockAnchorAtLocal = string(wallClockAnchorAt);
    logData.wallClockAnchorUncertaintySec = anchorAfter - anchorBefore;
    logData.preRunWarmupFlipCount = warmupDiagnostics.flipCount;
    logData.preRunWarmupMaxScheduleErrorSec = ...
        warmupDiagnostics.maxScheduleErrorSec;
    logData.runStatus = "running";

    % Preserve the original one-second blank between SPACE and presentation 1.
    initialBlankStart = experimentStart;
    nextStimulusTarget = initialBlankStart + postSpaceBlankDurationSec;
    blankKeepaliveStart = initialBlankStart;
    logData = writeRunFiles(logData, csvPath, matPath);

    totalPresentations = logData.expectedPresentations;
    presentationNumber = 0;

    %% Run all frequency blocks
    for blockNumber = 1:numel(frequenciesHz)
        requestedFrequencyHz = frequenciesHz(blockNumber);
        numberOfFrames = max(1, ...
            round(requestedStimulusDurationSec / ifi));

        [frameStates, frameLockedFrequencyHz, risingEdgeCount] = ...
            buildFrameStates( ...
                requestedFrequencyHz, refreshHz, numberOfFrames);

        for trialNumber = 1:trialsPerFrequency
            presentationNumber = presentationNumber + 1;
            logData.currentPresentation = presentationNumber;
            scheduledBreakNumber = find( ...
                scheduledSpacebarBreakPresentations == ...
                presentationNumber, 1);
            isScheduledSpacebarBreak = ~isempty(scheduledBreakNumber);
            if ~isScheduledSpacebarBreak
                scheduledBreakNumber = NaN;
            end
            requiresSpacebarAfterPresentation = ...
                presentationNumber < totalPresentations && ...
                (useSpacebarBetweenPresentations || ...
                isScheduledSpacebarBreak);
            [preTrialSerialText, preTrialSerialTime] = drainSerialInput(s);

            blankDiagnostics = maintainBlackDisplay( ...
                window, blankKeepaliveStart, nextStimulusTarget, ...
                displayKeepaliveIntervalSec, ifi, flipDontSync);
            if presentationNumber == 1
                logData.initialBlankKeepaliveFlipCount = ...
                    blankDiagnostics.flipCount;
                logData.initialBlankKeepaliveMaxScheduleErrorSec = ...
                    blankDiagnostics.maxScheduleErrorSec;
            elseif ~isempty(logData.trials)
                previousIndex = numel(logData.trials);
                logData.trials(previousIndex) = addBlankDiagnostics( ...
                    logData.trials(previousIndex), blankDiagnostics);
            end

            plannedStimulusStart = nextStimulusTarget;
            frameTargets = plannedStimulusStart + ...
                ((0:(numberOfFrames - 1))' * ifi);
            frameOnsetProxy = NaN(numberOfFrames, 1);
            frameFlipCall = NaN(numberOfFrames, 1);
            frameFlipReturn = NaN(numberOfFrames, 1);
            frameFlipIssued = buildTransitionMask(frameStates);
            transitionFrames = find(frameFlipIssued);

            triggerCommandTime = NaN;
            triggerSendTime = NaN;

            % A display flip is needed only when the visible state changes.
            % The monitor continues refreshing a held image by itself. This
            % removes hundreds of redundant backend calls while preserving
            % the exact frame-quantized square-wave schedule.
            for transitionIndex = 1:numel(transitionFrames)
                frame = transitionFrames(transitionIndex);
                checkForAbort();
                Screen('FillRect', window, [0 0 0]);
                if frameStates(frame)
                    Screen('FillOval', window, [1 1 1], circleRect);
                end
                Screen('DrawingFinished', window);

                [frameOnsetProxy(frame), frameFlipCall(frame), ...
                    frameFlipReturn(frame)] = flipAtTarget( ...
                        window, frameTargets(frame), ifi, flipDontSync);

                if frame == 1
                    stimulusStartTime = frameOnsetProxy(frame);

                    % Complete the preceding row using this actual onset proxy.
                    if ~isempty(logData.trials)
                        previousIndex = numel(logData.trials);
                        [previousRow, previousBlankOkay] = ...
                            finalizeBlankInterval( ...
                                logData.trials(previousIndex), ...
                                stimulusStartTime, experimentStart, ...
                                runStartedAt, ifi, timingToleranceFrames);
                        logData.trials(previousIndex) = previousRow;

                        if abortOnTimingViolation && ~previousBlankOkay
                            Screen('FillRect', window, [0 0 0]);
                            Screen('DrawingFinished', window);
                            flipAtTarget(window, GetSecs() + (2 * ifi), ...
                                ifi, flipDontSync);
                            writeRunFiles(logData, csvPath, matPath);
                            error('IntracranialEntrainment:TimingViolation', ...
                                ['Presentation %d blank interval lasted ' ...
                                '%.6f s; target %.6f +/- %.6f s. ' ...
                                'The run was aborted before sending the ' ...
                                'next onset trigger.'], ...
                                previousRow.presentation_number, ...
                                previousRow.post_stimulus_interval_s, ...
                                previousRow.blank_target_s, ...
                                timingToleranceFrames * ifi);
                        end
                    end

                    % Exactly one onset marker, immediately after frame 1.
                    triggerCommandTime = GetSecs();
                    writeline(s, triggerCommand);
                    triggerSendTime = GetSecs();
                    logData.startTriggerCount = ...
                        logData.startTriggerCount + 1;
                    logData.totalTriggerCount = ...
                        logData.totalTriggerCount + 1;
                end
            end

            %% End the flicker on its exact five-second target
            plannedStimulusEnd = ...
                plannedStimulusStart + requestedStimulusDurationSec;
            Screen('FillRect', window, [0 0 0]);
            Screen('DrawingFinished', window);
            [restStartTime, stimulusEndFlipCall, ...
                stimulusEndFlipReturn] = flipAtTarget( ...
                    window, plannedStimulusEnd, ifi, flipDontSync);
            stimulusEndTime = restStartTime;

            % Collect the onset acknowledgement only after the flicker, so no
            % serial wait can disturb the visual frame schedule.
            [triggerResponse, triggerResponseTime] = drainSerialInput(s);
            triggerAcknowledged = responseContainsExpected( ...
                triggerResponse, expectedTriggerResponse);

            % Exactly one offset marker at the black refresh ending flicker.
            endTriggerCommandTime = GetSecs();
            writeline(s, endTriggerCommand);
            endTriggerSendTime = GetSecs();
            logData.endTriggerCount = logData.endTriggerCount + 1;
            logData.totalTriggerCount = logData.totalTriggerCount + 1;
            [endTriggerResponse, endTriggerResponseTime] = ...
                waitForSerialInput(s, triggerResponseWaitSec);
            endTriggerAcknowledged = responseContainsExpected( ...
                endTriggerResponse, expectedTriggerResponse);

            %% Calculate diagnostics before committing the row
            transitionTargets = frameTargets(frameFlipIssued);
            transitionOnsetProxy = frameOnsetProxy(frameFlipIssued);
            transitionScheduleError = ...
                transitionOnsetProxy - transitionTargets;
            frameScheduleError = NaN(numberOfFrames, 1);
            frameScheduleError(frameFlipIssued) = ...
                transitionScheduleError;
            if numel(transitionFrames) > 1
                maxFrameIntervalError = max(abs( ...
                    diff(transitionOnsetProxy) - ...
                    diff(transitionTargets)));
            else
                maxFrameIntervalError = 0;
            end
            maxFrameScheduleError = ...
                max(abs(transitionScheduleError));
            missedFrameCount = sum(abs(transitionScheduleError) > ...
                (timingToleranceFrames * ifi));
            maxDeadlineLateness = max([0; transitionScheduleError]);
            stimulusDuration = stimulusEndTime - stimulusStartTime;
            timingToleranceSec = timingToleranceFrames * ifi;
            stimulusTimingOkay = ...
                abs(stimulusDuration - requestedStimulusDurationSec) ...
                    <= timingToleranceSec && ...
                abs(stimulusStartTime - plannedStimulusStart) ...
                    <= timingToleranceSec && ...
                abs(stimulusEndTime - plannedStimulusEnd) ...
                    <= timingToleranceSec && ...
                maxFrameScheduleError <= timingToleranceSec && ...
                maxFrameIntervalError <= timingToleranceSec;

            row = emptyTrialRow();
            row.schema_version = logSchemaVersion;
            row.code_version = codeVersion;
            row.run_id = string(runId);
            row.run_started_at_local = string(runStartedAt);
            row.block_number = blockNumber;
            row.trial_number = trialNumber;
            row.presentation_number = presentationNumber;
            row.scheduled_break_enabled = ...
                double(useTwoScheduledSpacebarBreaks);
            row.scheduled_break_after_presentation = ...
                double(isScheduledSpacebarBreak);
            row.scheduled_break_number = scheduledBreakNumber;
            row.requires_spacebar_after_presentation = ...
                double(requiresSpacebarAfterPresentation);
            if isScheduledSpacebarBreak
                row.advance_mode = "scheduled_spacebar_break";
            elseif useSpacebarBetweenPresentations
                row.advance_mode = "manual_spacebar"; %#ok<UNRCH>
            else
                row.advance_mode = "automatic_blank";
            end
            row.frequency_requested_hz = requestedFrequencyHz;
            row.frequency_frame_locked_hz = frameLockedFrequencyHz;
            row.frequency_error_hz = ...
                frameLockedFrequencyHz - requestedFrequencyHz;
            row.frequency_generation_method = ...
                "phase_accumulator_frame_quantized_square_wave";
            row.frequency_estimate_source = ...
                "scheduled_rising_edges_over_five_second_window";
            row.rising_edge_count = risingEdgeCount;
            row.screen_number = screenNumber;
            row.display_refresh_hz = refreshHz;
            row.inter_frame_interval_s = ifi;
            row.flip_dont_sync = flipDontSync;
            row.flip_timestamp_source = flipTimestampSource;
            row.frames_per_cycle = NaN;
            row.frames_on = NaN;
            row.frames_presented = numberOfFrames;
            row.screen_flip_count = numel(transitionFrames);
            row.state_transition_count = numel(transitionFrames) - 1;
            row.total_on_frames = sum(frameStates);
            row.total_off_frames = sum(~frameStates);
            row.duty_cycle_fraction = mean(frameStates);
            row.requested_stimulus_duration_s = ...
                requestedStimulusDurationSec;
            row.planned_stimulus_start_s = ...
                plannedStimulusStart - experimentStart;
            row.stimulus_start_s = ...
                stimulusStartTime - experimentStart;
            row.stimulus_start_local = wallClockText( ...
                runStartedAt, stimulusStartTime - experimentStart);
            row.stimulus_onset_error_s = ...
                stimulusStartTime - plannedStimulusStart;
            row.stimulus_start_flip_call_s = ...
                frameFlipCall(1) - experimentStart;
            row.stimulus_start_flip_return_s = ...
                frameFlipReturn(1) - experimentStart;
            row.planned_stimulus_end_s = ...
                plannedStimulusEnd - experimentStart;
            row.stimulus_end_s = ...
                stimulusEndTime - experimentStart;
            row.stimulus_end_local = wallClockText( ...
                runStartedAt, stimulusEndTime - experimentStart);
            row.stimulus_offset_error_s = ...
                stimulusEndTime - plannedStimulusEnd;
            row.stimulus_end_flip_call_s = ...
                stimulusEndFlipCall - experimentStart;
            row.stimulus_end_flip_return_s = ...
                stimulusEndFlipReturn - experimentStart;
            row.stimulus_duration_s = stimulusDuration;
            row.trigger_command = triggerCommand;
            row.trigger_command_s = ...
                triggerCommandTime - experimentStart;
            row.trigger_send_s = triggerSendTime - experimentStart;
            row.trigger_send_local = wallClockText( ...
                runStartedAt, triggerSendTime - experimentStart);
            row.trigger_delay_s = triggerSendTime - stimulusStartTime;
            if isfinite(triggerResponseTime)
                row.trigger_response_s = ...
                    triggerResponseTime - experimentStart;
            end
            row.trigger_response = triggerResponse;
            row.trigger_response_timestamp_meaning = ...
                "serial_buffer_collection_time_after_flicker";
            row.trigger_acknowledged = double(triggerAcknowledged);
            row.end_trigger_command = endTriggerCommand;
            row.end_trigger_command_s = ...
                endTriggerCommandTime - experimentStart;
            row.end_trigger_send_s = ...
                endTriggerSendTime - experimentStart;
            row.end_trigger_send_local = wallClockText( ...
                runStartedAt, endTriggerSendTime - experimentStart);
            row.end_trigger_delay_s = ...
                endTriggerSendTime - stimulusEndTime;
            if isfinite(endTriggerResponseTime)
                row.end_trigger_response_s = ...
                    endTriggerResponseTime - experimentStart;
            end
            row.end_trigger_response = endTriggerResponse;
            row.end_trigger_response_timestamp_meaning = ...
                "serial_buffer_collection_time_polled_after_offset_command";
            row.end_trigger_acknowledged = ...
                double(endTriggerAcknowledged);
            row.trigger_commands_sent_this_presentation = 2;
            row.cumulative_trigger_commands_sent = ...
                logData.totalTriggerCount;
            row.pre_stimulus_serial_drain = preTrialSerialText;
            if isfinite(preTrialSerialTime)
                row.pre_stimulus_serial_drain_s = ...
                    preTrialSerialTime - experimentStart;
            end
            row.rest_start_s = restStartTime - experimentStart;
            row.rest_start_local = wallClockText( ...
                runStartedAt, restStartTime - experimentStart);
            row.max_frame_schedule_error_s = maxFrameScheduleError;
            row.median_frame_schedule_error_s = ...
                median(transitionScheduleError);
            row.max_frame_interval_error_s = maxFrameIntervalError;
            row.missed_flip_count = missedFrameCount;
            row.max_missed_deadline_s = maxDeadlineLateness;
            row.max_transition_schedule_error_s = ...
                maxFrameScheduleError;
            row.median_transition_schedule_error_s = ...
                median(transitionScheduleError);
            row.max_transition_interval_error_s = ...
                maxFrameIntervalError;
            row.missed_transition_count = missedFrameCount;
            row.stimulus_timing_valid = double(stimulusTimingOkay);
            row.blank_timing_valid = NaN;
            row.timing_valid = double(stimulusTimingOkay);
            row.timing_validation_basis = ...
                "absolute_transition_schedule_and_post_wait_proxy_not_photodiode";
            if stimulusTimingOkay
                row.timing_status = "stimulus_valid_blank_pending";
                row.timing_issue = "";
            else
                row.timing_status = "invalid_stimulus_timing";
                row.timing_issue = sprintf([ ...
                    'duration %.6f s; max transition error %.6f s; ' ...
                    'max transition-interval error %.6f s'], ...
                    stimulusDuration, maxFrameScheduleError, ...
                    maxFrameIntervalError);
            end

            if presentationNumber < totalPresentations
                if requiresSpacebarAfterPresentation
                    row.advance_action = "spacebar";
                    row.blank_target_s = NaN;
                    row.automatic_blank_target_s = NaN;
                else
                    row.advance_action = "automatic_blank";
                    row.blank_target_s = automaticBlankDurationSec;
                    row.automatic_blank_target_s = ...
                        automaticBlankDurationSec;
                    nextStimulusTarget = ...
                        restStartTime + automaticBlankDurationSec;
                    blankKeepaliveStart = restStartTime;
                    row.next_stimulus_target_s = ...
                        nextStimulusTarget - experimentStart;
                end
            else
                row.advance_action = "final_rest";
                row.blank_target_s = finalRestDurationSec;
                row.automatic_blank_target_s = ...
                    automaticBlankDurationSec;
            end

            frameRecord = emptyFrameTiming();
            frameRecord.presentation_number = presentationNumber;
            frameRecord.frequency_requested_hz = requestedFrequencyHz;
            frameRecord.target_s = frameTargets - experimentStart;
            frameRecord.onset_proxy_s = ...
                frameOnsetProxy - experimentStart;
            frameRecord.flip_call_s = ...
                frameFlipCall - experimentStart;
            frameRecord.flip_return_s = ...
                frameFlipReturn - experimentStart;
            frameRecord.schedule_error_s = frameScheduleError;
            frameRecord.circle_on = frameStates;
            frameRecord.flip_issued = frameFlipIssued;

            logData.trials(end + 1, 1) = row;
            logData.frameTiming(end + 1, 1) = frameRecord;
            logData.completedPresentations = numel(logData.trials);
            logData = writeRunFiles(logData, csvPath, matPath);

            enforceCompletedPresentationQuality( ...
                row, presentationNumber, requestedStimulusDurationSec, ...
                timingToleranceSec, abortOnTimingViolation, ...
                requireTriggerAcknowledgement);

            %% Complete the blank transition
            if presentationNumber < totalPresentations
                if requiresSpacebarAfterPresentation
                    minimumRestTarget = ...
                        restStartTime + minimumManualRestDurationSec;
                    minimumRestDiagnostics = maintainBlackDisplay( ...
                        window, restStartTime, minimumRestTarget, ...
                        displayKeepaliveIntervalSec, ifi, flipDontSync);
                    waitUntilWithAbort( ...
                        minimumRestTarget);

                    if isScheduledSpacebarBreak
                        promptText = sprintf([ ...
                            'Break %d of %d\n\n' ...
                            'Press SPACEBAR to continue'], ...
                            scheduledBreakNumber, ...
                            numel(scheduledSpacebarBreakPresentations));
                    else
                        promptText = 'Press SPACEBAR to continue';
                    end
                    DrawFormattedText( ...
                        window, promptText, 'center', 'center');
                    Screen('DrawingFinished', window);
                    [promptOnset, ~, ~] = flipAtTarget( ...
                        window, GetSecs() + (2 * ifi), ...
                        ifi, flipDontSync);
                    [spacePressTime, promptDiagnostics] = ...
                        waitForSpacePressWithPromptKeepalive( ...
                            window, promptOnset, ...
                            displayKeepaliveIntervalSec, ...
                            ifi, flipDontSync);

                    Screen('FillRect', window, [0 0 0]);
                    Screen('DrawingFinished', window);
                    [blankStart, ~, ~] = flipAtTarget( ...
                        window, GetSecs() + (2 * ifi), ...
                        ifi, flipDontSync);
                    nextStimulusTarget = ...
                        blankStart + postSpaceBlankDurationSec;
                    blankKeepaliveStart = blankStart;

                    currentIndex = numel(logData.trials);
                    logData.trials(currentIndex) = addBlankDiagnostics( ...
                        logData.trials(currentIndex), ...
                        minimumRestDiagnostics);
                    logData.trials(currentIndex) = addBlankDiagnostics( ...
                        logData.trials(currentIndex), ...
                        promptDiagnostics);
                    logData.trials(currentIndex).advance_prompt_s = ...
                        promptOnset - experimentStart;
                    logData.trials(currentIndex).space_pressed_s = ...
                        spacePressTime - experimentStart;
                    logData.trials(currentIndex).next_stimulus_target_s = ...
                        nextStimulusTarget - experimentStart;
                    logData = writeRunFiles( ...
                        logData, csvPath, matPath);
                end
            else
                finalRestTarget = ...
                    restStartTime + finalRestDurationSec;
                finalBlankDiagnostics = maintainBlackDisplay( ...
                    window, restStartTime, finalRestTarget, ...
                    displayKeepaliveIntervalSec, ifi, flipDontSync);
                waitUntilWithAbort(finalRestTarget);
                finalSequenceEnd = GetSecs();

                currentIndex = numel(logData.trials);
                logData.trials(currentIndex) = addBlankDiagnostics( ...
                    logData.trials(currentIndex), ...
                    finalBlankDiagnostics);
                [finalRow, finalBlankOkay] = finalizeFinalRest( ...
                    logData.trials(currentIndex), finalSequenceEnd, ...
                    experimentStart, runStartedAt, ifi, ...
                    timingToleranceFrames);
                logData.trials(currentIndex) = finalRow;
                logData = writeRunFiles(logData, csvPath, matPath);

                if abortOnTimingViolation && ~finalBlankOkay
                    error('IntracranialEntrainment:TimingViolation', ...
                        ['Final rest lasted %.6f s; target %.6f +/- ' ...
                        '%.6f s.'], ...
                        finalRow.post_stimulus_interval_s, ...
                        finalRow.blank_target_s, timingToleranceSec);
                end
            end
        end
    end

    %% Validate the complete run, then mark it complete
    validateCompletedRun(logData);
    logData.currentPresentation = 0;
    logData.runStatus = "completed";
    logData.runCompleted = true;
    logData.experimentEndSec = finalSequenceEnd - experimentStart;
    logData.runEndedAtLocal = wallClockText( ...
        runStartedAt, logData.experimentEndSec);
    logData = writeRunFiles(logData, csvPath, matPath);

    %% End message
    DrawFormattedText(window, 'Experiment Completed', 'center', 'center');
    Screen('Flip', window, 0, 0, flipDontSync);
    WaitSecs(2);

    fprintf('Experiment completed with validated timing.\n');
    fprintf('Presentations: %d\n', logData.completedPresentations);
    fprintf('Arduino commands: %d (%d onset + %d offset)\n', ...
        logData.totalTriggerCount, logData.startTriggerCount, ...
        logData.endTriggerCount);
    fprintf('CSV saved to: %s\n', csvPath);
    fprintf('MAT saved to: %s\n', matPath);
catch ME
    %% Preserve the latest internally valid snapshot on abort or error
    if strcmp(ME.identifier, 'IntracranialEntrainment:UserAbort')
        logData.runStatus = "aborted_by_user";
    elseif strcmp(ME.identifier, ...
            'IntracranialEntrainment:TimingViolation')
        logData.runStatus = "invalid_timing_aborted";
    elseif strcmp(ME.identifier, ...
            'IntracranialEntrainment:TriggerAcknowledgementMissing')
        logData.runStatus = "trigger_error_aborted";
    else
        logData.runStatus = "error";
    end
    logData.runCompleted = false;
    logData.runErrorIdentifier = string(ME.identifier);
    logData.runErrorMessage = string(ME.message);

    if isfinite(experimentStart)
        errorEnd = GetSecs();
        logData.experimentEndSec = errorEnd - experimentStart;
        if ~isnat(runStartedAt)
            logData.runEndedAtLocal = wallClockText( ...
                runStartedAt, logData.experimentEndSec);
        else
            logData.runEndedAtLocal = localTimestampText();
        end
    else
        logData.runEndedAtLocal = localTimestampText();
    end

    try
        writeRunFiles(logData, csvPath, matPath);
    catch saveError
        fprintf(2, 'Recovery save failed; the previous atomic snapshot remains intact: %s\n', ...
            saveError.message);
    end
    fprintf(2, 'Run stopped: %s\n', ME.message);
    rethrow(ME);
end
end

function runInternalSelfTest()
testFolder = tempname;
mkdir(testFolder);
testCleanupGuard = onCleanup(@() removeSelfTestFolder(testFolder));
csvPath = fullfile(testFolder, 'synthetic.csv');
matPath = fullfile(testFolder, 'synthetic.mat');
regeneratedCsvPath = fullfile(testFolder, 'regenerated.csv');
emptyCsvPath = fullfile(testFolder, 'empty.csv');
emptyMatPath = fullfile(testFolder, 'empty.mat');
fullCsvPath = fullfile(testFolder, 'full_75_rows.csv');
fullMatPath = fullfile(testFolder, 'full_75_rows.mat');
fullRegeneratedCsvPath = fullfile( ...
    testFolder, 'full_75_rows_regenerated.csv');

testFrequencies = [4.5, 8, 10, 12, 23];
for frequency = testFrequencies
    [states, estimatedFrequency, risingEdgeCount] = ...
        buildFrameStates(frequency, 60, 300);
    transitionMask = buildTransitionMask(states);
    if numel(states) ~= 300 || risingEdgeCount < 2 || ...
            abs(estimatedFrequency - frequency) > 0.06 || ...
            ~transitionMask(1) || ...
            any(transitionMask(2:end) ~= ...
            (states(2:end) ~= states(1:end - 1)))
        error('IntracranialEntrainment:SelfTestFailed', ...
            'Frequency scheduler failed at %.1f Hz.', frequency);
    end
end

scheduledBreaks = calculateScheduledSpacebarBreakPresentations(75, true);
disabledBreaks = calculateScheduledSpacebarBreakPresentations(75, false);
if ~isequal(scheduledBreaks, [25, 50]) || ~isempty(disabledBreaks)
    error('IntracranialEntrainment:SelfTestFailed', ...
        'The two scheduled SPACE breaks are not exactly 25 and 50.');
end

fourSecondKeepalives = buildKeepaliveTargets( ...
    0, 4, 0.5, 0);
oneSecondKeepalives = buildKeepaliveTargets( ...
    0, 1, 0.5, 0);
if ~isequal(fourSecondKeepalives, (0.5:0.5:3.5)') || ...
        ~isequal(oneSecondKeepalives, 0.5)
    error('IntracranialEntrainment:SelfTestFailed', ...
        'Display keepalive schedule verification failed.');
end

emptyLog = struct();
emptyLog.runId = "EMPTY_SELFTEST";
emptyLog.runStatus = "initialized";
emptyLog.runCompleted = false;
emptyLog.runErrorIdentifier = "";
emptyLog.runErrorMessage = "";
emptyLog.runEndedAtLocal = "";
emptyLog.experimentEndSec = NaN;
emptyLog.completedPresentations = 0;
emptyLog.saveSequence = 0;
emptyLog.lastSavedAtLocal = "";
emptyLog.trials = repmat(emptyTrialRow(), 0, 1);
emptyLog.frameTiming = repmat(emptyFrameTiming(), 0, 1);
emptyLog = writeRunFiles(emptyLog, emptyCsvPath, emptyMatPath);
emptyCheck = readtable(emptyCsvPath, ...
    'FileType', 'text', 'TextType', 'string', ...
    'VariableNamingRule', 'preserve', 'Encoding', 'UTF-8');
if height(emptyCheck) ~= 0 || ...
        width(emptyCheck) ~= numel(fieldnames(emptyTrialRow())) || ...
        emptyLog.saveSequence ~= 1
    error('IntracranialEntrainment:SelfTestFailed', ...
        'Empty startup snapshot verification failed.');
end

row = emptyTrialRow();
row.schema_version = 4;
row.code_version = "selftest";
row.run_id = "SELFTEST";
testRunStartedAt = localDateTimeNow();
row.run_started_at_local = string(testRunStartedAt);
row.block_number = 1;
row.trial_number = 1;
row.presentation_number = 1;
row.frequency_requested_hz = 10;
row.frequency_frame_locked_hz = 10;
row.display_refresh_hz = 60;
row.frames_presented = 300;
row.screen_flip_count = 300;
row.state_transition_count = 299;
row.requested_stimulus_duration_s = 5;
row.planned_stimulus_start_s = 1;
row.stimulus_start_s = 1.001;
row.planned_stimulus_end_s = 6;
row.stimulus_end_s = 6.001;
row.stimulus_duration_s = 5;
row.trigger_command_s = 1.002;
row.trigger_send_s = 1.003;
row.trigger_delay_s = 0.002;
row.end_trigger_command_s = 6.002;
row.end_trigger_send_s = 6.003;
row.end_trigger_delay_s = 0.002;
row.trigger_commands_sent_this_presentation = 2;
row.cumulative_trigger_commands_sent = 2;
row.rest_start_s = 6.001;
row.advance_action = "automatic_blank";
row.blank_target_s = 4;
row.automatic_blank_target_s = 4;
row.next_stimulus_target_s = 10.001;
row.stimulus_timing_valid = 1;
[row, blankOkay] = finalizeBlankInterval( ...
    row, 10.001, 0, testRunStartedAt, 1 / 60, 1);
if ~blankOkay
    error('IntracranialEntrainment:SelfTestFailed', ...
        'Synthetic blank finalization failed.');
end

frameRecord = emptyFrameTiming();
frameRecord.presentation_number = 1;
frameRecord.frequency_requested_hz = 10;
frameRecord.target_s = 1 + ((0:299)' / 60);
frameRecord.onset_proxy_s = frameRecord.target_s + 0.001;
frameRecord.flip_call_s = frameRecord.target_s - 0.010;
frameRecord.flip_return_s = frameRecord.onset_proxy_s;
frameRecord.schedule_error_s = ...
    frameRecord.onset_proxy_s - frameRecord.target_s;
frameRecord.circle_on = mod((0:299)', 6) < 3;
frameRecord.flip_issued = true(300, 1);

testLog = struct();
testLog.runId = "SELFTEST";
testLog.runStatus = "selftest";
testLog.runCompleted = false;
testLog.runErrorIdentifier = "";
testLog.runErrorMessage = "";
testLog.runEndedAtLocal = "";
testLog.experimentEndSec = NaN;
testLog.completedPresentations = 1;
testLog.saveSequence = 0;
testLog.lastSavedAtLocal = "";
testLog.trials = row;
testLog.frameTiming = frameRecord;
testLog = writeRunFiles(testLog, csvPath, matPath);

loaded = load(matPath, 'logData');
regeneratedTable = struct2table(loaded.logData.trials);
writetable(regeneratedTable, regeneratedCsvPath, ...
    'FileType', 'text', 'Delimiter', ',', 'Encoding', 'UTF-8');
if ~strcmp(fileread(csvPath), fileread(regeneratedCsvPath))
    error('IntracranialEntrainment:SelfTestFailed', ...
        'CSV bytes do not match the MAT trial table.');
end

csvCheck = readtable(csvPath, ...
    'FileType', 'text', 'TextType', 'string', ...
    'VariableNamingRule', 'preserve', 'Encoding', 'UTF-8');
if height(csvCheck) ~= 1 || ...
        abs(csvCheck.stimulus_duration_s - ...
        (csvCheck.stimulus_end_s - csvCheck.stimulus_start_s)) > 1e-12 || ...
        abs(csvCheck.trigger_delay_s - ...
        (csvCheck.trigger_send_s - csvCheck.stimulus_start_s)) > 1e-12 || ...
        abs(csvCheck.post_stimulus_interval_s - ...
        (csvCheck.blank_interval_end_s - csvCheck.rest_start_s)) > 1e-12 || ...
        testLog.saveSequence ~= 1
    error('IntracranialEntrainment:SelfTestFailed', ...
        'CSV arithmetic or snapshot sequence verification failed.');
end

fullLog = testLog;
fullLog.saveSequence = 0;
fullLog.completedPresentations = 75;
fullLog.trials = repmat(testLog.trials, 75, 1);
fullLog.frameTiming = repmat(testLog.frameTiming, 75, 1);
for rowIndex = 1:75
    fullLog.trials(rowIndex).presentation_number = rowIndex;
    fullLog.trials(rowIndex).cumulative_trigger_commands_sent = ...
        2 * rowIndex;
    fullLog.frameTiming(rowIndex).presentation_number = rowIndex;
end
writeTimer = tic;
writeRunFiles(fullLog, fullCsvPath, fullMatPath);
fullWriteSeconds = toc(writeTimer);
fullLoaded = load(fullMatPath, 'logData');
fullRegeneratedTable = struct2table(fullLoaded.logData.trials);
writetable(fullRegeneratedTable, fullRegeneratedCsvPath, ...
    'FileType', 'text', 'Delimiter', ',', 'Encoding', 'UTF-8');
if ~strcmp(fileread(fullCsvPath), fileread(fullRegeneratedCsvPath))
    error('IntracranialEntrainment:SelfTestFailed', ...
        'Full 75-row CSV bytes do not match the MAT trial table.');
end
fprintf('SELFTEST_FULL_75_ROW_SNAPSHOT_SECONDS=%.3f\n', ...
    fullWriteSeconds);

fprintf(['SELFTEST PASSED: frequency schedule, empty and full schemas, ' ...
    'breaks at 25/50, atomic CSV/MAT writes, and byte-exact ' ...
    'reconciliation.\n']);
end

function breakPresentations = ...
        calculateScheduledSpacebarBreakPresentations( ...
        totalPresentations, enabled)
if ~isscalar(enabled) || (~islogical(enabled) && ...
        ~(isnumeric(enabled) && ismember(enabled, [0, 1])))
    error('IntracranialEntrainment:InvalidBreakSetting', ...
        'useTwoScheduledSpacebarBreaks must be true or false.');
end
if ~enabled
    breakPresentations = zeros(1, 0);
    return;
end
if ~isscalar(totalPresentations) || ~isfinite(totalPresentations) || ...
        totalPresentations < 3 || ...
        totalPresentations ~= floor(totalPresentations) || ...
        mod(totalPresentations, 3) ~= 0
    error('IntracranialEntrainment:InvalidBreakSchedule', ...
        ['The total number of presentations must be a positive multiple ' ...
        'of 3 when the two scheduled SPACE breaks are enabled.']);
end
oneThird = totalPresentations / 3;
breakPresentations = [oneThird, 2 * oneThird];
end

function transitionText = buildWelcomeTransitionText( ...
        useSpacebarBetweenPresentations, ...
        useTwoScheduledSpacebarBreaks, automaticBlankDurationSec)
if useSpacebarBetweenPresentations
    transitionText = [ ...
        'After each flickering presentation, press the SPACEBAR ' ...
        'to continue.'];
elseif useTwoScheduledSpacebarBreaks
    transitionText = [ ...
        'There will be two scheduled breaks. When prompted at each ' ...
        'break, press the SPACEBAR to continue.'];
else
    transitionText = sprintf([ ...
        'After each flickering presentation, the screen will remain ' ...
        'blank for %.1f seconds.'], automaticBlankDurationSec);
end
end

function validateSettings( ...
        frequenciesHz, trialsPerFrequency, stimulusDurationSec, ...
        automaticBlankDurationSec, minimumManualRestDurationSec, ...
        postSpaceBlankDurationSec, finalRestDurationSec, ...
        refreshHz, timingToleranceFrames)
if isempty(frequenciesHz) || any(~isfinite(frequenciesHz)) || ...
        any(frequenciesHz <= 0) || any(frequenciesHz >= refreshHz / 2)
    error('IntracranialEntrainment:InvalidFrequency', ...
        'Every flicker frequency must be greater than 0 and below 30 Hz.');
end

if ~isscalar(trialsPerFrequency) || trialsPerFrequency < 1 || ...
        trialsPerFrequency ~= floor(trialsPerFrequency)
    error('IntracranialEntrainment:InvalidTrialCount', ...
        'trialsPerFrequency must be a positive integer.');
end
durations = [stimulusDurationSec, automaticBlankDurationSec, ...
    minimumManualRestDurationSec, postSpaceBlankDurationSec, ...
    finalRestDurationSec];
if any(~isfinite(durations)) || any(durations <= 0)
    error('IntracranialEntrainment:InvalidDuration', ...
        'Every configured duration must be positive and finite.');
end
if ~isscalar(timingToleranceFrames) || ...
        timingToleranceFrames < 1 || ...
        timingToleranceFrames ~= floor(timingToleranceFrames)
    error('IntracranialEntrainment:InvalidTolerance', ...
        'timingToleranceFrames must be a positive integer.');
end
end

function removeSelfTestFolder(testFolder)
if isfolder(testFolder)
    rmdir(testFolder, 's');
end
end

function closeStaleArduinoConnections()
existingPorts = serialportfind;
for connectionIndex = numel(existingPorts):-1:1
    try
        if contains(lower(string(existingPorts(connectionIndex).Port)), ...
                "usbmodem")
            delete(existingPorts(connectionIndex));
        end
    catch
        % Ignore stale or already-invalid serial objects.
    end
end
end

function port = selectArduinoPort()
ports = string(serialportlist("available"));
usbPorts = ports(contains(lower(ports), "usbmodem"));
if isempty(usbPorts)
    error('IntracranialEntrainment:ArduinoNotFound', ...
        ['No usbmodem port is available. Unplug/replug the Leonardo, ' ...
        'and make sure Serial Monitor is closed.']);
end

cuPorts = usbPorts(contains(usbPorts, "/dev/cu."));
if ~isempty(cuPorts)
    port = cuPorts(1);
else
    port = usbPorts(1);
end
end

function assertRefreshRateAvailable( ...
        screenNumber, originalResolution, requestedHz)
availableModes = Screen('Resolutions', screenNumber);
sameSize = [availableModes.width] == originalResolution.width & ...
    [availableModes.height] == originalResolution.height;
availableHz = unique([availableModes(sameSize).hz]);
if ~any(abs(availableHz - requestedHz) < 0.1)
    error('IntracranialEntrainment:RefreshRateUnavailable', ...
        ['The display cannot use the required fixed %.0f Hz mode at ' ...
        '%dx%d. Available rates at this size: %s Hz.'], ...
        requestedHz, originalResolution.width, ...
        originalResolution.height, ...
        strjoin(string(availableHz), ', '));
end
end

function configureKeyboardQueue()
KbName('UnifyKeyNames');
allowedKeys = unique([KbName('space'), KbName('ESCAPE')]);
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

function [frameStates, estimatedFrequencyHz, risingEdgeCount] = ...
        buildFrameStates(requestedFrequencyHz, refreshHz, numberOfFrames)
% A phase accumulator preserves the requested average frequency at 60 Hz.
% This avoids silently presenting 23 Hz as 20 Hz, which happens when one
% integer frames-per-cycle value is rounded and reused for every cycle.
phase = mod(((0:(numberOfFrames - 1))' * ...
    requestedFrequencyHz / refreshHz), 1);
frameStates = phase < 0.5;
risingEdges = find(frameStates & [true; ~frameStates(1:end - 1)]);
risingEdgeCount = numel(risingEdges);
if risingEdgeCount >= 2
    elapsed = (risingEdges(end) - risingEdges(1)) / refreshHz;
    estimatedFrequencyHz = (risingEdgeCount - 1) / elapsed;
else
    estimatedFrequencyHz = NaN;
end
end

function transitionMask = buildTransitionMask(frameStates)
transitionMask = [true; ...
    frameStates(2:end) ~= frameStates(1:end - 1)];
end

function [onsetProxy, flipCallTime, flipReturnTime] = ...
        flipAtTarget(window, targetOnset, ifi, flipDontSync)
% Never pass a multi-second future target to Screen('Flip') on this backend.
% Wait until one frame before the target, queue the swap for the target VBL,
% then explicitly wait until the target before recording the proxy.
if targetOnset > 0
    waitUntilWithAbort(targetOnset - ifi);
    flipWhen = targetOnset - (0.5 * ifi);
else
    flipWhen = 0;
end

flipCallTime = GetSecs();
if flipDontSync == 1
    Screen('Flip', window, flipWhen, 0, 1);
    flipReturnTime = GetSecs();
    if targetOnset > 0
        WaitSecs('UntilTime', targetOnset);
    end
    onsetProxy = GetSecs();
else
    onsetProxy = Screen('Flip', window, flipWhen);
    flipReturnTime = GetSecs();
end
end

function diagnostics = maintainBlackDisplay( ...
        window, intervalStart, intervalEnd, keepaliveIntervalSec, ...
        ifi, flipDontSync)
% Re-present the unchanged black screen every 0.5 seconds. These are display
% swaps only: this function never sends an Arduino command. Keeping the gap
% between Screen flips below one second avoids the documented Apple-silicon
% backend stutter after long blank intervals.
candidateTargets = buildKeepaliveTargets( ...
    intervalStart, intervalEnd, keepaliveIntervalSec, ...
    GetSecs() + 2 * ifi);

onsetProxy = NaN(size(candidateTargets));
for targetIndex = 1:numel(candidateTargets)
    checkForAbort();
    Screen('FillRect', window, [0 0 0]);
    Screen('DrawingFinished', window);
    [onsetProxy(targetIndex), ~, ~] = flipAtTarget( ...
        window, candidateTargets(targetIndex), ifi, flipDontSync);
end

diagnostics = struct();
diagnostics.flipCount = numel(candidateTargets);
diagnostics.targetTimes = candidateTargets;
diagnostics.onsetProxyTimes = onsetProxy;
if isempty(candidateTargets)
    diagnostics.maxScheduleErrorSec = NaN;
else
    diagnostics.maxScheduleErrorSec = ...
        max(abs(onsetProxy - candidateTargets));
end
end

function candidateTargets = buildKeepaliveTargets( ...
        intervalStart, intervalEnd, keepaliveIntervalSec, ...
        earliestAllowedTarget)
candidateTargets = ( ...
    intervalStart + keepaliveIntervalSec): ...
    keepaliveIntervalSec: ...
    intervalEnd;
candidateTargets = candidateTargets(:);
candidateTargets = candidateTargets( ...
    candidateTargets < ...
    (intervalEnd - max(1e-9, 8 * eps(intervalEnd))) & ...
    candidateTargets > earliestAllowedTarget);
end

function [pressTime, diagnostics] = ...
        waitForSpacePressWithPromptKeepalive( ...
        window, promptOnset, keepaliveIntervalSec, ifi, flipDontSync)
KbQueueFlush();
targetTimes = zeros(0, 1);
onsetProxyTimes = zeros(0, 1);
lastPromptFlip = promptOnset;
while true
    [pressed, firstPress] = KbQueueCheck();
    if pressed
        if firstPress(KbName('ESCAPE')) > 0
            error('IntracranialEntrainment:UserAbort', ...
                'User pressed ESCAPE.');
        end
        if firstPress(KbName('space')) > 0
            pressTime = firstPress(KbName('space'));
            KbReleaseWait();
            KbQueueFlush();
            break;
        end
    end

    if GetSecs() >= ...
            (lastPromptFlip + keepaliveIntervalSec - 2 * ifi)
        DrawFormattedText( ...
            window, 'Press SPACEBAR to continue', ...
            'center', 'center');
        Screen('DrawingFinished', window);
        target = max( ...
            lastPromptFlip + keepaliveIntervalSec, ...
            GetSecs() + 2 * ifi);
        [onsetProxy, ~, ~] = flipAtTarget( ...
            window, target, ifi, flipDontSync);
        targetTimes(end + 1, 1) = target; %#ok<AGROW>
        onsetProxyTimes(end + 1, 1) = onsetProxy; %#ok<AGROW>
        lastPromptFlip = onsetProxy;
    else
        WaitSecs(0.005);
    end
end

diagnostics = struct();
diagnostics.flipCount = numel(targetTimes);
diagnostics.targetTimes = targetTimes;
diagnostics.onsetProxyTimes = onsetProxyTimes;
if isempty(targetTimes)
    diagnostics.maxScheduleErrorSec = NaN;
else
    diagnostics.maxScheduleErrorSec = ...
        max(abs(onsetProxyTimes - targetTimes));
end
end

function row = addBlankDiagnostics(row, diagnostics)
if ~isfinite(row.blank_keepalive_flip_count)
    row.blank_keepalive_flip_count = 0;
end
row.blank_keepalive_flip_count = ...
    row.blank_keepalive_flip_count + diagnostics.flipCount;

errors = [ ...
    row.blank_keepalive_max_schedule_error_s, ...
    diagnostics.maxScheduleErrorSec];
errors = errors(isfinite(errors));
if isempty(errors)
    row.blank_keepalive_max_schedule_error_s = NaN;
else
    row.blank_keepalive_max_schedule_error_s = max(errors);
end
end

function waitUntilWithAbort(targetTime)
while true
    checkForAbort();
    remaining = targetTime - GetSecs();
    if remaining <= 0
        return;
    end
    if remaining > 0.02
        WaitSecs(min(0.01, remaining / 2));
    else
        WaitSecs('UntilTime', targetTime);
    end
end
end

function pressTime = waitForSpacePress()
KbQueueFlush();
while true
    [pressed, firstPress] = KbQueueCheck();
    if pressed
        if firstPress(KbName('ESCAPE')) > 0
            error('IntracranialEntrainment:UserAbort', ...
                'User pressed ESCAPE.');
        end
        if firstPress(KbName('space')) > 0
            pressTime = firstPress(KbName('space'));
            KbReleaseWait();
            KbQueueFlush();
            return;
        end
    end
    WaitSecs(0.005);
end
end

function checkForAbort()
[pressed, firstPress] = KbQueueCheck();
if pressed && firstPress(KbName('ESCAPE')) > 0
    error('IntracranialEntrainment:UserAbort', ...
        'User pressed ESCAPE.');
end
end

function [row, blankOkay] = finalizeBlankInterval( ...
        row, nextStimulusStart, experimentStart, runStartedAt, ...
        ifi, timingToleranceFrames)
row.next_stimulus_start_s = nextStimulusStart - experimentStart;
row.next_stimulus_start_local = wallClockText( ...
    runStartedAt, row.next_stimulus_start_s);
row.blank_interval_end_s = row.next_stimulus_start_s;
row.blank_interval_end_local = row.next_stimulus_start_local;
row.post_stimulus_interval_s = ...
    row.blank_interval_end_s - row.rest_start_s;

if row.advance_action == "automatic_blank"
    row.blank_error_s = ...
        row.post_stimulus_interval_s - row.blank_target_s;
    blankOkay = abs(row.blank_error_s) <= ...
        (timingToleranceFrames * ifi);
    row.blank_timing_valid = double(blankOkay);
else
    % Manual mode is participant-paced, so its total blank duration is
    % descriptive rather than compared with a fixed-duration target.
    row.blank_error_s = NaN;
    blankOkay = true;
    row.blank_timing_valid = NaN;
end

row.timing_valid = double( ...
    row.stimulus_timing_valid == 1 && blankOkay);
if row.timing_valid == 1
    if row.advance_action == "automatic_blank"
        row.timing_status = "valid";
    else
        row.timing_status = "valid_manual_blank_not_fixed";
    end
    row.timing_issue = "";
else
    row.timing_status = "invalid_blank_timing";
    row.timing_issue = sprintf( ...
        'blank duration %.6f s; target %.6f s; error %.6f s', ...
        row.post_stimulus_interval_s, row.blank_target_s, ...
        row.blank_error_s);
end
end

function [row, blankOkay] = finalizeFinalRest( ...
        row, finalRestEnd, experimentStart, runStartedAt, ...
        ifi, timingToleranceFrames)
row.blank_interval_end_s = finalRestEnd - experimentStart;
row.blank_interval_end_local = wallClockText( ...
    runStartedAt, row.blank_interval_end_s);
row.post_stimulus_interval_s = ...
    row.blank_interval_end_s - row.rest_start_s;
row.blank_error_s = ...
    row.post_stimulus_interval_s - row.blank_target_s;
blankOkay = abs(row.blank_error_s) <= ...
    (timingToleranceFrames * ifi);
row.blank_timing_valid = double(blankOkay);
row.timing_valid = double( ...
    row.stimulus_timing_valid == 1 && blankOkay);
if row.timing_valid == 1
    row.timing_status = "valid";
    row.timing_issue = "";
else
    row.timing_status = "invalid_final_rest_timing";
    row.timing_issue = sprintf( ...
        'final rest %.6f s; target %.6f s; error %.6f s', ...
        row.post_stimulus_interval_s, row.blank_target_s, ...
        row.blank_error_s);
end
end

function enforceCompletedPresentationQuality( ...
        row, presentationNumber, requestedDurationSec, ...
        timingToleranceSec, abortOnTimingViolation, ...
        requireTriggerAcknowledgement)
if abortOnTimingViolation && row.stimulus_timing_valid ~= 1
    error('IntracranialEntrainment:TimingViolation', ...
        ['Presentation %d flicker lasted %.6f s; target %.6f +/- ' ...
        '%.6f s. %s'], ...
        presentationNumber, row.stimulus_duration_s, ...
        requestedDurationSec, timingToleranceSec, row.timing_issue);
end
if requireTriggerAcknowledgement && ...
        (row.trigger_acknowledged ~= 1 || ...
        row.end_trigger_acknowledged ~= 1)
    error('IntracranialEntrainment:TriggerAcknowledgementMissing', ...
        ['Presentation %d did not receive both Arduino acknowledgements. ' ...
        'Onset response="%s"; offset response="%s".'], ...
        presentationNumber, row.trigger_response, ...
        row.end_trigger_response);
end
end

function validateCompletedRun(logData)
if numel(logData.trials) ~= logData.expectedPresentations
    error('IntracranialEntrainment:IncompleteRun', ...
        'Expected %d presentations but recorded %d.', ...
        logData.expectedPresentations, numel(logData.trials));
end
if logData.startTriggerCount ~= logData.expectedPresentations || ...
        logData.endTriggerCount ~= logData.expectedPresentations || ...
        logData.totalTriggerCount ~= logData.expectedTriggerCommands
    error('IntracranialEntrainment:TriggerCountMismatch', ...
        ['Expected %d onset and %d offset commands; recorded %d onset ' ...
        'and %d offset commands.'], ...
        logData.expectedPresentations, logData.expectedPresentations, ...
        logData.startTriggerCount, logData.endTriggerCount);
end
for rowIndex = 1:numel(logData.trials)
    row = logData.trials(rowIndex);
    if row.stimulus_timing_valid ~= 1
        error('IntracranialEntrainment:InvalidCompletedRun', ...
            'Presentation %d has invalid stimulus timing.', rowIndex);
    end
    if row.advance_action ~= "spacebar" && ...
            row.blank_timing_valid ~= 1
        error('IntracranialEntrainment:InvalidCompletedRun', ...
            'Presentation %d has invalid or pending blank timing.', rowIndex);
    end
    if logData.requireTriggerAcknowledgement && ...
            (row.trigger_acknowledged ~= 1 || ...
            row.end_trigger_acknowledged ~= 1)
        error('IntracranialEntrainment:InvalidCompletedRun', ...
            'Presentation %d is missing a trigger acknowledgement.', ...
            rowIndex);
    end
end
end

function row = emptyTrialRow()
row = struct( ...
    'schema_version', NaN, ...
    'code_version', "", ...
    'run_id', "", ...
    'run_started_at_local', "", ...
    'run_status', "", ...
    'run_completed', false, ...
    'run_end_s', NaN, ...
    'run_ended_at_local', "", ...
    'run_error_identifier', "", ...
    'run_error_message', "", ...
    'snapshot_save_sequence', NaN, ...
    'snapshot_saved_at_local', "", ...
    'run_start_trigger_count', NaN, ...
    'run_end_trigger_count', NaN, ...
    'run_total_trigger_count', NaN, ...
    'run_expected_trigger_commands', NaN, ...
    'block_number', NaN, ...
    'trial_number', NaN, ...
    'presentation_number', NaN, ...
    'scheduled_break_enabled', NaN, ...
    'scheduled_break_after_presentation', NaN, ...
    'scheduled_break_number', NaN, ...
    'requires_spacebar_after_presentation', NaN, ...
    'advance_mode', "", ...
    'advance_action', "", ...
    'frequency_requested_hz', NaN, ...
    'frequency_frame_locked_hz', NaN, ...
    'frequency_error_hz', NaN, ...
    'frequency_generation_method', "", ...
    'frequency_estimate_source', "", ...
    'rising_edge_count', NaN, ...
    'screen_number', NaN, ...
    'display_refresh_hz', NaN, ...
    'inter_frame_interval_s', NaN, ...
    'flip_dont_sync', NaN, ...
    'flip_timestamp_source', "", ...
    'frames_per_cycle', NaN, ...
    'frames_on', NaN, ...
    'frames_presented', NaN, ...
    'screen_flip_count', NaN, ...
    'state_transition_count', NaN, ...
    'total_on_frames', NaN, ...
    'total_off_frames', NaN, ...
    'duty_cycle_fraction', NaN, ...
    'requested_stimulus_duration_s', NaN, ...
    'planned_stimulus_start_s', NaN, ...
    'stimulus_start_s', NaN, ...
    'stimulus_start_local', "", ...
    'stimulus_onset_error_s', NaN, ...
    'stimulus_start_flip_call_s', NaN, ...
    'stimulus_start_flip_return_s', NaN, ...
    'planned_stimulus_end_s', NaN, ...
    'stimulus_end_s', NaN, ...
    'stimulus_end_local', "", ...
    'stimulus_offset_error_s', NaN, ...
    'stimulus_end_flip_call_s', NaN, ...
    'stimulus_end_flip_return_s', NaN, ...
    'stimulus_duration_s', NaN, ...
    'trigger_command', "", ...
    'trigger_command_s', NaN, ...
    'trigger_send_s', NaN, ...
    'trigger_send_local', "", ...
    'trigger_delay_s', NaN, ...
    'trigger_response_s', NaN, ...
    'trigger_response', "", ...
    'trigger_response_timestamp_meaning', "", ...
    'trigger_acknowledged', NaN, ...
    'end_trigger_command', "", ...
    'end_trigger_command_s', NaN, ...
    'end_trigger_send_s', NaN, ...
    'end_trigger_send_local', "", ...
    'end_trigger_delay_s', NaN, ...
    'end_trigger_response_s', NaN, ...
    'end_trigger_response', "", ...
    'end_trigger_response_timestamp_meaning', "", ...
    'end_trigger_acknowledged', NaN, ...
    'trigger_commands_sent_this_presentation', NaN, ...
    'cumulative_trigger_commands_sent', NaN, ...
    'pre_stimulus_serial_drain_s', NaN, ...
    'pre_stimulus_serial_drain', "", ...
    'rest_start_s', NaN, ...
    'rest_start_local', "", ...
    'advance_prompt_s', NaN, ...
    'space_pressed_s', NaN, ...
    'blank_target_s', NaN, ...
    'next_stimulus_target_s', NaN, ...
    'next_stimulus_start_s', NaN, ...
    'next_stimulus_start_local', "", ...
    'blank_interval_end_s', NaN, ...
    'blank_interval_end_local', "", ...
    'post_stimulus_interval_s', NaN, ...
    'blank_error_s', NaN, ...
    'automatic_blank_target_s', NaN, ...
    'blank_keepalive_flip_count', NaN, ...
    'blank_keepalive_max_schedule_error_s', NaN, ...
    'max_frame_schedule_error_s', NaN, ...
    'median_frame_schedule_error_s', NaN, ...
    'max_frame_interval_error_s', NaN, ...
    'missed_flip_count', NaN, ...
    'max_missed_deadline_s', NaN, ...
    'max_transition_schedule_error_s', NaN, ...
    'median_transition_schedule_error_s', NaN, ...
    'max_transition_interval_error_s', NaN, ...
    'missed_transition_count', NaN, ...
    'stimulus_timing_valid', NaN, ...
    'blank_timing_valid', NaN, ...
    'timing_valid', NaN, ...
    'timing_validation_basis', "", ...
    'timing_status', "", ...
    'timing_issue', "");
end

function frameRecord = emptyFrameTiming()
frameRecord = struct( ...
    'presentation_number', NaN, ...
    'frequency_requested_hz', NaN, ...
    'target_s', zeros(0, 1), ...
    'onset_proxy_s', zeros(0, 1), ...
    'flip_call_s', zeros(0, 1), ...
    'flip_return_s', zeros(0, 1), ...
    'schedule_error_s', zeros(0, 1), ...
    'circle_on', false(0, 1), ...
    'flip_issued', false(0, 1));
end

function logData = writeRunFiles(logData, csvPath, matPath)
logData.saveSequence = logData.saveSequence + 1;
logData.lastSavedAtLocal = localTimestampText();
logData.completedPresentations = numel(logData.trials);

for rowIndex = 1:numel(logData.trials)
    logData.trials(rowIndex).run_status = string(logData.runStatus);
    logData.trials(rowIndex).run_completed = logData.runCompleted;
    logData.trials(rowIndex).run_end_s = logData.experimentEndSec;
    logData.trials(rowIndex).run_ended_at_local = ...
        string(logData.runEndedAtLocal);
    logData.trials(rowIndex).run_error_identifier = ...
        string(logData.runErrorIdentifier);
    logData.trials(rowIndex).run_error_message = ...
        string(logData.runErrorMessage);
    logData.trials(rowIndex).snapshot_save_sequence = ...
        logData.saveSequence;
    logData.trials(rowIndex).snapshot_saved_at_local = ...
        string(logData.lastSavedAtLocal);
    if isfield(logData, 'startTriggerCount')
        logData.trials(rowIndex).run_start_trigger_count = ...
            logData.startTriggerCount;
    end
    if isfield(logData, 'endTriggerCount')
        logData.trials(rowIndex).run_end_trigger_count = ...
            logData.endTriggerCount;
    end
    if isfield(logData, 'totalTriggerCount')
        logData.trials(rowIndex).run_total_trigger_count = ...
            logData.totalTriggerCount;
    end
    if isfield(logData, 'expectedTriggerCommands')
        logData.trials(rowIndex).run_expected_trigger_commands = ...
            logData.expectedTriggerCommands;
    end
end

validateLogData(logData);
trialTable = struct2table(logData.trials);

outputFolder = fileparts(csvPath);
temporaryCsvPath = [tempname(outputFolder) '.csv.tmp'];
temporaryMatPath = [tempname(outputFolder) '.mat.tmp'];
temporaryCleanupGuard = onCleanup(@() deleteTemporaryFiles( ...
    temporaryCsvPath, temporaryMatPath));

writetable(trialTable, temporaryCsvPath, ...
    'FileType', 'text', 'Delimiter', ',', 'Encoding', 'UTF-8');
save(temporaryMatPath, 'logData', '-v7');
verifyTemporarySnapshot( ...
    temporaryCsvPath, temporaryMatPath, trialTable, logData);

[csvMoved, csvMessage] = movefile( ...
    temporaryCsvPath, csvPath, 'f');
if ~csvMoved
    error('IntracranialEntrainment:CsvCommitFailed', ...
        'Could not atomically replace the CSV snapshot: %s', csvMessage);
end
[matMoved, matMessage] = movefile( ...
    temporaryMatPath, matPath, 'f');
if ~matMoved
    error('IntracranialEntrainment:MatCommitFailed', ...
        ['CSV snapshot %d was committed, but the matching MAT replace ' ...
        'failed: %s'], logData.saveSequence, matMessage);
end
end

function validateLogData(logData)
if numel(logData.trials) ~= numel(logData.frameTiming)
    error('IntracranialEntrainment:LogValidationFailed', ...
        'Trial rows and frame-timing records have different counts.');
end
if logData.completedPresentations ~= numel(logData.trials)
    error('IntracranialEntrainment:LogValidationFailed', ...
        'completedPresentations does not match the number of trial rows.');
end
if isfield(logData, 'startTriggerCount') && ...
        isfield(logData, 'endTriggerCount') && ...
        isfield(logData, 'totalTriggerCount') && ...
        logData.totalTriggerCount ~= ...
        (logData.startTriggerCount + logData.endTriggerCount)
    error('IntracranialEntrainment:LogValidationFailed', ...
        'Run-level trigger counters do not add up.');
end

arithmeticTolerance = 1e-6;
for rowIndex = 1:numel(logData.trials)
    row = logData.trials(rowIndex);
    frameRecord = logData.frameTiming(rowIndex);

    if row.presentation_number ~= rowIndex || ...
            frameRecord.presentation_number ~= rowIndex
        error('IntracranialEntrainment:LogValidationFailed', ...
            'Presentation numbering is not sequential at row %d.', ...
            rowIndex);
    end
    if row.run_id ~= string(logData.runId)
        error('IntracranialEntrainment:LogValidationFailed', ...
            'Run ID mismatch at row %d.', rowIndex);
    end
    requiredFinite = [ ...
        row.frequency_requested_hz, row.display_refresh_hz, ...
        row.requested_stimulus_duration_s, ...
        row.planned_stimulus_start_s, row.stimulus_start_s, ...
        row.planned_stimulus_end_s, row.stimulus_end_s, ...
        row.stimulus_duration_s, row.trigger_command_s, ...
        row.trigger_send_s, row.end_trigger_command_s, ...
        row.end_trigger_send_s, row.rest_start_s];
    if any(~isfinite(requiredFinite))
        error('IntracranialEntrainment:LogValidationFailed', ...
            'Required timing data are missing at row %d.', rowIndex);
    end
    if abs(row.stimulus_duration_s - ...
            (row.stimulus_end_s - row.stimulus_start_s)) > ...
            arithmeticTolerance
        error('IntracranialEntrainment:LogValidationFailed', ...
            'Stimulus duration equation failed at row %d.', rowIndex);
    end
    if abs(row.rest_start_s - row.stimulus_end_s) > ...
            arithmeticTolerance
        error('IntracranialEntrainment:LogValidationFailed', ...
            'Stimulus end and rest start differ at row %d.', rowIndex);
    end
    if row.trigger_command_s > row.trigger_send_s + ...
            arithmeticTolerance || ...
            row.end_trigger_command_s > row.end_trigger_send_s + ...
            arithmeticTolerance
        error('IntracranialEntrainment:LogValidationFailed', ...
            'Trigger command/send ordering failed at row %d.', rowIndex);
    end
    if abs(row.trigger_delay_s - ...
            (row.trigger_send_s - row.stimulus_start_s)) > ...
            arithmeticTolerance || ...
            abs(row.end_trigger_delay_s - ...
            (row.end_trigger_send_s - row.stimulus_end_s)) > ...
            arithmeticTolerance
        error('IntracranialEntrainment:LogValidationFailed', ...
            'Trigger delay equation failed at row %d.', rowIndex);
    end
    if row.trigger_commands_sent_this_presentation ~= 2 || ...
            row.cumulative_trigger_commands_sent ~= (2 * rowIndex)
        error('IntracranialEntrainment:LogValidationFailed', ...
            'Per-presentation trigger counts failed at row %d.', ...
            rowIndex);
    end
    if isfinite(row.blank_interval_end_s)
        if abs(row.post_stimulus_interval_s - ...
                (row.blank_interval_end_s - row.rest_start_s)) > ...
                arithmeticTolerance
            error('IntracranialEntrainment:LogValidationFailed', ...
                'Blank duration equation failed at row %d.', rowIndex);
        end
    end
    if isfinite(row.next_stimulus_start_s) && ...
            abs(row.next_stimulus_start_s - ...
            row.blank_interval_end_s) > arithmeticTolerance
        error('IntracranialEntrainment:LogValidationFailed', ...
            'Next-onset/blank-end mismatch at row %d.', rowIndex);
    end
    if numel(frameRecord.target_s) ~= row.frames_presented || ...
            numel(frameRecord.onset_proxy_s) ~= row.frames_presented || ...
            numel(frameRecord.circle_on) ~= row.frames_presented || ...
            numel(frameRecord.flip_issued) ~= row.frames_presented || ...
            sum(frameRecord.flip_issued) ~= row.screen_flip_count
        error('IntracranialEntrainment:LogValidationFailed', ...
            'Frame diagnostics have the wrong length at row %d.', ...
            rowIndex);
    end
end
end

function verifyTemporarySnapshot( ...
        csvPath, matPath, expectedTable, expectedLogData)
csvCheck = readtable(csvPath, ...
    'FileType', 'text', 'TextType', 'string', ...
    'VariableNamingRule', 'preserve', 'Encoding', 'UTF-8');
if height(csvCheck) ~= height(expectedTable) || ...
        width(csvCheck) ~= width(expectedTable) || ...
        ~isequal(string(csvCheck.Properties.VariableNames), ...
        string(expectedTable.Properties.VariableNames))
    error('IntracranialEntrainment:CsvVerificationFailed', ...
        'The temporary CSV failed its row/column/schema verification.');
end

matCheck = load(matPath, '-mat', 'logData');
if ~isfield(matCheck, 'logData') || ...
        matCheck.logData.saveSequence ~= expectedLogData.saveSequence || ...
        numel(matCheck.logData.trials) ~= ...
        numel(expectedLogData.trials)
    error('IntracranialEntrainment:MatVerificationFailed', ...
        'The temporary MAT failed its snapshot verification.');
end
end

function timestampText = wallClockText(runStartedAt, relativeSeconds)
if ~isfinite(relativeSeconds)
    timestampText = "";
    return;
end
timestamp = runStartedAt + seconds(relativeSeconds);
timestamp.Format = 'yyyy-MM-dd''T''HH:mm:ss.SSSXXX';
timestampText = string(timestamp);
end

function value = localDateTimeNow()
value = datetime('now', ...
    'TimeZone', 'local', ...
    'Format', 'yyyy-MM-dd''T''HH:mm:ss.SSSXXX');
end

function timestampText = localTimestampText()
timestampText = string(localDateTimeNow());
end

function [response, responseTime] = drainSerialInput(s)
response = "";
responseTime = NaN;
if isempty(s) || ~isvalid(s) || s.NumBytesAvailable <= 0
    return;
end
numberOfBytes = s.NumBytesAvailable;
rawBytes = read(s, numberOfBytes, "uint8");
responseTime = GetSecs();
response = strtrim(string(native2unicode(rawBytes, 'UTF-8')));
end

function [response, responseTime] = waitForSerialInput(s, timeoutSec)
response = "";
responseTime = NaN;
deadline = GetSecs() + timeoutSec;
while GetSecs() < deadline
    checkForAbort();
    if s.NumBytesAvailable > 0
        [response, responseTime] = drainSerialInput(s);
        return;
    end
    WaitSecs(0.002);
end
end

function acknowledged = responseContainsExpected(response, expected)
acknowledged = strlength(response) > 0 && ...
    contains(response, expected);
end

function deleteTemporaryFiles(csvPath, matPath)
if isfile(csvPath)
    delete(csvPath);
end
if isfile(matPath)
    delete(matPath);
end
end

function cleanupDisplay(window, screenNumber, originalResolution)
cleanupScreen(window);
restoreResolution(screenNumber, originalResolution);
end

function cleanupScreen(window)
try
    Priority(0);
catch
end
try
    if ~isempty(window)
        Screen('CloseAll');
    end
catch
end
try
    ShowCursor();
catch
end
end

function restoreResolution(screenNumber, originalResolution)
try
    if ~isempty(originalResolution)
        Screen('Resolution', screenNumber, ...
            originalResolution.width, originalResolution.height, ...
            originalResolution.hz, originalResolution.pixelSize);
    end
catch
end
end

function cleanupKeyboard()
try
    KbQueueStop();
catch
end
try
    KbQueueRelease();
catch
end
try
    RestrictKeysForKbCheck([]);
catch
end
try
    ListenChar(0);
catch
end
end

function cleanupSerial(s)
try
    if ~isempty(s) && isvalid(s)
        delete(s);
    end
catch
end
end
