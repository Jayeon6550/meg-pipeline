function attention_write_outputs(paths, runStatus, state)
%ATTENTION_WRITE_OUTPUTS Write every output file of the run.
%
%   attention_write_outputs(paths, runStatus, state)
%
% RUNSTATUS is 'initialized', 'running' (autosave after each block),
% 'completed', 'aborted' or 'crashed'.  Every save overwrites the same run
% files, so the files on disk always describe the latest known state.
% STATE has the fields cfg, triggerMap, schedule, runInfo, displayInfo,
% hardwareInfo, eyeInfo, rngState and errorReport.

cfg = state.cfg;
sch = state.schedule;
t0 = state.runInfo.run_start_vbl;

% ---- meg/ events.tsv: one row per pulse that was put on screen ----------
shown = find(sch.presented);
ev = struct();
n = numel(shown);
ev.onset = repmat({'n/a'}, n, 1);
ev.duration = sch.offset_vbl(shown) - sch.onset_vbl(shown);
ev.duration(sch.type_index(shown) == 7) = 0;
ev.trial_type = sch.trial_type(shown);
ev.value = sch.trigger_channel(shown);
ev.sample = repmat({'n/a'}, n, 1);
ev.channel = sch.trigger_channel(shown);
ev.block = sch.block(shown);
ev.attended_side = sch.attended_side(shown);
ev.target_side = sch.target_side(shown);
ev.trial_index = sch.trial_index(shown);
ev.onset_from_run_start = sch.onset_vbl(shown) - t0;
ev.eyelink_xdat = sch.eyelink_xdat(shown);
ev.hardware_emitted = sch.trigger_emitted(shown);
order = {'onset', 'duration', 'trial_type', 'value', 'sample', 'channel', ...
    'block', 'attended_side', 'target_side', 'trial_index', ...
    'onset_from_run_start', 'eyelink_xdat', 'hardware_emitted'};
attention_write_tsv(paths.events, ev, order);
attention_write_json(paths.eventsJson, eventsSidecar(state, runStatus, ev));

% ---- beh/ beh.tsv: every planned event with timing diagnostics ----------
ifi = getOr(state.displayInfo, 'ifi', NaN);
beh = struct();
copy = {'event_index', 'block', 'attended_side', 'trial_type', 'target_side', ...
    'trial_index', 'trigger_channel', 'trigger_rgb_r', 'trigger_rgb_g', ...
    'trigger_rgb_b', 'eyelink_xdat', 'status', 'presented', 'trigger_emitted', ...
    'planned_onset_from_block_start', 'planned_duration', 'n_missed_flips'};
for k = 1:numel(copy)
    beh.(copy{k}) = sch.(copy{k});
end
beh.actual_onset_from_block_start = sch.onset_vbl - sch.block_start_vbl;
beh.onset_error_ms = 1000 * (beh.actual_onset_from_block_start - ...
    sch.planned_onset_from_block_start);
beh.actual_duration = sch.offset_vbl - sch.onset_vbl;
beh.trigger_pulse_duration = sch.trigger_off_vbl - sch.onset_vbl;
tol = cfg.timingToleranceFrames * ifi;
beh.onset_timing_ok = abs(beh.onset_error_ms / 1000) <= tol;
beh.trigger_pulse_timing_ok = abs(beh.trigger_pulse_duration - ...
    cfg.triggerPulseFrames * ifi) <= 0.5 * ifi;
beh.onset_vbl = sch.onset_vbl;
beh.trigger_off_vbl = sch.trigger_off_vbl;
beh.offset_vbl = sch.offset_vbl;
behOrder = [copy(1:14), {'planned_onset_from_block_start', ...
    'actual_onset_from_block_start', 'onset_error_ms', 'planned_duration', ...
    'actual_duration', 'trigger_pulse_duration', 'onset_timing_ok', ...
    'trigger_pulse_timing_ok', 'n_missed_flips', 'onset_vbl', ...
    'trigger_off_vbl', 'offset_vbl'}];
attention_write_tsv(paths.beh, beh, behOrder);
attention_write_json(paths.behJson, behSidecar(state, runStatus));

% ---- sourcedata/ MATLAB snapshot (small: no textures, no workspace) -----
snapshot = state;
snapshot.run_status = runStatus;
snapshot.saved_at = datestr(now, 'yyyy-mm-ddTHH:MM:SS.FFF');
snapshot.paths = paths;
save(paths.snapshot, 'snapshot', '-v7');
end

% -------------------------------------------------------------------------
function md = eventsSidecar(state, runStatus, ev)
cfg = state.cfg;
tm = state.triggerMap;
ri = state.runInfo;
md = struct();
md.TaskName = cfg.taskName;
md.TaskDescription = attention_task_description(cfg);
md.Instructions = attention_instructions();
md.TriggerMode = tm.mode;            % read by the lab's KIT sanity check
presentation = struct();
presentation.OperatingSystem = getOr(ri, 'operating_system', 'n/a');
presentation.SoftwareName = 'Psychtoolbox';
presentation.SoftwareRRID = 'SCR_002881';
presentation.SoftwareVersion = getOr(ri, 'psychtoolbox_version', 'n/a');
presentation.Code = ['experiments/psychtoolbox/attention_task_improved (' ...
    cfg.codeVersion ')'];
md.StimulusPresentation = presentation;

trig = struct();
counts = struct();
levels = struct();
for k = 1:numel(tm.channels)
    key = sprintf('KIT%d', tm.channels(k));
    trig.(key) = struct('MNEChannel', sprintf('MISC %03d', tm.channels(k) - 223), ...
        'TrialType', tm.trial_type{k}, 'PixelRGB', tm.rgb(k, :), ...
        'EyeLinkXDAT', tm.xdat(k));
    counts.(key) = sum(ev.channel == tm.channels(k) & ev.hardware_emitted);
    levels.(tm.trial_type{k}) = sprintf('%s (KIT %d).', tm.descriptions{k}, ...
        tm.channels(k));
end
md.TriggerChannels = trig;
md.ExpectedTriggerCounts = counts;
md.ExpectedTriggerCountsNote = ['Hardware pulses per channel this run should ' ...
    'contain (rows with hardware_emitted = 1).'];
md.TriggerPulseFrames = cfg.triggerPulseFrames;
md.TriggerToProjectorLagSeconds = cfg.triggerToProjectorLagSeconds;
md.TriggerToProjectorLagNote = ['Measured delay from the KIT trigger to light ' ...
    'on the PROPixx. Not applied to any column; add it when epoching.'];
md.RunStatus = runStatus;
md.RunComplete = strcmp(runStatus, 'completed');
md.Production = cfg.isProduction;
md.MeasuredRefreshRateHz = getOr(state.displayInfo, 'measured_fps', NaN);
md.Options = cfg.opts;
md.Design = cfg.design;
md.EyeTracker = state.eyeInfo;

md.onset = struct('LongName', 'Event onset', 'Description', ...
    ['Seconds from the first sample of the MEG recording. Written as n/a by ' ...
    'the stimulus computer; fill_events_onsets.py fills it from the recorded ' ...
    'trigger pulses.'], 'Units', 's');
md.duration = struct('LongName', 'Event duration', 'Description', ...
    ['Measured time on screen of the target or cue (flip to flip); 0 for ' ...
    'block_end.'], 'Units', 's');
md.trial_type = struct('LongName', 'Event category', 'Description', ...
    'Target by attended side and target side, cue, or block end.', ...
    'Levels', levels);
pairs = arrayfun(@(c, k) sprintf('%d=%s', c, tm.trial_type{k}), ...
    tm.channels(:)', 1:numel(tm.channels), 'UniformOutput', false);
md.value = struct('LongName', 'Integer event identifier', 'Description', ...
    ['Equals the KIT trigger channel: ' strjoin(pairs, ', ') '.']);
md.sample = struct('LongName', 'Event sample', 'Description', ...
    ['Zero-based sample index in the MEG recording. Written as n/a; filled ' ...
    'by fill_events_onsets.py.']);
md.channel = struct('LongName', 'KIT trigger channel', 'Description', ...
    'KIT acquisition trigger channel (224-230) carrying the pulse.');
md.block = struct('LongName', 'Block', 'Description', ...
    'One-based block number within this run.');
md.attended_side = struct('LongName', 'Attended side', 'Description', ...
    'Side cued at the start of the block.', 'Levels', ...
    struct('left', 'attend left', 'right', 'attend right'));
md.target_side = struct('LongName', 'Target side', 'Description', ...
    'Side on which the target appeared; n/a for cue and block_end.', ...
    'Levels', struct('left', 'left of fixation', 'right', 'right of fixation'));
md.trial_index = struct('LongName', 'Trial index', 'Description', ...
    'One-based target number within the block; 0 for cue and block_end.');
md.onset_from_run_start = struct('LongName', 'Onset on the stimulus clock', ...
    'Description', ['Psychtoolbox flip (VBL) time of the frame carrying the ' ...
    'pulse minus that of the first fixation frame of the run.'], 'Units', 's');
md.eyelink_xdat = struct('LongName', 'EyeLink message code', 'Description', ...
    ['Value of the "xDAT <code>" message written to the EDF on the same ' ...
    'frame when the eye tracker is used.']);
md.hardware_emitted = struct('LongName', 'Hardware trigger emitted', ...
    'Description', ['1 when DataPixx pixel mode was active for this pulse; ' ...
    '0 in runs without DataPixx.']);
end

function md = behSidecar(state, runStatus)
cfg = state.cfg;
md = struct();
md.TaskName = cfg.taskName;
md.TaskDescription = attention_task_description(cfg);
md.Instructions = attention_instructions();
md.RunStatus = runStatus;
md.Production = cfg.isProduction;
md.CodeVersion = cfg.codeVersion;
md.Options = cfg.opts;
md.Design = cfg.design;
md.Stimulus = cfg.stimulus;
md.RunInfo = state.runInfo;
md.Display = state.displayInfo;
md.Hardware = state.hardwareInfo;
md.EyeTracker = state.eyeInfo;
md.ErrorReport = state.errorReport;
desc = @(t) struct('Description', t);
descU = @(t) struct('Description', t, 'Units', 's');
md.event_index = desc('One-based row number in presentation order.');
md.block = desc('One-based block number within this run.');
md.attended_side = desc('Side cued at the start of the block (left or right).');
md.trial_type = desc('See the Levels of trial_type in the events sidecar.');
md.target_side = desc('left or right; n/a for cue and block_end.');
md.trial_index = desc('One-based target number within the block; 0 otherwise.');
md.trigger_channel = desc('KIT trigger channel of this event.');
md.trigger_rgb_r = desc('Red value of the trigger pixel on the onset frame.');
md.trigger_rgb_g = desc('Green value of the trigger pixel on the onset frame.');
md.trigger_rgb_b = desc('Blue value of the trigger pixel on the onset frame.');
md.eyelink_xdat = desc('Code of the EyeLink xDAT message sent on the onset frame.');
md.status = desc('pending or completed.');
md.presented = desc('1 if the onset frame was flipped.');
md.trigger_emitted = desc('1 if DataPixx pixel mode was active at the onset flip.');
md.planned_onset_from_block_start = descU('Planned onset from the first fixation frame of the block.');
md.actual_onset_from_block_start = descU('Measured onset (VBL) from the first fixation frame of the block.');
md.onset_error_ms = struct('Description', 'Measured minus planned onset.', 'Units', 'ms');
md.planned_duration = descU('Nominal time on screen (0 for block_end).');
md.actual_duration = descU('Measured time on screen, onset flip to offset flip.');
md.trigger_pulse_duration = descU('Onset flip to the flip that cleared the trigger (nominally one refresh).');
md.onset_timing_ok = desc('Onset within the frame tolerance of the plan.');
md.trigger_pulse_timing_ok = desc('Trigger pulse within half a refresh of nominal.');
md.n_missed_flips = desc('Flips of this event that Psychtoolbox reported as missed deadlines.');
md.onset_vbl = descU('Onset flip, absolute GetSecs clock.');
md.trigger_off_vbl = descU('Flip that cleared the trigger, absolute GetSecs clock.');
md.offset_vbl = descU('Flip that removed the target or cue, absolute GetSecs clock.');
end

function value = getOr(s, name, default)
if isstruct(s) && isfield(s, name) && ~isempty(s.(name))
    value = s.(name);
else
    value = default;
end
end
