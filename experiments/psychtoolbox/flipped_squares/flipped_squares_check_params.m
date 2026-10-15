function [isOk, problems, derived] = flipped_squares_check_params(params, cfg)
%FLIPPED_SQUARES_CHECK_PARAMS Validate run parameters and derive timing.
%
%   [isOk, problems, derived] = flipped_squares_check_params(params, cfg)
%
% Used by the launcher (live feedback, Start button) and again by the run
% itself, so a scripted call cannot bypass the photosensitivity limits.
% PROBLEMS is a cell array of human-readable reasons the run is refused.
% DERIVED holds the planned run length and stimulus geometry.

s = cfg.safety;
problems = {};
names = {'nTrials', 'stimulusSeconds', 'isiSeconds', 'contrast', ...
    'squareSizeDeg', 'checksPerSide', 'rampSeconds'};
for k = 1:numel(names)
    if ~isfield(params, names{k})
        problems{end + 1} = sprintf('Missing parameter %s.', names{k}); %#ok<AGROW>
    elseif ~(isa(params.(names{k}), 'double') && ...
            isscalar(params.(names{k})) && isreal(params.(names{k})) && ...
            isfinite(params.(names{k})))
        % Only plain doubles: integer classes (int8, int32...) would round
        % and saturate later arithmetic and could slip past the limits.
        problems{end + 1} = sprintf( ...
            '%s must be one finite number (double).', names{k}); %#ok<AGROW>
    end
end

derived = struct();
if ~isempty(problems)
    isOk = false;
    return
end

p = params;
derived.soaSeconds = p.stimulusSeconds + p.isiSeconds;
derived.sequenceSeconds = p.nTrials * derived.soaSeconds;
derived.totalSeconds = cfg.preRunBaselineSeconds + derived.sequenceSeconds;
derived.onsetRateHz = 1 / derived.soaSeconds;
derived.transitionsPerSecond = 2 / derived.soaSeconds;
derived.nPerPattern = p.nTrials / 2;
derived.checkSizeDeg = p.squareSizeDeg / p.checksPerSide;
derived.cyclesPerDeg = 1 / (2 * derived.checkSizeDeg);
derived.lightDarkPairsPerSide = p.checksPerSide / 2;
derived.squareCm = 2 * cfg.viewingDistanceCm * tand(p.squareSizeDeg / 2);
derived.fractionOfScreenArea = derived.squareCm ^ 2 / ...
    (cfg.screenWidthCm * cfg.screenHeightCm);
derived.squarePxEstimate = round(derived.squareCm * ...
    cfg.nominalScreenWidthPx / cfg.screenWidthCm);
frame = 1 / cfg.expectedRefreshHz;
derived.minStimulusForRampSeconds = 2 * p.rampSeconds + 2 * frame;

% --- Design integrity -------------------------------------------------
if p.nTrials ~= round(p.nTrials) || p.nTrials < s.minTrials || ...
        p.nTrials > s.maxTrials
    problems{end + 1} = sprintf( ...
        'Number of trials must be a whole number from %d to %d.', ...
        s.minTrials, s.maxTrials);
elseif mod(p.nTrials, 2) ~= 0
    problems{end + 1} = ['Number of trials must be even so patterns A ' ...
        'and B are shown equally often.'];
end
if p.stimulusSeconds < s.minStimulusSeconds || ...
        p.stimulusSeconds > s.maxStimulusSeconds
    problems{end + 1} = sprintf( ...
        'Stimulus duration must be %.2f-%.2f s.', ...
        s.minStimulusSeconds, s.maxStimulusSeconds);
end
if p.isiSeconds < s.minIsiSeconds || p.isiSeconds > s.maxIsiSeconds
    problems{end + 1} = sprintf('ISI must be %.2f-%.2f s.', ...
        s.minIsiSeconds, s.maxIsiSeconds);
end
if p.rampSeconds < 0 || p.rampSeconds > s.maxRampSeconds
    problems{end + 1} = sprintf('Ramp must be 0-%.2f s.', s.maxRampSeconds);
elseif p.rampSeconds > 0 && p.rampSeconds < frame
    problems{end + 1} = sprintf(['Ramp must be 0 (abrupt) or at least one ' ...
        'frame (%.4f s at %d Hz).'], frame, cfg.expectedRefreshHz);
elseif p.stimulusSeconds < derived.minStimulusForRampSeconds - 1e-9
    problems{end + 1} = sprintf(['Stimulus duration must be at least ' ...
        '%.3f s (two ramps plus two frames) for a %.3f s ramp.'], ...
        derived.minStimulusForRampSeconds, p.rampSeconds);
end

% --- Photosensitivity limits ------------------------------------------
if derived.soaSeconds < s.minSoaSeconds - 1e-9
    problems{end + 1} = sprintf(['SAFETY: stimulus + ISI = %.2f s; ' ...
        'must be >= %.2f s (at most %.1f onset/s).'], ...
        derived.soaSeconds, s.minSoaSeconds, 1 / s.minSoaSeconds);
end
if p.contrast < s.minContrast || p.contrast > s.maxContrast
    problems{end + 1} = sprintf('SAFETY: contrast must be %.2f-%.2f.', ...
        s.minContrast, s.maxContrast);
end
if p.squareSizeDeg <= 0 || p.squareSizeDeg > s.maxSquareSizeDeg
    problems{end + 1} = sprintf( ...
        'SAFETY: square size must be > 0 and <= %.1f deg.', ...
        s.maxSquareSizeDeg);
end
if p.checksPerSide ~= round(p.checksPerSide) || p.checksPerSide < 2 || ...
        p.checksPerSide > s.maxChecksPerSide
    problems{end + 1} = sprintf( ...
        'SAFETY: checks per side must be a whole number from 2 to %d.', ...
        s.maxChecksPerSide);
elseif s.requireEvenChecks && mod(p.checksPerSide, 2) ~= 0
    problems{end + 1} = ['SAFETY: checks per side must be even (equal ' ...
        'light/dark area keeps screen luminance constant).'];
end
if derived.checkSizeDeg < s.minCheckSizeDeg - 1e-9
    problems{end + 1} = sprintf(['SAFETY: each check is %.2f deg; must ' ...
        'be >= %.2f deg (use fewer checks or a larger square).'], ...
        derived.checkSizeDeg, s.minCheckSizeDeg);
end
if derived.totalSeconds > s.maxRunSeconds
    problems{end + 1} = sprintf(['Run would last %s; the limit is %s. ' ...
        'Split it into several runs.'], ...
        flipped_squares_format_duration(derived.totalSeconds), ...
        flipped_squares_format_duration(s.maxRunSeconds));
end

isOk = isempty(problems);
end
