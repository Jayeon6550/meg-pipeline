function button_lr_write_outputs(paths, runStatus, state)
%BUTTON_LR_WRITE_OUTPUTS Write every BIDS output for the run.
%
% meg/ events.tsv+json (one row per pulse), beh/ beh.tsv+json (one row per
% trial), sourcedata/ full press log TSV, snapshot .mat.  RUNSTATUS is
% 'initialized', 'running', 'completed', 'aborted' or 'crashed'.

cfg = state.cfg;
[columns, order, sidecar] = button_lr_build_events(state.schedule, ...
    state.presses, state.runInfo, state.params, state.cueInfo, cfg, ...
    state.triggerMap);
sidecar.RunStatus = runStatus;
if isfield(state.displayInfo, 'measured_fps')
    sidecar.MeasuredRefreshRateHz = state.displayInfo.measured_fps;
end
sidecar.TaskParameters = state.params;
button_lr_write_tsv(paths.events, columns, order);
button_lr_write_json(paths.eventsJson, sidecar);

behOrder = {'presentation_index', 'trial_type', 'cue_hand', ...
    'trigger_channel', 'stim_file', 'status', 'presented', ...
    'trigger_expected', 'trigger_emitted', 'soa_seconds', ...
    'planned_onset_from_run_start', 'actual_onset_from_run_start', ...
    'onset_error_ms', 'actual_cue_duration', 'cue_timing_ok', ...
    'actual_trigger_pulse_duration', 'trigger_pulse_timing_ok', ...
    'response_hand', 'response_button', 'response_time', 'correct', ...
    'n_presses_in_window', 'response_press_index', 'cue_onset_vbl', ...
    'cue_onset_marker', 'marker_minus_vbl', 'cue_offset_vbl'};
button_lr_write_tsv(paths.beh, state.schedule, behOrder);
button_lr_write_json(paths.behJson, behSidecar(state, runStatus));

pressOrder = {'press_index', 'press_time', 'press_from_run_start', 'hand', ...
    'button', 'din_bit', 'presentation_index', 'response_type', 'correct', ...
    'response_time', 'trigger_channel', 'trigger_drawn', 'trigger_emitted', ...
    'trigger_vbl', 'trigger_marker', 'trigger_delay', 'trigger_pulse_duration'};
button_lr_write_tsv(paths.pressLog, state.presses, pressOrder);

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
    'Cued left/right button press. A small low-contrast arrow (%.1f deg, ' ...
    'contrast %.2f) appears at fixation for %.2f s; the participant presses ' ...
    'a button with the indicated hand (left box = left hand, right box = ' ...
    'right hand). Response window %.2f s from cue onset; cue onsets every ' ...
    '%.2f-%.2f s (uniform jitter); balanced constrained-random order.'], ...
    p.cueSizeDeg, p.cueContrast, p.cueSeconds, p.responseWindowSeconds, ...
    p.soaMinSeconds, p.soaMaxSeconds);
md.Instructions = ['Keep your eyes on the red dot. When an arrow appears, ' ...
    'press a button with the hand it points to, as quickly as you can.'];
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
md.Cue = state.cueInfo;
md.Display = state.displayInfo;
md.Hardware = state.hardwareInfo;
md.RunInfo = state.runInfo;
md.Summary = summary(state.schedule);

desc = @(t) struct('Description', t);
descU = @(t) struct('Description', t, 'Units', 's');
md.presentation_index = desc('Trial number.');
md.trial_type = desc('cue_left or cue_right.');
md.cue_hand = desc('Hand the arrow points to.');
md.trigger_channel = desc('KIT channel of the cue trigger.');
md.stim_file = desc('Cue image relative to the dataset stimuli/ directory.');
md.status = desc('pending, running, or completed.');
md.presented = desc('1 if the cue was shown.');
md.trigger_expected = desc('1 if this preset drives DataPixx triggers.');
md.trigger_emitted = desc('1 if pixel mode was active at the cue flip.');
md.soa_seconds = descU('Planned interval to the next cue (to run_end for the last).');
md.planned_onset_from_run_start = descU('Planned cue onset relative to the run-start frame.');
md.actual_onset_from_run_start = descU('Cue onset frame (VBL) relative to the run-start frame.');
md.onset_error_ms = struct('Description', 'Cue onset frame minus planned frame.', 'Units', 'ms');
md.actual_cue_duration = descU('First arrow frame to first frame without the arrow.');
md.cue_timing_ok = desc('Cue duration within one frame of the plan.');
md.actual_trigger_pulse_duration = descU('Cue trigger frame to the clearing frame.');
md.trigger_pulse_timing_ok = desc('Cue pulse within half a refresh of one frame.');
md.response_hand = desc('Hand of the first press in the window (n/a: no response).');
md.response_button = desc('Box and colour of that press.');
md.response_time = descU('First press minus cue onset (response clock).');
md.correct = desc('1 correct hand, 0 wrong hand, n/a no response.');
md.n_presses_in_window = desc('All presses within the response window.');
md.response_press_index = desc('Row of the first response in the press log.');
md.cue_onset_vbl = descU('Cue onset frame VBL (GetSecs clock).');
md.cue_onset_marker = descU('Cue onset frame on the DataPixx clock (production).');
md.marker_minus_vbl = descU(['DataPixx marker minus VBL for the cue frame; ' ...
    'constant across a run when markers and flips are aligned.']);
md.cue_offset_vbl = descU('First frame without the arrow (GetSecs clock).');
end

function s = summary(schedule)
done = schedule.presented(:);
responded = isfinite(schedule.correct(:)) & done;
s = struct();
s.n_cues_presented = sum(done);
s.n_responses = sum(responded);
s.n_correct = sum(schedule.correct(responded) == 1);
s.n_wrong_hand = sum(schedule.correct(responded) == 0);
s.n_missed = sum(done & ~responded);
rt = schedule.response_time(responded & schedule.correct(:) == 1);
if isempty(rt)
    s.median_rt_correct = NaN;
else
    s.median_rt_correct = median(rt);
end
end
