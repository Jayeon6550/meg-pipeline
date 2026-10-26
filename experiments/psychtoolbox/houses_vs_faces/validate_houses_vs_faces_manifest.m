function report = validate_houses_vs_faces_manifest(manifestInput, projectRoot)
%VALIDATE_HOUSES_VS_FACES_MANIFEST Check design balance and image assets.
%
% REPORT = VALIDATE_HOUSES_VS_FACES_MANIFEST() validates the manifest next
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
        error('HousesVsFaces:MissingManifest', ...
            'Stimulus manifest does not exist: %s', manifestPath);
    end
    manifest = readtable(manifestPath, 'TextType', 'string', ...
        'Encoding', 'UTF-8', 'VariableNamingRule', 'preserve');
    if nargin < 2 || isempty(projectRoot)
        projectRoot = fileparts(fileparts(manifestPath));
    end
end

requiredColumns = {'stimulus_id', 'condition', 'source_id', ...
    'source_category', 'asset_file'};
missingColumns = setdiff(requiredColumns, manifest.Properties.VariableNames);
if ~isempty(missingColumns)
    error('HousesVsFaces:InvalidManifestColumns', ...
        'Manifest is missing columns: %s', strjoin(missingColumns, ', '));
end
if height(manifest) ~= 40
    error('HousesVsFaces:WrongManifestSize', ...
        'Manifest must contain 40 unique stimuli; found %d.', ...
        height(manifest));
end

stimulusIds = string(manifest.stimulus_id);
if any(ismissing(stimulusIds) | strlength(strtrim(stimulusIds)) == 0)
    error('HousesVsFaces:BlankStimulusId', ...
        'Every stimulus_id must be nonblank.');
end
if numel(unique(stimulusIds)) ~= height(manifest)
    error('HousesVsFaces:DuplicateStimulusId', ...
        'Every stimulus_id must be unique.');
end

expectedConditions = ["face"; "house"];
conditions = string(manifest.condition);
unexpectedConditions = setdiff(unique(conditions), expectedConditions);
if ~isempty(unexpectedConditions)
    error('HousesVsFaces:UnexpectedCondition', ...
        'Unexpected condition labels: %s', ...
        strjoin(cellstr(unexpectedConditions), ', '));
end

conditionCounts = zeros(numel(expectedConditions), 1);
for conditionIndex = 1:numel(expectedConditions)
    conditionCounts(conditionIndex) = ...
        sum(conditions == expectedConditions(conditionIndex));
    if conditionCounts(conditionIndex) ~= 20
        error('HousesVsFaces:UnbalancedConditions', ...
            'Condition %s must contain 20 stimuli; found %d.', ...
            expectedConditions(conditionIndex), ...
            conditionCounts(conditionIndex));
    end
end

assetFiles = string(manifest.asset_file);
if numel(unique(assetFiles)) ~= height(manifest)
    error('HousesVsFaces:DuplicateAssetPath', ...
        'Every manifest row must reference a distinct asset_file.');
end

for row = 1:height(manifest)
    assetPath = fullfile(projectRoot, char(assetFiles(row)));
    if exist(assetPath, 'file') ~= 2
        error('HousesVsFaces:MissingAsset', ...
            'Missing asset for %s: %s', stimulusIds(row), assetPath);
    end
    imageInfo = imfinfo(assetPath);
    if imageInfo.Width ~= 255 || imageInfo.Height ~= 255
        error('HousesVsFaces:WrongAssetDimensions', ...
            'Asset %s must be 255x255; found %dx%d.', ...
            assetPath, imageInfo.Width, imageInfo.Height);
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
