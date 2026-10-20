function schedule = flipped_squares_build_schedule(params, cfg, triggerMap)
%FLIPPED_SQUARES_BUILD_SCHEDULE Planned reversal sequence for one block.
%
% The block starts with pattern A fading in.  Reversal k (k = 1..N) swaps
% the polarity, so after reversal k pattern B is on screen when k is odd
% and pattern A when k is even: A B A B ... strictly alternating, N/2
% reversals to each pattern.  Times are relative to the run-start trigger
% frame:
%
%   fade-in start     = preRunBaseline
%   reversal k        = preRunBaseline + ramp + k * period
%   fade-out start    = preRunBaseline + ramp + (N + 1) * period
%   first grey frame  = fade-out start + ramp
%   run end           = first grey frame + postRunBaseline
%
% SCHEDULE is a struct of N-by-1 columns (one row per reversal) plus the
% scalar block times in schedule.block.

n = params.nReversals;
if n < 2 || mod(n, 2) ~= 0 || n ~= round(n)
    error('FlippedSquares:InvalidReversalCount', ...
        'nReversals must be a positive even integer.');
end
period = 1 / params.reversalRateHz;
idx = (1:n)';
patternAfter = 1 + mod(idx, 2);          % odd k -> B (2), even k -> A (1)

schedule = struct();
schedule.presentation_index = idx;
schedule.condition_index = patternAfter;
schedule.trial_type = triggerMap.conditions(patternAfter);
schedule.trigger_channel = triggerMap.channels(patternAfter);
schedule.trigger_rgb_r = triggerMap.rgb(patternAfter, 1);
schedule.trigger_rgb_g = triggerMap.rgb(patternAfter, 2);
schedule.trigger_rgb_b = triggerMap.rgb(patternAfter, 3);
schedule.stim_file = repmat({'n/a'}, n, 1);
fadeIn = cfg.preRunBaselineSeconds;
schedule.planned_onset_from_run_start = fadeIn + params.rampSeconds + ...
    idx * period;

block = struct();
block.fade_in_from_run_start = fadeIn;
block.full_contrast_from_run_start = fadeIn + params.rampSeconds;
block.fade_out_from_run_start = fadeIn + params.rampSeconds + ...
    (n + 1) * period;
block.pattern_off_from_run_start = block.fade_out_from_run_start + ...
    params.rampSeconds;
block.run_end_from_run_start = block.pattern_off_from_run_start + ...
    cfg.postRunBaselineSeconds;
block.period_seconds = period;
schedule.block = block;

% Self-check of the invariants this function promises.
if sum(patternAfter == 1) ~= n / 2 || any(diff(patternAfter) == 0)
    error('FlippedSquares:InternalScheduleError', ...
        'Reversals must alternate and be balanced.');
end
end
