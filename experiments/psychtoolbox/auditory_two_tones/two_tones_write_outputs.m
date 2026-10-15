function two_tones_write_outputs(paths, runStatus, state)
%TWO_TONES_WRITE_OUTPUTS Write every BIDS output for the run.
%
% RUNSTATUS: 'initialized', 'running' (autosave), 'completed', 'aborted'
% or 'crashed'.  All saves overwrite the same files.

cfg = state.cfg;
schedule = state.schedule;

[columns, order, sidecar] = two_tones_build_events(schedule, ...
    state.runInfo, state.params, state.soundInfo, cfg, state.triggerMap);
sidecar.RunStatus = runStatus;
if isfield(state.displayInfo, 'measured_fps')
    sidecar.MeasuredRefreshRateHz = state.displayInfo.measured_fps;
end
sidecar.TaskParameters = state.params;
two_tones_write_tsv(paths.events, columns, order);
two_tones_write_json(paths.eventsJson, sidecar);

t0 = NaN;
if isfield(state.runInfo, 'run_start_vbl')
    t0 = state.runInfo.run_start_vbl;
end
schedule.offset_trigger_from_run_start = schedule.offset_trigger_vbl - t0;
behOrder = {'presentation_index', 'trial_type', 'frequency_hz', ...
    'trigger_channel', 'stim_file', 'status', 'presented', ...
    'trigger_expected', 'trigger_emitted', 'soa_seconds', ...
    'planned_onset_from_run_start', 'actual_onset_from_run_start', ...
    'onset_error_ms', 'actual_soa', 'soa_timing_ok', ...
    'actual_trigger_pulse_duration', 'trigger_pulse_timing_ok', ...
    'audio_start_minus_trigger_ms', 'audio_sync_ok', 'audio_xruns', ...
    'onset_trigger_delay', 'offset_trigger_emitted', ...
    'offset_trigger_from_run_start', 'offset_trigger_delay', 'actual_offset_trigger_pulse_duration', ...
    'offset_trigger_pulse_timing_ok', 'n_missed_flips', ...
    'planned_onset_vbl', 'actual_onset_vbl', 'trigger_off_vbl', ...
    'audio_scheduled_start', 'audio_start_time', 'audio_est_stop_time', ...
    'offset_trigger_vbl', 'offset_trigger_off_vbl'};
two_tones_write_tsv(paths.beh, schedule, behOrder);
two_tones_write_json(paths.behJson, behSidecar(state, runStatus));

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
    'Passive listening to two pure tones (%g Hz and %g Hz, %.3f s, ' ...
    '%.3f s raised-cosine ramps, %g dBFS peak) in a balanced ' ...
    'constrained-random order with onset-to-onset intervals spread ' ...
    'uniformly from %.2f to %.2f s, through insert earphones, while ' ...
    'fixating a static red dot on a grey screen.'], p.lowFreqHz, ...
    p.highFreqHz, p.toneSeconds, p.rampSeconds, p.levelDbfs, ...
    p.soaMinSeconds, p.soaMaxSeconds);
md.Instructions = ['Keep your eyes on the red dot and listen. ' ...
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
md.Sound = state.soundInfo;
md.Audio = state.audioInfo;
md.Display = state.displayInfo;
md.Hardware = state.hardwareInfo;
md.RunInfo = state.runInfo;

desc = @(t) struct('Description', t);
descU = @(t) struct('Description', t, 'Units', 's');
descMs = @(t) struct('Description', t, 'Units', 'ms');
md.presentation_index = desc('Tone number in the planned sequence.');
md.trial_type = desc('tone_low or tone_high.');
md.frequency_hz = struct('Description', 'Tone frequency.', 'Units', 'Hz');
md.trigger_channel = desc('KIT channel of the onset trigger.');
md.stim_file = desc('WAV path relative to the dataset stimuli/ directory.');
md.status = desc('pending, running, or completed.');
md.presented = desc('1 if the onset trigger frame was flipped and the sound scheduled.');
md.trigger_expected = desc('1 if this preset drives DataPixx triggers.');
md.trigger_emitted = desc('1 if pixel mode was active at the onset flip.');
md.soa_seconds = descU('Planned interval to the next tone (to run_end for the last tone).');
md.planned_onset_from_run_start = descU('Planned onset relative to the run-start frame (before frame rounding).');
md.actual_onset_from_run_start = descU('Onset trigger frame (VBL) relative to the run-start frame.');
md.onset_error_ms = descMs('Onset trigger frame minus the frame-rounded planned onset.');
md.actual_soa = descU('Measured interval from this onset frame to the next onset (or run_end) frame.');
md.soa_timing_ok = desc('actual_soa within one frame of the frame-rounded plan.');
md.actual_trigger_pulse_duration = descU('Onset trigger frame to its clearing frame.');
md.trigger_pulse_timing_ok = desc('Onset pulse within half a refresh of one frame.');
md.audio_start_minus_trigger_ms = descMs('PsychPortAudio StartTime minus onset trigger frame time.');
md.audio_sync_ok = desc('|audio_start_minus_trigger_ms| within cfg.audioSyncToleranceSeconds.');
md.audio_xruns = desc('Audio buffer underruns reported by PsychPortAudio (should be 0).');
md.offset_trigger_emitted = desc('1 if pixel mode was active at the offset-trigger flip (KIT 226).');
md.offset_trigger_from_run_start = descU('Offset trigger frame relative to the run-start frame.');
md.onset_trigger_delay = descU('Onset trigger frame minus PsychPortAudio-reported sound start.');
md.offset_trigger_delay = descU('Offset trigger frame minus sound end (reported start + duration).');
md.actual_offset_trigger_pulse_duration = descU('Offset trigger frame to its clearing frame.');
md.offset_trigger_pulse_timing_ok = desc('Offset pulse within half a refresh of one frame.');
md.n_missed_flips = desc('Flips Psychtoolbox reported as missed deadlines for this tone.');
md.planned_onset_vbl = descU('Onset frame target, anchored to a real flip ~0.1 s earlier (GetSecs clock).');
md.actual_onset_vbl = descU('Onset trigger frame VBL, absolute GetSecs clock.');
md.trigger_off_vbl = descU('VBL of the frame that cleared the onset trigger.');
md.audio_scheduled_start = descU('Start time requested from PsychPortAudio (GetSecs clock).');
md.audio_start_time = descU('PsychPortAudio-reported StartTime (GetSecs clock).');
md.audio_est_stop_time = descU('PsychPortAudio-estimated stop time (GetSecs clock).');
md.offset_trigger_vbl = descU('VBL of the frame carrying the offset trigger.');
md.offset_trigger_off_vbl = descU('VBL of the frame that cleared the offset trigger.');
end
