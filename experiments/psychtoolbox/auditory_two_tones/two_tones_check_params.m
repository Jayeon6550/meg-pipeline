function [isOk, problems, derived] = two_tones_check_params(params, cfg)
%TWO_TONES_CHECK_PARAMS Validate run parameters and derive the run length.
%
% Used by the launcher and again by the run, so scripted calls cannot
% bypass the safety limits.  The SOAs are spread evenly between min and
% max and shuffled, so the run length is exact:
%   baseline + nTrials * (soaMin + soaMax) / 2

s = cfg.safety;
problems = {};
names = {'nTrials', 'lowFreqHz', 'highFreqHz', 'toneSeconds', ...
    'rampSeconds', 'levelDbfs', 'soaMinSeconds', 'soaMaxSeconds'};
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
derived.tonesPerSecond = 1 / derived.soaMeanSeconds;
derived.nPerTone = p.nTrials / 2;
derived.minSilenceSeconds = p.soaMinSeconds - p.toneSeconds;
derived.peakAmplitude = 10 ^ (p.levelDbfs / 20);

if p.nTrials ~= round(p.nTrials) || p.nTrials < s.minTrials || ...
        p.nTrials > s.maxTrials
    problems{end + 1} = sprintf( ...
        'Number of trials must be a whole number from %d to %d.', ...
        s.minTrials, s.maxTrials);
elseif mod(p.nTrials, 2) ~= 0
    problems{end + 1} = ['Number of trials must be even so both tones ' ...
        'are played equally often.'];
end
for f = {'lowFreqHz', 'highFreqHz'}
    if p.(f{1}) < s.minFreqHz || p.(f{1}) > s.maxFreqHz
        problems{end + 1} = sprintf('%s must be %d-%d Hz.', f{1}, ...
            s.minFreqHz, s.maxFreqHz); %#ok<AGROW>
    end
end
if p.highFreqHz <= p.lowFreqHz
    problems{end + 1} = 'The high tone must be higher than the low tone.';
end
if p.toneSeconds < s.minToneSeconds || p.toneSeconds > s.maxToneSeconds
    problems{end + 1} = sprintf('Tone duration must be %.2f-%.2f s.', ...
        s.minToneSeconds, s.maxToneSeconds);
end
if p.rampSeconds < s.minRampSeconds || ...
        p.rampSeconds > s.maxRampFraction * p.toneSeconds + 1e-12
    problems{end + 1} = sprintf(['SAFETY: ramp must be at least %.3f s ' ...
        '(no clicks) and at most %d %% of the tone.'], s.minRampSeconds, ...
        round(100 * s.maxRampFraction));
end
if p.levelDbfs > s.maxLevelDbfs || p.levelDbfs < s.minLevelDbfs
    problems{end + 1} = sprintf('SAFETY: level must be %d to %d dBFS.', ...
        s.minLevelDbfs, s.maxLevelDbfs);
end
if p.soaMinSeconds < s.minSoaSeconds || p.soaMaxSeconds > s.maxSoaSeconds
    problems{end + 1} = sprintf('SOA must lie within %.2f-%.2f s.', ...
        s.minSoaSeconds, s.maxSoaSeconds);
end
if p.soaMaxSeconds < p.soaMinSeconds
    problems{end + 1} = 'SOA max must be >= SOA min.';
end
if derived.minSilenceSeconds < s.minSilenceSeconds - 1e-9
    problems{end + 1} = sprintf(['Silence between tones would be %.2f s; ' ...
        'it must be >= %.2f s (raise SOA min or shorten the tone).'], ...
        derived.minSilenceSeconds, s.minSilenceSeconds);
end
if derived.totalSeconds > s.maxRunSeconds
    problems{end + 1} = sprintf(['Run would last %s; the limit is %s. ' ...
        'Split it into several runs.'], ...
        two_tones_format_duration(derived.totalSeconds), ...
        two_tones_format_duration(s.maxRunSeconds));
end
isOk = isempty(problems);
end
