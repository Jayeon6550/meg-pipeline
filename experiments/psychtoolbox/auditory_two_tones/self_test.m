function self_test()
%SELF_TEST Headless checks for the two-tone localizer (no PTB needed).
%   self_test    or    main('validate')

fprintf('Two-tone localizer self-test\n');
isOctave = exist('OCTAVE_VERSION', 'builtin') ~= 0;
seedRandom(20261015);

% ---- 1. Trigger map ---------------------------------------------------
tm = two_tones_trigger_map();
assert(strcmp(tm.mode, 'single_channel'), 'single_channel mode.');
assert(isequal(tm.channels(:)', [224 225]) && isequal(tm.rgb, [4 0 0; 16 0 0]), ...
    'Tones on KIT 224/225 with the lab RGB codes.');
assert(tm.offset.channel == 226 && isequal(tm.offset.rgb, [64 0 0]), 'Offset 226.');
assert(tm.runStart.channel == 228 && isequal(tm.runStart.rgb, [0 4 0]), 'Start 228.');
assert(tm.runEnd.channel == 229 && isequal(tm.runEnd.rgb, [0 16 0]), 'End 229.');
pass('trigger map');

% ---- 2. Presets, safety limits, default run length ---------------------
cfg = two_tones_config('production');
assert(cfg.useDataPixx && cfg.fullScreen && cfg.expectedRefreshHz == 120, 'Production.');
for m = {'nohardware', 'debug'}
    c = two_tones_config(m{1});
    assert(~c.useDataPixx && strcmp(c.outputRootName, 'data_rehearsal'), m{1});
end
assert(cfg.audioSampleRate == 48000 && cfg.audioChannels == 2 && ...
    cfg.audioLatencyClass >= 1, 'Lab audio route: 48 kHz stereo, low latency.');
[ok, problems, d] = two_tones_check_params(cfg.defaults, cfg);
assert(ok, 'Defaults must pass: %s', strjoin(problems, '; '));
assert(abs(d.totalSeconds - (2 + 120 * 1.4)) < 1e-9, 'Default run length.');
assert(strcmp(two_tones_format_duration(d.totalSeconds), '2 min 50 s'), 'Text.');
pass('presets, safety limits, default run length (2 min 50 s)');

% ---- 3. Refusals -----------------------------------------------------------
bad = {
    'levelDbfs', 0, 'level above cap'
    'levelDbfs', -0.5, 'level above cap'
    'rampSeconds', 0, 'no ramp (click)'
    'rampSeconds', 0.04, 'ramp > 25 % of tone'
    'lowFreqHz', 100, 'frequency too low'
    'highFreqHz', 8000, 'frequency too high'
    'highFreqHz', 500, 'high not above low'
    'toneSeconds', 0.02, 'tone too short'
    'soaMinSeconds', 0.5, 'SOA too short'
    'soaMaxSeconds', 1.0, 'max < min'
    'nTrials', 121, 'odd trials'
    'nTrials', int32(20), 'integer class'
    'levelDbfs', NaN, 'NaN'};
for k = 1:size(bad, 1)
    p = cfg.defaults;
    p.(bad{k, 1}) = bad{k, 2};
    assert(~two_tones_check_params(p, cfg), 'Must refuse: %s', bad{k, 3});
end
p = cfg.defaults; p.toneSeconds = 0.5; p.rampSeconds = 0.05;
p.soaMinSeconds = 0.9; p.soaMaxSeconds = 1.0;        % 0.4 s silence
assert(~two_tones_check_params(p, cfg), 'Must refuse < 0.5 s silence.');
p = cfg.defaults; p.nTrials = 1000;                   % 1402 s > 15 min
assert(~two_tones_check_params(p, cfg), 'Must refuse > 15 min.');
pass(sprintf('%d unsafe/invalid parameter sets refused', size(bad, 1) + 2));

% ---- 4. Sounds ---------------------------------------------------------------
[snd, info] = two_tones_make_sounds(cfg.defaults, cfg);
peak = 10 ^ (cfg.defaults.levelDbfs / 20);
fs = cfg.audioSampleRate;
for k = 1:2
    y = snd{k};
    assert(size(y, 1) == 2 && size(y, 2) == round(0.1 * fs), 'Shape 2 x n.');
    assert(isequal(y(1, :), y(2, :)), 'Same tone in both ears.');
    assert(abs(y(1, 1)) < 1e-12, 'Starts at zero (no click).');
    assert(max(abs(y(1, :))) <= peak + 1e-12, 'Peak <= level.');
    assert(max(abs(y(1, :))) > 0.95 * peak, 'Peak reaches level.');
    nR = info.rampSamples;
    assert(all(abs(y(1, 1:nR)) <= peak * 1.0001), 'Ramp bounded.');
    Y = abs(fft(y(1, :), 2 ^ 16));
    [~, iMax] = max(Y(1:2 ^ 15));
    fPeak = (iMax - 1) * fs / 2 ^ 16;
    assert(abs(fPeak - info.frequenciesHz(k)) < 2, 'Tone frequency.');
end
pass('sounds: frequency, peak level, ramps, zero start, diotic');

% ---- 5. Schedule -----------------------------------------------------------
for nTrials = [2 10 120 600]
    for iteration = 1:30
        p = cfg.defaults;
        p.nTrials = nTrials;
        sch = two_tones_build_schedule(p, cfg, tm);
        ci = sch.condition_index;
        assert(sum(ci == 1) == nTrials / 2 && sum(ci == 2) == nTrials / 2, 'Balance.');
        assert(longestRun(ci) <= cfg.maxConditionRun, 'Max run.');
        assert(abs(sum(sch.soa_seconds) - nTrials * 1.4) < 1e-9, ...
            'Exact total SOA (run length).');
        assert(all(sch.soa_seconds >= 1.2 - 1e-12 & sch.soa_seconds <= 1.6 + 1e-12), ...
            'SOA within range.');
        assert(abs(sch.planned_onset_from_run_start(1) - 2) < 1e-12 && ...
            all(abs(diff(sch.planned_onset_from_run_start) - ...
            sch.soa_seconds(1:end - 1)) < 1e-9), 'Onsets from SOAs.');
        assert(isequal(sch.frequency_hz(ci == 1), 500 * ones(nTrials / 2, 1)), 'Freq.');
    end
end
pass('schedule: balanced, <= 3 repeats, uniform SOA jitter, exact length');

% ---- 6. Outputs (completed and aborted) ---------------------------------
root = tempname();
cleanupRoot = onCleanup(@() removeTree(root, isOctave)); %#ok<NASGU>
dbg = two_tones_config('debug');
for runNumber = 1:2
    state = fakeRun(dbg, tm, 10, runNumber, info);
    paths = two_tones_bids_paths(root, 'T01', '01', runNumber, dbg, true);
    complete = runNumber == 1;
    if complete
        status = 'completed';
    else
        status = 'aborted';
        state.schedule.presented(5:end) = false;
        state.schedule.offset_trigger_vbl(4:end) = NaN;
        state.runInfo.run_end_drawn = false;
    end
    two_tones_write_outputs(paths, status, state);
    [header, rows] = readTsv(paths.events);
    assert(isequal(header(1:5), {'onset', 'duration', 'trial_type', 'value', ...
        'sample'}), 'BIDS column order.');
    col = @(name) cellfun(@(r) r{strcmp(header, name)}, rows, 'UniformOutput', false);
    tt = col('trial_type');
    ch = str2double(col('channel'));
    rel = str2double(col('onset_from_run_start'));
    dly = str2double(col('trigger_delay'));
    nPres = sum(state.schedule.presented);
    nOff = sum(isfinite(state.schedule.offset_trigger_vbl) & state.schedule.presented);
    assert(numel(rows) == 1 + nPres + nOff + double(complete), 'One row per pulse.');
    assert(all(diff(rel) > 0), 'Time order.');
    assert(strcmp(tt{1}, 'run_start') && strcmp(tt{end}, 'run_end') == complete, ...
        'Run markers.');
    map = containers.Map({'tone_low', 'tone_high', 'tone_offset', 'run_start', ...
        'run_end'}, {224, 225, 226, 228, 229});
    for r = 1:numel(rows)
        assert(ch(r) == map(tt{r}), 'trial_type/channel.');
        if any(strcmp(tt{r}, {'tone_low', 'tone_high'}))
            assert(abs(dly(r) + 0.00005) < 1e-9, 'Onset trigger_delay logged.');
        end
    end
    offRows = strcmp(tt, 'tone_offset');
    assert(all(abs(dly(offRows) - 0.0002) < 1e-9), 'Offset trigger_delay logged.');
    sc = jsondecode(fileread(paths.eventsJson));
    assert(strcmp(sc.TriggerMode, 'single_channel') && strcmp(sc.RunStatus, status) ...
        && sc.RunComplete == complete, 'Sidecar status.');
    for c = [224 225 226 228 229]
        assert(sc.ExpectedTriggerCounts.(sprintf('KIT%d', c)) == sum(ch == c), 'Counts.');
    end
    assert(all(ismember(header, fieldnames(sc))), 'events columns described.');
    [bh, br] = readTsv(paths.beh);
    bj = jsondecode(fileread(paths.behJson));
    assert(numel(br) == 10 && all(ismember(bh, fieldnames(bj))), 'beh described.');
end
assert(two_tones_next_run(root, 'T01', '01', dbg) == 3, 'Next run.');
pass('BIDS outputs: one row per pulse, trigger_delay, counts, aborted run');
fprintf('All two-tone self-tests passed.\n');
end

% -------------------------------------------------------------------------
function state = fakeRun(cfg, tm, nTrials, runNumber, info)
p = cfg.defaults;
p.nTrials = nTrials;
[~, ~, derived] = two_tones_check_params(p, cfg);
sch = two_tones_build_schedule(p, cfg, tm);
sch = two_tones_init_results(sch, cfg);
sch.stim_file = {'task-twotones/low.wav'; 'task-twotones/high.wav'};
sch.stim_file = sch.stim_file(sch.condition_index);
t0 = 1000;
ifi = 1 / 120;
sch.actual_onset_vbl = t0 + round(sch.planned_onset_from_run_start / ifi) * ifi;
sch.actual_onset_from_run_start = sch.actual_onset_vbl - t0;
sch.presented(:) = true;
sch.trigger_emitted(:) = true;
sch.audio_start_minus_trigger_ms(:) = 0.05;
sch.onset_trigger_delay(:) = -0.00005;
sch.offset_trigger_vbl = sch.actual_onset_vbl + 0.1 + 0.0002;
sch.offset_trigger_delay(:) = 0.0002;
sch.offset_trigger_emitted(:) = true;
sch.status(:) = {'completed'};
runInfo = struct('subject', 'T01', 'session', '01', 'run', runNumber, ...
    'created_at', '2026-10-15T12:00:00', 'run_start_drawn', true, ...
    'run_start_emitted', true, 'run_start_vbl', t0, 'run_end_drawn', true, ...
    'run_end_emitted', true, 'run_end_vbl', sch.actual_onset_vbl(end) + 1.4);
state = struct('cfg', cfg, 'params', p, 'derived', derived, 'runInfo', runInfo, ...
    'displayInfo', struct('ifi', ifi), 'audioInfo', struct('sample_rate', 48000), ...
    'hardwareInfo', struct('requested', false), 'triggerMap', tm, ...
    'soundInfo', info, 'schedule', sch, 'rngStateBeforeSchedule', [], ...
    'rngStateAfterSchedule', [], 'currentTrial', nTrials, 'errorReport', '');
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
