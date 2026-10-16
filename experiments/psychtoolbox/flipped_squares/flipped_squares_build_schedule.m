function schedule = flipped_squares_build_schedule(params, cfg, triggerMap)
%FLIPPED_SQUARES_BUILD_SCHEDULE Balanced, constrained random A/B sequence.
%
% Exactly nTrials/2 presentations of each pattern.  No pattern occurs more
% than cfg.maxConditionRun times in a row.  The sequence is drawn one
% position at a time with probability proportional to the remaining count
% of each pattern (a uniform draw over valid balanced sequences would need
% rejection sampling that becomes impractical for long runs).
%
% SCHEDULE is a struct of n-by-1 columns (one row per planned presentation).

n = params.nTrials;
if n < 2 || mod(n, 2) ~= 0 || n ~= round(n)
    error('FlippedSquares:InvalidTrialCount', ...
        'nTrials must be a positive even integer.');
end
maxRun = cfg.maxConditionRun;
nConditions = numel(triggerMap.conditions);

sequence = [];
for attempt = 1:1000
    remaining = (n / nConditions) * ones(1, nConditions);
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
        weights = remaining .* allowed;
        cumulative = cumsum(weights) / sum(weights);
        sequence(pos) = find(rand() <= cumulative, 1, 'first');
        remaining(sequence(pos)) = remaining(sequence(pos)) - 1;
    end
    if ~failed
        break
    end
end
if failed
    error('FlippedSquares:RandomizationFailed', ...
        'Could not build a valid sequence after 1000 attempts.');
end

soa = params.stimulusSeconds + params.isiSeconds;
idx = (1:n)';
schedule = struct();
schedule.presentation_index = idx;
schedule.condition_index = sequence;
schedule.trial_type = triggerMap.conditions(sequence);
schedule.trigger_channel = triggerMap.channels(sequence);
schedule.trigger_rgb_r = triggerMap.rgb(sequence, 1);
schedule.trigger_rgb_g = triggerMap.rgb(sequence, 2);
schedule.trigger_rgb_b = triggerMap.rgb(sequence, 3);
schedule.stim_file = repmat({'n/a'}, n, 1);
% Planned times relative to the run-start trigger (first baseline frame).
schedule.planned_onset_from_run_start = ...
    cfg.preRunBaselineSeconds + (idx - 1) * soa;
schedule.planned_offset_from_run_start = ...
    schedule.planned_onset_from_run_start + params.stimulusSeconds;

% Self-check of the invariants this function promises.
for c = 1:nConditions
    if sum(sequence == c) ~= n / nConditions
        error('FlippedSquares:InternalScheduleError', 'Unbalanced schedule.');
    end
end
if longestRun(sequence) > maxRun
    error('FlippedSquares:InternalScheduleError', ...
        'Schedule violates the maximum run constraint.');
end
end

function runLength = longestRun(sequence)
runLength = 1;
current = 1;
for k = 2:numel(sequence)
    if sequence(k) == sequence(k - 1)
        current = current + 1;
        runLength = max(runLength, current);
    else
        current = 1;
    end
end
end
