function schedule = attention_build_schedule(cfg, triggerMap)
%ATTENTION_BUILD_SCHEDULE One row per trigger pulse, in presentation order.
%
% Per block: the cue, nTargetsPerBlock targets (half left, half right,
% shuffled with randperm exactly as in the original task), and block_end.
% Uses the current random stream; the caller seeds and records it.

d = cfg.design;
n = d.nTargetsPerBlock;
sideNames = {'left', 'right'};
soa = d.targetDuration + d.delayInBetween;
firstTarget = d.initialCenterFixation + d.cueDuration + d.delay;

block = []; attended = {}; targetSide = {}; trialIndex = [];
typeIndex = []; planned = []; plannedDuration = [];
for b = 1:numel(d.blockOrder)
    att = d.blockOrder(b);                       % 1 = left, 2 = right
    sides = [ones(1, n / 2), 2 * ones(1, n / 2)];
    sides = sides(randperm(n));
    % trial-type index into triggerMap: 224 AL-TR, 225 AL-TL, 226 AR-TR, 227 AR-TL
    lookup = [2 1; 4 3];                         % (attended, target side)
    tIdx = [4 + att, lookup(att, sides), 7];
    tSide = [{'n/a'}, sideNames(sides), {'n/a'}];
    tPlan = [d.initialCenterFixation, firstTarget + (0:n - 1) * soa, ...
        firstTarget + n * soa];
    tDur = [d.cueDuration, repmat(d.targetDuration, 1, n), 0];
    m = n + 2;
    block = [block; repmat(b, m, 1)]; %#ok<AGROW>
    attended = [attended; repmat(sideNames(att), m, 1)]; %#ok<AGROW>
    typeIndex = [typeIndex; tIdx(:)]; %#ok<AGROW>
    targetSide = [targetSide; tSide(:)]; %#ok<AGROW>
    trialIndex = [trialIndex; 0; (1:n)'; 0]; %#ok<AGROW>
    planned = [planned; tPlan(:)]; %#ok<AGROW>
    plannedDuration = [plannedDuration; tDur(:)]; %#ok<AGROW>
end
trialType = triggerMap.trial_type(typeIndex);
nRows = numel(block);

schedule = struct();
schedule.event_index = (1:nRows)';
schedule.block = block;
schedule.attended_side = attended;
schedule.trial_type = trialType(:);
schedule.target_side = targetSide;
schedule.trial_index = trialIndex;
schedule.type_index = typeIndex;
schedule.trigger_channel = triggerMap.channels(typeIndex);
schedule.trigger_rgb_r = triggerMap.rgb(typeIndex, 1);
schedule.trigger_rgb_g = triggerMap.rgb(typeIndex, 2);
schedule.trigger_rgb_b = triggerMap.rgb(typeIndex, 3);
schedule.eyelink_xdat = triggerMap.xdat(typeIndex);
schedule.planned_onset_from_block_start = planned;
schedule.planned_duration = plannedDuration;
% Results, filled during the run.
schedule.status = repmat({'pending'}, nRows, 1);
schedule.presented = false(nRows, 1);
schedule.trigger_emitted = false(nRows, 1);
schedule.block_start_vbl = nan(nRows, 1);
schedule.onset_vbl = nan(nRows, 1);
schedule.trigger_off_vbl = nan(nRows, 1);
schedule.offset_vbl = nan(nRows, 1);
schedule.n_missed_flips = zeros(nRows, 1);
end
