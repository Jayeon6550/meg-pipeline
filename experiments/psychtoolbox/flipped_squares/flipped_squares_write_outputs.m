function flipped_squares_write_outputs(paths, runStatus, state)
%FLIPPED_SQUARES_WRITE_OUTPUTS Write every BIDS output for the run.
%
%   flipped_squares_write_outputs(paths, runStatus, state)
%
% RUNSTATUS is 'initialized', 'running' (autosave), 'completed', 'aborted'
% or 'crashed'.  All saves overwrite the same run files, so the files on
% disk always describe the latest known state; RunStatus in the JSON
% sidecars says which one.  STATE holds cfg, params, derived, runInfo,
% displayInfo, hardwareInfo, triggerMap, imageInfo, schedule,
% rngStateBeforeSchedule, rngStateAfterSchedule, currentTrial, errorReport.

cfg = state.cfg;
schedule = state.schedule;
triggerMap = state.triggerMap;

% ---- meg/ events.tsv + events.json -----------------------------------
[columns, order, sidecar] = flipped_squares_build_events(schedule, ...
    state.runInfo, state.params, state.imageInfo, cfg, triggerMap);
sidecar.RunStatus = runStatus;
if isfield(state.displayInfo, 'measured_fps')
    sidecar.MeasuredRefreshRateHz = state.displayInfo.measured_fps;
end
sidecar.TaskParameters = state.params;
flipped_squares_write_tsv(paths.events, columns, order);
flipped_squares_write_json(paths.eventsJson, sidecar);

% ---- beh/ beh.tsv + beh.json (one row per planned presentation) -------
behOrder = {'presentation_index', 'trial_type', 'trigger_channel', ...
    'trigger_rgb_r', 'trigger_rgb_g', 'trigger_rgb_b', 'stim_file', ...
    'status', 'presented', 'trigger_expected', 'trigger_emitted', ...
    'planned_onset_from_run_start', 'actual_onset_from_run_start', ...
    'onset_error_ms', 'actual_interval', 'actual_trigger_pulse_duration', ...
    'interval_timing_ok', 'trigger_pulse_timing_ok', 'n_missed_flips', ...
    'planned_onset_vbl', 'actual_onset_vbl', 'trigger_off_vbl'};
flipped_squares_write_tsv(paths.beh, schedule, behOrder);
flipped_squares_write_json(paths.behJson, behSidecar(state, runStatus));

% ---- sourcedata/ full MATLAB snapshot ---------------------------------
snapshot = state;
snapshot.run_status = runStatus;
snapshot.saved_at = datestr(now, 'yyyy-mm-ddTHH:MM:SS.FFF');
snapshot.paths = paths;
save(paths.snapshot, 'snapshot', '-v7');
end

function md = behSidecar(state, runStatus)
cfg = state.cfg;
p = state.params;
md = struct();
md.TaskName = cfg.taskName;
if p.fullScreen == 1
    patternDescription = sprintf(['a full-screen checkerboard (%.2f deg ' ...
        'checks, centred on the fixation dot)'], p.checkSizeDeg);
else
    patternDescription = sprintf('a %d x %d checkerboard square (%.1f deg)', ...
        p.checksPerSide, p.checksPerSide, p.squareSizeDeg);
end
if p.epilepsySafe == 1
    profileDescription = ['Epilepsy-safe profile: low contrast, small ' ...
        'central field, constant mean luminance, <= 2 luminance changes ' ...
        'per second per check.'];
else
    profileDescription = ['Participant without epilepsy (confirmed by the ' ...
        'operator); constant mean luminance.'];
end
md.TaskDescription = sprintf([ ...
    'Passive viewing of %s, Michelson contrast %.2f, on a mean-luminance ' ...
    'grey background. After a %.1f s grey baseline the pattern fades in ' ...
    'over %.2f s (raised cosine), then reverses polarity abruptly ' ...
    '(pattern A <-> B) at %.2f reversals/s for %d reversals, fades out ' ...
    'over %.2f s, and is followed by %.1f s of grey. %s'], ...
    patternDescription, p.contrast, cfg.preRunBaselineSeconds, ...
    p.rampSeconds, p.reversalRateHz, p.nReversals, p.rampSeconds, ...
    cfg.postRunBaselineSeconds, profileDescription);
md.Instructions = ['Keep your eyes on the red dot in the centre. A ' ...
    'checkerboard will appear and keep flipping. No response is needed.'];
md.ParticipantProfile = profileDescription;
md.RunStatus = runStatus;
md.CodeVersion = cfg.codeVersion;
md.Mode = cfg.mode;
md.Subject = state.runInfo.subject;
md.Session = state.runInfo.session;
md.Run = state.runInfo.run;
md.RunStartedAt = state.runInfo.created_at;
md.CurrentTrial = state.currentTrial;
md.ErrorReport = state.errorReport;
md.Parameters = p;
md.PlannedTiming = state.derived;
md.SafetyLimits = cfg.safety;
md.Stimulus = state.imageInfo;
md.Display = state.displayInfo;
md.Hardware = state.hardwareInfo;
md.TriggerMap = struct('Mode', state.triggerMap.mode, ...
    'Conditions', {state.triggerMap.conditions}, ...
    'Channels', state.triggerMap.channels, ...
    'RGB', state.triggerMap.rgb, ...
    'FadeInChannel', state.triggerMap.fadeIn.channel, ...
    'FadeOutChannel', state.triggerMap.fadeOut.channel, ...
    'RunStartChannel', state.triggerMap.runStart.channel, ...
    'RunEndChannel', state.triggerMap.runEnd.channel);
md.RunInfo = state.runInfo;

desc = @(t) struct('Description', t);
descU = @(t) struct('Description', t, 'Units', 's');
md.presentation_index = desc('One-based reversal number.');
md.trial_type = desc('reversal_to_a or reversal_to_b (see events.json Levels).');
md.trigger_channel = desc('KIT trigger channel of this reversal.');
md.trigger_rgb_r = desc('Red value of the trigger pixel on the reversal frame.');
md.trigger_rgb_g = desc('Green value of the trigger pixel on the reversal frame.');
md.trigger_rgb_b = desc('Blue value of the trigger pixel on the reversal frame.');
md.stim_file = desc('Image shown after this reversal, relative to the dataset stimuli/ directory.');
md.status = desc('pending, running, or completed.');
md.presented = desc('1 if the reversal frame was flipped.');
md.trigger_expected = desc('1 if this preset drives DataPixx triggers.');
md.trigger_emitted = desc('1 if pixel mode was active at the reversal flip.');
md.planned_onset_from_run_start = descU('Planned reversal time relative to the run-start trigger frame.');
md.actual_onset_from_run_start = descU('Measured reversal (VBL) relative to the run-start trigger frame.');
md.onset_error_ms = struct('Description', 'Measured minus planned reversal time.', 'Units', 'ms');
md.actual_interval = descU('This reversal to the next one (to the fade-out start for the last reversal).');
md.actual_trigger_pulse_duration = descU('Reversal frame to trigger-off frame (nominally one refresh).');
md.interval_timing_ok = desc('Reversal interval within the frame tolerance of the configured period.');
md.trigger_pulse_timing_ok = desc('Trigger pulse within half a refresh of nominal.');
md.n_missed_flips = desc('Flips (reversal + trigger-off) Psychtoolbox reported as missed deadlines.');
md.planned_onset_vbl = descU('Planned reversal, absolute GetSecs clock.');
md.actual_onset_vbl = descU('Reversal VBL timestamp, absolute GetSecs clock.');
md.trigger_off_vbl = descU('VBL timestamp of the frame that cleared the trigger.');
end
