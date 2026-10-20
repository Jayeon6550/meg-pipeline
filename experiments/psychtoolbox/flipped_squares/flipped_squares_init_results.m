function schedule = flipped_squares_init_results(schedule, cfg)
%FLIPPED_SQUARES_INIT_RESULTS Add empty result/timing columns (one row per reversal).
n = numel(schedule.presentation_index);
nanCol = NaN(n, 1);
schedule.status = repmat({'pending'}, n, 1);
schedule.presented = false(n, 1);
schedule.trigger_expected = repmat(logical(cfg.useDataPixx), n, 1);
schedule.trigger_emitted = false(n, 1);
schedule.planned_onset_vbl = nanCol;     % absolute GetSecs targets
schedule.actual_onset_vbl = nanCol;      % frame showing the new polarity
schedule.actual_onset_from_run_start = nanCol;
schedule.onset_error_ms = nanCol;
schedule.trigger_off_vbl = nanCol;
schedule.actual_trigger_pulse_duration = nanCol;
schedule.actual_interval = nanCol;       % this reversal -> next reversal
                                         % (fade-out start for the last)
schedule.n_missed_flips = zeros(n, 1);
schedule.trigger_pulse_timing_ok = false(n, 1);
schedule.interval_timing_ok = false(n, 1);
end
