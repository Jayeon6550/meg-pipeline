function worden_write_outputs(paths, runStatus, state)
%WORDEN_WRITE_OUTPUTS Write every output file of the run.
%
%   worden_write_outputs(paths, runStatus, state)
%
% RUNSTATUS: 'initialized', 'running' (autosave after each block),
% 'completed', 'aborted' or 'crashed'.  Every save overwrites the same run
% files.  STATE has the fields cfg, triggerMap, trials, blocks, presses,
% runInfo, displayInfo, hardwareInfo, eyeInfo, rngState, errorReport.

cfg = state.cfg;
T = state.trials;
B = state.blocks;
P = state.presses;
tm = state.triggerMap;
t0 = state.runInfo.run_start_vbl;
ifi = getOr(state.displayInfo, 'ifi', NaN);

% ---- meg/ events.tsv: one row per trigger pulse put on screen -----------
rows = {};
na = 'n/a';
for b = find(isfinite(B.start_vbl))'
    rows{end + 1} = row(B.start_vbl(b), 5, B.trigger_emitted(b), b, 0, ...
        B.task{b}, B.visual_field{b}, B.target_identity{b}); %#ok<AGROW>
end
for b = find(isfinite(B.end_vbl))'
    rows{end + 1} = row(B.end_vbl(b), 6, B.trigger_emitted(b), b, 0, ...
        B.task{b}, B.visual_field{b}, B.target_identity{b}); %#ok<AGROW>
end
for k = find(isfinite(T.cue_vbl))'
    r = row(T.cue_vbl(k), 1 + strcmp(T.cue_side{k}, 'right'), T.trigger_emitted(k), ...
        T.block(k), T.trial_in_block(k), T.task{k}, T.visual_field{k}, T.target_identity{k});
    r = trialFields(r, T, k);
    r.duration = T.cue_off_vbl(k) - T.cue_vbl(k);
    rows{end + 1} = r; %#ok<AGROW>
end
for k = find(isfinite(T.stim_vbl))'
    r = row(T.stim_vbl(k), 3 + strcmp(T.stimulus_side{k}, 'right'), T.trigger_emitted(k), ...
        T.block(k), T.trial_in_block(k), T.task{k}, T.visual_field{k}, T.target_identity{k});
    r = trialFields(r, T, k);
    r.duration = T.stim_off_vbl(k) - T.stim_vbl(k);
    r.response_time = T.response_time(k);
    r.outcome = T.outcome{k};
    rows{end + 1} = r; %#ok<AGROW>
end
for p = find(isfinite(P.trigger_vbl))'
    b = P.block(p);
    r = row(P.trigger_vbl(p), 7, P.trigger_emitted(p), b, 0, B.task{b}, ...
        B.visual_field{b}, B.target_identity{b});
    k = P.trial(p);
    if k > 0
        r = trialFields(r, T, k);
        r.trial = T.trial_in_block(k);
        r.outcome = T.outcome{k};
    end
    r.response_time = P.rt(p);
    r.response_type = P.response_type{p};
    r.trigger_delay = P.trigger_vbl(p) - P.time(p);
    rows{end + 1} = r; %#ok<AGROW>
end
n = numel(rows);
[~, order] = sort(cellfun(@(r) r.time, rows));
rows = rows(order);
num = @(f) reshape(cellfun(@(r) r.(f), rows), [], 1);
txt = @(f) reshape(cellfun(@(r) r.(f), rows, 'UniformOutput', false), [], 1);
ev = struct();
ev.onset = repmat({na}, n, 1);
ev.duration = num('duration');
ev.trial_type = reshape(tm.trial_type(num('type')), [], 1);
ev.value = tm.channels(num('type'));
ev.sample = repmat({na}, n, 1);
ev.channel = tm.channels(num('type'));
ev.block = num('block');
ev.trial = num('trial');
ev.task = txt('task');
ev.visual_field = txt('visual_field');
ev.target_identity = txt('target_identity');
ev.cue_side = txt('cue_side');
ev.cue_arrow_color = txt('cue_arrow_color');
ev.stimulus_side = txt('stimulus_side');
ev.stimulus_identity = txt('stimulus_identity');
ev.location_cued = num('location_cued');
ev.is_target = num('is_target');
ev.outcome = txt('outcome');
ev.response_time = num('response_time');
ev.response_type = txt('response_type');
ev.trigger_delay = num('trigger_delay');
ev.onset_from_run_start = num('time') - t0;
ev.eyelink_xdat = tm.xdat(num('type'));
ev.hardware_emitted = logical(num('emitted'));
if n == 0
    for f = {'trial_type', 'task', 'visual_field', 'target_identity', 'cue_side', ...
            'cue_arrow_color', 'stimulus_side', 'stimulus_identity', 'outcome', 'response_type'}
        ev.(f{1}) = cell(0, 1);
    end
    for f = {'duration', 'value', 'channel', 'block', 'trial', 'location_cued', 'is_target', ...
            'response_time', 'trigger_delay', 'onset_from_run_start', 'eyelink_xdat'}
        ev.(f{1}) = zeros(0, 1);
    end
    ev.hardware_emitted = false(0, 1);
end
evOrder = {'onset', 'duration', 'trial_type', 'value', 'sample', 'channel', 'block', ...
    'trial', 'task', 'visual_field', 'target_identity', 'cue_side', 'cue_arrow_color', ...
    'stimulus_side', 'stimulus_identity', 'location_cued', 'is_target', 'outcome', ...
    'response_time', 'response_type', 'trigger_delay', 'onset_from_run_start', ...
    'eyelink_xdat', 'hardware_emitted'};
worden_write_tsv(paths.events, ev, evOrder);
worden_write_json(paths.eventsJson, eventsSidecar(state, runStatus, ev));

% ---- beh/ beh.tsv: one row per trial ------------------------------------
beh = struct();
copy = {'trial_index', 'block', 'trial_in_block', 'task', 'visual_field', ...
    'target_identity', 'cue_side', 'cue_arrow_color', 'stimulus_side', ...
    'stimulus_identity', 'location_cued', 'is_target', 'extra_target', 'status', ...
    'responded', 'response_time', 'outcome', 'iti_planned'};
for k = 1:numel(copy)
    beh.(copy{k}) = T.(copy{k});
end
beh.cue_duration = T.cue_off_vbl - T.cue_vbl;
beh.cue_to_stimulus = T.stim_vbl - T.cue_vbl;
beh.stimulus_duration = T.stim_off_vbl - T.stim_vbl;
beh.cue_trigger_pulse = T.cue_trigger_off_vbl - T.cue_vbl;
beh.stimulus_trigger_pulse = T.stim_trigger_off_vbl - T.stim_vbl;
planned = getOr(state.displayInfo, 'planned', struct('cue', NaN, 'soa', NaN));
tol = cfg.timingToleranceFrames * ifi;
beh.timing_ok = abs(beh.cue_duration - planned.cue) <= tol & ...
    abs(beh.cue_to_stimulus - planned.soa) <= tol & ...
    abs(beh.cue_trigger_pulse - ifi) <= 0.5 * ifi & ...
    abs(beh.stimulus_trigger_pulse - ifi) <= 0.5 * ifi;
beh.n_missed_flips = T.n_missed_flips;
beh.trigger_emitted = T.trigger_emitted;
beh.cue_onset_from_run_start = T.cue_vbl - t0;
beh.stimulus_onset_from_run_start = T.stim_vbl - t0;
behOrder = [copy, {'cue_duration', 'cue_to_stimulus', 'stimulus_duration', ...
    'cue_trigger_pulse', 'stimulus_trigger_pulse', 'timing_ok', 'n_missed_flips', ...
    'trigger_emitted', 'cue_onset_from_run_start', 'stimulus_onset_from_run_start'}];
worden_write_tsv(paths.beh, beh, behOrder);
worden_write_json(paths.behJson, behSidecar(state, runStatus));

% ---- sourcedata/: every press, and the MATLAB snapshot ------------------
pr = P;
pr.time_from_run_start = P.time - t0;
pr.trigger_delay = P.trigger_vbl - P.time;
worden_write_tsv(paths.presses, pr, {'press_index', 'time_from_run_start', 'block', ...
    'trial', 'box', 'button', 'response_type', 'rt', 'trigger_delay', 'trigger_emitted'});
snapshot = state;
snapshot.run_status = runStatus;
snapshot.saved_at = datestr(now, 'yyyy-mm-ddTHH:MM:SS.FFF');
snapshot.paths = paths;
save(paths.snapshot, 'snapshot', '-v7');
end

% -------------------------------------------------------------------------
function r = row(time, type, emitted, block, trial, task, field, target)
r = struct('time', time, 'type', type, 'emitted', double(emitted), 'block', block, ...
    'trial', trial, 'task', task, 'visual_field', field, 'target_identity', target, ...
    'duration', 0, 'cue_side', 'n/a', 'cue_arrow_color', 'n/a', ...
    'stimulus_side', 'n/a', 'stimulus_identity', 'n/a', 'location_cued', NaN, ...
    'is_target', NaN, 'outcome', 'n/a', 'response_time', NaN, ...
    'response_type', 'n/a', 'trigger_delay', NaN);
end

function r = trialFields(r, T, k)
r.cue_side = T.cue_side{k};
r.cue_arrow_color = T.cue_arrow_color{k};
r.stimulus_side = T.stimulus_side{k};
r.stimulus_identity = T.stimulus_identity{k};
r.location_cued = double(T.location_cued(k));
r.is_target = double(T.is_target(k));
end

function s = summary(state)
T = state.trials;
done = strcmp(T.status, 'completed');
s = struct();
s.TrialsCompleted = sum(done);
s.Targets = sum(done & T.is_target);
s.Hits = sum(done & strcmp(T.outcome, 'hit'));
s.Misses = sum(done & strcmp(T.outcome, 'miss'));
s.FalseAlarms = sum(done & strcmp(T.outcome, 'false_alarm'));
s.CorrectRejections = sum(done & strcmp(T.outcome, 'correct_rejection'));
s.Accuracy = (s.Hits - s.FalseAlarms) / max(1, s.Hits + s.Misses);
s.AccuracyFormula = '(hits - false alarms) / (hits + misses), as in the paper';
s.MedianHitResponseTime = median(T.response_time(done & strcmp(T.outcome, 'hit')));
s.MissedFlips = sum(T.n_missed_flips);
end

function md = common(state, runStatus)
cfg = state.cfg;
md = struct();
md.TaskName = cfg.taskName;
md.TaskDescription = worden_task_description(cfg);
md.Instructions = worden_instructions('summary');
md.RunStatus = runStatus;
md.RunComplete = strcmp(runStatus, 'completed');
md.Production = cfg.isProduction;
md.CodeVersion = cfg.codeVersion;
md.Options = cfg.opts;
md.Design = cfg.design;
md.Stimulus = cfg.stimulus;
md.CueColors = getOr(state.runInfo, 'cue_colors', struct());
md.Performance = summary(state);
md.MeasuredRefreshRateHz = getOr(state.displayInfo, 'measured_fps', NaN);
md.RealizedDurations = getOr(state.displayInfo, 'planned', struct());
md.EyeTracker = state.eyeInfo;
end

function md = eventsSidecar(state, runStatus, ev)
cfg = state.cfg;
tm = state.triggerMap;
ri = state.runInfo;
md = common(state, runStatus);
md.TriggerMode = tm.mode;            % read by the lab's KIT sanity check
md.StimulusPresentation = struct( ...
    'OperatingSystem', getOr(ri, 'operating_system', 'n/a'), ...
    'SoftwareName', 'Psychtoolbox', 'SoftwareRRID', 'SCR_002881', ...
    'SoftwareVersion', getOr(ri, 'psychtoolbox_version', 'n/a'), ...
    'Code', ['experiments/psychtoolbox/attention_task_worden (' cfg.codeVersion ')']);
trig = struct();
counts = struct();
levels = struct();
for k = 1:numel(tm.channels)
    key = sprintf('KIT%d', tm.channels(k));
    trig.(key) = struct('MNEChannel', sprintf('MISC %03d', tm.channels(k) - 223), ...
        'TrialType', tm.trial_type{k}, 'PixelRGB', tm.rgb(k, :), 'EyeLinkXDAT', tm.xdat(k));
    counts.(key) = sum(ev.channel == tm.channels(k) & ev.hardware_emitted);
    levels.(tm.trial_type{k}) = sprintf('%s (KIT %d).', tm.descriptions{k}, tm.channels(k));
end
md.TriggerChannels = trig;
md.ExpectedTriggerCounts = counts;
md.ExpectedTriggerCountsNote = ['Hardware pulses per channel this run should ' ...
    'contain (rows with hardware_emitted = 1).'];
md.TriggerPulseFrames = cfg.triggerPulseFrames;
md.TriggerToProjectorLagSeconds = cfg.triggerToProjectorLagSeconds;
md.TriggerToProjectorLagNote = ['Measured delay from the KIT trigger to light ' ...
    'on the PROPixx. Not applied to any column; add it when epoching.'];
md.ResponseClock = getOr(ri, 'response_clock', 'n/a');
d = @(long, text) struct('LongName', long, 'Description', text);
du = @(long, text) struct('LongName', long, 'Description', text, 'Units', 's');
md.onset = du('Event onset', ['Seconds from the first sample of the MEG recording. ' ...
    'Written as n/a by the stimulus computer; fill_events_onsets.py fills it from ' ...
    'the recorded trigger pulses.']);
md.duration = du('Event duration', ['Measured time on screen of the cue or stimulus ' ...
    '(for motion: first dot onset to second dot offset); 0 for the other events.']);
md.trial_type = struct('LongName', 'Event category', 'Description', ...
    'Cue by direction, stimulus by side, response, or block marker.', 'Levels', levels);
pairs = arrayfun(@(c, k) sprintf('%d=%s', c, tm.trial_type{k}), ...
    tm.channels(:)', 1:numel(tm.channels), 'UniformOutput', false);
md.value = d('Integer event identifier', ['Equals the KIT trigger channel: ' ...
    strjoin(pairs, ', ') '.']);
md.sample = d('Event sample', ['Zero-based sample index in the MEG recording. ' ...
    'Written as n/a; filled by fill_events_onsets.py.']);
md.channel = d('KIT trigger channel', 'KIT trigger channel (224-230) carrying the pulse.');
md.block = d('Block', 'One-based block number within this run.');
md.trial = d('Trial', 'One-based trial number within the block; 0 for block markers and for presses outside a response window.');
md.task = struct('LongName', 'Discrimination task of the block', 'Description', ...
    'Stimulus class of the block.', 'Levels', struct( ...
    'orientation', 'rotated T', 'motion', 'apparent motion of a dot'));
md.visual_field = struct('LongName', 'Visual field of the block', 'Description', ...
    'Whether the two location markers are above or below the horizontal meridian.', ...
    'Levels', struct('upper', 'upper visual field', 'lower', 'lower visual field'));
md.target_identity = d('Target of the block', ['The stimulus to respond to: T_000, ' ...
    'T_090, T_180, T_270 (T rotated clockwise by that many degrees) or motion_up, ' ...
    'motion_right, motion_down, motion_left.']);
md.cue_side = d('Cued side', 'left or right: direction of the arrow cue, i.e. the side to attend.');
md.cue_arrow_color = d('Cue colours', 'red: red arrow on a green disc; green: green arrow on a red disc.');
md.stimulus_side = d('Stimulus side', 'left or right location marker.');
md.stimulus_identity = d('Stimulus', 'Same coding as target_identity.');
md.location_cued = d('Stimulus at the cued location', '1 if stimulus_side equals cue_side.');
md.is_target = d('Target trial', '1 if the stimulus is the target of the block AND appears at the cued location (a response is required).');
md.outcome = struct('LongName', 'Trial outcome', 'Description', ...
    'On stimulus and response rows.', 'Levels', struct('hit', 'target, responded', ...
    'miss', 'target, no response', 'false_alarm', 'not a target, responded', ...
    'correct_rejection', 'not a target, no response'));
md.response_time = du('Response time', ['Button press minus stimulus onset (first ' ...
    'press of the trial). On stimulus rows and response rows.']);
md.response_type = struct('LongName', 'Kind of press', 'Description', ...
    'On response rows.', 'Levels', struct('first', 'first press after the stimulus of a trial', ...
    'extra', 'further press in the same trial', ...
    'outside', 'press before the first stimulus of a block or between a cue and its stimulus'));
md.trigger_delay = du('Press to trigger delay', ['Response rows: flip time of the ' ...
    'response trigger frame minus the time of the press. Subtract it from the filled ' ...
    'onset to get the time of the press.']);
md.onset_from_run_start = du('Onset on the stimulus clock', ['Psychtoolbox flip (VBL) ' ...
    'time of the frame carrying the pulse minus that of the first block_start frame.']);
md.eyelink_xdat = d('EyeLink message code', 'Value of the "xDAT <code>" message written to the EDF on the same frame.');
md.hardware_emitted = d('Hardware trigger emitted', '1 when DataPixx pixel mode was active for this pulse.');
end

function md = behSidecar(state, runStatus)
md = common(state, runStatus);
md.RunInfo = state.runInfo;
md.Display = state.displayInfo;
md.Hardware = state.hardwareInfo;
md.Blocks = state.blocks;
md.ErrorReport = state.errorReport;
d = @(t) struct('Description', t);
du = @(t) struct('Description', t, 'Units', 's');
md.trial_index = d('One-based trial number within the run.');
md.block = d('One-based block number.');
md.trial_in_block = d('One-based trial number within the block.');
md.task = d('orientation or motion.');
md.visual_field = d('upper or lower.');
md.target_identity = d('Target of the block (see events.json).');
md.cue_side = d('left or right.');
md.cue_arrow_color = d('red (red arrow on green disc) or green (green arrow on red disc).');
md.stimulus_side = d('left or right.');
md.stimulus_identity = d('Stimulus shown (see events.json).');
md.location_cued = d('1 if the stimulus appeared at the cued location.');
md.is_target = d('1 if a response was required.');
md.extra_target = d('1 if this trial was turned into a target at the cued side by the 0.1 per-trial rule.');
md.status = d('pending or completed.');
md.responded = d('1 if the right-hand button was pressed between this stimulus and the next cue.');
md.response_time = du('First press minus stimulus onset.');
md.outcome = d('hit, miss, false_alarm or correct_rejection.');
md.iti_planned = du('Drawn interval from stimulus offset to the next cue (uniform 1.5 to 3.0).');
md.cue_duration = du('Measured cue duration.');
md.cue_to_stimulus = du('Measured cue onset to stimulus onset.');
md.stimulus_duration = du('Measured stimulus duration.');
md.cue_trigger_pulse = du('Measured length of the cue trigger pulse.');
md.stimulus_trigger_pulse = du('Measured length of the stimulus trigger pulse.');
md.timing_ok = d('Cue duration and cue-stimulus interval within one frame of the realized plan, trigger pulses within half a frame of one refresh.');
md.n_missed_flips = d('Flips of this trial that Psychtoolbox reported as missed deadlines.');
md.trigger_emitted = d('1 if DataPixx pixel mode was active.');
md.cue_onset_from_run_start = du('Cue onset from the first block_start frame.');
md.stimulus_onset_from_run_start = du('Stimulus onset from the first block_start frame.');
end

function value = getOr(s, name, default)
if isstruct(s) && isfield(s, name) && ~isempty(s.(name))
    value = s.(name);
else
    value = default;
end
end
