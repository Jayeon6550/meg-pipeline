function self_test()
%SELF_TEST Headless checks of the attention task (no Psychtoolbox needed).
%
%   main('validate')   or   self_test
%
% Checks the configuration, the trigger map, the trial schedule and the
% output writers by simulating a full run into a temporary folder.

fprintf('attention_task_improved self-test\n');
nChecks = 0;
    function check(condition, message)
        nChecks = nChecks + 1;
        if ~condition
            error('Attention:SelfTestFailed', 'FAILED: %s', message);
        end
        fprintf('  ok  %s\n', message);
    end

% ---- configuration ---------------------------------------------------------
cfg = attention_config();
check(cfg.isProduction && strcmp(cfg.outputRootName, 'data'), ...
    'default options are a production run saved in data/');
check(cfg.design.nTargetsPerBlock == 462, '462 targets per 10-minute block, as in the original');
check(abs(cfg.design.targetDuration + cfg.design.delayInBetween - 1.3) < 1e-12, ...
    'target onset every 1.3 s');
check(isequal(cfg.stimulus.targetColorRgba, [0 0 0 0.06 * 255]) && ...
    cfg.stimulus.targetSizePx == 30 && cfg.stimulus.cueSizePx == 35 && ...
    isequal(cfg.stimulus.backgroundRgb, [127.5 127.5 127.5]), ...
    'stimulus constants equal the original task');
testOptions = {struct('useDataPixx', false), struct('fullScreen', false), ...
    struct('skipSyncTests', true), struct('bigTriggerPatch', true), ...
    struct('nTargetsPerBlock', 20)};
allTest = true;
for k = 1:numel(testOptions)
    c = attention_config(testOptions{k});
    allTest = allTest && ~c.isProduction && strcmp(c.outputRootName, 'data_rehearsal');
end
check(allTest, 'every test option sends the output to data_rehearsal/');
withEye = attention_config(struct('eyeTracker', 'on'));
check(withEye.isProduction, ...
    'the eye tracker does not change production status');
refused = false;
try
    attention_config(struct('nTargetsPerBlock', 7));
catch
    refused = true;
end
check(refused, 'an odd number of targets is refused');
here = fileparts(mfilename('fullpath'));
check(exist(fullfile(here, cfg.stimulus.cueFiles{1}), 'file') == 2 && ...
    exist(fullfile(here, cfg.stimulus.cueFiles{2}), 'file') == 2, 'cue images are present');

% ---- trigger map -------------------------------------------------------------
tm = attention_trigger_map();
check(isequal(tm.channels(1:4)', 224:227) && isequal(tm.rgb(1:4, :), ...
    [4 0 0; 16 0 0; 64 0 0; 0 1 0]), 'channels 224-227 keep the original trial types and colours');
% pixel mode: red bits 0-7 -> DOUT 0-7, green -> 8-15; KIT 224 + k = DOUT 2k + 2
bits = tm.rgb(:, 1) + 256 * tm.rgb(:, 2) + 65536 * tm.rgb(:, 3);
check(isequal(log2(bits)', 2 * (tm.channels' - 224) + 2), ...
    'each event raises exactly one trigger line, the one of its KIT channel');
check(numel(unique(tm.xdat)) == numel(tm.xdat) && ...
    ~any(ismember(tm.xdat, [cfg.eyelink.xdatRecordingStart cfg.eyelink.xdatRecordingEnd])), ...
    'EyeLink xDAT codes are unique');

% ---- schedule ------------------------------------------------------------------
rng(1);
sch = attention_build_schedule(cfg, tm);
n = cfg.design.nTargetsPerBlock;
check(numel(sch.event_index) == 2 * (n + 2), 'two blocks of cue + 462 targets + block end');
count = @(ch) sum(sch.trigger_channel == ch);
check(count(224) == n / 2 && count(225) == n / 2 && count(226) == n / 2 && ...
    count(227) == n / 2, '231 targets on each of the channels 224-227');
check(count(228) == 1 && count(229) == 1 && count(230) == 2, ...
    'one cue per block (228, 229) and one block end per block (230)');
b1 = sch.block == 1;
check(all(strcmp(sch.attended_side(b1), 'left')) && all(strcmp(sch.attended_side(~b1), 'right')), ...
    'block 1 attends left, block 2 attends right');
isTarget = sch.trial_index > 0;
okSide = all(strcmp(sch.target_side(isTarget & ismember(sch.trigger_channel, [224 226])), 'right')) && ...
    all(strcmp(sch.target_side(isTarget & ismember(sch.trigger_channel, [225 227])), 'left'));
check(okSide, 'target side matches the trigger channel');
t1 = sch.planned_onset_from_block_start(b1 & isTarget);
check(abs(t1(1) - 3.0) < 1e-9 && max(abs(diff(t1) - 1.3)) < 1e-9, ...
    'first target 3.0 s after block start, then every 1.3 s');
sides = sch.target_side(b1 & isTarget);
check(~isequal(sides, sort(sides)), 'target order is shuffled');
one = attention_build_schedule(attention_config(struct('blocks', 'right', 'nTargetsPerBlock', 10)), tm);
check(numel(one.event_index) == 12 && one.trigger_channel(1) == 229 && ...
    all(ismember(one.trigger_channel(2:11), [226 227])), 'single attend-right block uses 229, 226, 227, 230');

% ---- outputs of a simulated run ---------------------------------------------------
root = tempname;
cleaner = onCleanup(@() rmdir(root, 's')); %#ok<NASGU>
paths = attention_bids_paths(root, 'sub-T01', '01', 1, cfg, true);
check(strcmp(paths.base, 'sub-T01_ses-01_task-attention_run-01'), 'BIDS file name');
check(numel(paths.edfHostName) <= 12 && strcmp(paths.edfHostName, 'AT010101.edf'), ...
    'EyeLink host file name has at most 8 characters');
long = attention_bids_paths(root, 'participant123', 'session9', 12, cfg, false);
check(numel(long.edfHostName) == 12, 'long labels are shortened for the EyeLink host');
badLabel = false;
try
    attention_bids_label('P_01', 'sub');
catch
    badLabel = true;
end
check(badLabel, 'a subject label with "_" is refused');

ifi = 1 / 120;
S = struct('cfg', cfg, 'triggerMap', tm, 'schedule', sch, 'rngState', rng, ...
    'errorReport', '', 'eyeInfo', struct('mode', 'off'), ...
    'hardwareInfo', struct('datapixx_opened', true), ...
    'displayInfo', struct('ifi', ifi, 'measured_fps', 120), ...
    'runInfo', struct('run_start_vbl', 100, 'operating_system', 'test', ...
    'psychtoolbox_version', 'test'));
attention_write_outputs(paths, 'initialized', S);
ev0 = readTsv(paths.events);
check(isempty(ev0.rows), 'no event rows before anything was shown');
% simulate: block 2 starts 20 s after block 1 ends
blockStart = 100 + (sch.block - 1) * (cfg.design.blockSeconds + 20);
sch.block_start_vbl = blockStart;
sch.onset_vbl = blockStart + sch.planned_onset_from_block_start;
sch.trigger_off_vbl = sch.onset_vbl + ifi;
sch.offset_vbl = sch.onset_vbl + sch.planned_duration;
sch.presented(:) = true;
sch.trigger_emitted(:) = true;
sch.status(:) = {'completed'};
S.schedule = sch;
attention_write_outputs(paths, 'completed', S);
ev = readTsv(paths.events);
check(size(ev.rows, 1) == 2 * (n + 2), 'events.tsv has one row per trigger pulse');
check(isequal(ev.header(1:5), {'onset', 'duration', 'trial_type', 'value', 'sample'}), ...
    'events.tsv columns start with onset, duration, trial_type, value, sample');
check(all(strcmp(ev.rows(:, 1), 'n/a')), 'onset is n/a until filled from the recording');
check(strcmp(ev.rows{1, 3}, 'cue_attend_left') && strcmp(ev.rows{1, 4}, '228') && ...
    strcmp(ev.rows{end, 3}, 'block_end'), 'first row is the attend-left cue, last row a block end');
onsetCol = find(strcmp(ev.header, 'onset_from_run_start'));
onsets = str2double(ev.rows(:, onsetCol));
check(all(diff(onsets) > 0) && abs(onsets(1) - 1.5) < 1e-6, 'events are in time order from the run start');
js = jsondecode(fileread(paths.eventsJson));
check(strcmp(js.TriggerMode, 'single_channel') && js.ExpectedTriggerCounts.KIT224 == n / 2 && ...
    js.ExpectedTriggerCounts.KIT230 == 2 && js.RunComplete, 'events.json has the trigger map and expected counts');
check(all(isfield(js, ev.header)), 'every events.tsv column is described in events.json');
beh = readTsv(paths.beh);
jb = jsondecode(fileread(paths.behJson));
check(all(isfield(jb, beh.header)), 'every beh.tsv column is described in beh.json');
okCol = find(strcmp(beh.header, 'onset_timing_ok'));
check(all(strcmp(beh.rows(:, okCol), '1')), 'simulated timing passes the timing checks');
jm = jsondecode(fileread(paths.taskMegJson));
check(strcmp(jm.TaskName, 'attention') && ~isempty(jm.TaskDescription) && ~isempty(jm.Instructions), ...
    'task-attention_meg.json has TaskName, TaskDescription and Instructions');
info = dir(paths.snapshot);
check(~isempty(info) && info.bytes < 5e6, 'MATLAB snapshot is saved and small');
check(attention_next_run(root, 'T01', '01', cfg) == 2, 'the next run number is 2 after run 1');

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
