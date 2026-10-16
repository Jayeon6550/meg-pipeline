function paths = button_lr_bids_paths(bidsRoot, subject, session, run, cfg, create)
%FLIPPED_SQUARES_BIDS_PATHS File names for one run inside a BIDS tree.
%
%   paths = button_lr_bids_paths(bidsRoot, 'P01', '01', 1, cfg, true)
%
% Layout (task label 'buttonlr', run 01):
%
%   <bidsRoot>/dataset_description.json, README
%   <bidsRoot>/sub-P01/ses-01/meg/sub-P01_ses-01_task-buttonlr_run-01_events.tsv/.json
%   <bidsRoot>/sub-P01/ses-01/beh/sub-P01_ses-01_task-buttonlr_run-01_beh.tsv/.json
%   <bidsRoot>/stimuli/task-buttonlr/<cue>.png
%   <bidsRoot>/sourcedata/sub-P01/ses-01/beh/<base>_desc-snapshot_beh.mat
%   <bidsRoot>/sourcedata/sub-P01/ses-01/beh/<base>_desc-matlabconsole_log.txt
%   <bidsRoot>/sourcedata/sub-P01/ses-01/beh/<base>_desc-presses_beh.tsv (every press)
%
% The meg/ events files are copied next to the converted KIT recording
% (same sub/ses/task/run entities) when the raw .con is added to the MEG
% BIDS dataset.  With CREATE true, directories and the dataset-level
% files are created if missing.

if nargin < 6
    create = false;
end
subject = button_lr_bids_label(subject, 'sub');
session = button_lr_bids_label(session, 'ses');
if ~(isnumeric(run) && isscalar(run) && run == round(run) && ...
        run >= 1 && run <= 99)
    error('ButtonLR:InvalidRun', 'Run must be a whole number 1-99.');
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
paths.stimRelDir = ['task-' cfg.taskName];
paths.stimDir = fullfile(bidsRoot, 'stimuli', paths.stimRelDir);
paths.events = fullfile(paths.megDir, [paths.base '_events.tsv']);
paths.eventsJson = fullfile(paths.megDir, [paths.base '_events.json']);
paths.beh = fullfile(paths.behDir, [paths.base '_beh.tsv']);
paths.behJson = fullfile(paths.behDir, [paths.base '_beh.json']);
paths.snapshot = fullfile(paths.sourceDir, ...
    [paths.base '_desc-snapshot_beh.mat']);
paths.consoleLog = fullfile(paths.sourceDir, ...
    [paths.base '_desc-matlabconsole_log.txt']);
paths.pressLog = fullfile(paths.sourceDir, [paths.base '_desc-presses_beh.tsv']);

if create
    dirs = {bidsRoot, paths.megDir, paths.behDir, paths.sourceDir, ...
        paths.stimDir};
    for k = 1:numel(dirs)
        if exist(dirs{k}, 'dir') ~= 7
            mkdir(dirs{k});
        end
    end
    writeDatasetFiles(bidsRoot, cfg);
end
end

function writeDatasetFiles(bidsRoot, cfg)
descriptionPath = fullfile(bidsRoot, 'dataset_description.json');
if exist(descriptionPath, 'file') ~= 2
    description = struct();
    description.Name = [cfg.taskLongName ' - stimulus computer logs'];
    description.BIDSVersion = '1.8.0';
    description.DatasetType = 'raw';
    generatedBy = struct('Name', 'button_lr (Psychtoolbox)', ...
        'Version', cfg.codeVersion, 'Description', ...
        'NYUAD MEG lab experiments/psychtoolbox/button_press_lr');
    description.GeneratedBy = {generatedBy};
    button_lr_write_json(descriptionPath, description);
end
readmePath = fullfile(bidsRoot, 'README');
if exist(readmePath, 'file') ~= 2
    fid = fopen(readmePath, 'w');
    if fid ~= -1
        fprintf(fid, [ ...
            '%s\n\n' ...
            'Stimulus-computer output of the button_lr Psychtoolbox ' ...
            'experiment (NYUAD MEG lab).\n' ...
            'meg/*_events.tsv/.json: trigger-alignment event tables; copy ' ...
            'them next to the converted KIT recording with the same ' ...
            'entities.\n' ...
            'beh/*_beh.tsv/.json: one row per planned presentation with ' ...
            'cue timing and the response.\n' ...
            'stimuli/: the cue images shown.\n' ...
            'sourcedata/: MATLAB snapshot and console log for each run.\n'], ...
            cfg.taskLongName);
        fclose(fid);
    end
end
end
