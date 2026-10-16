function schedule = button_lr_build_schedule(params, cfg, triggerMap)
%BUTTON_LR_BUILD_SCHEDULE Balanced, constrained random left/right cues.
%
% Exactly nTrials/2 left and right cues, never more than cfg.maxConditionRun
% of the same hand in a row.  SOAs are spread evenly from soaMin to soaMax
% and shuffled (uniform jitter, exact run length).  SOA(k) runs from cue k
% to cue k+1 (for the last cue: to the run_end trigger).

n = params.nTrials;
if n < 2 || mod(n, 2) ~= 0 || n ~= round(n)
    error('ButtonLR:InvalidTrialCount', 'nTrials must be a positive even integer.');
end
maxRun = cfg.maxConditionRun;
failed = true;
for attempt = 1:1000
    remaining = [n / 2, n / 2];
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
    error('ButtonLR:RandomizationFailed', 'Could not build a valid sequence.');
end
soa = linspace(params.soaMinSeconds, params.soaMaxSeconds, n)';
soa = soa(randperm(n));
schedule = struct();
schedule.presentation_index = (1:n)';
schedule.condition_index = sequence;
schedule.trial_type = triggerMap.conditions(sequence);
schedule.cue_hand = triggerMap.hands(sequence);
schedule.trigger_channel = triggerMap.channels(sequence);
schedule.trigger_rgb_r = triggerMap.rgb(sequence, 1);
schedule.trigger_rgb_g = triggerMap.rgb(sequence, 2);
schedule.trigger_rgb_b = triggerMap.rgb(sequence, 3);
schedule.stim_file = repmat({'n/a'}, n, 1);
schedule.soa_seconds = soa;
schedule.planned_onset_from_run_start = cfg.preRunBaselineSeconds + ...
    [0; cumsum(soa(1:end - 1))];
end
