function varargout = nw_save(command, varargin)
%NW_SAVE One way to save what an experiment produces on the MEG stimulus computer.
%
% NYUAD MEG lab standard, version 1.1. Documentation: docs "Experiment
% design". The Python twin of this function is
% experiments/psychopy/template/nw_save.py: same folders, same file names,
% same columns.
%
% This file is part of the experiment template
% (experiments/psychtoolbox/template): copy the whole template folder to
% start an experiment. An experiment keeps the copy it was written and
% tested with: when the lab updates the standard, the template changes and
% the experiments that already run are left as they are. The version is
% written in every snapshot (NWSaveVersion, NWSaveFile).
%
% With the template, what the experiment is (dataset, task, triggers,
% devices) is written once in experiment.json and the run is opened with
%
%   nw_save('Start', 'experimentDir', here, 'definition', 'experiment.json', 'launch', launch);
%
% Without it, the same things are given as arguments, as below.
%
% nw_save writes files and nothing else: it sends no trigger and talks to no
% device. The experiment sends the pulse, then tells nw_save about it.
%
% Called like Screen or Datapixx: a command, then its arguments. One run is
% open at a time and nw_save keeps it, so there is nothing to pass around.
% While a run is open the function is locked in memory, so a "clear all" in
% the experiment does not lose the run; nw_save('Finish') unlocks it.
%
%   nw_save('Start', 'experimentDir', fileparts(mfilename('fullpath')), ...
%       'dataset', 'my-study', 'task', 'mystudy', 'subject', '0955', 'session', '01', ...
%       'triggerMode', 'single_channel', ...
%       'triggers', struct( ...
%           'cue',      struct('line', 224, 'modality', 'visual'), ...
%           'target',   struct('line', 225, 'modality', 'visual'), ...
%           'response', struct('line', 226, 'modality', 'response')), ...
%       'devices', {'responsepixx', 'photodiode'});     % only what this experiment uses
%
%   nw_save('Trigger', 'cue', vbl, 'trial_index', k, 'cue_side', 'left');
%   nw_save('Press', tPress, 'right box/red', 'trial_index', k, 'response_time', rt);
%   nw_save('Trial', 'trial_index', k, 'condition', 'valid', 'response', 'left', ...
%       'response_time', rt, 'correct', true);
%   nw_save('Finish', 'completed');
%
% Commands (not case sensitive)
%   paths = nw_save('Start', name, value, ...)   open a run. Names:
%       definition     experiment.json (file name, or the result of
%                      nw_save('ReadDefinition')): dataset, task, trigger mode,
%                      triggers, devices, column descriptions
%       launch         what nw_launcher returned: subject, session, run,
%                      official, and which devices are on for this run
%     and, without the template or to override them:
%       experimentDir  folder of the experiment; the output goes to its data/
%                      (official runs) or data_test/ folder
%       dataset        name of the dataset folder of the project on NYU Box
%       task           BIDS task label (letters and digits)
%       subject, session ('01'), run ([] = next free run number)
%       official       true (default): data/; false: data_test/
%       triggerMode    'single_channel' (one KIT line per event), 'binary_coded'
%                      (one code 1-255 per event) or 'none' (no triggers: rest)
%       triggers       struct, one field per event: struct('line', 224, 'modality',
%                      'visual', 'description', '...'); binary_coded: 'code' instead
%                      of 'line'. modality: visual, auditory, response or other
%       devices        what the experiment uses besides the display and the
%                      triggers: cell array with any of responsepixx, keyboard,
%                      photodiode, eyelink, audio, microphone, dial; or a struct
%                      with one field per device holding its settings
%       taskDescription, instructions, clock (which clock the times come from),
%       software (struct), codeVersion, timingConstraints (cell array of structs,
%       see nw_save('StimulusLogConstraint')), triggerDuration (how long a pulse
%       stays on: struct('Frames', 1, 'FrameMs', 8.3333) or struct('Ms', 30);
%       with a definition, PulseFrames frames of the Display.RefreshRateHz of
%       experiment.json), autosave (true: save after every trial),
%       captureConsole (true: diary to the console log)
%   nw_save('Trigger', name, stimTime, column, value, ...)   one trigger pulse;
%       stimTime is the time of the flip that carries it. Columns the function
%       knows: trial_index, duration (of the event), trigger_delay (0), sent
%       (true), trial_type (name), trigger_duration (how long the pulse stayed
%       on, s: time of the flip that ends it - stimTime); any other column is
%       added to events.tsv.
%   nw_save('SetTriggerDuration', 'frames', n, 'frameMs', ms)   how long a pulse
%       is meant to stay on, for events.json (TriggerDuration); or 'ms', 30 for
%       a pulse not tied to the display. Stage 1 of the pipeline compares
%       every pulse of the recording with it.
%   nw_save('Trial', column, value, ...)         one trial of beh.tsv; saves the run
%   nw_save('Press', stimTime, button, column, value, ...)   responsepixx, keyboard
%   nw_save('Dial', stimTime, value, column, value, ...)     dial
%   path = nw_save('Voice', stimTime, column, value, ...)    microphone: where to
%       save the next sound file
%   nw_save('Log', table, column, value, ...)    one row of a device table
%   nw_save('AddTable', name, columns, about)    a table of your own
%   nw_save('Describe', column, description, units, levels, table)   what a column
%       of your own contains; only column and description are needed. Without
%       table the description is used in every table that has the column.
%   nw_save('SetDevice', device, name, value, ...)   what is only known during the
%       run (calibration result, sampling rate...)
%   nw_save('Info', name, value)                 anything else worth keeping
%   path = nw_save('Path', key)                  'events', 'beh', 'console_log',
%       'snapshot', 'edf' (eyelink), a table name, 'root', 'base'...
%   name = nw_save('EyeLinkHostName')            EDF name for the host PC (8 chars)
%   c = nw_save('StimulusLogConstraint', toleranceMs)   timing constraint: the
%       recording must reproduce the intervals of stim_time
%   nw_save('Write')                             save everything logged so far
%   nw_save('Write', 'running')                  the same, and mark the run as started
%   findings = nw_save('Finish', status, err)    last save and self-check; status:
%       'completed' (default), 'aborted' or 'crashed'; err: the MException
%   tf = nw_save('IsOpen')
%   def = nw_save('ReadDefinition', file)        experiment.json, read and checked
%   def = nw_save('Definition')                  the definition of the open run
%   n = nw_save('NextRun', experimentDir, dataset, task, subject, session, official)
%   d = nw_save('Devices')                       the devices of the standard
%
% Wrap the experiment so that a crash still saves the run:
%
%   try
%       ... experiment ...
%       nw_save('Finish', 'completed');
%   catch err
%       nw_save('Finish', 'crashed', err);
%       sca; rethrow(err);
%   end
%
% Check a folder afterwards:  python nw_save.py check <experimentDir>/data/<dataset>

% Reading order: the dispatcher below, then
%   The standard     localDevices, localTables, the fixed columns
%   Start            names, paths, folders
%   Tables           rows are kept in memory and added to the end of their file
%   Content          what goes into each .json
%   Writers          TSV, JSON

persistent R
if isempty(R)
    R = struct('open', false);
end
if nargin < 1
    help nw_save
    return
end

into = '';              % logging commands: the table that gets a row, and the row
row = [];
switch lower(command)
    case 'start'
        if R.open
            warning('nw_save:RunLeftOpen', ...
                'The previous run (%s) was left open; it is saved as crashed.', R.base);
            R.error = 'left open: a new run was started before nw_save(''Finish'')';
            R = localFinish(R, 'crashed');
        end
        R = localStart(varargin{:});
        mlock                   % a "clear all" during the run must not lose it
        varargout{1} = R.paths;

    case 'trigger'
        localNeedOpen(R);
        [R, row] = localTrigger(R, varargin{:});
        into = 'events';

    case 'trial'
        localNeedOpen(R);
        row = localPairs(varargin);
        if ~isfield(row, 'trial_index')
            row.trial_index = numel(R.tables.beh.rows) + 1;
        end
        row = orderfields(row, [find(strcmp(fieldnames(row), 'trial_index')); ...
            find(~strcmp(fieldnames(row), 'trial_index'))]);
        key = localCell(row.trial_index);
        if any(strcmp(R.trialIds, key))
            R.trialIdsUnique = false;
        end
        R.trialIds{end + 1} = key;
        into = 'beh';

    case 'press'
        localNeedOpen(R);
        if numel(varargin) < 2
            error('nw_save:Arguments', 'Use nw_save(''Press'', stimTime, button, ...).');
        end
        row = localPairs(varargin(3:end));
        row.stim_time = varargin{1};
        row.button = varargin{2};
        if ~isfield(row, 'device')
            if isfield(R.devices, 'responsepixx'), row.device = 'responsepixx'; else, row.device = 'keyboard'; end
        end
        into = localDeviceTable(R, 'presses');

    case 'dial'
        localNeedOpen(R);
        if numel(varargin) < 2
            error('nw_save:Arguments', 'Use nw_save(''Dial'', stimTime, value, ...).');
        end
        row = localPairs(varargin(3:end));
        row.stim_time = varargin{1};
        row.value = varargin{2};
        into = localDeviceTable(R, 'dial');

    case 'voice'
        localNeedOpen(R);
        if ~isfield(R.tables, 'voice')
            error('nw_save:NoTable', 'List ''microphone'' in the devices of the run to save voice recordings.');
        end
        row = localPairs(varargin(2:end));
        row.stim_time = varargin{1};
        number = numel(R.tables.voice.rows) + 1;
        row.filename = sprintf('%s_desc-voice%03d_audio.wav', R.base, number);
        if ~isfield(row, 'sampling_frequency')
            row.sampling_frequency = R.devices.microphone.SamplingFrequency;
        end
        R.voiceFiles{end + 1} = row.filename;
        into = 'voice';
        varargout{1} = fullfile(R.paths.audio_dir, row.filename);

    case 'log'
        localNeedOpen(R);
        into = localDeviceTable(R, varargin{1});
        row = localPairs(varargin(2:end));

    case 'addtable'
        localNeedOpen(R);
        name = varargin{1};
        if isempty(regexp(name, '^[A-Za-z][A-Za-z0-9]*$', 'once'))
            error('nw_save:TableName', 'Table name "%s": letters and digits only, starting with a letter.', name);
        end
        if isfield(R.tables, name)
            error('nw_save:TableName', 'Table "%s" already exists.', name);
        end
        about = '';
        if numel(varargin) > 2, about = varargin{3}; end
        R.tables.(name) = localNewTable(varargin{2}, '', about, struct());
        R.deviceTables{end + 1} = name;
        R.paths.(name) = fullfile(R.paths.source_dir, sprintf('%s_desc-%s_beh.tsv', R.base, name));
        R.paths.([name '_json']) = fullfile(R.paths.source_dir, sprintf('%s_desc-%s_beh.json', R.base, name));

    case 'describe'
        localNeedOpen(R);
        entry = struct('Description', varargin{2});
        if numel(varargin) > 2 && ~isempty(varargin{3}), entry.Units = varargin{3}; end
        if numel(varargin) > 3 && ~isempty(varargin{4}), entry.Levels = varargin{4}; end
        if numel(varargin) > 4 && ~isempty(varargin{5})
            table = varargin{5};
            if ~isfield(R.tables, table)
                error('nw_save:NoTable', 'Table "%s" does not exist.', table);
            end
            R.tables.(table).descriptions.(varargin{1}) = entry;
        else
            R.described.(varargin{1}) = entry;      % every table that has this column
        end

    case 'setdevice'
        localNeedOpen(R);
        name = lower(varargin{1});
        if ~isfield(R.devices, name)
            error('nw_save:NoDevice', 'Device "%s" is not used by this run (devices: %s).', ...
                name, localJoin(fieldnames(R.devices)));
        end
        extra = localPairs(varargin(2:end));
        names = fieldnames(extra);
        for k = 1:numel(names)
            R.devices.(name).(names{k}) = extra.(names{k});
        end

    case 'settriggerduration'
        localNeedOpen(R);
        R.triggerDuration = localTriggerDuration(localPairs(varargin));

    case 'info'
        localNeedOpen(R);
        R.info.(varargin{1}) = varargin{2};

    case 'path'
        localNeedOpen(R);
        if ~isfield(R.paths, varargin{1})
            error('nw_save:NoPath', 'No file "%s" in this run. Available: %s.', ...
                varargin{1}, localJoin(sort(fieldnames(R.paths))));
        end
        varargout{1} = R.paths.(varargin{1});

    case 'eyelinkhostname'
        localNeedOpen(R);
        prefix = 'E';
        if ~isempty(varargin), prefix = varargin{1}; end
        varargout{1} = localHostName(R, prefix);

    case 'stimuluslogconstraint'
        tolerance = 2;
        onlyBelow = 10000;
        if numel(varargin) > 0, tolerance = varargin{1}; end
        if numel(varargin) > 1, onlyBelow = varargin{2}; end
        varargout{1} = struct('Name', 'recording against the stimulus log', ...
            'Description', ['the interval between two consecutive pulses in the recording equals the ' ...
            'interval between their stim_time; longer intervals (breaks) are left out'], ...
            'From', '*', 'To', '*', 'ExpectedFromColumn', 'stim_time', 'ColumnUnit', 's', ...
            'ToleranceMs', tolerance, 'OnlyBelowMs', onlyBelow);

    case 'write'
        localNeedOpen(R);
        status = '';
        if ~isempty(varargin), status = varargin{1}; end
        R = localWrite(R, status);

    case 'finish'
        if ~R.open
            warning('nw_save:NoRun', 'nw_save(''Finish''): no run is open.');
            varargout{1} = {};
            return
        end
        status = 'completed';
        if ~isempty(varargin) && ~isempty(varargin{1}), status = varargin{1}; end
        if numel(varargin) > 1 && ~isempty(varargin{2})
            R.error = localErrorText(varargin{2});
        end
        [R, findings] = localFinish(R, status);
        munlock
        varargout{1} = findings;

    case 'isopen'
        varargout{1} = R.open;

    case 'devices'
        varargout{1} = localDevices();

    case 'readdefinition'
        varargout{1} = localReadDefinition(varargin{1});

    case 'definition'
        localNeedOpen(R);
        varargout{1} = R.definition;

    case 'nextrun'
        official = true;
        if numel(varargin) > 5, official = logical(varargin{6}); end
        folder = 'data_test';
        if official, folder = 'data'; end
        varargout{1} = localNextRun(fullfile(varargin{1}, folder, varargin{2}), ...
            localLabel(varargin{4}, 'sub'), localLabel(varargin{5}, 'ses'), localLabel(varargin{3}, 'task'));

    otherwise
        error('nw_save:Command', 'Unknown command "%s". See "help nw_save".', command);
end

if ~isempty(into)
    % The row is added here, on the persistent variable itself: handing a table
    % to a function to add one row makes MATLAB copy all its rows every time.
    index = R.tables.(into).index;
    if ~isempty(index)
        row.(index) = numel(R.tables.(into).rows) + 1;
    end
    names = fieldnames(row);
    isNew = ~isfield(R.tables.(into).known, names);
    if any(isNew)
        fresh = names(isNew);
        R.tables.(into).columns = [R.tables.(into).columns, fresh'];
        for k = 1:numel(fresh)
            R.tables.(into).known.(fresh{k}) = [];
        end
        R.tables.(into).rewrite = true;
    end
    R.tables.(into).rows{end + 1} = row;
    if strcmp(into, 'beh') && R.autosave
        R = localAutosave(R);
    end
end
end

% =========================================================================
% The standard
% =========================================================================
function columns = localEventsColumns()
columns = {'onset', 'duration', 'trial_type', 'value', 'channel', ...
    'trigger_delay', 'stim_time', 'trial_index', 'sent', 'trigger_duration'};
end

function d = localEventsDescriptions()
d = struct();
d.onset = localD(['n/a here: filled from the KIT trigger channels of the recording ' ...
    'during preprocessing (KIT general pipeline, stage 8)'], 's');
d.duration = localD(['duration of the event (time on screen, length of the sound); ' ...
    'n/a when not measured'], 's');
d.trial_type = localD('name of the event');
d.value = localD(['event code. single_channel: the KIT trigger line (224-231); ' ...
    'binary_coded: the code on the eight lines (1-255, KIT 224 = bit 0); ' ...
    'n/a = no pulse was sent for this row']);
d.channel = localD(['KIT trigger line(s) that carried the pulse (binary_coded: the lines ' ...
    'that were high, joined by +); n/a = no pulse was sent for this row, ' ...
    'so it is not in the recording']);
d.trigger_delay = localD(['time from the event to its trigger pulse: 0 when the pulse ' ...
    'leaves on the frame that shows the event; for a button press, ' ...
    'from the press to the pulse'], 's');
d.stim_time = localD(['time of the trigger pulse on the clock of the stimulus computer ' ...
    '(time of the screen flip that carries it)'], 's');
d.trial_index = localD(['trial this pulse belongs to (same number as in beh.tsv, ' ...
    '1 = first trial); n/a outside trials']);
d.sent = localD('1 if the pulse was sent to the KIT system, 0 if not (triggers off)');
d.trigger_duration = localD(['how long the trigger pulse stayed on, measured by the experiment ' ...
    '(from the flip that starts the pulse to the flip that ends it); ' ...
    'not the duration of the event; n/a when not measured'], 's');
d.stim_file = localD('sound file played (path relative to the stimuli folder of the experiment)');
end

function d = localBehDescriptions()
d = struct();
d.trial_index = localD('trial number within the run, 1 = first trial');
d.block = localD('block number within the run, 1 = first block');
d.condition = localD('experimental condition of the trial');
d.response = localD('response given; n/a = none');
d.response_time = localD('time from the event the participant responds to, to the response', 's');
d.correct = localD('1 correct, 0 wrong, n/a no response or not applicable');
end

function t = localTables()
% Tables that devices add: sourcedata/.../beh/<base>_desc-<table>_beh.tsv + .json.
% "index" is a column the function fills by itself (1, 2, 3...).
t = struct();
t.presses.index = 'press_index';
t.presses.columns = {'press_index', 'stim_time', 'trial_index', 'device', 'button', 'response_time'};
t.presses.about = 'Every button or key press of the run, including those that are not the response of a trial.';
t.presses.descriptions = struct( ...
    'press_index', localD('press number within the run, 1 = first press'), ...
    'stim_time', localD('time of the press on the clock of the stimulus computer', 's'), ...
    'trial_index', localD('trial during which the press came; n/a outside trials'), ...
    'device', localD('responsepixx or keyboard'), ...
    'button', localD('button (e.g. right box/red) or key that was pressed'), ...
    'response_time', localD(['time from the event the participant responds to, to the press; ' ...
    'n/a outside a response window'], 's'), ...
    'response', localD('name of the response in experiment.json that this button or key gives; n/a = none'));
t.dial.index = 'sample_index';
t.dial.columns = {'sample_index', 'stim_time', 'trial_index', 'value'};
t.dial.about = 'Readings of the dial.';
t.dial.descriptions = struct( ...
    'sample_index', localD('reading number within the run, 1 = first reading'), ...
    'stim_time', localD('time of the reading on the clock of the stimulus computer', 's'), ...
    'trial_index', localD('trial during which the reading was taken; n/a outside trials'), ...
    'value', localD('dial reading (unit: see Units of the dial in the snapshot)'));
t.voice.index = 'recording_index';
t.voice.columns = {'recording_index', 'filename', 'stim_time', 'trial_index', 'duration', 'sampling_frequency'};
t.voice.about = 'One row per sound file recorded from the microphone.';
t.voice.descriptions = struct( ...
    'recording_index', localD('recording number within the run, 1 = first recording'), ...
    'filename', localD('sound file, in the audio folder next to this beh folder'), ...
    'stim_time', localD('start of the recording on the clock of the stimulus computer', 's'), ...
    'trial_index', localD('trial the recording belongs to; n/a outside trials'), ...
    'duration', localD('length of the recording', 's'), ...
    'sampling_frequency', localD('sampling frequency of the sound file', 'Hz'));
end

function d = localDevices()
% What each device adds to a run. An experiment lists only the devices it
% uses; nothing of a device that is not listed is written or expected.
%   table          a table of localTables, written from the rows the experiment logs
%   eventsJson     block added to events.json (defaults + the settings of the run)
%   eventsColumns  columns events.tsv must then have
d = struct();
d.responsepixx = localDevice('VPixx ResponsePixx button boxes', 'presses', '', {}, ...
    struct('Manufacturer', 'VPixx Technologies'));
d.keyboard = localDevice('Keyboard (testing outside the MSR)', 'presses', '', {}, struct());
d.photodiode = localDevice('Photodiode on the projector screen (KIT 232)', '', 'Photodiode', {}, ...
    struct('Used', true, 'Channel', 'KIT232', 'MNEChannel', 'MISC 009', ...
    'Patch', 'describe the patch: where it is, on which frames it is white'));
analog = struct('KIT233', 'sample onset (analog card pin ST)', ...
    'KIT234', 'DAC0: gaze x (monocular mapping)', 'KIT235', 'DAC1: gaze y (monocular mapping)', ...
    'KIT236', 'DAC2: pupil (monocular mapping)', 'KIT237', 'DAC3', 'KIT238', 'DAC4', 'KIT239', 'DAC5');
d.eyelink = localDevice('SR Research EyeLink eye tracker', '', '', {}, ...
    struct('Manufacturer', 'SR Research', 'SamplingFrequency', 'n/a', 'RecordedEye', 'n/a', ...
    'CalibrationType', 'n/a', 'AnalogOutputToKIT', analog));
d.audio = localDevice('Sound played to the participant', '', 'Audio', {'stim_file'}, ...
    struct('Used', true, 'SamplingFrequency', 'n/a'));
d.microphone = localDevice('Microphone (voice of the participant)', 'voice', '', {}, ...
    struct('SamplingFrequency', 'n/a'));
d.dial = localDevice('Dial', 'dial', '', {}, struct('Units', 'n/a'));
end

function s = localDevice(label, table, eventsJson, eventsColumns, defaults)
s = struct('label', label, 'table', table, 'eventsJson', eventsJson);
s.eventsColumns = eventsColumns;
s.defaults = defaults;
end

function d = localD(text, units)
d = struct('Description', text);
if nargin > 1
    d.Units = units;
end
end

% =========================================================================
% Start
% =========================================================================
function R = localStart(varargin)
if numel(varargin) == 1 && isstruct(varargin{1})
    given = varargin{1};
else
    given = localPairs(varargin);
end
o = struct('experimentdir', '', 'dataset', '', 'task', '', 'subject', '', 'session', '01', ...
    'run', [], 'official', true, 'triggermode', 'single_channel', 'triggers', struct(), ...
    'taskdescription', '', 'instructions', '', 'clock', '', 'software', struct(), ...
    'codeversion', '', 'autosave', true, 'captureconsole', true);
o.devices = {};
o.timingconstraints = {};
o.triggerduration = [];
o.definition = [];
o.launch = [];
names = fieldnames(given);
was = struct();                       % the options given in this call
for k = 1:numel(names)
    key = lower(strrep(names{k}, '_', ''));
    if ~isfield(o, key)
        error('nw_save:Option', 'Unknown option "%s" for nw_save(''Start''). See "help nw_save".', names{k});
    end
    o.(key) = given.(names{k});
    was.(key) = true;
end
if isempty(o.experimentdir)
    error('nw_save:Option', 'nw_save(''Start'') needs experimentDir.');
end
% the definition (experiment.json) gives what was not given in the call
def = [];
if ~isempty(o.definition)
    def = o.definition;
    if ischar(def)
        if exist(def, 'file') ~= 2
            def = fullfile(o.experimentdir, def);
        end
        def = localReadDefinition(def);
    end
    if ~isfield(was, 'dataset'), o.dataset = def.dataset; end
    if ~isfield(was, 'task'), o.task = def.task; end
    if ~isfield(was, 'triggermode'), o.triggermode = def.triggerMode; end
    if ~isfield(was, 'triggers'), o.triggers = def.triggers; end
    if ~isfield(was, 'devices'), o.devices = localDevicesOfLaunch(def, o.launch); end
    if ~isfield(was, 'taskdescription'), o.taskdescription = def.taskDescription; end
    if ~isfield(was, 'instructions'), o.instructions = def.instructions; end
    if ~isfield(was, 'timingconstraints'), o.timingconstraints = def.timingConstraints; end
    if ~isfield(was, 'triggerduration') && ~strcmpi(strtrim(o.triggermode), 'none')
        % the nominal frame; the hardware helper replaces it with the measured one
        o.triggerduration = struct('Frames', def.pulseFrames, 'FrameMs', 1000 / def.display.RefreshRateHz);
    end
end
% the launcher gives who is recorded
if ~isempty(o.launch)
    if ~isfield(was, 'subject'), o.subject = o.launch.subject; end
    if ~isfield(was, 'session'), o.session = o.launch.session; end
    if ~isfield(was, 'run'), o.run = o.launch.run; end
    if ~isfield(was, 'official'), o.official = o.launch.official; end
end
for need = {'dataset', 'task', 'subject'}
    if isempty(o.(need{1}))
        error('nw_save:Option', ['nw_save(''Start'') needs %s (directly, or through ''definition'' ' ...
            'and ''launch'').'], need{1});
    end
end

R = struct('open', false);
R.version = '1.1';
% 1.1  trigger duration: events.json TriggerDuration (how long a pulse is meant to stay on) and
%      the trigger_duration column of events.tsv (how long each pulse stayed on); stage 1 of
%      the pipeline compares both with the recording.
R.task = localLabel(o.task, 'task');
R.subject = localLabel(o.subject, 'sub');
R.session = localLabel(o.session, 'ses');
R.dataset = o.dataset;
R.official = logical(o.official);
if ~ischar(o.dataset) || isempty(regexp(o.dataset, '^[A-Za-z0-9][A-Za-z0-9_-]*$', 'once'))
    error('nw_save:Dataset', ['The dataset name is not valid: use letters, digits, "-" and "_" ' ...
        '(the name of the dataset folder on NYU Box).']);
end
folder = 'data_test';
if R.official, folder = 'data'; end
R.root = fullfile(o.experimentdir, folder, o.dataset);
R.mode = lower(strtrim(o.triggermode));
if ~any(strcmp(R.mode, {'single_channel', 'binary_coded', 'none'}))
    error('nw_save:TriggerMode', 'triggerMode "%s" is not single_channel, binary_coded or none.', o.triggermode);
end

% devices: cell array of names, or struct name -> settings
known = localDevices();
R.devices = struct();
if ischar(o.devices), o.devices = {o.devices}; end
if iscell(o.devices)
    list = o.devices;
    settings = cell(size(list));
else
    list = fieldnames(o.devices)';
    settings = cellfun(@(n) o.devices.(n), list, 'UniformOutput', false);
end
for k = 1:numel(list)
    name = lower(strtrim(list{k}));
    if ~isfield(known, name)
        error('nw_save:Device', 'Unknown device "%s". Known devices: %s.', list{k}, localJoin(sort(fieldnames(known))));
    end
    merged = known.(name).defaults;
    if isstruct(settings{k})
        extra = fieldnames(settings{k});
        for e = 1:numel(extra)
            merged.(extra{e}) = settings{k}.(extra{e});
        end
    end
    R.devices.(name) = merged;
end
R.triggers = localTriggers(R.mode, o.triggers, isfield(R.devices, 'photodiode'));
if isfield(R.devices, 'photodiode') && ~strcmp(R.mode, 'single_channel')
    fprintf('nw_save: note - the photodiode stage of the pipeline reads single_channel events only.\n');
end

% run number and paths
sourceDir = fullfile(R.root, 'sourcedata', ['sub-' R.subject], ['ses-' R.session]);
base = @(run) sprintf('sub-%s_ses-%s_task-%s_run-%02d', R.subject, R.session, R.task, run);
logOf = @(run) fullfile(sourceDir, 'beh', [base(run) '_desc-console_log.txt']);
if isempty(o.run)
    o.run = localNextRun(R.root, R.subject, R.session, R.task);
elseif ~(isnumeric(o.run) && isscalar(o.run) && o.run == round(o.run) && o.run >= 1 && o.run <= 99)
    error('nw_save:Run', 'The run must be a whole number from 1 to 99.');
elseif exist(logOf(o.run), 'file') == 2
    error('nw_save:Run', 'Run %02d already exists. Use ''run'', [] to take the next free number.', o.run);
end
R.run = o.run;
R.base = base(R.run);
subSes = fullfile(['sub-' R.subject], ['ses-' R.session]);
p = struct('root', R.root, 'base', R.base);
p.meg_dir = fullfile(R.root, subSes, 'meg');
p.beh_dir = fullfile(R.root, subSes, 'beh');
p.source_dir = fullfile(sourceDir, 'beh');
p.eyetrack_dir = fullfile(sourceDir, 'eyetrack');
p.audio_dir = fullfile(sourceDir, 'audio');
p.events = fullfile(p.meg_dir, [R.base '_events.tsv']);
p.events_json = fullfile(p.meg_dir, [R.base '_events.json']);
p.beh = fullfile(p.beh_dir, [R.base '_beh.tsv']);
p.beh_json = fullfile(p.beh_dir, [R.base '_beh.json']);
p.console_log = fullfile(p.source_dir, [R.base '_desc-console_log.txt']);
p.snapshot = fullfile(p.source_dir, [R.base '_desc-snapshot_beh.json']);
if isfield(R.devices, 'eyelink')
    p.edf = fullfile(p.eyetrack_dir, [R.base '_eyetrack.edf']);
    p.eyelink_json = fullfile(p.eyetrack_dir, [R.base '_eyetrack.json']);
end

% tables: events, beh, and one per device that has one
eventsColumns = localEventsColumns();
used = fieldnames(R.devices);
standard = localTables();
R.tables = struct();
R.deviceTables = {};
for k = 1:numel(used)
    eventsColumns = [eventsColumns, known.(used{k}).eventsColumns]; %#ok<AGROW>
    name = known.(used{k}).table;
    if ~isempty(name) && ~any(strcmp(R.deviceTables, name))
        R.deviceTables{end + 1} = name;
    end
end
R.tables.events = localNewTable(eventsColumns, '', '', struct());
R.tables.beh = localNewTable({'trial_index'}, '', '', struct());
for k = 1:numel(R.deviceTables)
    name = R.deviceTables{k};
    R.tables.(name) = localNewTable(standard.(name).columns, standard.(name).index, ...
        standard.(name).about, standard.(name).descriptions);
    p.(name) = fullfile(p.source_dir, sprintf('%s_desc-%s_beh.tsv', R.base, name));
    p.([name '_json']) = fullfile(p.source_dir, sprintf('%s_desc-%s_beh.json', R.base, name));
end
R.paths = p;

R.taskDescription = o.taskdescription;
R.instructions = o.instructions;
R.clock = o.clock;
if isempty(R.clock)
    R.clock = 'clock of the stimulus computer, as given to nw_save by the experiment';
end
R.software = o.software;
R.codeVersion = o.codeversion;
if isstruct(o.timingconstraints)
    o.timingconstraints = num2cell(o.timingconstraints);
end
R.timingConstraints = o.timingconstraints;
R.triggerDuration = localTriggerDuration(o.triggerduration);   % events.json TriggerDuration, or []
R.autosave = logical(o.autosave);
R.info = struct();
R.described = struct();           % 'Describe': columns of the experiment, any table
R.definition = def;               % experiment.json, with the template
R.launch = o.launch;              % what was chosen in the launcher
R.triggersOn = true;              % false: pulses are logged with sent = 0
if ~isempty(def)
    R.described = def.columns;
    [~, defName, defExt] = fileparts(def.file);
    R.info.Definition = [defName defExt];
end
if ~isempty(o.launch)
    R.info.Launch = o.launch;
    if isfield(o.launch, 'use') && isfield(o.launch.use, 'triggers')
        R.triggersOn = logical(o.launch.use.triggers);
    end
end
R.status = 'initialized';
R.started = localNow();
R.ended = '';
R.error = '';
R.sentValues = zeros(0, 1);
R.sentTypes = {};                 % trial types of the pulses sent, and how many of each
R.sentTypeCounts = [];
R.nSent = 0;
R.lastTime = -Inf;
R.timeOrderOk = true;
R.trialIds = {};
R.trialIdsUnique = true;
R.voiceFiles = {};
R.script = localCallerScript();
R.experimentDir = o.experimentdir;
[R.nwSaveFile, isLocal] = localModuleLocation(o.experimentdir);

dirs = {p.meg_dir, p.beh_dir, p.source_dir};
if isfield(R.devices, 'eyelink'), dirs{end + 1} = p.eyetrack_dir; end
if isfield(R.devices, 'microphone'), dirs{end + 1} = p.audio_dir; end
for k = 1:numel(dirs)
    if exist(dirs{k}, 'dir') ~= 7
        mkdir(dirs{k});
    end
end
localDatasetFiles(R);

kind = 'TEST';
if R.official, kind = 'official'; end
header = sprintf('# %s\n# started %s | nw_save %s | %s run\n', R.base, R.started, R.version, kind);
R.captureConsole = logical(o.captureconsole);
if R.captureConsole
    diary off
    localWriteText(p.console_log, header);
    diary(p.console_log);
else
    localWriteText(p.console_log, header);
end
R.open = true;
fprintf('nw_save: %s -> %s\n', R.base, R.root);
fprintf('nw_save: version %s, from %s\n', R.version, R.nwSaveFile);
if ~isLocal
    fprintf(['nw_save: NOTE - this copy of nw_save.m is not in the folder of the experiment. Copy it into\n' ...
        '         %s\n         so that the experiment keeps the version it was tested with.\n'], o.experimentdir);
end
devs = localJoin(fieldnames(R.devices));
if isempty(devs), devs = 'none'; end
fprintf('nw_save: devices: %s | triggers: %s\n', devs, R.mode);
R = localWrite(R, '');
end

function run = localNextRun(root, subject, session, task)
% First run number that has left no file for this subject, session and task.
% A run that only left its console log counts, so a number is never used twice.
folder = fullfile(root, 'sourcedata', ['sub-' subject], ['ses-' session], 'beh');
for run = 1:99
    name = sprintf('sub-%s_ses-%s_task-%s_run-%02d_desc-console_log.txt', subject, session, task, run);
    if exist(fullfile(folder, name), 'file') ~= 2
        return
    end
end
error('nw_save:Run', 'More than 99 runs for sub-%s ses-%s task-%s.', subject, session, task);
end

function def = localReadDefinition(file)
% Read experiment.json: what the experiment is, written once. The file uses
% the words of the BIDS sidecars it ends up in (TaskName, TriggerMode,
% TriggerChannels...). Returns a struct with the same content under fixed
% names, checked: dataset, task, taskDescription, instructions, triggerMode,
% triggers, pulseFrames, devices, responses, columns, timingConstraints,
% display, launcher, file.
if exist(file, 'file') ~= 2
    error('nw_save:Definition', 'The experiment definition %s cannot be found.', file);
end
[~, base, ext] = fileparts(file);
name = [base ext];
try
    raw = jsondecode(fileread(file));
catch err
    error('nw_save:Definition', ['%s is not valid JSON: %s\nLook for a missing or extra comma, quote ' ...
        'or bracket near that place.'], name, err.message);
end
if ~isstruct(raw) || numel(raw) ~= 1
    error('nw_save:Definition', '%s must contain one JSON object { ... }.', name);
end
allowed = {'Dataset', 'TaskName', 'TaskDescription', 'Instructions', 'TriggerMode', 'TriggerChannels', ...
    'TriggerCodes', 'PulseFrames', 'Devices', 'Responses', 'Columns', 'TimingConstraints', 'Display', 'Launcher'};
given = fieldnames(raw);
for k = 1:numel(given)
    if ~any(strcmp(given{k}, allowed)) && ~strncmp(given{k}, 'x_', 2)
        error('nw_save:Definition', '%s: unknown entry "%s". Entries: %s (an entry starting with _ is ignored).', ...
            name, given{k}, localJoin(allowed));
    end
end
for need = {'Dataset', 'TaskName', 'TriggerMode'}
    if ~isfield(raw, need{1}) || isempty(raw.(need{1}))
        error('nw_save:Definition', '%s: "%s" is missing.', name, need{1});
    end
end
mode = regexprep(regexprep(lower(raw.TriggerMode), '[^a-z0-9]+', '_'), '^_|_$', '');
switch mode
    case 'single_channel', block = 'TriggerChannels'; key = 'line'; other = 'TriggerCodes'; example = 'KIT224';
    case 'binary_coded', block = 'TriggerCodes'; key = 'code'; other = 'TriggerChannels'; example = '1';
    case 'none', block = ''; key = ''; other = ''; example = '';
    otherwise
        error('nw_save:Definition', '%s: TriggerMode "%s" is not single_channel, binary_coded or none.', ...
            name, raw.TriggerMode);
end
triggers = struct();
if ~isempty(block)
    if isfield(raw, other) && ~isempty(raw.(other)) && ~isempty(fieldnames(raw.(other)))
        error('nw_save:Definition', '%s: TriggerMode is %s, so the triggers go in "%s", not in "%s".', ...
            name, mode, block, other);
    end
    if ~isfield(raw, block) || ~isstruct(raw.(block)) || isempty(fieldnames(raw.(block)))
        error('nw_save:Definition', '%s: TriggerMode is %s but "%s" is missing or empty.', name, mode, block);
    end
    labels = fieldnames(raw.(block));
    for k = 1:numel(labels)
        spec = raw.(block).(labels{k});
        number = str2double(regexp(labels{k}, '\d+', 'match', 'once'));
        if isnan(number)
            error('nw_save:Definition', '%s: %s entry "%s" must be named by its %s (e.g. %s).', ...
                name, block, labels{k}, key, example);
        end
        if ~isstruct(spec) || ~isfield(spec, 'TrialType') || isempty(spec.TrialType)
            error('nw_save:Definition', '%s: %s "%s" needs a "TrialType" (the name of the event).', ...
                name, block, labels{k});
        end
        if ~isvarname(spec.TrialType)
            error('nw_save:Definition', ['%s: TrialType "%s" must be made of letters, digits and _ ' ...
                'and start with a letter.'], name, spec.TrialType);
        end
        if isfield(triggers, spec.TrialType)
            error('nw_save:Definition', '%s: TrialType "%s" is used twice in %s.', name, spec.TrialType, block);
        end
        triggers.(spec.TrialType) = struct(key, number, 'modality', localTake(spec, 'Modality', ''), ...
            'description', localTake(spec, 'Description', ''), ...
            'photodiode_patch', logical(localTake(spec, 'PhotodiodePatch', true)));
    end
elseif (isfield(raw, 'TriggerChannels') && ~isempty(raw.TriggerChannels)) || ...
        (isfield(raw, 'TriggerCodes') && ~isempty(raw.TriggerCodes))
    error('nw_save:Definition', '%s: TriggerMode is "none" but triggers are listed.', name);
end
known = localDevices();
devices = struct();
if isfield(raw, 'Devices') && isstruct(raw.Devices)
    list = fieldnames(raw.Devices);
    for k = 1:numel(list)
        device = lower(list{k});
        if ~isfield(known, device)
            error('nw_save:Definition', '%s: unknown device "%s". Known devices: %s.', name, list{k}, ...
                localJoin(sort(fieldnames(known))));
        end
        settings = raw.Devices.(list{k});
        if ~isstruct(settings), settings = struct(); end
        devices.(device) = settings;
    end
elseif isfield(raw, 'Devices') && ~isempty(raw.Devices)
    error('nw_save:Definition', '%s: "Devices" must be an object: {"responsepixx": {}, ...}.', name);
end
localTriggers(mode, triggers, isfield(devices, 'photodiode'));     % same checks as at Start
responses = struct();
if isfield(raw, 'Responses') && isstruct(raw.Responses)
    responses = raw.Responses;
    list = fieldnames(responses);
    for k = 1:numel(list)
        if ~isstruct(responses.(list{k}))
            error('nw_save:Definition', '%s: Responses entry "%s" must be {"Button": ..., "Key": ...}.', name, list{k});
        end
    end
end
display = struct('RefreshRateHz', 120, 'Screen', [], 'BackgroundColor', [0 0 0], ...
    'TextColor', [255 255 255], 'TextSize', 32, 'DebugWindowSize', [1200 800]);
if isfield(raw, 'Display') && isstruct(raw.Display)
    list = fieldnames(raw.Display);
    for k = 1:numel(list)
        value = raw.Display.(list{k});
        if isnumeric(value), value = value(:)'; end
        display.(list{k}) = value;
    end
end
launcher = struct();
launcher.Fields = {};
if isfield(raw, 'Launcher') && isstruct(raw.Launcher) && isfield(raw.Launcher, 'Fields')
    fields = raw.Launcher.Fields;
    if isstruct(fields), fields = num2cell(fields(:)'); end
    if ~iscell(fields), fields = {}; end
    for k = 1:numel(fields)
        if ~isstruct(fields{k}) || ~isfield(fields{k}, 'Name') || ~isvarname(fields{k}.Name)
            error('nw_save:Definition', ['%s: every Launcher field needs a "Name" (letters, digits, _) ' ...
                'and may have a "Label" and a "Default".'], name);
        end
    end
    launcher.Fields = fields(:)';
end
constraints = {};
if isfield(raw, 'TimingConstraints') && ~isempty(raw.TimingConstraints)
    constraints = raw.TimingConstraints;
    if isstruct(constraints), constraints = num2cell(constraints(:)'); end
    if ~iscell(constraints)
        error('nw_save:Definition', '%s: "TimingConstraints" must be a list [ {...}, {...} ].', name);
    end
    constraints = constraints(:)';
end
columns = struct();
if isfield(raw, 'Columns') && isstruct(raw.Columns), columns = raw.Columns; end
def = struct('file', file, 'dataset', raw.Dataset, 'task', localLabel(raw.TaskName, 'task'), ...
    'taskDescription', localTake(raw, 'TaskDescription', ''), 'instructions', localTake(raw, 'Instructions', ''), ...
    'triggerMode', mode, 'triggers', triggers, 'pulseFrames', max(1, round(localTake(raw, 'PulseFrames', 1))), ...
    'devices', devices, 'responses', responses, 'columns', columns);
def.timingConstraints = constraints;
def.display = display;
def.launcher = launcher;
end

function devices = localDevicesOfLaunch(def, launch)
% The devices of a run: those of the definition, minus the ones switched off
% in the launcher. Without the button box the presses come from the keyboard.
devices = struct();
names = fieldnames(def.devices);
for k = 1:numel(names)
    on = true;
    if ~isempty(launch) && isfield(launch, 'use') && isfield(launch.use, names{k})
        on = logical(launch.use.(names{k}));
    end
    if on
        devices.(names{k}) = def.devices.(names{k});
    end
end
hasResponses = isfield(def.devices, 'responsepixx') || ~isempty(fieldnames(def.responses));
if hasResponses && ~isfield(devices, 'responsepixx') && ~isfield(devices, 'keyboard')
    devices.keyboard = struct();
end
end

function label = localLabel(value, entity)
% A subject, session or task label: letters and digits only.
% localLabel('sub-0955', 'sub') -> '0955'; localLabel(1, 'ses') -> '01'.
if isnumeric(value) && isscalar(value) && value == round(value)
    value = sprintf('%02d', value);
end
if ~ischar(value)
    try
        value = char(value);
    catch
        error('nw_save:Label', 'The %s label must be text.', entity);
    end
end
label = strtrim(value);
prefix = [entity '-'];
if numel(label) > numel(prefix) && strcmpi(label(1:numel(prefix)), prefix)
    label = label(numel(prefix) + 1:end);
end
if isempty(regexp(label, '^[A-Za-z0-9]+$', 'once'))
    error('nw_save:Label', ['The %s label "%s" is not valid: use letters and digits only ' ...
        '(no spaces, "-" or "_").'], entity, value);
end
end

function triggers = localTriggers(mode, given, needModality)
% struct('cue', 224) or struct('cue', struct('line', 224, 'modality', 'visual', ...))
% -> struct array with fields name, number, modality, description, patch.
triggers = struct('name', {}, 'number', {}, 'modality', {}, 'description', {}, 'patch', {});
names = {};
if isstruct(given), names = fieldnames(given); end
if strcmp(mode, 'none')
    if ~isempty(names)
        error('nw_save:Triggers', 'triggerMode is "none" but triggers were given.');
    end
    return
end
if isempty(names)
    error('nw_save:Triggers', 'triggerMode "%s" needs triggers: struct(name, ...).', mode);
end
key = 'line';
if strcmp(mode, 'binary_coded'), key = 'code'; end
modalities = {'visual', 'auditory', 'response', 'other'};
for k = 1:numel(names)
    spec = given.(names{k});
    if ~isstruct(spec)
        spec = struct(key, spec);
    end
    if ~isfield(spec, key)
        error('nw_save:Triggers', 'Trigger "%s": give its %s as a number.', names{k}, key);
    end
    number = spec.(key);
    if ischar(number)
        number = str2double(regexprep(number, '^KIT', '', 'ignorecase'));
    end
    if ~(isnumeric(number) && isscalar(number) && isfinite(number) && number == round(number))
        error('nw_save:Triggers', 'Trigger "%s": give its %s as a number.', names{k}, key);
    end
    if strcmp(mode, 'single_channel') && ~(number >= 224 && number <= 231)
        error('nw_save:Triggers', 'Trigger "%s": line %d is not a KIT trigger line (224-231).', names{k}, number);
    end
    if strcmp(mode, 'binary_coded') && ~(number >= 1 && number <= 255)
        error('nw_save:Triggers', 'Trigger "%s": code %d is not in 1-255 (0 means "no event").', names{k}, number);
    end
    same = find([triggers.number] == number, 1);
    if ~isempty(same)
        error('nw_save:Triggers', ['Triggers "%s" and "%s" have the same %s (%d). Give each event its own, ' ...
            'or log both under one name and tell them apart with ''trial_type''.'], ...
            triggers(same).name, names{k}, key, number);
    end
    modality = '';
    if isfield(spec, 'modality'), modality = lower(strtrim(spec.modality)); end
    if isempty(modality)
        if needModality
            error('nw_save:Triggers', ['Trigger "%s": give its modality (%s). The photodiode stage of the ' ...
                'pipeline moves the visual events only.'], names{k}, localJoin(modalities));
        end
        modality = 'other';
    end
    if ~any(strcmp(modality, modalities))
        error('nw_save:Triggers', 'Trigger "%s": modality "%s" is not one of %s.', names{k}, modality, localJoin(modalities));
    end
    description = names{k};
    if isfield(spec, 'description') && ~isempty(spec.description), description = spec.description; end
    patch = true;
    if isfield(spec, 'photodiode_patch'), patch = logical(spec.photodiode_patch); end
    triggers(end + 1) = struct('name', names{k}, 'number', number, 'modality', modality, ...
        'description', description, 'patch', patch); %#ok<AGROW>
end
[~, order] = sort([triggers.number]);
triggers = triggers(order);
end

function localDatasetFiles(R)
description = fullfile(R.root, 'dataset_description.json');
if exist(description, 'file') ~= 2
    d = struct('Name', [R.dataset ' - stimulus computer output'], 'BIDSVersion', '1.10.0', ...
        'DatasetType', 'raw');
    d.GeneratedBy = {struct('Name', 'nw_save', 'Version', R.version, ...
        'Description', 'NYUAD MEG lab standard for stimulus-computer output')};
    localWriteJson(description, d);
end
readme = fullfile(R.root, 'README');
if exist(readme, 'file') ~= 2
    text = sprintf(['Stimulus-computer output of the task "%s" (NYUAD MEG lab, nw_save standard %s).\n\n' ...
        'sub-*/ses-*/meg/*_events.tsv + .json   one row per trigger pulse; read by the KIT general pipeline.\n' ...
        '                                       Put each KIT recording next to them as <same name>_meg.con.\n' ...
        'sub-*/ses-*/beh/*_beh.tsv + .json      one row per trial.\n' ...
        'sourcedata/sub-*/ses-*/beh/            console log, snapshot of the run (settings, devices, versions),\n' ...
        '                                       and one table per device (presses, dial, voice).\n' ...
        'sourcedata/sub-*/ses-*/eyetrack/       EyeLink recordings (EDF) and their description.\n' ...
        'sourcedata/sub-*/ses-*/audio/          microphone recordings.\n\n' ...
        'Copy the content of this folder into the dataset folder of the project on NYU Box.\n'], ...
        R.task, R.version);
    localWriteText(readme, text);
end
end

function [location, isLocal] = localModuleLocation(experimentDir)
% Where this copy of nw_save is, and whether it is inside the experiment
% folder. Inside, the path is given from the experiment folder.
location = [strrep(mfilename('fullpath'), '\', '/') '.m'];
folders = {experimentDir, fullfile(pwd, experimentDir)};
isLocal = false;
for k = 1:numel(folders)
    folder = [regexprep(strrep(folders{k}, '\', '/'), '/+$', '') '/'];
    if strncmpi(location, folder, numel(folder))
        location = location(numel(folder) + 1:end);
        isLocal = true;
        return
    end
end
end

function name = localHostName(R, prefix)
tail = @(s, n) s(max(1, numel(s) - n + 1):end);
name = sprintf('%s%s%s%02d.edf', prefix(1), tail(R.subject, 3), tail(R.session, 2), R.run);
end

function localNeedOpen(R)
if ~R.open
    error('nw_save:NoRun', 'No run is open: call nw_save(''Start'', ...) first.');
end
end

% =========================================================================
% Tables
% =========================================================================
function T = localNewTable(columns, index, about, descriptions)
% A table: its columns, its rows (one struct per row) and what is already in
% its file. Logging a row only stores it; the text is made when the table is
% saved. After the first save new rows are added at the end of the file,
% which stays open; the file is written again in full when a row brings a
% new column.
T = struct('index', index, 'about', about, 'descriptions', descriptions);
T.columns = columns;
T.known = cell2struct(cell(numel(columns), 1), columns(:), 1);    % for a fast "is this a new column?"
T.rows = {};
T.nWritten = 0;
T.rewrite = true;
T.fid = -1;
end

function line = localLine(row, columns)
cells = cell(1, numel(columns));
for k = 1:numel(columns)
    if isfield(row, columns{k})
        cells{k} = localCell(row.(columns{k}));
    else
        cells{k} = 'n/a';
    end
end
line = localJoin(cells, sprintf('\t'));
end

function table = localDeviceTable(R, table)
if ~ischar(table) || ~any(strcmp(table, R.deviceTables))
    error('nw_save:NoTable', ['Table "%s" does not exist. List its device in the devices of the run ' ...
        'or call nw_save(''AddTable''). Tables of this run: %s.'], localCell(table), localJoin(R.deviceTables));
end
end

function [R, row] = localTrigger(R, varargin)
if numel(varargin) < 2
    error('nw_save:Arguments', 'Use nw_save(''Trigger'', name, stimTime, ...).');
end
name = varargin{1};
which = find(strcmp({R.triggers.name}, name), 1);
if isempty(which)
    error('nw_save:Trigger', 'Trigger "%s" was not declared. Declared: %s.', name, localJoin({R.triggers.name}));
end
extra = localPairs(varargin(3:end));
filled = {'onset', 'value', 'channel', 'stim_time'};
clash = filled(isfield(extra, filled));
if ~isempty(clash)
    error('nw_save:Trigger', '"%s" is a column the function fills; it cannot be given as an extra column.', clash{1});
end
number = R.triggers(which).number;
sent = R.triggersOn;                 % the choice made in the launcher; true without a launcher
if isfield(extra, 'sent') && ~isempty(extra.sent), sent = logical(extra.sent); end
row = struct();
row.onset = [];
row.duration = localTake(extra, 'duration', []);
row.trial_type = localTake(extra, 'trial_type', name);
if sent
    row.value = number;
    if strcmp(R.mode, 'single_channel')
        row.channel = number;
    else
        lines = 223 + find(bitget(number, 1:8));
        row.channel = localJoin(arrayfun(@(n) sprintf('%d', n), lines, 'UniformOutput', false), '+');
    end
else
    row.value = [];
    row.channel = [];
end
row.trigger_delay = localTake(extra, 'trigger_delay', 0);
row.stim_time = varargin{2};
row.trial_index = localTake(extra, 'trial_index', []);
row.sent = sent;
row.trigger_duration = localTake(extra, 'trigger_duration', []);
names = fieldnames(extra);
for k = 1:numel(names)
    if ~isfield(row, names{k})
        row.(names{k}) = extra.(names{k});
    end
end
if sent
    R.nSent = R.nSent + 1;
    R.sentValues(end + 1, 1) = number;
    type = localCell(row.trial_type);
    which = find(strcmp(R.sentTypes, type), 1);
    if isempty(which)
        R.sentTypes{end + 1} = type;
        R.sentTypeCounts(end + 1) = 1;
    else
        R.sentTypeCounts(which) = R.sentTypeCounts(which) + 1;
    end
end
if isnumeric(row.stim_time) && isscalar(row.stim_time)
    if row.stim_time < R.lastTime
        R.timeOrderOk = false;
    end
    R.lastTime = row.stim_time;
end
end

function spec = localTriggerDuration(given)
% The TriggerDuration field of events.json: struct('Frames', n, 'FrameMs', ms) for a
% pulse that lasts a number of frames of the display, struct('Ms', ms) otherwise;
% ToleranceMs is optional. given: such a struct (any letter case), a number of ms, or [].
spec = [];
if isempty(given)
    return
end
if isnumeric(given)
    given = struct('Ms', given);
end
if ~isstruct(given) || numel(given) ~= 1
    error('nw_save:TriggerDuration', ['The trigger duration is struct(''Frames'', n, ''FrameMs'', ms), ' ...
        'struct(''Ms'', ms) or a number of ms.']);
end
low = struct();
names = fieldnames(given);
for k = 1:numel(names)
    key = lower(strrep(names{k}, '_', ''));
    if ~any(strcmp(key, {'frames', 'framems', 'ms', 'tolerancems', 'description'}))
        error('nw_save:TriggerDuration', ...
            'TriggerDuration: unknown field "%s" (use Frames, FrameMs, Ms, ToleranceMs).', names{k});
    end
    low.(key) = given.(names{k});
end
labels = struct('frames', 'Frames', 'framems', 'FrameMs', 'ms', 'Ms', 'tolerancems', 'ToleranceMs');
keys = fieldnames(labels);
for k = 1:numel(keys)
    if isfield(low, keys{k}) && ~isempty(low.(keys{k}))
        v = low.(keys{k});
        if ~isnumeric(v) || ~isscalar(v) || ~isfinite(v) || v <= 0
            error('nw_save:TriggerDuration', 'TriggerDuration: %s must be a positive number.', labels.(keys{k}));
        end
    elseif isfield(low, keys{k})
        low = rmfield(low, keys{k});
    end
end
spec = struct();
if isfield(low, 'frames') || isfield(low, 'framems')
    if ~isfield(low, 'frames') || ~isfield(low, 'framems')
        error('nw_save:TriggerDuration', ...
            'TriggerDuration: Frames and FrameMs go together (number of frames, ms per frame).');
    end
    spec.Frames = double(low.frames);
    spec.FrameMs = round(double(low.framems) * 1e4) / 1e4;
elseif isfield(low, 'ms')
    spec.Ms = double(low.ms);
else
    spec = [];
    return
end
if isfield(low, 'tolerancems')
    spec.ToleranceMs = double(low.tolerancems);
end
end

function value = localTake(s, name, default)
if isfield(s, name)
    value = s.(name);
else
    value = default;
end
end

function s = localPairs(pairs)
% {'name', value, ...} -> struct. The last argument may be a struct: its fields
% are columns too (nw_save('Trial', 'trial_index', k, result)).
more = struct();
if mod(numel(pairs), 2) == 1 && isstruct(pairs{end}) && numel(pairs{end}) == 1
    more = pairs{end};
    pairs = pairs(1:end - 1);
end
if mod(numel(pairs), 2) ~= 0
    error('nw_save:Arguments', 'Columns are given as name, value pairs; one value is missing.');
end
s = struct();
for k = 1:2:numel(pairs)
    name = pairs{k};
    if ~ischar(name) || ~isvarname(name)
        error('nw_save:Arguments', ['"%s" cannot be a column name: use letters, digits and "_", ' ...
            'starting with a letter.'], localCell(name));
    end
    s.(name) = pairs{k + 1};
end
names = fieldnames(more);
for k = 1:numel(names)
    s.(names{k}) = more.(names{k});
end
end

% =========================================================================
% Content of the files
% =========================================================================
function R = localWrite(R, status)
if ~isempty(status)
    if ~any(strcmp(status, {'initialized', 'running', 'completed', 'aborted', 'crashed'}))
        error('nw_save:Status', 'Status "%s" is not initialized, running, completed, aborted or crashed.', status);
    end
    R.status = status;
elseif strcmp(R.status, 'initialized') && (~isempty(R.tables.events.rows) || ~isempty(R.tables.beh.rows))
    R.status = 'running';
end
p = R.paths;
written = {};
names = localTablesToWrite(R);
for k = 1:numel(names)
    [written{end + 1}, R.tables.(names{k})] = localWriteTable(p.(names{k}), R.tables.(names{k}), true); %#ok<AGROW>
    written{end + 1} = localWriteJson(p.([names{k} '_json']), localJsonOf(R, names{k})); %#ok<AGROW>
end
if isfield(R.devices, 'eyelink')
    md = R.devices.eyelink;
    md.TaskName = R.task;
    md.HostFileName = localHostName(R, 'E');
    md.EDFSaved = exist(p.edf, 'file') == 2;
    written{end + 1} = localWriteJson(p.eyelink_json, md);
end
localWriteJson(p.snapshot, localSnapshot(R, written));
end

function R = localAutosave(R)
% After a trial: add the new rows to the tables. The .json files and the
% snapshot are written again only when a table got a new column or the run
% has just started; 'Write' and 'Finish' write everything.
if strcmp(R.status, 'initialized')
    R = localWrite(R, '');
    return
end
names = localTablesToWrite(R);
for k = 1:numel(names)
    [~, R.tables.(names{k}), whole] = localWriteTable(R.paths.(names{k}), R.tables.(names{k}), false);
    if whole
        localWriteJson(R.paths.([names{k} '_json']), localJsonOf(R, names{k}));
    end
end
end

function names = localTablesToWrite(R)
names = {};
if ~strcmp(R.mode, 'none'), names{end + 1} = 'events'; end
if ~isempty(R.tables.beh.rows), names{end + 1} = 'beh'; end
names = [names, R.deviceTables];
end

function md = localJsonOf(R, name)
T = R.tables.(name);
switch name
    case 'events'
        md = localEventsJson(R);
    case 'beh'
        md = localColumnBlock(localCommon(R), T.columns, T.descriptions, R.described, localBehDescriptions());
    otherwise
        md = localCommon(R);
        md.Description = T.about;
        md.StimulusClock = R.clock;
        md = localColumnBlock(md, T.columns, T.descriptions, R.described);
end
end

function md = localCommon(R)
md = struct('TaskName', R.task);
if ~isempty(R.taskDescription), md.TaskDescription = R.taskDescription; end
if ~isempty(R.instructions), md.Instructions = R.instructions; end
md.RunStatus = R.status;
md.Official = R.official;
md.NWSaveVersion = R.version;
end

function md = localColumnBlock(md, columns, varargin)
for k = 1:numel(columns)
    entry = struct('Description', 'n/a (describe this column with nw_save(''Describe''))');
    for s = 1:numel(varargin)
        if isfield(varargin{s}, columns{k})
            entry = varargin{s}.(columns{k});
            break
        end
    end
    md.(columns{k}) = entry;
end
end

function md = localEventsJson(R)
md = localCommon(R);
md.TriggerMode = R.mode;
patchUsed = isfield(R.devices, 'photodiode');
if strcmp(R.mode, 'single_channel')
    channels = struct();
    counts = struct();
    for k = 1:numel(R.triggers)
        t = R.triggers(k);
        key = sprintf('KIT%d', t.number);
        channels.(key) = struct('TrialType', t.name, 'MNEChannel', sprintf('MISC %03d', t.number - 223), ...
            'Modality', t.modality, 'PhotodiodePatch', patchUsed && t.patch, 'Description', t.description);
        counts.(key) = sum(R.sentValues == t.number);
    end
    md.TriggerChannels = channels;
else
    codes = containers.Map('KeyType', 'char', 'ValueType', 'any');
    counts = containers.Map('KeyType', 'char', 'ValueType', 'any');
    for k = 1:numel(R.triggers)
        t = R.triggers(k);
        lines = 223 + find(bitget(t.number, 1:8));
        entry = struct('TrialType', t.name, 'Modality', t.modality);
        entry.Lines = arrayfun(@(n) sprintf('KIT%d', n), lines, 'UniformOutput', false);
        entry.Description = t.description;
        codes(sprintf('%d', t.number)) = entry;
        counts(sprintf('%d', t.number)) = sum(R.sentValues == t.number);
    end
    md.TriggerCodes = codes;
    bits = struct();
    for b = 0:7
        bits.(sprintf('KIT%d', 224 + b)) = struct('MNEChannel', sprintf('MISC %03d', b + 1), 'Weight', 2 ^ b);
    end
    md.TriggerCodeBits = bits;
end
md.ExpectedTriggerCounts = counts;
if patchUsed
    md.Photodiode = R.devices.photodiode;
else
    md.Photodiode = struct('Used', false);
end
if isfield(R.devices, 'audio')
    md.Audio = R.devices.audio;
end
if isfield(R.devices, 'eyelink')
    md.EyeTracker = struct('Used', true, 'File', localRelative(R.paths.edf, R.root));
end
md.OnsetRule = 'onset = time of the pulse in the recording - trigger_delay';
md.StimulusClock = R.clock;
md.StimulusPresentation = localStimulusPresentation(R);
if ~isempty(R.timingConstraints)
    md.TimingConstraints = R.timingConstraints;
end
if ~isempty(R.triggerDuration)
    md.TriggerDuration = R.triggerDuration;
end
md = localColumnBlock(md, R.tables.events.columns, R.tables.events.descriptions, R.described, ...
    localEventsDescriptions());
end

function block = localStimulusPresentation(R)
block = struct('OperatingSystem', computer, 'SoftwareName', 'Psychtoolbox', 'SoftwareVersion', 'n/a');
try
    block.SoftwareVersion = PsychtoolboxVersion;
catch
    block.SoftwareName = 'MATLAB';
    block.SoftwareVersion = version;
end
block.SoftwareRRID = 'SCR_002881';
if ~strcmp(block.SoftwareName, 'Psychtoolbox')
    block = rmfield(block, 'SoftwareRRID');
end
names = fieldnames(R.software);
for k = 1:numel(names)
    key = names{k};
    if strcmpi(key, 'name'), key = 'SoftwareName'; end
    if strcmpi(key, 'version'), key = 'SoftwareVersion'; end
    block.(key) = R.software.(names{k});
end
end

function s = localSnapshot(R, written)
files = cellfun(@(f) localRelative(f, R.root), written, 'UniformOutput', false);
files{end + 1} = localRelative(R.paths.console_log, R.root);
s = struct('NWSaveVersion', R.version, 'WrittenBy', 'nw_save.m', 'NWSaveFile', R.nwSaveFile, ...
    'Dataset', R.dataset, 'Base', R.base, ...
    'Subject', R.subject, 'Session', R.session, 'Task', R.task, 'Run', R.run, ...
    'Official', R.official, 'RunStatus', R.status, 'Started', R.started);
s.Ended = R.ended;
if isempty(s.Ended), s.Ended = 'n/a'; end
s.Error = R.error;
if isempty(s.Error), s.Error = 'n/a'; end
s.TriggerMode = R.mode;
key = 'Line';
if strcmp(R.mode, 'binary_coded'), key = 'Code'; end
triggers = struct();
for k = 1:numel(R.triggers)
    triggers.(R.triggers(k).name) = struct(key, R.triggers(k).number, 'Modality', R.triggers(k).modality);
end
s.Triggers = triggers;
s.Devices = R.devices;
s.Tables = sort(R.deviceTables);
rows = struct();
for k = 1:numel(R.deviceTables)
    rows.(R.deviceTables{k}) = numel(R.tables.(R.deviceTables{k}).rows);
end
byType = containers.Map('KeyType', 'char', 'ValueType', 'any');
for k = 1:numel(R.sentTypes)
    byType(R.sentTypes{k}) = R.sentTypeCounts(k);
end
s.Counts = struct('Pulses', numel(R.tables.events.rows), 'PulsesSent', R.nSent, ...
    'PulsesSentByTrialType', byType, 'Trials', numel(R.tables.beh.rows), 'Rows', rows);
computerName = getenv('COMPUTERNAME');
if isempty(computerName), computerName = getenv('HOSTNAME'); end
if isempty(computerName), computerName = 'n/a'; end
s.Software = struct('MATLAB', version, 'Platform', computer, 'Computer', computerName, ...
    'Script', R.script, 'Stimulus', localStimulusPresentation(R));
code = localGitRevision(R.experimentDir);
code.Version = R.codeVersion;
if isempty(code.Version), code.Version = 'n/a'; end
s.Code = code;
s.StimulusClock = R.clock;
s.Info = R.info;
s.Files = sort(files);
end

function [R, findings] = localFinish(R, status)
R.ended = localNow();
R = localWrite(R, status);
findings = localCheck(R);
nErrors = sum(strcmp(findings(:, 1), 'error'));
fprintf('nw_save: run %s, %d pulses, %d trials -> %s\n', R.status, numel(R.tables.events.rows), ...
    numel(R.tables.beh.rows), R.root);
for k = 1:size(findings, 1)
    fprintf('nw_save: %s: %s: %s\n', upper(findings{k, 1}), findings{k, 2}, findings{k, 3});
end
if nErrors > 0
    fprintf('nw_save: self-check FAILED (%d errors)\n', nErrors);
elseif ~isempty(findings)
    fprintf('nw_save: self-check passed with %d warning(s)\n', size(findings, 1));
else
    fprintf('nw_save: self-check passed\n');
end
if R.captureConsole
    diary off
end
fid = fopen(R.paths.console_log, 'a', 'n', 'UTF-8');
if fid ~= -1
    fprintf(fid, '# ended %s | %s\n', R.ended, R.status);
    fclose(fid);
end
R.open = false;
end

function findings = localCheck(R)
% What can go wrong during a run. The names, columns and .json files are
% right by construction; "python nw_save.py check <folder>" checks them too.
findings = cell(0, 3);
p = R.paths;
if ~strcmp(R.status, 'completed')
    findings(end + 1, :) = {'warning', 'snapshot', sprintf('the run is %s, not completed', R.status)};
end
names = [{'events', 'beh'}, R.deviceTables];
files = {'events.json', 'beh.json'};
standard = {localEventsDescriptions(), localBehDescriptions()};
for k = 1:numel(names)
    T = R.tables.(names{k});
    if isempty(T.rows) && k <= 2
        continue
    end
    known = T.descriptions;
    general = fieldnames(R.described);
    for e = 1:numel(general)
        known.(general{e}) = R.described.(general{e});
    end
    if k <= 2
        extra = fieldnames(standard{k});
        for e = 1:numel(extra)
            if ~isfield(known, extra{e}), known.(extra{e}) = standard{k}.(extra{e}); end
        end
        file = files{k};
    else
        file = sprintf('desc-%s_beh.json', names{k});
    end
    missing = T.columns(~isfield(known, T.columns));
    for m = 1:numel(missing)
        findings(end + 1, :) = {'warning', file, sprintf('column "%s" is not described', missing{m})}; %#ok<AGROW>
    end
end
if isempty(R.tables.beh.rows)
    if ~strcmp(R.mode, 'none')
        findings(end + 1, :) = {'warning', 'beh.tsv', 'no beh.tsv: no trial was logged'};
    end
else
    recommended = {'block', 'condition', 'response', 'response_time', 'correct'};
    absent = recommended(~ismember(recommended, R.tables.beh.columns));
    if ~isempty(absent)
        findings(end + 1, :) = {'warning', 'beh.tsv', ['recommended columns absent: ' localJoin(absent)]};
    end
    if ~R.trialIdsUnique
        findings(end + 1, :) = {'error', 'beh.tsv', 'trial_index is not unique'};
    end
end
if ~strcmp(R.mode, 'none')
    if isempty(R.tables.events.rows)
        findings(end + 1, :) = {'warning', 'events.tsv', 'no pulse was logged'};
    elseif R.nSent == 0
        findings(end + 1, :) = {'warning', 'events.tsv', ...
            'no pulse was sent (triggers off): nothing to compare with a recording'};
    end
    if ~R.timeOrderOk
        findings(end + 1, :) = {'error', 'events.tsv', ...
            'stim_time goes back in time; rows must be in the order the pulses were sent'};
    end
    if isempty(R.triggerDuration)
        findings(end + 1, :) = {'warning', 'events.json', ...
            'TriggerDuration is not declared: stage 1 cannot check how long the pulses stay on'};
    end
end
for k = 1:numel(R.voiceFiles)
    if exist(fullfile(p.audio_dir, R.voiceFiles{k}), 'file') ~= 2
        findings(end + 1, :) = {'error', 'desc-voice_beh.tsv', ['sound file missing: ' R.voiceFiles{k}]}; %#ok<AGROW>
    end
end
if isfield(R.devices, 'eyelink') && exist(p.edf, 'file') ~= 2
    level = 'warning';
    if strcmp(R.status, 'completed'), level = 'error'; end
    findings(end + 1, :) = {level, [R.base '_eyetrack.edf'], ...
        'EDF file missing: receive it from the host PC and save it at this path'};
end
end

% =========================================================================
% Writers
% =========================================================================
function s = localCell(v)
% A value as the text of a table cell: nothing -> n/a, true / false -> 1 / 0,
% whole numbers as they are, other numbers with six decimals (microseconds).
if ischar(v)
    s = v(:)';
    if any(s < 32)
        s = regexprep(s, '[\t\r\n]+', ' ');
    end
    s = strtrim(s);
    if isempty(s), s = 'n/a'; end
elseif islogical(v) && isscalar(v)
    s = sprintf('%d', v);
elseif isnumeric(v) || islogical(v)
    if isempty(v)
        s = 'n/a';
    elseif isscalar(v)
        v = double(v);
        if ~isfinite(v)
            s = 'n/a';
        elseif v == round(v) && abs(v) < 1e15
            s = sprintf('%d', v);
        else
            s = sprintf('%.6f', v);
        end
    else
        s = localJoin(arrayfun(@localCell, v(:)', 'UniformOutput', false), ',');
    end
elseif iscell(v)
    if isempty(v)
        s = 'n/a';
    else
        s = localJoin(cellfun(@localCell, v(:)', 'UniformOutput', false), ',');
    end
else
    try
        s = localCell(char(v));
    catch
        s = 'n/a';
    end
end
end

function text = localJoin(cells, separator)
if nargin < 2
    separator = ', ';
end
if isempty(cells)
    text = '';
    return
end
cells = cells(:)';
cells(2, :) = {separator};
cells{2, end} = '';
text = [cells{:}];
end

function [path, T, whole] = localWriteTable(path, T, full)
% Write a table; whole is true when the whole file was written.
newline = sprintf('\n');
whole = full || T.rewrite;      % T.rewrite is true until the file has been written once
if ~whole
    fresh = T.rows(T.nWritten + 1:end);
    if isempty(fresh)
        return
    end
    lines = cellfun(@(r) localLine(r, T.columns), fresh, 'UniformOutput', false);
    try
        if T.fid < 3 || ~strcmp(fopen(T.fid), path)    % not open, or closed by an fclose('all')
            T.fid = fopen(path, 'a', 'n', 'UTF-8');     % 'a': every fwrite is handed to Windows at once
        end
        fwrite(T.fid, unicode2native([localJoin(lines, newline) newline], 'UTF-8'), 'uint8');
        T.nWritten = numel(T.rows);
        return
    catch
        whole = true;                   % locked: write the whole table beside it
    end
end
T = localCloseTable(T, path);
text = [localJoin(T.columns, sprintf('\t')) newline];
if ~isempty(T.rows)
    lines = cellfun(@(r) localLine(r, T.columns), T.rows, 'UniformOutput', false);
    text = [text localJoin(lines, newline) newline];
end
target = path;
path = localWriteText(target, text);
T.nWritten = numel(T.rows);
T.rewrite = ~strcmp(path, target);      % saved beside the file: write in full again next time
end

function T = localCloseTable(T, path)
if T.fid >= 3
    try
        if strcmp(fopen(T.fid), path)
            fclose(T.fid);
        end
    catch
    end
end
T.fid = -1;
end

function path = localWriteJson(path, value)
try
    text = jsonencode(value, 'PrettyPrint', true);
catch
    text = jsonencode(value);          % MATLAB before R2021a
end
path = localWriteText(path, [text sprintf('\n')]);
end

function path = localWriteText(path, text)
% Write a whole file. A file that cannot be written (open in Excel) is
% written beside it, so nothing is lost.
if ~localPut(path, text)
    spare = sprintf('%s.unsaved-%s', path, datestr(now, 'HHMMSS'));
    if localPut(spare, text)
        warning('nw_save:FileLocked', ...
            'A file could not be replaced (open in another program?); saved as %s', spare);
        path = spare;
    else
        warning('nw_save:CannotWrite', 'Could not write %s', path);
    end
end
end

function ok = localPut(path, text)
fid = fopen(path, 'w', 'n', 'UTF-8');
ok = fid ~= -1;
if ok
    fwrite(fid, unicode2native(text, 'UTF-8'), 'uint8');
    fclose(fid);
end
end

function relative = localRelative(path, root)
relative = path;
if strncmp(path, root, numel(root))
    relative = path(numel(root) + 2:end);
end
relative = strrep(relative, '\', '/');
end

function text = localNow()
try
    text = char(datetime('now', 'TimeZone', 'local', 'Format', 'yyyy-MM-dd''T''HH:mm:ssXXX'));
catch
    text = datestr(now, 'yyyy-mm-ddTHH:MM:SS');
end
end

function text = localErrorText(err)
if ischar(err)
    text = err;
    return
end
try
    text = getReport(err, 'extended', 'hyperlinks', 'off');
catch
    text = err.message;
    try
        for k = 1:numel(err.stack)
            text = sprintf('%s\n  %s (line %d)', text, err.stack(k).name, err.stack(k).line);
        end
    catch
    end
end
end

function script = localCallerScript()
script = 'n/a';
try
    stack = dbstack('-completenames');
    here = mfilename('fullpath');
    for k = 1:numel(stack)
        if isempty(strfind(stack(k).file, here)) %#ok<STREMP>
            script = stack(k).file;
            break
        end
    end
catch
end
end

function code = localGitRevision(folder)
% Commit and branch of the repository that holds the experiment; empty when unknown.
code = struct();
try
    here = folder;
    while exist(fullfile(here, '.git'), 'file') == 0
        parent = fileparts(here);
        if strcmp(parent, here) || isempty(parent)
            return
        end
        here = parent;
    end
    gitDir = fullfile(here, '.git');
    if exist(gitDir, 'dir') ~= 7                       % worktree: ".git" is a file "gitdir: <path>"
        gitDir = strtrim(regexprep(fileread(gitDir), '^gitdir:\s*', ''));
    end
    head = strtrim(fileread(fullfile(gitDir, 'HEAD')));
    if ~strncmp(head, 'ref:', 4)
        code.Commit = head;
        return
    end
    ref = strtrim(head(5:end));
    common = gitDir;
    if exist(fullfile(gitDir, 'commondir'), 'file') == 2
        common = fullfile(gitDir, strtrim(fileread(fullfile(gitDir, 'commondir'))));
    end
    commit = 'n/a';
    candidates = {fullfile(gitDir, ref), fullfile(common, ref)};
    for k = 1:numel(candidates)
        if exist(candidates{k}, 'file') == 2
            commit = strtrim(fileread(candidates{k}));
            break
        end
    end
    if strcmp(commit, 'n/a') && exist(fullfile(common, 'packed-refs'), 'file') == 2
        token = regexp(fileread(fullfile(common, 'packed-refs')), ...
            ['([0-9a-f]{40}) ' regexptranslate('escape', ref) '\s'], 'tokens', 'once');
        if ~isempty(token), commit = token{1}; end
    end
    code.Commit = commit;
    code.Branch = regexprep(ref, '^refs/heads/', '');
catch
end
end
