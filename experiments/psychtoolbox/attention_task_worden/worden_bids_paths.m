function paths = worden_bids_paths(bidsRoot, subject, session, run, cfg, create)
%WORDEN_BIDS_PATHS File names for one run inside a BIDS tree.
%
%   <bidsRoot>/dataset_description.json, README, task-attentionworden_meg.json
%   <bidsRoot>/sub-01/ses-01/meg/<base>_events.tsv/.json   one row per trigger pulse
%   <bidsRoot>/sub-01/ses-01/beh/<base>_beh.tsv/.json      one row per trial
%   <bidsRoot>/sourcedata/sub-01/ses-01/beh/<base>_desc-presses_beh.tsv
%   <bidsRoot>/sourcedata/sub-01/ses-01/beh/<base>_desc-snapshot_beh.mat
%   <bidsRoot>/sourcedata/sub-01/ses-01/beh/<base>_desc-matlabconsole_log.txt
%   <bidsRoot>/sourcedata/sub-01/ses-01/eyetrack/<base>_eyetrack.edf
% with <base> = sub-01_ses-01_task-attentionworden_run-01.

if nargin < 6
    create = false;
end
subject = worden_bids_label(subject, 'sub');
session = worden_bids_label(session, 'ses');
if ~(isnumeric(run) && isscalar(run) && run == round(run) && run >= 1 && run <= 99)
    error('Worden:InvalidRun', 'Run must be a whole number 1-99.');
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
paths.events = fullfile(paths.megDir, [paths.base '_events.tsv']);
paths.eventsJson = fullfile(paths.megDir, [paths.base '_events.json']);
paths.beh = fullfile(paths.behDir, [paths.base '_beh.tsv']);
paths.behJson = fullfile(paths.behDir, [paths.base '_beh.json']);
paths.presses = fullfile(paths.sourceDir, [paths.base '_desc-presses_beh.tsv']);
paths.snapshot = fullfile(paths.sourceDir, [paths.base '_desc-snapshot_beh.mat']);
paths.consoleLog = fullfile(paths.sourceDir, [paths.base '_desc-matlabconsole_log.txt']);
paths.edf = fullfile(paths.eyeDir, [paths.base '_eyetrack.edf']);
paths.taskMegJson = fullfile(bidsRoot, ['task-' cfg.taskName '_meg.json']);
% EyeLink host file name: at most 8 characters before .edf.
tail = @(s, n) s(max(1, numel(s) - n + 1):end);
paths.edfHostName = sprintf('W%s%s%02d.edf', tail(subject, 3), tail(session, 2), run);

if create
    dirs = {bidsRoot, paths.megDir, paths.behDir, paths.sourceDir};
    if ~strcmp(cfg.opts.eyeTracker, 'off')
        dirs{end + 1} = paths.eyeDir;
    end
    for k = 1:numel(dirs)
        if exist(dirs{k}, 'dir') ~= 7
            mkdir(dirs{k});
        end
    end
    descriptionPath = fullfile(bidsRoot, 'dataset_description.json');
    if exist(descriptionPath, 'file') ~= 2
        description = struct();
        description.Name = [cfg.taskLongName ' - stimulus computer logs'];
        description.BIDSVersion = '1.8.0';
        description.DatasetType = 'raw';
        description.GeneratedBy = {struct('Name', 'attention_task_worden (Psychtoolbox)', ...
            'Version', cfg.codeVersion, 'Description', ...
            'NYUAD MEG lab experiments/psychtoolbox/attention_task_worden')};
        description.ReferencesAndLinks = {'https://doi.org/10.1523/JNEUROSCI.20-06-j0002.2000'};
        worden_write_json(descriptionPath, description);
    end
    if exist(paths.taskMegJson, 'file') ~= 2
        md = struct();
        md.TaskName = cfg.taskName;
        md.TaskDescription = worden_task_description(cfg);
        md.Instructions = worden_instructions('summary');
        md.Manufacturer = 'KIT/Yokogawa';
        md.InstitutionName = 'New York University Abu Dhabi';
        md.PowerLineFrequency = 50;
        md.DewarPosition = 'upright';
        worden_write_json(paths.taskMegJson, md);
    end
    readmePath = fullfile(bidsRoot, 'README');
    if exist(readmePath, 'file') ~= 2
        fid = fopen(readmePath, 'w');
        if fid ~= -1
            fprintf(fid, ['%s\n\nStimulus-computer output of the attention_task_worden ' ...
                'Psychtoolbox experiment (NYUAD MEG lab).\n' ...
                'meg/*_events.tsv/.json: one row per trigger pulse; copy next to the KIT ' ...
                'recording of the same run.\n' ...
                'beh/*_beh.tsv/.json: one row per trial with the response and flip timing.\n' ...
                'sourcedata/: every button press, MATLAB snapshot, console log, EyeLink EDF.\n' ...
                'task-attentionworden_meg.json: task-level fields for the MEG sidecar.\n'], ...
                cfg.taskLongName);
            fclose(fid);
        end
    end
end
end
