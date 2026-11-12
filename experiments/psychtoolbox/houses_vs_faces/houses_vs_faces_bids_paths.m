function paths = houses_vs_faces_bids_paths(bidsRoot, subject, session, run, cfg, create, projectRoot)
%HOUSES_VS_FACES_BIDS_PATHS File names for one run inside a BIDS tree.
%
%   paths = houses_vs_faces_bids_paths(bidsRoot, 'P01', '01', 1, cfg, true, projectRoot)
%
% Layout (task label 'housesvsfaces', run 01), the same as the other
% MEG Psychtoolbox experiments:
%
%   <bidsRoot>/dataset_description.json, README
%   <bidsRoot>/sub-P01/ses-01/meg/sub-P01_ses-01_task-housesvsfaces_run-01_events.tsv/.json
%   <bidsRoot>/sub-P01/ses-01/beh/sub-P01_ses-01_task-housesvsfaces_run-01_beh.tsv
%   <bidsRoot>/stimuli/{faces,houses}/<image>.png
%   <bidsRoot>/sourcedata/sub-P01/ses-01/beh/<base>_desc-snapshot_beh.mat
%   <bidsRoot>/sourcedata/sub-P01/ses-01/beh/<base>_desc-matlabconsole_log.txt
%   <bidsRoot>/sourcedata/sub-P01/ses-01/beh/<base>_desc-<kind>_*   (initialized,
%                                        autosave, abort, crash checkpoints)
%
% The meg/ events files go next to the converted KIT recording (same
% sub/ses/task/run entities).  With CREATE true, directories, the
% dataset-level files and the stimulus images (copied from PROJECTROOT)
% are created if missing.

if nargin < 6
    create = false;
end
if nargin < 7
    projectRoot = '';
end
subject = houses_vs_faces_bids_label(subject, 'sub');
session = houses_vs_faces_bids_label(session, 'ses');
if ~(isnumeric(run) && isscalar(run) && run == round(run) && ...
        run >= 1 && run <= 99)
    error('HousesVsFaces:InvalidRun', 'Run must be a whole number 1-99.');
end

paths = struct();
paths.root = bidsRoot;
paths.subject = subject;
paths.session = session;
paths.run = run;
paths.base = sprintf('sub-%s_ses-%s_task-%s_run-%02d', ...
    subject, session, cfg.taskName, run);
subSes = fullfile(['sub-' subject], ['ses-' session]);
paths.megDir = fullfile(bidsRoot, subSes, 'meg');
paths.behDir = fullfile(bidsRoot, subSes, 'beh');
paths.sourceDir = fullfile(bidsRoot, 'sourcedata', subSes, 'beh');
paths.stimDir = fullfile(bidsRoot, 'stimuli');

% Output files in the structure main.m writes (files.<saveKind>.*).
files = struct();
files.final = struct( ...
    'mat', fullfile(paths.sourceDir, [paths.base '_desc-snapshot_beh.mat']), ...
    'trials', fullfile(paths.behDir, [paths.base '_beh.tsv']), ...
    'events', fullfile(paths.megDir, [paths.base '_events.tsv']), ...
    'eventsJson', fullfile(paths.megDir, [paths.base '_events.json']));
kinds = {'initialized', 'autosave', 'abort', 'crash'};
for k = 1:numel(kinds)
    prefix = fullfile(paths.sourceDir, ...
        sprintf('%s_desc-%s', paths.base, kinds{k}));
    files.(kinds{k}) = struct('mat', [prefix '_beh.mat'], ...
        'trials', [prefix '_beh.tsv'], ...
        'events', [prefix '_events.tsv'], ...
        'eventsJson', [prefix '_events.json']);
end
files.consoleLog = fullfile(paths.sourceDir, ...
    [paths.base '_desc-matlabconsole_log.txt']);
paths.files = files;
paths.events = files.final.events;
paths.snapshot = files.final.mat;
paths.consoleLog = files.consoleLog;

if create
    dirs = {bidsRoot, paths.megDir, paths.behDir, paths.sourceDir};
    for k = 1:numel(dirs)
        if exist(dirs{k}, 'dir') ~= 7
            mkdir(dirs{k});
        end
    end
    writeDatasetFiles(bidsRoot, cfg);
    copyStimuli(projectRoot, paths.stimDir);
end
end

function writeDatasetFiles(bidsRoot, cfg)
descriptionPath = fullfile(bidsRoot, 'dataset_description.json');
if exist(descriptionPath, 'file') ~= 2
    description = struct();
    description.Name = [cfg.taskLongName ' - stimulus computer logs'];
    description.BIDSVersion = '1.8.0';
    description.DatasetType = 'raw';
    description.GeneratedBy = {struct('Name', ...
        'houses_vs_faces (Psychtoolbox)', 'Version', cfg.codeVersion, ...
        'Description', 'NYUAD MEG lab experiments/psychtoolbox/houses_vs_faces')};
    fid = fopen(descriptionPath, 'w', 'n', 'UTF-8');
    if fid ~= -1
        fprintf(fid, '%s\n', jsonencode(description, 'PrettyPrint', true));
        fclose(fid);
    end
end
readmePath = fullfile(bidsRoot, 'README');
if exist(readmePath, 'file') ~= 2
    fid = fopen(readmePath, 'w');
    if fid ~= -1
        fprintf(fid, [ ...
            '%s\n\n' ...
            'Stimulus-computer output of the houses_vs_faces Psychtoolbox ' ...
            'experiment (NYUAD MEG lab).\n' ...
            'meg/*_events.tsv/.json: trigger-alignment event tables; copy ' ...
            'them next to the converted KIT recording with the same ' ...
            'entities.\n' ...
            'beh/*_beh.tsv: one row per planned presentation with flip ' ...
            'timing diagnostics.\n' ...
            'stimuli/: the images shown (stim_file paths are relative to ' ...
            'this folder).\n' ...
            'sourcedata/: MATLAB snapshot, console log and checkpoint ' ...
            'files for each run.\n'], cfg.taskLongName);
        fclose(fid);
    end
end
end

function copyStimuli(projectRoot, stimDir)
if isempty(projectRoot)
    return
end
folders = {'faces', 'houses'};
for k = 1:numel(folders)
    source = fullfile(projectRoot, 'stimuli', folders{k});
    target = fullfile(stimDir, folders{k});
    if exist(source, 'dir') == 7 && exist(target, 'dir') ~= 7
        copyfile(source, target);
    end
end
end
