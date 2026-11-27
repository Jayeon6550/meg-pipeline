function report = validate_arabic_localizer_manifest(manifestInput, projectRoot)
%VALIDATE_ARABIC_LOCALIZER_MANIFEST Check design balance and image assets.
%
% REPORT = VALIDATE_ARABIC_LOCALIZER_MANIFEST() validates the manifest next
% to this file.  A table or another CSV path may be supplied for testing.

if nargin < 1 || isempty(manifestInput)
    projectRoot = fileparts(mfilename('fullpath'));
    manifestInput = fullfile(projectRoot, 'stimuli', ...
        'stimulus_manifest.csv');
end

if istable(manifestInput)
    manifest = manifestInput;
    if nargin < 2 || isempty(projectRoot)
        projectRoot = fileparts(mfilename('fullpath'));
    end
else
    manifestPath = char(manifestInput);
    if exist(manifestPath, 'file') ~= 2
        error('ArabicLocalizer:MissingManifest', ...
            'Stimulus manifest does not exist: %s', manifestPath);
    end
    manifest = readtable(manifestPath, 'TextType', 'string', ...
        'Encoding', 'UTF-8', 'VariableNamingRule', 'preserve');
    if nargin < 2 || isempty(projectRoot)
        projectRoot = fileparts(fileparts(manifestPath));
    end
end

requiredColumns = {'stimulus_id', 'condition', 'source_id', 'arabic_text', ...
    'source_category', 'length', 'asset_file'};
missingColumns = setdiff(requiredColumns, manifest.Properties.VariableNames);
if ~isempty(missingColumns)
    error('ArabicLocalizer:InvalidManifestColumns', ...
        'Manifest is missing columns: %s', strjoin(missingColumns, ', '));
end
if height(manifest) ~= 80
    error('ArabicLocalizer:WrongManifestSize', ...
        'Manifest must contain 80 unique stimuli; found %d.', ...
        height(manifest));
end

stimulusIds = string(manifest.stimulus_id);
if any(ismissing(stimulusIds) | strlength(strtrim(stimulusIds)) == 0)
    error('ArabicLocalizer:BlankStimulusId', ...
        'Every stimulus_id must be nonblank.');
end
if numel(unique(stimulusIds)) ~= height(manifest)
    error('ArabicLocalizer:DuplicateStimulusId', ...
        'Every stimulus_id must be unique.');
end

expectedConditions = ["arabic_word"; "arabic_nonword"; "face"; "house"];
conditions = string(manifest.condition);
unexpectedConditions = setdiff(unique(conditions), expectedConditions);
if ~isempty(unexpectedConditions)
    error('ArabicLocalizer:UnexpectedCondition', ...
        'Unexpected condition labels: %s', ...
        strjoin(cellstr(unexpectedConditions), ', '));
end

conditionCounts = zeros(numel(expectedConditions), 1);
for conditionIndex = 1:numel(expectedConditions)
    conditionCounts(conditionIndex) = ...
        sum(conditions == expectedConditions(conditionIndex));
    if conditionCounts(conditionIndex) ~= 20
        error('ArabicLocalizer:UnbalancedConditions', ...
            'Condition %s must contain 20 stimuli; found %d.', ...
            expectedConditions(conditionIndex), ...
            conditionCounts(conditionIndex));
    end
end

arabicText = string(manifest.arabic_text);
arabicText(ismissing(arabicText)) = "";
arabicRows = ismember(conditions, ["arabic_word", "arabic_nonword"]);
if any(strlength(strtrim(arabicText(arabicRows))) == 0)
    error('ArabicLocalizer:BlankArabicText', ...
        'Every Arabic word and nonword row must contain arabic_text.');
end
if any(strlength(strtrim(arabicText(~arabicRows))) > 0)
    error('ArabicLocalizer:UnexpectedImageText', ...
        'Face and house rows must not contain arabic_text.');
end

sourceCategories = string(manifest.source_category);
stimulusLengths = manifest.length;
for category = ["Artificial", "Natural"]
    for requestedLength = [4 5]
        cellCount = sum(conditions == "arabic_word" & ...
            sourceCategories == category & stimulusLengths == requestedLength);
        if cellCount ~= 5
            error('ArabicLocalizer:UnbalancedWordCells', ...
                'Need 5 %s length-%d words; found %d.', ...
                category, requestedLength, cellCount);
        end
    end
end
for requestedLength = [4 5]
    cellCount = sum(conditions == "arabic_nonword" & ...
        stimulusLengths == requestedLength);
    if cellCount ~= 10
        error('ArabicLocalizer:UnbalancedNonwordLengths', ...
            'Need 10 length-%d nonwords; found %d.', ...
            requestedLength, cellCount);
    end
end

assetFiles = string(manifest.asset_file);
if numel(unique(assetFiles)) ~= height(manifest)
    error('ArabicLocalizer:DuplicateAssetPath', ...
        'Every manifest row must reference a distinct asset_file.');
end

for row = 1:height(manifest)
    assetPath = fullfile(projectRoot, char(assetFiles(row)));
    if exist(assetPath, 'file') ~= 2
        error('ArabicLocalizer:MissingAsset', ...
            'Missing asset for %s: %s', stimulusIds(row), assetPath);
    end
    imageInfo = imfinfo(assetPath);
    if imageInfo.Width ~= 255 || imageInfo.Height ~= 255
        error('ArabicLocalizer:WrongAssetDimensions', ...
            'Asset %s must be 255x255; found %dx%d.', ...
            assetPath, imageInfo.Width, imageInfo.Height);
    end

    % Arabic is pre-rendered to avoid right-to-left/font differences on the
    % stimulus PC.  Check the intended white-on-black representation.
    if arabicRows(row)
        imageData = imread(assetPath);
        if ismatrix(imageData)
            imageData = repmat(imageData, 1, 1, 3);
        elseif size(imageData, 3) == 4
            imageData = imageData(:, :, 1:3);
        end
        cornerPixels = [reshape(imageData(1, 1, :), 1, []), ...
            reshape(imageData(1, end, :), 1, []), ...
            reshape(imageData(end, 1, :), 1, []), ...
            reshape(imageData(end, end, :), 1, [])];
        if any(cornerPixels ~= 0)
            error('ArabicLocalizer:ArabicBackgroundNotBlack', ...
                'Arabic asset %s must have a black background.', assetPath);
        end
        if max(imageData(:)) < 250
            error('ArabicLocalizer:ArabicForegroundNotWhite', ...
                'Arabic asset %s does not contain white lettering.', assetPath);
        end
    end
end

report = struct();
report.validated_at = datetime('now');
report.total_stimuli = height(manifest);
report.condition_counts = table(expectedConditions, conditionCounts, ...
    'VariableNames', {'condition', 'count'});
report.asset_count = numel(assetFiles);
report.project_root = projectRoot;
end
