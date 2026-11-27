function [isOk, problems, derived] = button_lr_check_params(params, cfg)
%BUTTON_LR_CHECK_PARAMS Validate run parameters and derive the run length.
%
% SOAs are spread evenly between min and max and shuffled, so the run
% length is exact: baseline + nTrials * (soaMin + soaMax) / 2.

s = cfg.safety;
problems = {};
names = {'nTrials', 'cueSeconds', 'responseWindowSeconds', ...
    'soaMinSeconds', 'soaMaxSeconds', 'cueSizeDeg', 'cueContrast'};
for k = 1:numel(names)
    if ~isfield(params, names{k})
        problems{end + 1} = sprintf('Missing parameter %s.', names{k}); %#ok<AGROW>
    elseif ~(isa(params.(names{k}), 'double') && isscalar(params.(names{k})) ...
            && isreal(params.(names{k})) && isfinite(params.(names{k})))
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
derived.soaMeanSeconds = (p.soaMinSeconds + p.soaMaxSeconds) / 2;
derived.sequenceSeconds = p.nTrials * derived.soaMeanSeconds;
derived.totalSeconds = cfg.preRunBaselineSeconds + derived.sequenceSeconds;
derived.cuesPerSecond = 1 / derived.soaMeanSeconds;
derived.nPerHand = p.nTrials / 2;
derived.postWindowSeconds = p.soaMinSeconds - p.responseWindowSeconds;

if p.nTrials ~= round(p.nTrials) || p.nTrials < s.minTrials || p.nTrials > s.maxTrials
    problems{end + 1} = sprintf('Number of trials must be a whole number from %d to %d.', ...
        s.minTrials, s.maxTrials);
elseif mod(p.nTrials, 2) ~= 0
    problems{end + 1} = 'Number of trials must be even (equal left and right cues).';
end
if p.cueSeconds < s.minCueSeconds || p.cueSeconds > s.maxCueSeconds
    problems{end + 1} = sprintf('Cue duration must be %.2f-%.2f s.', ...
        s.minCueSeconds, s.maxCueSeconds);
end
if p.responseWindowSeconds < s.minResponseWindowSeconds || ...
        p.responseWindowSeconds < p.cueSeconds
    problems{end + 1} = sprintf(['Response window must be >= %.2f s and ' ...
        '>= the cue duration.'], s.minResponseWindowSeconds);
end
if p.soaMinSeconds < s.minSoaSeconds || p.soaMaxSeconds > s.maxSoaSeconds
    problems{end + 1} = sprintf('SAFETY: SOA must lie within %.1f-%.1f s.', ...
        s.minSoaSeconds, s.maxSoaSeconds);
end
if p.soaMaxSeconds < p.soaMinSeconds
    problems{end + 1} = 'SOA max must be >= SOA min.';
end
if derived.postWindowSeconds < s.minPostWindowSeconds - 1e-9
    problems{end + 1} = sprintf(['The response window must end at least ' ...
        '%.1f s before the next cue (SOA min - window = %.2f s).'], ...
        s.minPostWindowSeconds, derived.postWindowSeconds);
end
if p.cueSizeDeg < s.minCueSizeDeg || p.cueSizeDeg > s.maxCueSizeDeg
    problems{end + 1} = sprintf('SAFETY: cue size must be %.1f-%.1f deg.', ...
        s.minCueSizeDeg, s.maxCueSizeDeg);
end
if p.cueContrast < s.minCueContrast || p.cueContrast > s.maxCueContrast
    problems{end + 1} = sprintf('SAFETY: cue contrast must be %.2f-%.2f.', ...
        s.minCueContrast, s.maxCueContrast);
end
if derived.totalSeconds > s.maxRunSeconds
    problems{end + 1} = sprintf('Run would last %s; the limit is %s.', ...
        button_lr_format_duration(derived.totalSeconds), ...
        button_lr_format_duration(s.maxRunSeconds));
end
isOk = isempty(problems);
end
