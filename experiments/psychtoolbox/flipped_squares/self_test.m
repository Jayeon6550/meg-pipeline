function self_test()
%SELF_TEST Headless checks: safety limits, triggers, images, reversal schedule, BIDS.
%
% Needs neither Psychtoolbox nor DataPixx.  Run after ANY change to the
% configuration, trigger map, stimulus generator, scheduler or writers:
%   self_test            (or  main('validate') )

fprintf('Flipped squares self-test\n');
isOctave = exist('OCTAVE_VERSION', 'builtin') ~= 0;
seedRandom(20261015);

% ---- 1. Trigger map ---------------------------------------------------
tm = flipped_squares_trigger_map();
assert(strcmp(tm.mode, 'single_channel'), 'Trigger mode must be single_channel.');
assert(isequal(tm.channels(:)', [224 225]), 'Patterns must use KIT 224/225.');
assert(isequal(tm.rgb, [4 0 0; 16 0 0]), ...
    'Pattern RGB must match general/trigger_template.m (224, 225).');
assert(tm.runStart.channel == 228 && isequal(tm.runStart.rgb, [0 4 0]), ...
    'Run start must be KIT 228 = RGB [0 4 0].');
assert(tm.fadeOut.channel == 226 && isequal(tm.fadeOut.rgb, [64 0 0]), ...
    'Fade-out must be KIT 226 = RGB [64 0 0].');
assert(tm.fadeIn.channel == 227 && isequal(tm.fadeIn.rgb, [0 1 0]), ...
    'Fade-in must be KIT 227 = RGB [0 1 0].');
assert(tm.runEnd.channel == 229 && isequal(tm.runEnd.rgb, [0 16 0]), ...
    'Run end must be KIT 229 = RGB [0 16 0].');
allCh = [tm.channels(:); tm.fadeIn.channel; tm.fadeOut.channel; ...
    tm.runStart.channel; tm.runEnd.channel];
assert(numel(unique(allCh)) == numel(allCh) && all(allCh >= 224 & ...
    allCh <= 231), 'Every event needs its own KIT channel 224-231.');
assert(isequal(tm.offRgb, [0 0 0]), 'Trigger-off pixel must be black.');
pass('trigger map');

% ---- 2. Presets and safety limits vs. photosensitivity guidance --------
cfg = flipped_squares_config('production');
assert(cfg.useDataPixx && cfg.fullScreen && ~cfg.skipSyncTests && ...
    cfg.requireExpectedRefresh && cfg.expectedRefreshHz == 120, ...
    'Production must use DataPixx, full screen, sync tests and 120 Hz.');
assert(strcmp(cfg.outputRootName, 'data'), 'Production writes to data/.');
for m = {'nohardware', 'debug'}
    c = flipped_squares_config(m{1});
    assert(~c.useDataPixx, '%s must not use DataPixx.', m{1});
    assert(strcmp(c.outputRootName, 'data_rehearsal'), ...
        '%s must not write into the production data/ folder.', m{1});
end
s = cfg.safety;
assert(s.maxReversalRateHz < 3, ...
    'Luminance changes per check must stay below 3 per second.');
assert(s.maxChecksPerSide / 2 < 5, ...
    'Fewer than 5 light-dark pairs per side are allowed.');
assert(s.requireEvenChecks, 'Even checks keep mean luminance constant.');
assert(s.maxContrast < 1, 'Full black/white contrast must not be allowed.');
maxCm = 2 * cfg.viewingDistanceCm * tand(s.maxSquareSizeDeg / 2);
assert(maxCm ^ 2 / (cfg.screenWidthCm * cfg.screenHeightCm) < 0.10, ...
    'The largest allowed square must cover < 10 % of the screen.');
assert(1 / (2 * s.minCheckSizeDeg) <= 0.5, ...
    'Spatial frequency must stay <= 0.5 cycles/deg.');
[ok, problems, d] = flipped_squares_check_params(cfg.defaults, cfg);
assert(ok, 'Defaults must pass: %s', strjoin(problems, '; '));
assert(abs(d.totalSeconds - (2 + 1 + 241 * 0.5 + 1 + 2)) < 1e-9, ...
    'Default run length.');
assert(abs(d.periodFrames - 60) < 1e-9, '2 reversals/s = 60 frames.');
assert(strcmp(flipped_squares_format_duration(d.totalSeconds), ...
    '2 min 07 s'), 'Duration text.');
assert(strcmp(flipped_squares_format_duration(45), '45 s'), 'Short text.');
pass('presets, safety limits, default run length (2 min 07 s)');

% ---- 3. Unsafe or invalid parameters are refused -----------------------
bad = {
    'contrast', 0.9, 'contrast above limit'
    'contrast', 1.0, 'full contrast'
    'reversalRateHz', 2.5, 'reversal rate above 2/s'
    'reversalRateHz', 4, '2 full cycles/s (4 reversals/s)'
    'reversalRateHz', 0.2, 'reversal rate below minimum'
    'reversalRateHz', 1.7, 'non-whole frames per reversal'
    'checksPerSide', 5, 'odd checks (luminance change)'
    'checksPerSide', 10, 'too many checks'
    'squareSizeDeg', 13, 'square too large'
    'nReversals', 121, 'odd reversal count'
    'nReversals', 0, 'zero reversals'
    'nReversals', 2.5, 'fractional reversals'
    'rampSeconds', 3.5, 'fade too long'
    'rampSeconds', 0.004, 'sub-frame fade'
    'nReversals', NaN, 'non-numeric'};
for k = 1:size(bad, 1)
    p = cfg.defaults;
    p.(bad{k, 1}) = bad{k, 2};
    assert(~flipped_squares_check_params(p, cfg), ...
        'Must refuse: %s', bad{k, 3});
end
p = cfg.defaults; p.squareSizeDeg = 3.5; p.checksPerSide = int8(4);
assert(~flipped_squares_check_params(p, cfg), 'Must refuse integer classes.');
p = cfg.defaults; p.nReversals = int32(20);
assert(~flipped_squares_check_params(p, cfg), 'Must refuse int32 reversals.');
p = cfg.defaults; p.contrast = true;
assert(~flipped_squares_check_params(p, cfg), 'Must refuse logicals.');
p = cfg.defaults; p.squareSizeDeg = 5; p.checksPerSide = 8;   % 0.625 deg checks
assert(~flipped_squares_check_params(p, cfg), 'Must refuse small checks.');
p = cfg.defaults; p.nReversals = 1200; p.reversalRateHz = 1;  % > 15 min
assert(~flipped_squares_check_params(p, cfg), 'Must refuse > 15 min.');
for rate = [2 1.5 1.2 1 0.5]
    p = cfg.defaults; p.reversalRateHz = rate; p.nReversals = 20;
    assert(flipped_squares_check_params(p, cfg), ...
        'Rate %.1f/s must be allowed.', rate);
end
p = cfg.defaults; p.rampSeconds = 0;
assert(flipped_squares_check_params(p, cfg), 'No fade must be allowed.');
% Participant profile: full screen only without epilepsy.
p = cfg.defaults;
assert(p.epilepsySafe == 1 && p.fullScreen == 0, ...
    'Default must be the epilepsy-safe square.');
p.fullScreen = 1;
[okFs, problemsFs] = flipped_squares_check_params(p, cfg);
assert(~okFs && any(~cellfun(@isempty, strfind(problemsFs, 'WITHOUT epilepsy'))), ...
    'Full screen must be refused for the epilepsy-safe profile.');
p.epilepsySafe = 0;
[okFs, problemsFs, dFs] = flipped_squares_check_params(p, cfg);
assert(okFs, 'Full screen must be allowed without epilepsy: %s', ...
    strjoin(problemsFs, '; '));
assert(dFs.fractionOfScreenArea == 1 && dFs.checkSizeDeg == p.checkSizeDeg, ...
    'Full-screen derived geometry.');
p.squareSizeDeg = 40; p.checksPerSide = 31;   % ignored in full screen
assert(flipped_squares_check_params(p, cfg), ...
    'Square settings must not matter in full screen.');
p.checkSizeDeg = 0.5;
assert(~flipped_squares_check_params(p, cfg), ...
    'Minimum check size still applies in full screen.');
p.checkSizeDeg = 2.5; p.contrast = 0.9;
assert(~flipped_squares_check_params(p, cfg), ...
    'Contrast limit still applies in full screen.');
p = cfg.defaults; p.epilepsySafe = 0;
p.squareSizeDeg = 20;
assert(~flipped_squares_check_params(p, cfg), ...
    'The square size limit still applies when not full screen.');
p = cfg.defaults; p.epilepsySafe = 0.5;
assert(~flipped_squares_check_params(p, cfg), 'epilepsySafe must be 0/1.');
pass(sprintf(['%d unsafe/invalid parameter sets refused; full screen ' ...
    'only without epilepsy'], size(bad, 1) + 12));

% ---- 4. Stimulus images -------------------------------------------------
for gamma = [1 2.2]
    for contrast = [0.05 0.4 0.6]
        for n = [2 4 8]
            c = cfg;
            c.displayGamma = gamma;
            p = cfg.defaults;
            p.contrast = contrast;
            p.checksPerSide = n;
            [A, B, info] = flipped_squares_make_images(p, c, 157);
            assert(isa(A, 'uint8') && size(A, 3) == 3, 'RGB uint8 image.');
            assert(isequal(size(A), size(B)) && ...
                size(A, 1) == info.squarePx && ...
                mod(info.squarePx, n) == 0, 'Whole number of checks.');
            assert(A(1, 1, 1) == info.lightValue && ...
                B(1, 1, 1) == info.darkValue, 'A starts light, B dark.');
            assert(all(double(A(:)) + double(B(:)) == ...
                info.lightValue + info.darkValue), ...
                'B must be the exact polarity flip of A.');
            assert(abs(info.meanLuminanceA - info.meanLuminanceB) < 1e-12, ...
                'A and B must have identical mean luminance.');
            assert(abs(info.meanLuminanceA - info.backgroundLuminance) < 0.01, ...
                'Pattern mean luminance must equal the background.');
            assert(abs(info.actualContrast - contrast) < 0.01, ...
                'Realized contrast must match the request.');
            row = double(A(1, :, 1));
            assert(sum(diff(row) ~= 0) == n - 1, 'Check count per row.');
        end
    end
end
pf = cfg.defaults; pf.epilepsySafe = 0; pf.fullScreen = 1;
for sz = {[1920 1080], [1200 800], [1921 1081]}
    for checkPx = [60 87 131]
        [A, B, info] = flipped_squares_make_images(pf, cfg, sz{1}, checkPx);
        assert(isequal([size(A, 2) size(A, 1)], sz{1}), 'Full-screen size.');
        assert(all(double(A(:)) + double(B(:)) == ...
            info.lightValue + info.darkValue), 'Exact polarity flip.');
        % Exact for an even width (projector: 1920 x 1080); a one-pixel
        % centre column/row makes odd sizes differ by ~1e-7.
        tol = 1e-12 + 1e-5 * any(mod(sz{1}, 2));
        assert(abs(info.meanLuminanceA - info.meanLuminanceB) < tol, ...
            'A and B must have identical mean luminance (full screen).');
        cx = floor(sz{1}(1) / 2) + 1; cy = floor(sz{1}(2) / 2) + 1;
        assert(A(cy, cx, 1) == info.lightValue && ...
            A(cy, cx - 1, 1) == info.darkValue, ...
            'A check corner must sit at the screen centre.');
    end
end
pass('images: polarity flip, constant mean luminance, contrast, gamma, full screen');

% ---- 5. Schedule --------------------------------------------------------
for nRev = [2 4 10 240 1200]
    for rate = [2 1]
        p = cfg.defaults;
        p.nReversals = nRev;
        p.reversalRateHz = rate;
        sch = flipped_squares_build_schedule(p, cfg, tm);
        ci = sch.condition_index;
        assert(numel(ci) == nRev, 'Schedule length.');
        assert(ci(1) == 2 && all(diff(ci) ~= 0), ...
            'Starts on A, so reversal 1 is to B; strict alternation.');
        assert(sum(ci == 1) == nRev / 2, 'Balanced reversals to A/B.');
        assert(isequal(sch.trigger_channel, tm.channels(ci)), ...
            'Trigger channel follows the new pattern.');
        b = sch.block;
        assert(abs(b.fade_in_from_run_start - cfg.preRunBaselineSeconds) ...
            < 1e-12, 'Fade-in after the baseline.');
        assert(abs(sch.planned_onset_from_run_start(1) - ...
            (b.full_contrast_from_run_start + 1 / rate)) < 1e-9, ...
            'First reversal one period after full contrast.');
        assert(all(abs(diff(sch.planned_onset_from_run_start) - 1 / rate) ...
            < 1e-9), 'Reversals on a fixed grid.');
        assert(abs(b.fade_out_from_run_start - ...
            sch.planned_onset_from_run_start(end) - 1 / rate) < 1e-9, ...
            'Fade-out one period after the last reversal.');
        [~, ~, d] = flipped_squares_check_params(p, cfg);
        assert(abs(b.run_end_from_run_start - d.totalSeconds) < 1e-9, ...
            'Planned run end equals the launcher run length.');
    end
end
pass('schedule: alternating, balanced, fixed reversal grid');

% ---- 6. BIDS labels and paths -------------------------------------------
assert(strcmp(flipped_squares_bids_label('sub-P01', 'sub'), 'P01'), 'Prefix.');
assert(strcmp(flipped_squares_bids_label(' 07 ', 'ses'), '07'), 'Trim.');
assert(strcmp(flipped_squares_bids_label(3, 'ses'), '03'), 'Numeric.');
for badLabel = {'P_01', 'P-01', 'P 01', ''}
    assert(throws(@() flipped_squares_bids_label(badLabel{1}, 'sub')), ...
        'Label "%s" must be refused.', badLabel{1});
end
pass('BIDS labels');

% ---- 7. Output files (completed and aborted runs) -----------------------
root = tempname();
cleanupRoot = onCleanup(@() removeTree(root, isOctave));
debugCfg = flipped_squares_config('debug');
assert(flipped_squares_next_run(root, 'T01', '01', debugCfg) == 1, ...
    'First run must be 1.');
for runNumber = 1:2
    state = fakeRun(debugCfg, tm, 12, runNumber);
    paths = flipped_squares_bids_paths(root, 'T01', '01', runNumber, ...
        debugCfg, true);
    if runNumber == 1
        status = 'completed';
    else
        status = 'aborted';
        % Aborted after reversal 5: reversal 5 has no measured interval,
        % reversals 6+ were never shown; no fade-out, no run_end.
        state.schedule.presented(6:end) = false;
        state.schedule.trigger_emitted(6:end) = false;
        state.schedule.actual_interval(5:end) = NaN;
        state.schedule.status(6:end) = {'pending'};
        state.runInfo.fade_out_drawn = false;
        state.runInfo.fade_out_emitted = false;
        state.runInfo.run_end_drawn = false;
        state.runInfo.run_end_emitted = false;
    end
    flipped_squares_write_outputs(paths, status, state);

    expectedBase = sprintf('sub-T01_ses-01_task-flippedsquares_run-%02d', ...
        runNumber);
    assert(exist(fullfile(root, 'sub-T01', 'ses-01', 'meg', ...
        [expectedBase '_events.tsv']), 'file') == 2, 'events.tsv path.');
    assert(exist(fullfile(root, 'sub-T01', 'ses-01', 'beh', ...
        [expectedBase '_beh.tsv']), 'file') == 2, 'beh.tsv path.');
    assert(exist(fullfile(root, 'sourcedata', 'sub-T01', 'ses-01', 'beh', ...
        [expectedBase '_desc-snapshot_beh.mat']), 'file') == 2, 'snapshot.');
    assert(exist(fullfile(root, 'dataset_description.json'), 'file') == 2, ...
        'dataset_description.json.');

    [header, rows] = readTsv(paths.events);
    assert(isequal(header(1:5), {'onset', 'duration', 'trial_type', ...
        'value', 'sample'}), 'BIDS column order.');
    nPresented = sum(state.schedule.presented);
    complete = runNumber == 1;
    assert(numel(rows) == 2 + nPresented + 2 * double(complete), ...
        ['One row per trigger pulse (run start, fade-in, reversals, ' ...
        'fade-out, run end).']);
    col = @(name) cellfun(@(r) r{strcmp(header, name)}, rows, ...
        'UniformOutput', false);
    assert(all(strcmp(col('onset'), 'n/a')) && all(strcmp(col('sample'), ...
        'n/a')), 'Onset/sample are n/a (filled in preprocessing).');
    tt = col('trial_type');
    ch = str2double(col('channel'));
    val = str2double(col('value'));
    pat = col('pattern');
    rel = str2double(col('onset_from_run_start'));
    assert(strcmp(tt{1}, 'run_start') && ch(1) == 228, 'Run start row.');
    assert(strcmp(tt{2}, 'pattern_fade_in') && ch(2) == 227 && ...
        strcmp(pat{2}, 'a'), 'Fade-in row (pattern A).');
    assert(isequal(ch, val), 'value equals KIT channel.');
    assert(all(diff(rel) > 0), 'Rows must be in time order.');
    assert(strcmp(tt{end}, 'run_end') == complete, ...
        'run_end only (and last) for a completed run.');
    nameOf = containers.Map({'reversal_to_a', 'reversal_to_b', ...
        'pattern_fade_in', 'pattern_fade_out', 'run_start', 'run_end'}, ...
        {224, 225, 227, 226, 228, 229});
    revRows = find(~cellfun(@isempty, regexp(tt, '^reversal_to_[ab]$')));
    assert(numel(revRows) == nPresented, 'One row per shown reversal.');
    for r = 1:numel(rows)
        assert(ch(r) == nameOf(tt{r}), 'trial_type/channel mismatch.');
    end
    for r = revRows(:)'
        assert(strcmp(pat{r}, tt{r}(end)), 'pattern column.');
    end
    assert(all(~strcmp(pat(revRows(1:end - 1)), pat(revRows(2:end)))), ...
        'Consecutive reversals alternate.');
    dur = col('duration');
    if complete
        assert(strcmp(tt{end - 1}, 'pattern_fade_out') && ...
            strcmp(pat{end - 1}, pat{revRows(end)}), ...
            'Fade-out follows the last reversal and names its pattern.');
    else
        assert(strcmp(dur{revRows(end)}, 'n/a'), ...
            'Unmeasured interval is n/a.');
        assert(strcmp(tt{end}(1:9), 'reversal_'), ...
            'Aborted run ends with the last shown reversal.');
    end
    sidecar = jsondecode(fileread(paths.eventsJson));
    assert(strcmp(sidecar.TriggerMode, 'single_channel'), 'TriggerMode.');
    assert(strcmp(sidecar.RunStatus, status), 'RunStatus.');
    assert(sidecar.RunComplete == complete, 'RunComplete flag.');
    for c = [224 225 226 227 228 229]
        key = sprintf('KIT%d', c);
        assert(sidecar.ExpectedTriggerCounts.(key) == sum(ch == c), ...
            'ExpectedTriggerCounts must match the table.');
        assert(isfield(sidecar.TriggerChannels, key), 'TriggerChannels.');
    end
    assert(abs(sidecar.TriggerToProjectorLagSeconds - 0.00836) < 1e-12, ...
        'Projector lag logged.');
    assert(all(ismember(header, fieldnames(sidecar))), ...
        'Every events column must be described in events.json.');
    [behHeader, behRows] = readTsv(paths.beh);
    assert(numel(behRows) == 12, 'beh.tsv has one row per planned reversal.');
    behJson = jsondecode(fileread(paths.behJson));
    assert(all(ismember(behHeader, fieldnames(behJson))), ...
        'Every beh column must be described in beh.json.');
    assert(flipped_squares_next_run(root, 'T01', '01', debugCfg) == ...
        runNumber + 1, 'Next free run.');
end
pass('BIDS outputs: events/beh TSV+JSON, snapshot, completed + aborted');

fprintf('All flipped squares self-tests passed.\n');
end

% -------------------------------------------------------------------------
function state = fakeRun(cfg, tm, nReversals, runNumber)
p = cfg.defaults;
p.nReversals = nReversals;
[~, ~, derived] = flipped_squares_check_params(p, cfg);
sch = flipped_squares_build_schedule(p, cfg, tm);
sch = flipped_squares_init_results(sch, cfg);
[~, ~, info] = flipped_squares_make_images(p, cfg, 155);
info.actualRampSeconds = p.rampSeconds;
names = {'task-flippedsquares/a.png'; 'task-flippedsquares/b.png'};
sch.stim_file = names(sch.condition_index);
ifi = 1 / 120;
t0 = 1000;
sch.planned_onset_vbl = t0 + sch.planned_onset_from_run_start;
sch.actual_onset_vbl = sch.planned_onset_vbl + 0.0001;
sch.actual_onset_from_run_start = sch.actual_onset_vbl - t0;
sch.onset_error_ms = 0.1 * ones(nReversals, 1);
sch.trigger_off_vbl = sch.actual_onset_vbl + ifi;
sch.actual_trigger_pulse_duration = ifi * ones(nReversals, 1);
sch.actual_interval = derived.periodSeconds * ones(nReversals, 1);
sch.presented(:) = true;
sch.status(:) = {'completed'};
sch.interval_timing_ok(:) = true;
sch.trigger_pulse_timing_ok(:) = true;
sch.trigger_emitted(:) = true;
b = sch.block;

runInfo = struct('subject', 'T01', 'session', '01', 'run', runNumber, ...
    'created_at', '2026-10-16T12:00:00', 'run_start_drawn', true, ...
    'run_start_emitted', true, 'run_start_vbl', t0, ...
    'fade_in_drawn', true, 'fade_in_emitted', true, ...
    'fade_in_vbl', t0 + b.fade_in_from_run_start, ...
    'fade_out_drawn', true, 'fade_out_emitted', true, ...
    'fade_out_vbl', t0 + b.fade_out_from_run_start, ...
    'run_end_drawn', true, 'run_end_emitted', true, ...
    'run_end_vbl', t0 + b.run_end_from_run_start, ...
    'operating_system', 'test', 'psychtoolbox_version', 'n/a');
state = struct('cfg', cfg, 'params', p, 'derived', derived, ...
    'runInfo', runInfo, 'displayInfo', struct('ifi', ifi), ...
    'hardwareInfo', struct('requested', false), 'triggerMap', tm, ...
    'imageInfo', info, 'schedule', sch, 'rngStateBeforeSchedule', [], ...
    'rngStateAfterSchedule', [], 'currentTrial', nReversals, 'errorReport', '');
end

function [header, rows] = readTsv(path)
text = fileread(path);
lines = regexp(text, '\r?\n', 'split');
lines = lines(~cellfun(@isempty, lines));
header = strsplit(lines{1}, sprintf('\t'));
rows = cellfun(@(l) strsplit(l, sprintf('\t')), lines(2:end), ...
    'UniformOutput', false);
for r = 1:numel(rows)
    assert(numel(rows{r}) == numel(header), 'Ragged TSV row %d.', r);
end
end

function n = longestRun(x)
n = 1;
current = 1;
for k = 2:numel(x)
    if x(k) == x(k - 1)
        current = current + 1;
        n = max(n, current);
    else
        current = 1;
    end
end
end

function tf = throws(fn)
tf = false;
try
    fn();
catch
    tf = true;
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
