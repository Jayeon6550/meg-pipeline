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
    'onset_error_ms', 'actual_stimulus_duration', 'actual_isi_duration', ...
    'actual_trigger_pulse_duration', 'offset_trigger_emitted', ...
    'offset_trigger_from_run_start', 'actual_offset_trigger_pulse_duration', ...
    'offset_error_ms', 'stimulus_timing_ok', 'isi_timing_ok', ...
    'trigger_pulse_timing_ok', 'offset_trigger_pulse_timing_ok', ...
    'n_flips', 'n_missed_flips', 'planned_onset_vbl', 'actual_onset_vbl', ...
    'full_contrast_vbl', 'trigger_off_vbl', 'offset_ramp_start_vbl', ...
    'offset_trigger_vbl', 'offset_trigger_off_vbl', 'actual_offset_vbl'};
t0 = NaN;
if isfield(state.runInfo, 'run_start_vbl')
    t0 = state.runInfo.run_start_vbl;
end
schedule.offset_trigger_from_run_start = schedule.offset_trigger_vbl - t0;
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
md.TaskDescription = sprintf([ ...
    'Passive viewing of a %d x %d checkerboard square (%.1f deg, ' ...
    'Michelson contrast %.2f) on a mean-luminance grey background. ' ...
    'Two polarity-flipped images (pattern_a, pattern_b) are shown in a ' ...
    'balanced constrained-random order for %.3f s each, separated by ' ...
    '%.3f s of grey, with a %.3f s raised-cosine contrast ramp at onset ' ...
    'and offset. Designed for a participant with epilepsy: low contrast, ' ...
    'small central field, constant mean luminance, <= %.1f onset/s.'], ...
    p.checksPerSide, p.checksPerSide, p.squareSizeDeg, p.contrast, ...
    p.stimulusSeconds, p.isiSeconds, p.rampSeconds, ...
    1 / cfg.safety.minSoaSeconds);
md.Instructions = ['Keep your eyes on the red dot in the centre. ' ...
    'No response is needed.'];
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
    'RunStartChannel', state.triggerMap.runStart.channel, ...
    'RunStartRGB', state.triggerMap.runStart.rgb);
md.RunInfo = state.runInfo;

desc = @(t) struct('Description', t);
descU = @(t) struct('Description', t, 'Units', 's');
md.presentation_index = desc('One-based position in the planned sequence.');
md.trial_type = desc('pattern_a or pattern_b (see events.json Levels).');
md.trigger_channel = desc('KIT trigger channel for this pattern.');
md.trigger_rgb_r = desc('Red value of the trigger pixel at onset.');
md.trigger_rgb_g = desc('Green value of the trigger pixel at onset.');
md.trigger_rgb_b = desc('Blue value of the trigger pixel at onset.');
md.stim_file = desc('Image path relative to the dataset stimuli/ directory.');
md.status = desc('pending, running, or completed.');
md.presented = desc('1 if the pattern onset frame was flipped.');
md.trigger_expected = desc('1 if this preset drives DataPixx triggers.');
md.trigger_emitted = desc('1 if pixel mode was active at the onset flip.');
md.planned_onset_from_run_start = descU('Planned onset relative to the run-start trigger frame.');
md.actual_onset_from_run_start = descU('Measured onset (VBL) relative to the run-start trigger frame.');
md.onset_error_ms = struct('Description', 'Measured minus planned onset.', 'Units', 'ms');
md.actual_stimulus_duration = descU('First pattern frame to first grey frame.');
md.actual_isi_duration = descU('First grey frame to the next pattern onset (to run end for the last trial).');
md.actual_trigger_pulse_duration = descU('Onset frame to trigger-off frame (nominally one refresh).');
md.offset_trigger_emitted = desc('1 if pixel mode was active at the offset-trigger flip (KIT 226).');
md.offset_trigger_from_run_start = descU('Offset-trigger frame (VBL) relative to the run-start trigger frame.');
md.actual_offset_trigger_pulse_duration = descU('Offset-trigger frame to its clearing frame (nominally one refresh).');
md.offset_trigger_pulse_timing_ok = desc('Offset trigger pulse within half a refresh of nominal.');
md.offset_trigger_vbl = descU('VBL timestamp of the frame carrying the offset trigger.');
md.offset_trigger_off_vbl = descU('VBL timestamp of the frame that cleared the offset trigger.');
md.offset_error_ms = struct('Description', 'Measured minus planned first grey frame.', 'Units', 'ms');
md.stimulus_timing_ok = desc('Stimulus duration within the frame tolerance.');
md.isi_timing_ok = desc('ISI within the frame tolerance.');
md.trigger_pulse_timing_ok = desc('Onset trigger pulse within half a refresh of nominal.');
md.n_flips = desc('Number of Screen flips for this presentation.');
md.n_missed_flips = desc('Flips Psychtoolbox reported as missed deadlines.');
md.planned_onset_vbl = descU('Planned onset, absolute GetSecs clock.');
md.actual_onset_vbl = descU('Onset VBL timestamp, absolute GetSecs clock.');
md.full_contrast_vbl = descU('First full-contrast frame VBL timestamp.');
md.trigger_off_vbl = descU('VBL timestamp of the frame that cleared the trigger.');
md.offset_ramp_start_vbl = descU('VBL timestamp of the first offset-ramp frame (n/a without ramp).');
md.actual_offset_vbl = descU('VBL timestamp of the first grey frame after the pattern.');
end
