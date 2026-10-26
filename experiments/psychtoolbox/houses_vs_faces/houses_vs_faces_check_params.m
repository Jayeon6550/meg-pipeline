function [isOk, problems, derived] = houses_vs_faces_check_params(params, cfg, nItemsPerCondition)
%HOUSES_VS_FACES_CHECK_PARAMS Validate run parameters and derive timing.
%
%   [isOk, problems, derived] = houses_vs_faces_check_params(params, cfg, nItems)
%
% PARAMS has nPasses, stimulusSeconds, blankSeconds and rampSeconds.
% NITEMSPERCONDITION is the number of images per condition in the
% manifest (default 20).  Used by the launcher (live feedback, Start
% button) and again by the run itself, so a scripted call cannot bypass
% the limits in cfg.safety.  PROBLEMS lists human-readable reasons the run
% is refused; DERIVED holds the planned presentation count and run length.

if nargin < 3 || isempty(nItemsPerCondition)
    nItemsPerCondition = 20;
end
s = cfg.safety;
problems = {};
names = {'nPasses', 'stimulusSeconds', 'blankSeconds', 'rampSeconds'};
for k = 1:numel(names)
    if ~isfield(params, names{k})
        problems{end + 1} = sprintf('Missing parameter %s.', names{k}); %#ok<AGROW>
    elseif ~(isa(params.(names{k}), 'double') && ...
            isscalar(params.(names{k})) && isreal(params.(names{k})) && ...
            isfinite(params.(names{k})))
        problems{end + 1} = sprintf( ...
            '%s must be one finite number.', names{k}); %#ok<AGROW>
    end
end

derived = struct();
if ~isempty(problems)
    isOk = false;
    return
end

p = params;
nConditions = numel(houses_vs_faces_trigger_map().conditions.condition);
itemsUsed = min(cfg.itemsPerCondition, nItemsPerCondition);
frame = 1 / cfg.expectedRefreshHz;
derived.itemsPerCondition = itemsUsed;
derived.nPerConditionPerPass = itemsUsed;
derived.nPerCondition = p.nPasses * itemsUsed;
derived.nPresentations = nConditions * derived.nPerCondition;
derived.soaSeconds = p.stimulusSeconds + p.blankSeconds;
derived.sequenceSeconds = derived.nPresentations * derived.soaSeconds;
derived.startSeconds = cfg.warmupFrames * frame + cfg.preRunBlankSeconds;
derived.totalSeconds = derived.startSeconds + derived.sequenceSeconds;
derived.rampFrames = round(p.rampSeconds / frame);
derived.fullContrastSeconds = p.stimulusSeconds - 2 * p.rampSeconds;
derived.minStimulusForRampSeconds = 2 * p.rampSeconds + 2 * frame;

if p.nPasses ~= round(p.nPasses) || p.nPasses < s.minPasses || ...
        p.nPasses > s.maxPasses
    problems{end + 1} = sprintf( ...
        'Number of passes must be a whole number from %d to %d.', ...
        s.minPasses, s.maxPasses);
end
if p.stimulusSeconds < s.minStimulusSeconds || ...
        p.stimulusSeconds > s.maxStimulusSeconds
    problems{end + 1} = sprintf('Image duration must be %.2f-%.2f s.', ...
        s.minStimulusSeconds, s.maxStimulusSeconds);
end
if p.blankSeconds < s.minBlankSeconds || p.blankSeconds > s.maxBlankSeconds
    problems{end + 1} = sprintf('Blank duration must be %.2f-%.2f s.', ...
        s.minBlankSeconds, s.maxBlankSeconds);
end
if p.rampSeconds < 0 || p.rampSeconds > s.maxRampSeconds
    problems{end + 1} = sprintf('Fade must be 0-%.2f s.', s.maxRampSeconds);
elseif p.rampSeconds > 0 && p.rampSeconds < frame
    problems{end + 1} = sprintf(['Fade must be 0 (abrupt) or at least ' ...
        'one frame (%.4f s at %d Hz).'], frame, cfg.expectedRefreshHz);
elseif p.stimulusSeconds < derived.minStimulusForRampSeconds - 1e-9
    problems{end + 1} = sprintf(['Image duration must be at least ' ...
        '%.3f s (two fades plus two frames) for a %.3f s fade.'], ...
        derived.minStimulusForRampSeconds, p.rampSeconds);
end
if derived.soaSeconds < s.minSoaSeconds - 1e-9
    problems{end + 1} = sprintf(['Image + blank = %.2f s; must be ' ...
        '>= %.2f s (at most %.1f image onset/s).'], derived.soaSeconds, ...
        s.minSoaSeconds, 1 / s.minSoaSeconds);
end
if derived.totalSeconds > s.maxRunSeconds
    problems{end + 1} = sprintf(['Run would last %s; the limit is %s. ' ...
        'Use fewer passes and run it twice.'], ...
        houses_vs_faces_format_duration(derived.totalSeconds), ...
        houses_vs_faces_format_duration(s.maxRunSeconds));
end
isOk = isempty(problems);
end
