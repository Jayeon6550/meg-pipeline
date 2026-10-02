function schedule = build_arabic_localizer_schedule(manifest, cfg, triggerMap)
%BUILD_ARABIC_LOCALIZER_SCHEDULE Create two constrained randomized passes.
%
% Every selected stimulus occurs exactly once in each pass.  Across the
% complete run (including the pass boundary), no condition can occur more
% than cfg.maxConditionRun times consecutively.  The final stimulus of one
% pass cannot be the first stimulus of the next pass.

if ~istable(manifest)
    error('ArabicLocalizer:ScheduleNeedsTable', ...
        'manifest must be a MATLAB table.');
end
if cfg.nPasses < 1 || cfg.nPasses ~= round(cfg.nPasses)
    error('ArabicLocalizer:InvalidPassCount', ...
        'cfg.nPasses must be a positive integer.');
end
if cfg.maxConditionRun < 1 || ...
        cfg.maxConditionRun ~= round(cfg.maxConditionRun)
    error('ArabicLocalizer:InvalidRunConstraint', ...
        'cfg.maxConditionRun must be a positive integer.');
end

expectedConditions = string(triggerMap.conditions.condition);
manifestConditions = string(manifest.condition);
selectedManifestRows = zeros(0, 1);

for conditionIndex = 1:numel(expectedConditions)
    matchingRows = find(manifestConditions == expectedConditions(conditionIndex));
    if isfinite(cfg.itemsPerCondition)
        if cfg.itemsPerCondition < 1 || ...
                cfg.itemsPerCondition ~= round(cfg.itemsPerCondition)
            error('ArabicLocalizer:InvalidDebugItemCount', ...
                'itemsPerCondition must be a positive integer or Inf.');
        end
        if numel(matchingRows) < cfg.itemsPerCondition
            error('ArabicLocalizer:InsufficientConditionItems', ...
                'Condition %s has fewer than %d items.', ...
                expectedConditions(conditionIndex), cfg.itemsPerCondition);
        end
        % Randomize the debug subset too, so repeated dry runs exercise
        % different assets rather than always selecting the first rows.
        matchingRows = matchingRows(randperm(numel(matchingRows), ...
            cfg.itemsPerCondition));
    end
    selectedManifestRows = [selectedManifestRows; matchingRows(:)]; %#ok<AGROW>
end

baseManifest = manifest(selectedManifestRows, :);
nItemsPerPass = height(baseManifest);
allManifestRows = zeros(nItemsPerPass * cfg.nPasses, 1);
passNumbers = zeros(nItemsPerPass * cfg.nPasses, 1);
passTrials = zeros(nItemsPerPass * cfg.nPasses, 1);

previousConditionTail = strings(0, 1);
previousLastStimulus = "";
writeIndex = 0;

for passNumber = 1:cfg.nPasses
    foundOrder = false;
    for attempt = 1:10000
        candidateOrder = randperm(nItemsPerPass);
        candidateConditions = string(baseManifest.condition(candidateOrder));
        candidateStimuli = string(baseManifest.stimulus_id(candidateOrder));
        if previousLastStimulus ~= "" && ...
                candidateStimuli(1) == previousLastStimulus
            continue
        end
        if ~conditionSequenceIsValid(previousConditionTail, ...
                candidateConditions, cfg.maxConditionRun)
            continue
        end
        foundOrder = true;
        break
    end
    if ~foundOrder
        error('ArabicLocalizer:RandomizationFailed', ...
            'Could not create pass %d after 10,000 shuffles.', passNumber);
    end

    passRows = selectedManifestRows(candidateOrder);
    targetRows = writeIndex + (1:nItemsPerPass);
    allManifestRows(targetRows) = passRows;
    passNumbers(targetRows) = passNumber;
    passTrials(targetRows) = (1:nItemsPerPass)';
    writeIndex = writeIndex + nItemsPerPass;

    tailLength = min(cfg.maxConditionRun, numel(candidateConditions));
    previousConditionTail = candidateConditions(end - tailLength + 1:end);
    previousLastStimulus = candidateStimuli(end);
end

schedule = manifest(allManifestRows, :);
presentationIndex = (1:height(schedule))';
repeatNumber = passNumbers;
manifestIndex = allManifestRows;
schedule = addvars(schedule, presentationIndex, passNumbers, passTrials, ...
    repeatNumber, manifestIndex, 'Before', 1, 'NewVariableNames', ...
    {'presentation_index', 'pass_number', 'pass_trial', ...
    'repeat_number', 'manifest_index'});

% Attach the trigger definition to every row so the saved trial table is
% self-describing even when read without the MATLAB snapshot.
nTrials = height(schedule);
triggerChannel = zeros(nTrials, 1);
triggerRgbR = zeros(nTrials, 1);
triggerRgbG = zeros(nTrials, 1);
triggerRgbB = zeros(nTrials, 1);
for row = 1:nTrials
    mapRow = triggerMap.conditions.condition == string(schedule.condition(row));
    if nnz(mapRow) ~= 1
        error('ArabicLocalizer:MissingTriggerMapping', ...
            'Condition %s does not have exactly one trigger mapping.', ...
            string(schedule.condition(row)));
    end
    triggerChannel(row) = triggerMap.conditions.channel(mapRow);
    triggerRgbR(row) = triggerMap.conditions.rgb_r(mapRow);
    triggerRgbG(row) = triggerMap.conditions.rgb_g(mapRow);
    triggerRgbB(row) = triggerMap.conditions.rgb_b(mapRow);
end
schedule = addvars(schedule, triggerChannel, triggerRgbR, triggerRgbG, ...
    triggerRgbB, 'NewVariableNames', {'trigger_channel', ...
    'trigger_rgb_r', 'trigger_rgb_g', 'trigger_rgb_b'});

if ~conditionSequenceIsValid(strings(0, 1), ...
        string(schedule.condition), cfg.maxConditionRun)
    error('ArabicLocalizer:InternalScheduleError', ...
        'The completed schedule violates the condition-run constraint.');
end
for passNumber = 1:cfg.nPasses
    passRows = schedule.pass_number == passNumber;
    if numel(unique(string(schedule.stimulus_id(passRows)))) ~= nItemsPerPass
        error('ArabicLocalizer:DuplicateWithinPass', ...
            'Pass %d does not contain every selected item once.', passNumber);
    end
end
end

function isValid = conditionSequenceIsValid(previousTail, candidate, maxRun)
sequence = [string(previousTail(:)); string(candidate(:))];
if isempty(sequence)
    isValid = true;
    return
end

currentRun = 1;
isValid = true;
for index = 2:numel(sequence)
    if sequence(index) == sequence(index - 1)
        currentRun = currentRun + 1;
        if currentRun > maxRun
            isValid = false;
            return
        end
    else
        currentRun = 1;
    end
end
end
