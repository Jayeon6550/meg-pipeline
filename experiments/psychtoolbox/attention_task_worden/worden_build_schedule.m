function [trials, blocks] = worden_build_schedule(cfg)
%WORDEN_BUILD_SCHEDULE Blocks and trials of one run.
%
% BLOCKS: each task (orientation, motion) x visual field (upper, lower)
% equally often when the number of blocks is a multiple of 4, in random
% order; the target of each block is drawn so that the four stimuli of a
% task serve as target equally often.
%
% TRIALS, per block of 16 (paper, Procedure): every combination of the four
% stimuli x cue side x stimulus side once, in random order.  Then, for each
% trial, with probability 0.1 the stimulus is replaced by the target at the
% cued side, "so that the number of targets per block would not be
% completely deterministic".
%
% Uses the current random stream; the caller seeds and records it.

d = cfg.design;
nB = d.nBlocks;
sides = {'left', 'right'};
colors = {'red', 'green'};

% ---- blocks -------------------------------------------------------------
[ti, fi] = ndgrid(1:2, 1:2);
types = [ti(:), fi(:)];                          % 4 block types
order = [];
while numel(order) < nB
    order = [order, randperm(4)]; %#ok<AGROW>
end
order = order(1:nB);
blocks = struct();
blocks.block = (1:nB)';
blocks.task = reshape(d.tasks(types(order, 1)), [], 1);
blocks.visual_field = reshape(d.fields(types(order, 2)), [], 1);
blocks.target_identity = cell(nB, 1);
for t = 1:2                                       % balanced targets per task
    idx = find(types(order, 1) == t);
    pool = [];
    while numel(pool) < numel(idx)
        pool = [pool, randperm(4)]; %#ok<AGROW>
    end
    ids = d.identities.(d.tasks{t});
    blocks.target_identity(idx) = reshape(ids(pool(1:numel(idx))), [], 1);
end
blocks.lead_in_planned = d.itiRange(1) + diff(d.itiRange) * rand(nB, 1);
blocks.status = repmat({'pending'}, nB, 1);
blocks.start_vbl = nan(nB, 1);
blocks.start_trigger_off_vbl = nan(nB, 1);
blocks.end_vbl = nan(nB, 1);
blocks.end_trigger_off_vbl = nan(nB, 1);
blocks.trigger_emitted = false(nB, 1);
blocks.clock_offset = nan(nB, 1);
blocks.clock_offset_uncertainty = nan(nB, 1);
blocks.n_targets = zeros(nB, 1);
blocks.n_hits = nan(nB, 1);
blocks.n_misses = nan(nB, 1);
blocks.n_false_alarms = nan(nB, 1);
blocks.accuracy = nan(nB, 1);

% ---- trials -------------------------------------------------------------
n = d.trialsPerBlock;
[si, ci, li] = ndgrid(1:4, 1:2, 1:2);            % stimulus, cue side, stimulus side
combos = [si(:), ci(:), li(:)];
N = nB * n;
trials = struct();
trials.trial_index = (1:N)';
trials.block = zeros(N, 1);
trials.trial_in_block = zeros(N, 1);
trials.task = cell(N, 1);
trials.visual_field = cell(N, 1);
trials.target_identity = cell(N, 1);
trials.cue_side = cell(N, 1);
trials.cue_arrow_color = cell(N, 1);
trials.stimulus_side = cell(N, 1);
trials.stimulus_identity = cell(N, 1);
trials.location_cued = false(N, 1);
trials.is_target = false(N, 1);
trials.extra_target = false(N, 1);
trials.iti_planned = zeros(N, 1);
for b = 1:nB
    ids = d.identities.(blocks.task{b});
    c = combos(randperm(n), :);
    for k = 1:n
        r = (b - 1) * n + k;
        cue = sides{c(k, 2)};
        stimSide = sides{c(k, 3)};
        identity = ids{c(k, 1)};
        extra = rand < d.extraTargetProbability;
        if extra
            stimSide = cue;
            identity = blocks.target_identity{b};
        end
        trials.block(r) = b;
        trials.trial_in_block(r) = k;
        trials.task{r} = blocks.task{b};
        trials.visual_field{r} = blocks.visual_field{b};
        trials.target_identity{r} = blocks.target_identity{b};
        trials.cue_side{r} = cue;
        trials.cue_arrow_color{r} = colors{randi(2)};
        trials.stimulus_side{r} = stimSide;
        trials.stimulus_identity{r} = identity;
        trials.location_cued(r) = strcmp(cue, stimSide);
        trials.is_target(r) = trials.location_cued(r) && ...
            strcmp(identity, blocks.target_identity{b});
        trials.extra_target(r) = extra;
        trials.iti_planned(r) = d.itiRange(1) + diff(d.itiRange) * rand;
    end
    blocks.n_targets(b) = sum(trials.is_target(trials.block == b));
end
% Results, filled during the run.
trials.status = repmat({'pending'}, N, 1);
trials.trigger_emitted = false(N, 1);
trials.cue_vbl = nan(N, 1);
trials.cue_trigger_off_vbl = nan(N, 1);
trials.cue_off_vbl = nan(N, 1);
trials.stim_vbl = nan(N, 1);
trials.stim_trigger_off_vbl = nan(N, 1);
trials.stim_off_vbl = nan(N, 1);
trials.responded = false(N, 1);
trials.response_time = nan(N, 1);
trials.outcome = repmat({'n/a'}, N, 1);
trials.n_missed_flips = zeros(N, 1);
end
