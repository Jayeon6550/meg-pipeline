function paths = attention_bids_paths(bidsRoot, subject, session, run, cfg, create)
%ATTENTION_BIDS_PATHS File names for one run inside a BIDS tree.
%
%   <bidsRoot>/dataset_description.json, README, task-attention_meg.json
%   <bidsRoot>/sub-01/ses-01/meg/sub-01_ses-01_task-attention_run-01_events.tsv/.json
%   <bidsRoot>/sub-01/ses-01/beh/sub-01_ses-01_task-attention_run-01_beh.tsv/.json
%   <bidsRoot>/stimuli/task-attention/arrowLeft.png, arrowRight.png
%   <bidsRoot>/sourcedata/sub-01/ses-01/beh/<base>_desc-snapshot_beh.mat
%   <bidsRoot>/sourcedata/sub-01/ses-01/beh/<base>_desc-matlabconsole_log.txt
%   <bidsRoot>/sourcedata/sub-01/ses-01/eyetrack/<base>_eyetrack.edf
%
% The meg/ events files go next to the KIT recording of the same run when
% the .con is added to the MEG BIDS dataset.

if nargin < 6
    create = false;
end
subject = attention_bids_label(subject, 'sub');
session = attention_bids_label(session, 'ses');
if ~(isnumeric(run) && isscalar(run) && run == round(run) && run >= 1 && run <= 99)
    error('Attention:InvalidRun', 'Run must be a whole number 1-99.');
end
paths = struct();
paths.root = bidsRoot;
paths.subject = subject;
paths.session = session;
paths.run = run;
paths.base = sprintf('sub-%s_ses-%s_task-%s_run-%02d', subject, session, ...
    cfg.taskName, run);
subSes = fullfile(['sub-' subject], ['ses-' session]);
paths.megDir = fullfile(bidsRoot, subSes, 'meg');
paths.behDir = fullfile(bidsRoot, subSes, 'beh');
paths.sourceDir = fullfile(bidsRoot, 'sourcedata', subSes, 'beh');
paths.eyeDir = fullfile(bidsRoot, 'sourcedata', subSes, 'eyetrack');
paths.stimRelDir = ['task-' cfg.taskName];
paths.stimDir = fullfile(bidsRoot, 'stimuli', paths.stimRelDir);
paths.events = fullfile(paths.megDir, [paths.base '_events.tsv']);
paths.eventsJson = fullfile(paths.megDir, [paths.base '_events.json']);
paths.beh = fullfile(paths.behDir, [paths.base '_beh.tsv']);
paths.behJson = fullfile(paths.behDir, [paths.base '_beh.json']);
paths.snapshot = fullfile(paths.sourceDir, [paths.base '_desc-snapshot_beh.mat']);
paths.consoleLog = fullfile(paths.sourceDir, [paths.base '_desc-matlabconsole_log.txt']);
paths.edf = fullfile(paths.eyeDir, [paths.base '_eyetrack.edf']);
paths.taskMegJson = fullfile(bidsRoot, ['task-' cfg.taskName '_meg.json']);
% EyeLink host file name: at most 8 characters before .edf.
tail = @(s, n) s(max(1, numel(s) - n + 1):end);
paths.edfHostName = sprintf('A%s%s%02d.edf', tail(subject, 3), tail(session, 2), run);

if create
    dirs = {bidsRoot, paths.megDir, paths.behDir, paths.sourceDir, paths.stimDir};
    if ~strcmp(cfg.opts.eyeTracker, 'off')
        dirs{end + 1} = paths.eyeDir;
    end
    for k = 1:numel(dirs)
        if exist(dirs{k}, 'dir') ~= 7
            mkdir(dirs{k});
        end
    end
    writeDatasetFiles(bidsRoot, cfg, paths);
end
end

function writeDatasetFiles(bidsRoot, cfg, paths)
descriptionPath = fullfile(bidsRoot, 'dataset_description.json');
if exist(descriptionPath, 'file') ~= 2
    description = struct();
    description.Name = [cfg.taskLongName ' - stimulus computer logs'];
    description.BIDSVersion = '1.8.0';
    description.DatasetType = 'raw';
    generatedBy = struct('Name', 'attention_task_improved (Psychtoolbox)', ...
        'Version', cfg.codeVersion, 'Description', ...
        'NYUAD MEG lab experiments/psychtoolbox/attention_task_improved');
    description.GeneratedBy = {generatedBy};
    attention_write_json(descriptionPath, description);
end
if exist(paths.taskMegJson, 'file') ~= 2
    % Task-level fields of the MEG sidecar (BIDS inheritance).  Merge them
    % into the *_meg.json written when the .con is converted.
    md = struct();
    md.TaskName = cfg.taskName;
    md.TaskDescription = attention_task_description(cfg);
    md.Instructions = attention_instructions();
    md.Manufacturer = 'KIT/Yokogawa';
    md.InstitutionName = 'New York University Abu Dhabi';
    md.PowerLineFrequency = 50;
    md.DewarPosition = 'upright';
    attention_write_json(paths.taskMegJson, md);
end
readmePath = fullfile(bidsRoot, 'README');
if exist(readmePath, 'file') ~= 2
    fid = fopen(readmePath, 'w');
    if fid ~= -1
        fprintf(fid, ['%s\n\nStimulus-computer output of the attention_task_improved ' ...
            'Psychtoolbox experiment (NYUAD MEG lab).\n' ...
            'meg/*_events.tsv/.json: one row per trigger pulse; copy next to the KIT ' ...
            'recording of the same run.\n' ...
            'beh/*_beh.tsv/.json: every planned event with flip-timing diagnostics.\n' ...
            'stimuli/: the cue images shown.\n' ...
            'sourcedata/: MATLAB snapshot, console log and EyeLink EDF of each run.\n' ...
            'task-attention_meg.json: task-level fields for the MEG sidecar.\n'], ...
            cfg.taskLongName);
        fclose(fid);
    end
end
end
