function schedule = two_tones_build_schedule(params, cfg, triggerMap)
%TWO_TONES_BUILD_SCHEDULE Balanced, constrained random tone sequence.
%
% Exactly nTrials/2 of each tone, never more than cfg.maxConditionRun of
% the same tone in a row.  SOAs are nTrials values spread evenly from
% soaMin to soaMax, shuffled: the jitter is uniform and the total length
% is exact.  SOA(k) is the interval from tone k to tone k+1 (for the last
% tone: to the run_end trigger).

n = params.nTrials;
if n < 2 || mod(n, 2) ~= 0 || n ~= round(n)
    error('TwoTones:InvalidTrialCount', 'nTrials must be a positive even integer.');
end
maxRun = cfg.maxConditionRun;
nCond = numel(triggerMap.conditions);
failed = true;
for attempt = 1:1000
    remaining = (n / nCond) * ones(1, nCond);
    sequence = zeros(n, 1);
    failed = false;
    for pos = 1:n
        allowed = remaining > 0;
        if pos > maxRun
            tail = sequence(pos - maxRun:pos - 1);
            if all(tail == tail(1))
                allowed(tail(1)) = false;
            end
        end
        if ~any(allowed)
            failed = true;
            break
        end
        w = remaining .* allowed;
        sequence(pos) = find(rand() <= cumsum(w) / sum(w), 1, 'first');
        remaining(sequence(pos)) = remaining(sequence(pos)) - 1;
    end
    if ~failed
        break
    end
end
if failed
    error('TwoTones:RandomizationFailed', 'Could not build a valid sequence.');
end

if n == 1
    soa = params.soaMinSeconds;
else
    soa = linspace(params.soaMinSeconds, params.soaMaxSeconds, n)';
end
soa = soa(randperm(n));
onsets = cfg.preRunBaselineSeconds + [0; cumsum(soa(1:end - 1))];

idx = (1:n)';
schedule = struct();
schedule.presentation_index = idx;
schedule.condition_index = sequence;
schedule.trial_type = triggerMap.conditions(sequence);
schedule.frequency_hz = reshape([params.lowFreqHz; params.highFreqHz], [], 1);
schedule.frequency_hz = schedule.frequency_hz(sequence);
schedule.trigger_channel = triggerMap.channels(sequence);
schedule.trigger_rgb_r = triggerMap.rgb(sequence, 1);
schedule.trigger_rgb_g = triggerMap.rgb(sequence, 2);
schedule.trigger_rgb_b = triggerMap.rgb(sequence, 3);
schedule.stim_file = repmat({'n/a'}, n, 1);
schedule.soa_seconds = soa;
schedule.planned_onset_from_run_start = onsets;
end
