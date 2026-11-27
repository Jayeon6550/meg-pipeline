function self_test()
%SELF_TEST Headless checks for the button-press task (no PTB needed).
%   self_test    or    main('validate')

fprintf('Button-press task self-test\n');
isOctave = exist('OCTAVE_VERSION', 'builtin') ~= 0;
seedRandom(20261015);

% ---- 1. Trigger map ---------------------------------------------------
tm = button_lr_trigger_map();
allCh = [tm.channels(:); tm.press.channel(:); tm.runStart.channel; tm.runEnd.channel];
assert(isequal(allCh', [224 225 226 227 228 229]), 'Channels 224-229.');
assert(isequal([tm.rgb; tm.press.rgb; tm.runStart.rgb; tm.runEnd.rgb], ...
    [4 0 0; 16 0 0; 64 0 0; 0 1 0; 0 4 0; 0 16 0]), 'Lab RGB codes.');
assert(isequal(tm.press.hand(:)', {'left', 'right'}), 'Press hands.');
pass('trigger map (cues 224/225, presses 226/227, run 228/229)');

% ---- 2. Presets and limits ------------------------------------------------
cfg = button_lr_config('production');
assert(cfg.useDataPixx && cfg.fullScreen && cfg.expectedRefreshHz == 120, 'Prod.');
for m = {'nohardware', 'debug'}
    c = button_lr_config(m{1});
    assert(~c.useDataPixx && strcmp(c.outputRootName, 'data_rehearsal'), m{1});
end
assert(isequal(cfg.dinHand, [repmat({'right'}, 1, 5), repmat({'left'}, 1, 5)]), ...
    'Bits 0-4 right box, 5-9 left box (lab mapping).');
[ok, problems, d] = button_lr_check_params(cfg.defaults, cfg);
assert(ok, 'Defaults: %s', strjoin(problems, '; '));
assert(abs(d.totalSeconds - (2 + 80 * 3.5)) < 1e-9 && ...
    strcmp(button_lr_format_duration(d.totalSeconds), '4 min 42 s'), 'Run length.');
bad = {'cueContrast', 0.9; 'cueSizeDeg', 7; 'soaMinSeconds', 1.0; ...
    'responseWindowSeconds', 3.0; 'responseWindowSeconds', 0.3; ...
    'cueSeconds', 0.1; 'nTrials', 81; 'nTrials', int16(10); 'soaMaxSeconds', 2.5};
for k = 1:size(bad, 1)
    p = cfg.defaults;
    p.(bad{k, 1}) = bad{k, 2};
    assert(~button_lr_check_params(p, cfg), 'Must refuse %s=%g', bad{k, 1}, ...
        double(bad{k, 2}));
end
pass(sprintf('presets, limits, default run length 4 min 42 s, %d refusals', size(bad, 1)));

% ---- 3. DIN decoding ----------------------------------------------------
[pr, last] = button_lr_decode_din(0, [1, 0, 2^5, 2^5 + 2^2, 0], 10:14, cfg);
assert(numel(pr) == 3 && last == 0, 'Three rising edges.');
assert(pr(1).bit == 0 && strcmp(pr(1).hand, 'right') && strcmp(pr(1).button, ...
    'right box red') && pr(1).time == 10, 'Right red press.');
assert(pr(2).bit == 5 && strcmp(pr(2).hand, 'left') && pr(2).time == 12, 'Left red.');
assert(pr(3).bit == 2 && strcmp(pr(3).button, 'right box green') && pr(3).time == 13, ...
    'Second button while the first is held.');
[pr] = button_lr_decode_din(2^10, 2^10 + 2^11, 1, cfg);
assert(isempty(pr), 'Bits outside 0-9 ignored.');
c2 = cfg; c2.buttonActiveHigh = false;
pr = button_lr_decode_din(1023, [1022, 1023], [1 2], c2);
assert(numel(pr) == 1 && pr(1).bit == 0 && pr(1).time == 1, 'Active-low option.');
pass('DIN decoding: rising edges, held buttons, masking, polarity');

% ---- 4. Press classification ----------------------------------------------
cue = [10; 13; NaN];
hands = {'left'; 'right'; 'left'};
resp = [false; false; false];
[t, ty, co, rt] = button_lr_classify_press(9, 'left', cue, hands, 1.5, resp);
assert(t == 0 && strcmp(ty, 'outside') && isnan(co) && isnan(rt), 'Before first cue.');
[t, ty, co, rt] = button_lr_classify_press(10.4, 'left', cue, hands, 1.5, resp);
assert(t == 1 && strcmp(ty, 'first') && co == 1 && abs(rt - 0.4) < 1e-12, 'Correct.');
[t, ty, co] = button_lr_classify_press(10.6, 'right', cue, hands, 1.5, [true; false; false]);
assert(t == 1 && strcmp(ty, 'extra') && co == 0, 'Extra press, wrong hand.');
[t, ty] = button_lr_classify_press(11.6, 'left', cue, hands, 1.5, resp);
assert(t == 0 && strcmp(ty, 'outside'), 'After the window.');
[t, ty, co] = button_lr_classify_press(13.2, 'left', cue, hands, 1.5, resp);
assert(t == 2 && strcmp(ty, 'first') && co == 0, 'Wrong hand response.');
pass('press classification: first / extra / outside, correct, RT');

% ---- 5. Cue images --------------------------------------------------------
[polys, color, imgs, info] = button_lr_make_cue(cfg.defaults, cfg, 30);
assert(isequal(color, round(128 * 0.6) * [1 1 1]), 'Arrow grey = bg * (1 - contrast).');
halfLength = cfg.defaults.cueSizeDeg * 30 / 2;
assert(abs(max(polys{2}(:, 1)) - halfLength) < 1e-9 && ...
    abs(min(polys{1}(:, 1)) + halfLength) < 1e-9, ...
    'Arrow length = cue size; tips point right/left.');
for k = 1:2
    img = double(imgs{k}(:, :, 1));
    arrow = img == color(1);
    [~, cols] = find(arrow);
    tipSide = mean(cols) - (size(img, 2) + 1) / 2;    % head is heavier
    if k == 1
        assert(tipSide < 0, 'Left arrow mass on the left.');
    else
        assert(tipSide > 0, 'Right arrow mass on the right.');
    end
    dot = imgs{k}(:, :, 1) == cfg.fixationColor(1) & imgs{k}(:, :, 2) == 0;
    assert(any(dot(:)), 'Fixation dot drawn.');
end
assert(abs(info.weberContrast + 0.4) < 0.01, 'Weber contrast -0.4.');
pass('cue: arrow geometry, direction, contrast, fixation dot');

% ---- 6. Schedule ---------------------------------------------------------
for nTrials = [2 10 80 400]
    for it = 1:30
        p = cfg.defaults;
        p.nTrials = nTrials;
        sch = button_lr_build_schedule(p, cfg, tm);
        ci = sch.condition_index;
        assert(sum(ci == 1) == nTrials / 2 && longestRun(ci) <= 3, 'Balance/run.');
        assert(abs(sum(sch.soa_seconds) - nTrials * 3.5) < 1e-9, 'Exact length.');
        assert(isequal(sch.cue_hand, tm.hands(ci)), 'Cue hand.');
    end
end
pass('schedule: balanced, <= 3 repeats, uniform SOA jitter, exact length');

% ---- 7. Outputs ------------------------------------------------------------
root = tempname();
cleanupRoot = onCleanup(@() removeTree(root, isOctave)); %#ok<NASGU>
dbg = button_lr_config('debug');
for runNumber = 1:2
    complete = runNumber == 1;
    state = fakeRun(dbg, tm, runNumber, info, complete);
    paths = button_lr_bids_paths(root, 'T01', '01', runNumber, dbg, true);
    if complete
        status = 'completed';
    else
        status = 'aborted';
    end
    button_lr_write_outputs(paths, status, state);
    [h, rows] = readTsv(paths.events);
    col = @(name) cellfun(@(r) r{strcmp(h, name)}, rows, 'UniformOutput', false);
    tt = col('trial_type');
    ch = str2double(col('channel'));
    rel = str2double(col('onset_from_run_start'));
    dly = str2double(col('trigger_delay'));
    rtype = col('response_type');
    assert(all(diff(rel) > 0), 'Rows sorted by pulse time.');
    map = containers.Map({'cue_left', 'cue_right', 'press_left', 'press_right', ...
        'run_start', 'run_end'}, {224, 225, 226, 227, 228, 229});
    for r = 1:numel(rows)
        assert(ch(r) == map(tt{r}), 'trial_type/channel.');
        if strncmp(tt{r}, 'press', 5)
            assert(dly(r) > 0, 'Press trigger_delay > 0.');
            assert(any(strcmp(rtype{r}, {'first', 'extra', 'outside'})), 'Type.');
        else
            assert(dly(r) == 0, 'Cue/run trigger_delay 0.');
        end
    end
    nDrawn = sum(state.presses.trigger_drawn);
    assert(numel(rows) == 1 + sum(state.schedule.presented) + nDrawn + double(complete), ...
        'Rows = pulses (undrawn press triggers excluded).');
    assert(strcmp(tt{end}, 'run_end') == complete, 'run_end only when complete.');
    sc = jsondecode(fileread(paths.eventsJson));
    for c = 224:229
        assert(sc.ExpectedTriggerCounts.(sprintf('KIT%d', c)) == sum(ch == c), 'Counts.');
    end
    assert(all(ismember(h, fieldnames(sc))) && sc.RunComplete == complete, 'Sidecar.');
    [bh, br] = readTsv(paths.beh);
    bj = jsondecode(fileread(paths.behJson));
    assert(numel(br) == 4 && all(ismember(bh, fieldnames(bj))), 'beh.');
    [~, pr] = readTsv(paths.pressLog);
    assert(numel(pr) == numel(state.presses.press_index), 'Press log has every press.');
end
pass('BIDS outputs: pulses sorted, press delays, counts, aborted run, press log');
fprintf('All button-press self-tests passed.\n');
end

% -------------------------------------------------------------------------
function state = fakeRun(cfg, tm, runNumber, cueInfo, complete)
p = cfg.defaults;
p.nTrials = 4;
[~, ~, derived] = button_lr_check_params(p, cfg);
sch = button_lr_build_schedule(p, cfg, tm);
[sch, pr] = button_lr_init_results(sch, cfg);
t0 = 1000;
sch.presented(:) = true;
sch.trigger_emitted(:) = true;
sch.cue_onset_vbl = t0 + sch.planned_onset_from_run_start;
sch.actual_cue_duration(:) = 0.5;
sch.correct = [1; 0; NaN; 1];
sch.response_time = [0.4; 0.5; NaN; 0.45];
sch.response_button = {'left box red'; 'left box red'; 'n/a'; 'right box red'};
% presses: trial 1 correct, trial 2 wrong hand, outside press, trial 4 correct
pt = [sch.cue_onset_vbl(1) + 0.4; sch.cue_onset_vbl(2) + 0.5; ...
    sch.cue_onset_vbl(3) + 2.0; sch.cue_onset_vbl(4) + 0.45];
pr.press_index = (1:4)';
pr.press_time = pt;
pr.press_from_run_start = pt - t0;
pr.hand = {'left'; 'left'; 'right'; 'right'};
pr.button = {'left box red'; 'left box red'; 'right box blue'; 'right box red'};
pr.din_bit = [5; 5; 3; 0];
pr.presentation_index = [1; 2; 0; 4];
pr.response_type = {'first'; 'first'; 'outside'; 'first'};
pr.correct = [1; 0; NaN; 1];
pr.response_time = [0.4; 0.5; NaN; 0.45];
pr.trigger_channel = [226; 226; 227; 227];
pr.trigger_drawn = true(4, 1);
pr.trigger_emitted = true(4, 1);
pr.trigger_vbl = pt + 0.012;
pr.trigger_marker = NaN(4, 1);
pr.trigger_delay = 0.012 * ones(4, 1);
pr.trigger_pulse_duration = (1 / 120) * ones(4, 1);
runEnd = sch.cue_onset_vbl(end) + sch.soa_seconds(end);
if ~complete
    sch.presented(4) = false;
    pr.trigger_drawn(4) = false;   % press logged but its trigger never drawn
end
runInfo = struct('subject', 'T01', 'session', '01', 'run', runNumber, ...
    'created_at', '2026-10-15T12:00:00', 'run_start_drawn', true, ...
    'run_start_emitted', true, 'run_start_vbl', t0, 'run_end_drawn', complete, ...
    'run_end_emitted', complete, 'run_end_vbl', runEnd, ...
    'response_clock', 'test', 'response_device', 'test');
state = struct('cfg', cfg, 'params', p, 'derived', derived, 'runInfo', runInfo, ...
    'displayInfo', struct('ifi', 1 / 120), 'hardwareInfo', struct('requested', false), ...
    'triggerMap', tm, 'cueInfo', cueInfo, 'schedule', sch, 'presses', pr, ...
    'rngStateBeforeSchedule', [], 'rngStateAfterSchedule', [], ...
    'currentTrial', 4, 'errorReport', '');
end

function [header, rows] = readTsv(path)
lines = regexp(fileread(path), '\r?\n', 'split');
lines = lines(~cellfun(@isempty, lines));
header = strsplit(lines{1}, sprintf('\t'));
rows = cellfun(@(l) strsplit(l, sprintf('\t')), lines(2:end), 'UniformOutput', false);
for r = 1:numel(rows)
    assert(numel(rows{r}) == numel(header), 'Ragged TSV row %d.', r);
end
end

function n = longestRun(x)
n = 1; current = 1;
for k = 2:numel(x)
    if x(k) == x(k - 1)
        current = current + 1; n = max(n, current);
    else
        current = 1;
    end
end
end

function seedRandom(seed)
try
    rng(seed, 'twister');
catch
    rand('twister', seed); %#ok<RAND>
end
end

function removeTree(root, isOctave)
if exist(root, 'dir') == 7
    if isOctave
        confirm_recursive_rmdir(false);
    end
    rmdir(root, 's');
end
end

function pass(message)
fprintf('  PASS  %s\n', message);
end
