function self_test()
%SELF_TEST Headless checks of the Worden task (no Psychtoolbox needed).
%
%   main('validate')   or   self_test
%
% Checks the configuration against the paper, the trigger map, the block
% and trial schedule, the geometry, and the output writers by simulating a
% full run into a temporary folder.

fprintf('attention_task_worden self-test\n');
nChecks = 0;
    function check(condition, message)
        nChecks = nChecks + 1;
        if ~condition
            error('Worden:SelfTestFailed', 'FAILED: %s', message);
        end
        fprintf('  ok  %s\n', message);
    end

% ---- configuration (values of the paper) ------------------------------------
cfg = worden_config();
d = cfg.design;
s = cfg.stimulus;
check(cfg.isProduction && strcmp(cfg.outputRootName, 'data'), ...
    'default options are a production run saved in data/');
check(d.cueDuration == 0.035 && d.delay == 1.0 && d.orientationDuration == 0.085 && ...
    d.dotDuration == 0.030 && d.dotGap == 0.015 && isequal(d.itiRange, [1.5 3.0]), ...
    'timing: cue 35 ms, delay 1000 ms, T 85 ms, dots 30/15/30 ms, 1.5-3 s to the next cue');
check(d.trialsPerBlock == 16 && d.extraTargetProbability == 0.1, ...
    '16 trials per block, extra target probability 0.1');
check(s.markerSizeDeg == 1.2 && s.markerLateralDeg == 3.5 && s.markerVerticalDeg == 3.5 && ...
    s.cueDiameterDeg == 1 && s.tSizeDeg == 1 && s.dotDiameterDeg == 0.25 && ...
    isequal(s.backgroundRgb, [0 0 0]), 'stimulus sizes and positions of the paper, black background');
testOptions = {struct('useDataPixx', false), struct('fullScreen', false), ...
    struct('skipSyncTests', true), struct('bigTriggerPatch', true), ...
    struct('practice', true), struct('nBlocks', 6), struct('autopilot', true)};
allTest = true;
for k = 1:numel(testOptions)
    c = worden_config(testOptions{k});
    allTest = allTest && ~c.isProduction && strcmp(c.outputRootName, 'data_rehearsal');
end
check(allTest, 'every test option sends the output to data_rehearsal/');
refused = false;
try
    worden_config(struct('nBlocks', 0));
catch
    refused = true;
end
check(refused, 'zero blocks is refused');

% ---- trigger map --------------------------------------------------------------
tm = worden_trigger_map();
bits = tm.rgb(:, 1) + 256 * tm.rgb(:, 2) + 65536 * tm.rgb(:, 3);
check(isequal(tm.channels', 224:230) && isequal(log2(bits)', 2 * (tm.channels' - 224) + 2), ...
    'each event raises exactly one trigger line, the one of its KIT channel');
check(numel(unique(tm.xdat)) == 7 && ~any(ismember(tm.xdat, [110 111])), 'EyeLink xDAT codes are unique');

% ---- schedule -------------------------------------------------------------------
rng(7);
[T, B] = worden_build_schedule(cfg);
check(numel(B.block) == 8 && numel(T.block) == 128, '8 blocks of 16 trials by default');
combos = strcat(B.task, '-', B.visual_field);
[~, ~, ic] = unique(combos);
check(isequal(accumarray(ic, 1)', [2 2 2 2]), 'each task x visual field twice in 8 blocks');
okBlock = true;
okTarget = true;
for b = 1:8
    r = find(T.block == b);
    base = r(~T.extra_target(r));
    key = strcat(T.stimulus_identity(base), '|', T.cue_side(base), '|', T.stimulus_side(base));
    okBlock = okBlock && numel(unique(key)) == numel(base) && numel(r) == 16;
    ids = d.identities.(B.task{b});
    okTarget = okTarget && all(ismember(T.stimulus_identity(r), ids)) && ...
        ismember(B.target_identity{b}, ids);
    ex = r(T.extra_target(r));
    okTarget = okTarget && all(T.is_target(ex));
end
check(okBlock, 'every stimulus x cue side x stimulus side at most once per block (16 trials)');
check(okTarget, 'stimuli and target belong to the task of the block; extra targets are targets');
expected = T.location_cued & strcmp(T.stimulus_identity, T.target_identity);
check(isequal(T.is_target, expected) && isequal(T.location_cued, strcmp(T.cue_side, T.stimulus_side)), ...
    'a trial is a target only if the target stimulus is at the cued location');
check(all(B.n_targets >= 1) && isequal(B.n_targets, accumarray(T.block, T.is_target)), ...
    'target counts per block are consistent');
check(all(T.iti_planned >= 1.5 & T.iti_planned <= 3.0), 'interval to the next cue within 1.5-3.0 s');
big = worden_config(struct('nBlocks', 32));
rng(3);
[T2, ~] = worden_build_schedule(big);
frac = mean(T2.extra_target);
check(frac > 0.04 && frac < 0.18 && abs(mean(strcmp(T2.cue_side, 'left')) - 0.5) < 0.06, ...
    'about 10 % extra targets; cue left and right about equally often');

% ---- geometry -----------------------------------------------------------------------
G = worden_geometry(cfg, [0 0 1920 1080], 1920, 76);
pxPerCm = 1920 / cfg.screenWidthCm;
check(G.markerX == round(cfg.viewingDistanceCm * tand(3.5) * pxPerCm) && G.markerX == G.markerY, ...
    sprintf('location markers %d px (3.5 deg) from fixation horizontally and vertically', G.markerX));
check(abs(2 * G.markerHalf - 2 * 60 * tand(0.6) * pxPerCm) < 1e-9 && G.tHalf < G.markerHalf && ...
    G.dotStep + G.dotRadius < G.markerHalf, 'T and moving dots fit inside the 1.2 deg marker');
check(isequal(G.greenRgb, [0 76 0]) && G.cx == 960 && G.cy == 540, 'cue green and screen centre');
frames = @(sec) max(1, round(sec * 120));
check(frames(0.035) == 4 && frames(0.085) == 10 && frames(0.030) == 4 && frames(0.015) == 2 && ...
    frames(1.0) == 120, 'at 120 Hz: cue 4 frames, T 10 frames, dots 4 / 2 / 4 frames');

% ---- instructions ---------------------------------------------------------------------
pages = worden_instructions('intro', 'Press a button');
check(numel(pages) == 3 && all(cellfun(@(p) ~isempty(strfind(p, 'Press a button')), pages)), ...
    'three instruction pages, each saying how to continue');
blockText = worden_instructions('block', 2, 8, 'motion', 'upper', 'Press a button');
check(~isempty(strfind(blockText{1}, 'Block 2 of 8')) && ~isempty(strfind(blockText{1}, 'UPPER')), ...
    'block screen names the block, the shapes and the position of the squares');
allIds = [d.identities.orientation, d.identities.motion];
check(all(cellfun(@(id) ~isempty(worden_instructions('name', id)), allIds)), ...
    'every stimulus has a plain-language name');

% ---- outputs of a simulated run -----------------------------------------------------------
root = tempname;
cleaner = onCleanup(@() rmdir(root, 's')); %#ok<NASGU>
paths = worden_bids_paths(root, 'sub-T01', '01', 1, cfg, true);
check(strcmp(paths.base, 'sub-T01_ses-01_task-attentionworden_run-01'), 'BIDS file name');
check(strcmp(paths.edfHostName, 'WT010101.edf'), 'EyeLink host file name has at most 8 characters');
cal = worden_calibration('load', root, 'T01', '01');
check(isempty(cal.greenValue), 'no flicker calibration by default');
worden_calibration('save', root, 'T01', '01', 91, struct('Method', 'test'));
cal = worden_calibration('load', root, 'T01', '01');
check(cal.greenValue == 91, 'flicker calibration is saved and loaded per participant');

ifi = 1 / 120;
P = struct('press_index', zeros(0, 1), 'time', zeros(0, 1), 'block', zeros(0, 1), ...
    'trial', zeros(0, 1), 'box', {cell(0, 1)}, 'button', {cell(0, 1)}, ...
    'response_type', {cell(0, 1)}, 'rt', zeros(0, 1), 'trigger_vbl', zeros(0, 1), ...
    'trigger_emitted', false(0, 1));
S = struct('cfg', cfg, 'triggerMap', tm, 'trials', T, 'blocks', B, 'presses', P, ...
    'rngState', rng, 'errorReport', '', 'eyeInfo', struct('mode', 'off'), ...
    'hardwareInfo', struct('datapixx_opened', true), ...
    'displayInfo', struct('ifi', ifi, 'measured_fps', 120, 'planned', ...
    struct('cue', 4 * ifi, 'soa', 124 * ifi)), ...
    'runInfo', struct('run_start_vbl', NaN, 'operating_system', 'test', ...
    'psychtoolbox_version', 'test'));
worden_write_outputs(paths, 'initialized', S);
ev0 = readTsv(paths.events);
check(isempty(ev0.rows), 'no event rows before anything was shown');

% simulate the run: perfect timing, a hit on every target, one false alarm
t = 100;
S.runInfo.run_start_vbl = t;
for b = 1:8
    B.start_vbl(b) = t;
    B.start_trigger_off_vbl(b) = t + ifi;
    B.trigger_emitted(b) = true;
    t = t + 2;
    for k = find(T.block == b)'
        T.cue_vbl(k) = t;
        T.cue_trigger_off_vbl(k) = t + ifi;
        T.cue_off_vbl(k) = t + 4 * ifi;
        T.stim_vbl(k) = t + 124 * ifi;
        T.stim_trigger_off_vbl(k) = T.stim_vbl(k) + ifi;
        T.stim_off_vbl(k) = T.stim_vbl(k) + 10 * ifi;
        T.trigger_emitted(k) = true;
        T.status{k} = 'completed';
        falseAlarm = (k == 5) && ~T.is_target(k);
        if T.is_target(k) || falseAlarm
            j = numel(P.press_index) + 1;
            P.press_index(j, 1) = j;
            P.time(j, 1) = T.stim_vbl(k) + 0.45;
            P.block(j, 1) = b;
            P.trial(j, 1) = k;
            P.box{j, 1} = 'right';
            P.button{j, 1} = 'red';
            P.response_type{j, 1} = 'first';
            P.rt(j, 1) = 0.45;
            P.trigger_vbl(j, 1) = P.time(j) + 0.012;
            P.trigger_emitted(j, 1) = true;
            T.responded(k) = true;
            T.response_time(k) = 0.45;
        end
        outcomes = {'correct_rejection', 'false_alarm'; 'miss', 'hit'};
        T.outcome{k} = outcomes{T.is_target(k) + 1, T.responded(k) + 1};
        t = T.stim_off_vbl(k) + T.iti_planned(k);
    end
    B.end_vbl(b) = t;
    B.end_trigger_off_vbl(b) = t + ifi;
    t = t + 10;
end
S.trials = T;
S.blocks = B;
S.presses = P;
worden_write_outputs(paths, 'completed', S);
ev = readTsv(paths.events);
nPress = numel(P.press_index);
check(size(ev.rows, 1) == 8 * 2 + 128 * 2 + nPress, ...
    'events.tsv: block start and end, a cue and a stimulus per trial, one row per response');
check(isequal(ev.header(1:5), {'onset', 'duration', 'trial_type', 'value', 'sample'}), ...
    'events.tsv columns start with onset, duration, trial_type, value, sample');
col = @(name) ev.rows(:, strcmp(ev.header, name));
onsets = str2double(col('onset_from_run_start'));
check(all(diff(onsets) > 0) && onsets(1) == 0, 'events are in time order from the first block start');
types = col('trial_type');
values = str2double(col('value'));
check(strcmp(types{1}, 'block_start') && values(1) == 228 && strcmp(types{end}, 'block_end'), ...
    'first row is a block start (KIT 228), last row a block end');
isCue = ismember(types, {'cue_left', 'cue_right'});
check(sum(isCue) == 128 && all(strcmp(strcat('cue_', col('cue_side')), types) == isCue), ...
    'cue rows carry the cue side that their trigger channel encodes');
isResp = strcmp(types, 'response');
check(sum(isResp) == nPress && all(abs(str2double(ev.rows(isResp, strcmp(ev.header, 'trigger_delay'))) - 0.012) < 1e-6), ...
    'response rows carry the press-to-trigger delay');
js = jsondecode(fileread(paths.eventsJson));
check(strcmp(js.TriggerMode, 'single_channel') && js.ExpectedTriggerCounts.KIT228 == 8 && ...
    js.ExpectedTriggerCounts.KIT224 + js.ExpectedTriggerCounts.KIT225 == 128 && ...
    js.ExpectedTriggerCounts.KIT230 == nPress && js.RunComplete, ...
    'events.json has the trigger map and expected counts');
check(all(isfield(js, ev.header)), 'every events.tsv column is described in events.json');
check(js.Performance.Hits == sum(T.is_target) && js.Performance.Misses == 0, ...
    'performance summary counts the hits');
beh = readTsv(paths.beh);
jb = jsondecode(fileread(paths.behJson));
check(size(beh.rows, 1) == 128 && all(isfield(jb, beh.header)), ...
    'beh.tsv has one row per trial and every column is described in beh.json');
check(all(strcmp(beh.rows(:, strcmp(beh.header, 'timing_ok')), '1')), ...
    'simulated timing passes the timing checks');
pressTable = readTsv(paths.presses);
check(size(pressTable.rows, 1) == nPress, 'every button press is listed in sourcedata');
jm = jsondecode(fileread(paths.taskMegJson));
check(strcmp(jm.TaskName, 'attentionworden') && ~isempty(jm.Instructions), ...
    'task-attentionworden_meg.json has TaskName, TaskDescription and Instructions');
info = dir(paths.snapshot);
check(~isempty(info) && info.bytes < 5e6, 'MATLAB snapshot is saved and small');
check(worden_next_run(root, 'T01', '01', cfg) == 2, 'the next run number is 2 after run 1');

fprintf('All %d checks passed.\n', nChecks);
end

function t = readTsv(filePath)
lines = regexp(strtrim(fileread(filePath)), '\r?\n', 'split');
t.header = strsplit(lines{1}, sprintf('\t'));
t.rows = cell(numel(lines) - 1, numel(t.header));
for k = 2:numel(lines)
    t.rows(k - 1, :) = strsplit(lines{k}, sprintf('\t'));
end
end
