function self_test()
%SELF_TEST Headless checks: safety limits, triggers, images, schedule, BIDS.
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
assert(tm.offset.channel == 226 && isequal(tm.offset.rgb, [64 0 0]), ...
    'Pattern offset must be KIT 226 = RGB [64 0 0].');
assert(tm.runEnd.channel == 229 && isequal(tm.runEnd.rgb, [0 16 0]), ...
    'Run end must be KIT 229 = RGB [0 16 0].');
allCh = [tm.channels(:); tm.offset.channel; tm.runStart.channel; ...
    tm.runEnd.channel];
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
assert(2 / s.minSoaSeconds < 3, ...
    'Luminance transitions must stay below 3 per second.');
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
assert(abs(d.totalSeconds - (2 + 120 * 2)) < 1e-9, 'Default run length.');
assert(strcmp(flipped_squares_format_duration(d.totalSeconds), ...
    '4 min 02 s'), 'Duration text.');
assert(strcmp(flipped_squares_format_duration(45), '45 s'), 'Short text.');
pass('presets, safety limits, default run length (4 min 02 s)');

% ---- 3. Unsafe or invalid parameters are refused -----------------------
bad = {
    'contrast', 0.9, 'contrast above limit'
    'contrast', 1.0, 'full contrast'
    'isiSeconds', 0.4, 'ISI below minimum'
    'checksPerSide', 5, 'odd checks (luminance change)'
    'checksPerSide', 10, 'too many checks'
    'squareSizeDeg', 13, 'square too large'
    'nTrials', 121, 'odd trial count'
    'nTrials', 0, 'zero trials'
    'nTrials', 2.5, 'fractional trials'
    'rampSeconds', 0.3, 'ramp too long'
    'stimulusSeconds', 0.1, 'stimulus too short'
    'stimulusSeconds', NaN, 'non-numeric'};
for k = 1:size(bad, 1)
    p = cfg.defaults;
    p.(bad{k, 1}) = bad{k, 2};
    assert(~flipped_squares_check_params(p, cfg), ...
        'Must refuse: %s', bad{k, 3});
end
p = cfg.defaults; p.squareSizeDeg = 3.5; p.checksPerSide = int8(4);
assert(~flipped_squares_check_params(p, cfg), 'Must refuse integer classes.');
p = cfg.defaults; p.nTrials = int32(20);
assert(~flipped_squares_check_params(p, cfg), 'Must refuse int32 trials.');
p = cfg.defaults; p.contrast = true;
assert(~flipped_squares_check_params(p, cfg), 'Must refuse logicals.');
p = cfg.defaults; p.rampSeconds = 0.004;            % < 1 frame at 120 Hz
assert(~flipped_squares_check_params(p, cfg), 'Must refuse sub-frame ramp.');
p = cfg.defaults; p.squareSizeDeg = 5; p.checksPerSide = 8;   % 0.625 deg checks
assert(~flipped_squares_check_params(p, cfg), 'Must refuse small checks.');
p = cfg.defaults; p.stimulusSeconds = 0.2; p.rampSeconds = 0.1;
assert(~flipped_squares_check_params(p, cfg), 'Ramp must fit stimulus.');
p = cfg.defaults; p.stimulusSeconds = 0.3; p.isiSeconds = 0.6;
p.rampSeconds = 0;                                   % 0.9 s SOA
assert(~flipped_squares_check_params(p, cfg), 'Must refuse > 1 onset/s.');
p = cfg.defaults; p.nTrials = 600;                   % 1202 s > 15 min
assert(~flipped_squares_check_params(p, cfg), 'Must refuse > 15 min.');
p = cfg.defaults; p.nTrials = 10; p.stimulusSeconds = 0.3;
p.isiSeconds = 0.7; p.rampSeconds = 0;               % exactly 1 onset/s
assert(flipped_squares_check_params(p, cfg), 'Boundary SOA 1 s allowed.');
pass(sprintf('%d unsafe/invalid parameter sets refused', size(bad, 1) + 8));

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
pass('images: polarity flip, constant mean luminance, contrast, gamma');

% ---- 5. Schedule --------------------------------------------------------
for nTrials = [2 4 10 120 450]
    for iteration = 1:40
        p = cfg.defaults;
        p.nTrials = nTrials;
        sch = flipped_squares_build_schedule(p, cfg, tm);
        ci = sch.condition_index;
        assert(numel(ci) == nTrials, 'Schedule length.');
        assert(sum(ci == 1) == nTrials / 2 && sum(ci == 2) == nTrials / 2, ...
            'Balanced A/B.');
        assert(longestRun(ci) <= cfg.maxConditionRun, 'Max run length.');
        assert(isequal(sch.trigger_channel, tm.channels(ci)), ...
            'Trigger channel follows the pattern.');
        soa = p.stimulusSeconds + p.isiSeconds;
        assert(abs(sch.planned_onset_from_run_start(1) - ...
            cfg.preRunBaselineSeconds) < 1e-12, 'First onset after baseline.');
        assert(all(abs(diff(sch.planned_onset_from_run_start) - soa) < 1e-9), ...
            'Onsets on a fixed SOA grid.');
    end
end
pass('schedule: balanced, <= 3 repeats, fixed SOA grid (200 schedules)');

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
        % Aborted while trial 5 was on screen: trial 5 has an onset but no
        % offset trigger; trials 6+ were never shown; no run_end.
        state.schedule.presented(6:end) = false;
        state.schedule.actual_stimulus_duration(5:end) = NaN;
        state.schedule.offset_trigger_vbl(5:end) = NaN;
        state.schedule.offset_trigger_emitted(5:end) = false;
        state.schedule.status(6:end) = {'pending'};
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
    nOffsets = sum(isfinite(state.schedule.offset_trigger_vbl));
    complete = runNumber == 1;
    assert(numel(rows) == 1 + nPresented + nOffsets + double(complete), ...
        'One row per trigger pulse (run start, onsets, offsets, run end).');
    col = @(name) cellfun(@(r) r{strcmp(header, name)}, rows, ...
        'UniformOutput', false);
    assert(all(strcmp(col('onset'), 'n/a')) && all(strcmp(col('sample'), ...
        'n/a')), 'Onset/sample are n/a (filled in preprocessing).');
    tt = col('trial_type');
    ch = str2double(col('channel'));
    val = str2double(col('value'));
    pat = col('pattern');
    pidx = str2double(col('presentation_index'));
    rel = str2double(col('onset_from_run_start'));
    assert(strcmp(tt{1}, 'run_start') && ch(1) == 228, 'Run start row.');
    assert(isequal(ch, val), 'value equals KIT channel.');
    assert(all(diff(rel) > 0), 'Rows must be in time order.');
    assert(strcmp(tt{end}, 'run_end') == complete, ...
        'run_end only (and last) for a completed run.');
    nameOf = containers.Map({'pattern_a', 'pattern_b', 'pattern_offset', ...
        'run_start', 'run_end'}, {224, 225, 226, 228, 229});
    for r = 1:numel(rows)
        assert(ch(r) == nameOf(tt{r}), 'trial_type/channel mismatch.');
        if strcmp(tt{r}, 'pattern_offset')
            assert(strcmp(tt{r - 1}(1:8), 'pattern_') && ...
                pidx(r - 1) == pidx(r) && strcmp(pat{r - 1}, pat{r}), ...
                'Offset must follow its own onset and name its pattern.');
        elseif any(strcmp(tt{r}, {'pattern_a', 'pattern_b'}))
            assert(strcmp(pat{r}, tt{r}(end)), 'pattern column.');
        end
    end
    assert(sum(strcmp(tt, 'pattern_offset')) == nOffsets, 'Offset rows.');
    dur = col('duration');
    if runNumber == 2
        onsetRows = find(~cellfun(@isempty, regexp(tt, '^pattern_[ab]$')));
        assert(strcmp(dur{onsetRows(end)}, 'n/a'), ...
            'Interrupted duration is n/a.');
        assert(strcmp(tt{end}, 'pattern_b') || strcmp(tt{end}, 'pattern_a'), ...
            'Aborted run ends with the interrupted onset (no offset/run_end).');
    end
    sidecar = jsondecode(fileread(paths.eventsJson));
    assert(strcmp(sidecar.TriggerMode, 'single_channel'), 'TriggerMode.');
    assert(strcmp(sidecar.RunStatus, status), 'RunStatus.');
    assert(sidecar.RunComplete == complete, 'RunComplete flag.');
    for c = [224 225 226 228 229]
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
    assert(numel(behRows) == 12, 'beh.tsv has one row per planned trial.');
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
function state = fakeRun(cfg, tm, nTrials, runNumber)
p = cfg.defaults;
p.nTrials = nTrials;
[~, ~, derived] = flipped_squares_check_params(p, cfg);
sch = flipped_squares_build_schedule(p, cfg, tm);
sch = flipped_squares_init_results(sch, cfg);
[~, ~, info] = flipped_squares_make_images(p, cfg, 155);
names = {'task-flippedsquares/a.png'; 'task-flippedsquares/b.png'};
sch.stim_file = names(sch.condition_index);
ifi = 1 / 120;
t0 = 1000;
sch.planned_onset_vbl = t0 + sch.planned_onset_from_run_start;
sch.planned_offset_vbl = t0 + sch.planned_offset_from_run_start;
sch.actual_onset_vbl = sch.planned_onset_vbl + 0.0001;
sch.actual_onset_from_run_start = sch.actual_onset_vbl - t0;
sch.onset_error_ms = 0.1 * ones(nTrials, 1);
sch.trigger_off_vbl = sch.actual_onset_vbl + ifi;
sch.actual_trigger_pulse_duration = ifi * ones(nTrials, 1);
sch.actual_offset_vbl = sch.planned_offset_vbl + 0.0001;
sch.actual_stimulus_duration = sch.actual_offset_vbl - sch.actual_onset_vbl;
sch.actual_isi_duration = p.isiSeconds * ones(nTrials, 1);
sch.presented(:) = true;
sch.status(:) = {'completed'};
sch.stimulus_timing_ok(:) = true;
sch.isi_timing_ok(:) = true;
sch.trigger_pulse_timing_ok(:) = true;
sch.n_flips(:) = 8;
sch.offset_trigger_vbl = sch.actual_offset_vbl - 0.05;
sch.offset_trigger_off_vbl = sch.offset_trigger_vbl + ifi;
sch.actual_offset_trigger_pulse_duration = ifi * ones(nTrials, 1);
sch.offset_trigger_pulse_timing_ok(:) = true;
sch.offset_trigger_emitted(:) = true;
sch.trigger_emitted(:) = true;

runInfo = struct('subject', 'T01', 'session', '01', 'run', runNumber, ...
    'created_at', '2026-10-15T12:00:00', 'run_start_drawn', true, ...
    'run_start_emitted', true, 'run_start_vbl', t0, ...
    'run_end_drawn', true, 'run_end_emitted', true, ...
    'run_end_vbl', sch.actual_offset_vbl(end) + p.isiSeconds, ...
    'operating_system', 'test', 'psychtoolbox_version', 'n/a');
state = struct('cfg', cfg, 'params', p, 'derived', derived, ...
    'runInfo', runInfo, 'displayInfo', struct('ifi', ifi), ...
    'hardwareInfo', struct('requested', false), 'triggerMap', tm, ...
    'imageInfo', info, 'schedule', sch, 'rngStateBeforeSchedule', [], ...
    'rngStateAfterSchedule', [], 'currentTrial', nTrials, 'errorReport', '');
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
