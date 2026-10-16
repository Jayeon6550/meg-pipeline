function [isOk, problems, derived] = flipped_squares_check_params(params, cfg)
%FLIPPED_SQUARES_CHECK_PARAMS Validate run parameters and derive timing.
%
%   [isOk, problems, derived] = flipped_squares_check_params(params, cfg)
%
% Used by the launcher (live feedback, Start button) and again by the run
% itself, so a scripted call cannot bypass the photosensitivity limits.
% PROBLEMS is a cell array of human-readable reasons the run is refused.
% DERIVED holds the planned run length, reversal timing and stimulus
% geometry.

s = cfg.safety;
problems = {};
names = {'epilepsySafe', 'fullScreen', 'nReversals', 'reversalRateHz', ...
    'contrast', 'squareSizeDeg', 'checksPerSide', 'checkSizeDeg', ...
    'rampSeconds'};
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
frame = 1 / cfg.expectedRefreshHz;
derived.periodSeconds = 1 / max(p.reversalRateHz, eps);
derived.periodFrames = derived.periodSeconds / frame;
derived.blockSeconds = 2 * p.rampSeconds + ...
    (p.nReversals + 1) * derived.periodSeconds;
derived.totalSeconds = cfg.preRunBaselineSeconds + derived.blockSeconds + ...
    cfg.postRunBaselineSeconds;
derived.reversalsPerSecond = p.reversalRateHz;
derived.transitionsPerSecond = p.reversalRateHz;  % per check
derived.nToA = floor(p.nReversals / 2);
derived.nToB = p.nReversals - derived.nToA;
derived.rampFrames = round(p.rampSeconds / frame);
derived.fullScreen = p.fullScreen == 1;
pxPerCm = cfg.nominalScreenWidthPx / cfg.screenWidthCm;
if derived.fullScreen
    derived.checkSizeDeg = p.checkSizeDeg;
    derived.lightDarkPairsPerSide = NaN;
    derived.squareCm = NaN;
    derived.fractionOfScreenArea = 1;
    derived.squarePxEstimate = NaN;
    derived.fieldDeg = 2 * atand([cfg.screenWidthCm, cfg.screenHeightCm] / ...
        2 / cfg.viewingDistanceCm);
else
    derived.checkSizeDeg = p.squareSizeDeg / p.checksPerSide;
    derived.lightDarkPairsPerSide = p.checksPerSide / 2;
    derived.squareCm = 2 * cfg.viewingDistanceCm * tand(p.squareSizeDeg / 2);
    derived.fractionOfScreenArea = derived.squareCm ^ 2 / ...
        (cfg.screenWidthCm * cfg.screenHeightCm);
    derived.squarePxEstimate = round(derived.squareCm * pxPerCm);
    derived.fieldDeg = [p.squareSizeDeg, p.squareSizeDeg];
end
derived.cyclesPerDeg = 1 / (2 * derived.checkSizeDeg);
derived.checkPxEstimate = round(2 * cfg.viewingDistanceCm * ...
    tand(derived.checkSizeDeg / 2) * pxPerCm);

% --- Participant profile ----------------------------------------------
if ~ismember(p.epilepsySafe, [0 1]) || ~ismember(p.fullScreen, [0 1])
    problems{end + 1} = 'epilepsySafe and fullScreen must be 0 or 1.';
elseif p.fullScreen == 1 && p.epilepsySafe == 1
    problems{end + 1} = ['SAFETY: the full-screen checkerboard is only ' ...
        'allowed for a participant WITHOUT epilepsy (untick the epilepsy ' ...
        'box first).'];
end

% --- Design integrity -------------------------------------------------
if p.nReversals ~= round(p.nReversals) || p.nReversals < s.minReversals || ...
        p.nReversals > s.maxReversals
    problems{end + 1} = sprintf( ...
        'Number of reversals must be a whole number from %d to %d.', ...
        s.minReversals, s.maxReversals);
elseif mod(p.nReversals, 2) ~= 0
    problems{end + 1} = ['Number of reversals must be even so reversals ' ...
        'to A and to B are equally frequent.'];
end
if p.rampSeconds < 0 || p.rampSeconds > s.maxRampSeconds
    problems{end + 1} = sprintf('Fade must be 0-%.1f s.', s.maxRampSeconds);
elseif p.rampSeconds > 0 && p.rampSeconds < frame
    problems{end + 1} = sprintf(['Fade must be 0 (abrupt) or at least one ' ...
        'frame (%.4f s at %d Hz).'], frame, cfg.expectedRefreshHz);
end
if p.reversalRateHz >= s.minReversalRateHz - 1e-9 && ...
        p.reversalRateHz <= s.maxReversalRateHz + 1e-9 && ...
        abs(derived.periodFrames - round(derived.periodFrames)) > 1e-6
    problems{end + 1} = sprintf(['%.3g reversals/s is %.2f frames per ' ...
        'reversal at %d Hz; use a rate with a whole number of frames ' ...
        '(e.g. 2, 1.5, 1.2 or 1).'], p.reversalRateHz, ...
        derived.periodFrames, cfg.expectedRefreshHz);
end

% --- Photosensitivity limits ------------------------------------------
if p.reversalRateHz > s.maxReversalRateHz + 1e-9 || ...
        p.reversalRateHz < s.minReversalRateHz - 1e-9
    problems{end + 1} = sprintf(['SAFETY: reversal rate must be ' ...
        '%.1f-%.1f per second (each reversal is one luminance change ' ...
        'per check; < 3 per second).'], s.minReversalRateHz, ...
        s.maxReversalRateHz);
end
if p.contrast < s.minContrast || p.contrast > s.maxContrast
    problems{end + 1} = sprintf('SAFETY: contrast must be %.2f-%.2f.', ...
        s.minContrast, s.maxContrast);
end
if derived.fullScreen
    % Full-screen board: no square size or check count; the check size is
    % set directly.  The minimum check size below still applies.
    if p.checkSizeDeg > s.maxCheckSizeDeg
        problems{end + 1} = sprintf('Check size must be <= %.0f deg.', ...
            s.maxCheckSizeDeg);
    end
else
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
end
if derived.checkSizeDeg < s.minCheckSizeDeg - 1e-9
    problems{end + 1} = sprintf(['SAFETY: each check is %.2f deg; must ' ...
        'be >= %.2f deg (use larger checks).'], ...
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
