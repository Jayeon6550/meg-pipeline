function launch = nw_launcher(definitionFile, varargin)
%NW_LAUNCHER Start-up window of an experiment: who is recorded, and with what.
%
% Part of the experiment template of the NYUAD MEG lab. Do not edit: what the
% window shows comes from experiment.json.
%
%   launch = nw_launcher('experiment.json')
%
% shows a window asking for the participant, the session and the run, whether
% this is an official run or a test, and which devices are used for this run.
% It returns [] when the window is cancelled, otherwise a struct:
%
%   launch.subject, launch.session   labels (letters and digits)
%   launch.run                       run number (the next free one is proposed)
%   launch.official                  true: saved in data/, false: data_test/
%   launch.use.triggers              send the trigger pulses (DataPixx)
%   launch.use.<device>              one per device of experiment.json
%   launch.fullScreen                false: a window, for debugging
%   launch.simulate                  true: the responses are generated
%   launch.fields.<name>             the extra fields of experiment.json (text)
%   launch.experimentDir, launch.definitionFile
%
% Hand it to nw_save('Start', ..., 'launch', launch) and nw_ptb('Open', launch).
%
% Without a window (tests, scripts), give the answers yourself; what is not
% given keeps its default:
%
%   launch = nw_launcher('experiment.json', 'answers', struct('subject', '0955', ...
%       'official', false, 'fullScreen', false, 'simulate', true));
%
% The participant, the session and the extra fields of the last launch are
% proposed again the next time (kept in data/nw_last_launch.json, a folder
% that is not in Git). The switches always start from the standard official
% run: everything on, full screen, no simulation.

answers = [];
for k = 1:2:numel(varargin)
    if strcmpi(varargin{k}, 'answers')
        answers = varargin{k + 1};
    else
        error('nw_launcher:Option', 'Unknown option "%s".', varargin{k});
    end
end
if exist(definitionFile, 'file') ~= 2
    error('nw_launcher:Definition', 'The experiment definition %s cannot be found.', definitionFile);
end
experimentDir = fileparts(definitionFile);
if isempty(experimentDir)
    experimentDir = pwd;
    definitionFile = fullfile(pwd, definitionFile);
end
def = nw_save('ReadDefinition', definitionFile);
known = nw_save('Devices');

% ---- the switches of a run: triggers, one per device, full screen, simulate
switches = struct('name', {}, 'label', {});
if ~strcmp(def.triggerMode, 'none')
    switches(end + 1) = struct('name', 'triggers', 'label', ...
        'Send the triggers to the MEG (DataPixx). Off: the pulses are only logged.');
end
devices = fieldnames(def.devices);
for k = 1:numel(devices)
    label = sprintf('Use: %s', known.(devices{k}).label);
    if strcmp(devices{k}, 'responsepixx')
        label = [label '. Off: the keyboard keys of experiment.json.']; %#ok<AGROW>
    end
    switches(end + 1) = struct('name', devices{k}, 'label', label); %#ok<AGROW>
end

% ---- defaults: an official run with everything on; then the last launch
launch = struct('subject', '', 'session', '01', 'run', [], 'official', true);
launch.use = struct();
for k = 1:numel(switches)
    launch.use.(switches(k).name) = true;
end
launch.fullScreen = true;
launch.simulate = false;
launch.fields = struct();
fields = def.launcher.Fields;
for k = 1:numel(fields)
    launch.fields.(fields{k}.Name) = localText(localGet(fields{k}, 'Default', ''));
end
lastFile = fullfile(experimentDir, 'data', 'nw_last_launch.json');
launch = localMerge(launch, localReadLast(lastFile), {'run', 'official', 'use', 'fullScreen', 'simulate'});
launch.run = [];

if ~isempty(answers)
    % ---- no window: the answers are given
    launch = localMerge(launch, answers, {});
    [launch, problem] = localCheck(launch, def, experimentDir, isfield(answers, 'run') && ~isempty(answers.run));
    if ~isempty(problem)
        error('nw_launcher:Answers', '%s', problem);
    end
else
    launch = localWindow(launch, def, experimentDir, switches, fields);
    if isempty(launch)
        return
    end
end
launch.experimentDir = experimentDir;
launch.definitionFile = definitionFile;
localWriteLast(lastFile, launch);
end

% =========================================================================
function launch = localWindow(launch, def, experimentDir, switches, fields)
% The window. Returns [] when it is cancelled.
bg = [0.94 0.94 0.94];
nRows = numel(switches) + 2 + numel(fields);
height = 300 + 28 * nRows;
fig = figure('Name', sprintf('%s  (%s)', def.task, def.dataset), 'NumberTitle', 'off', ...
    'MenuBar', 'none', 'ToolBar', 'none', 'Resize', 'off', 'Visible', 'off', 'Color', bg, ...
    'Units', 'pixels', 'Position', [100 100 640 height], 'CloseRequestFcn', @onCancel);
movegui(fig, 'center');
y = height - 44;
mkLabel([20 y 600 28], sprintf('Task "%s"  -  dataset "%s"', def.task, def.dataset), 14, 'bold');

y = y - 48;
mkLabel([20 y 90 22], 'Participant', 11, 'normal');
h.subject = mkEdit([112 y - 2 110 28], launch.subject, @onIdentity);
mkLabel([240 y 60 22], 'Session', 11, 'normal');
h.session = mkEdit([300 y - 2 60 28], launch.session, @onIdentity);
mkLabel([380 y 35 22], 'Run', 11, 'normal');
h.run = mkEdit([415 y - 2 50 28], '', @onRunEdited);
h.runNote = mkLabel([475 y 150 22], '', 9, 'normal');

y = y - 40;
h.official = mkCheck([20 y 600 24], ['Official run with a participant (saved in data/). ' ...
    'Off: a test (saved in data_test/).'], launch.official, @onIdentity);

y = y - 34;
mkLabel([20 y 600 22], 'For this run', 11, 'bold');
h.use = struct();
for k = 1:numel(switches)
    y = y - 28;
    h.use.(switches(k).name) = mkCheck([36 y 590 24], switches(k).label, launch.use.(switches(k).name), @onChange);
end
y = y - 28;
h.fullScreen = mkCheck([36 y 590 24], 'Full screen on the stimulus display. Off: a window (debugging).', ...
    launch.fullScreen, @onChange);
y = y - 28;
h.simulate = mkCheck([36 y 590 24], 'Simulate the responses (no participant: trigger test, debugging).', ...
    launch.simulate, @onChange);

h.fields = struct();
for k = 1:numel(fields)
    y = y - 32;
    mkLabel([20 y 220 22], localGet(fields{k}, 'Label', fields{k}.Name), 11, 'normal');
    h.fields.(fields{k}.Name) = mkEdit([245 y - 2 200 28], launch.fields.(fields{k}.Name), @onChange);
end

h.status = uicontrol(fig, 'Style', 'text', 'Units', 'pixels', 'Position', [20 62 600 y - 76], ...
    'BackgroundColor', bg, 'HorizontalAlignment', 'left', 'FontSize', 10, 'String', '');
uicontrol(fig, 'Style', 'pushbutton', 'Units', 'pixels', 'Position', [390 16 110 34], ...
    'String', 'Start', 'FontSize', 11, 'FontWeight', 'bold', 'Callback', @onStart);
uicontrol(fig, 'Style', 'pushbutton', 'Units', 'pixels', 'Position', [510 16 110 34], ...
    'String', 'Cancel', 'FontSize', 11, 'Callback', @onCancel);

accepted = false;
runEdited = false;
result = [];
refresh();
set(fig, 'Visible', 'on');
try
    uicontrol(h.subject);
catch
end
uiwait(fig);
if ishandle(fig)
    delete(fig);
end
if accepted
    launch = result;
else
    launch = [];
end

    function current = read()
        current = launch;
        current.subject = strtrim(get(h.subject, 'String'));
        current.session = strtrim(get(h.session, 'String'));
        current.run = str2double(get(h.run, 'String'));
        if isnan(current.run), current.run = []; end
        current.official = logical(get(h.official, 'Value'));
        names = fieldnames(h.use);
        for i = 1:numel(names)
            current.use.(names{i}) = logical(get(h.use.(names{i}), 'Value'));
        end
        current.fullScreen = logical(get(h.fullScreen, 'Value'));
        current.simulate = logical(get(h.simulate, 'Value'));
        names = fieldnames(h.fields);
        for i = 1:numel(names)
            current.fields.(names{i}) = strtrim(get(h.fields.(names{i}), 'String'));
        end
    end

    function refresh()
        current = read();
        [checked, problem] = localCheck(current, def, experimentDir, runEdited);
        if ~runEdited && isempty(problem)
            set(h.run, 'String', sprintf('%d', checked.run));
        end
        if runEdited
            set(h.runNote, 'String', '');
        else
            set(h.runNote, 'String', '(next free run)');
        end
        if ~isempty(problem)
            set(h.status, 'String', problem, 'ForegroundColor', [0.75 0 0]);
            return
        end
        folder = 'data_test';
        kind = 'TEST run';
        if checked.official
            folder = 'data';
            kind = 'OFFICIAL run';
        end
        text = sprintf('%s  ->  %s/%s/sub-%s/ses-%s, run %02d', kind, folder, def.dataset, ...
            checked.subject, checked.session, checked.run);
        unusual = localUnusual(checked);
        colour = [0 0.4 0];
        if checked.official && ~isempty(unusual)
            text = sprintf('%s\nNot the standard set-up for an official run: %s.', text, unusual);
            colour = [0.8 0.4 0];
        elseif ~checked.official
            colour = [0 0.2 0.7];
        end
        set(h.status, 'String', text, 'ForegroundColor', colour);
    end

    function onIdentity(~, ~)
        runEdited = false;
        refresh();
    end

    function onRunEdited(~, ~)
        runEdited = ~isempty(strtrim(get(h.run, 'String')));
        refresh();
    end

    function onChange(~, ~)
        refresh();
    end

    function onStart(~, ~)
        current = read();
        [checked, problem] = localCheck(current, def, experimentDir, runEdited);
        if ~isempty(problem)
            set(h.status, 'String', problem, 'ForegroundColor', [0.75 0 0]);
            return
        end
        unusual = localUnusual(checked);
        if checked.official && ~isempty(unusual)
            answer = questdlg(sprintf(['This is an OFFICIAL run, but: %s.\n\nStart anyway? ' ...
                '(Untick "Official run" for a test.)'], unusual), 'Official run', 'Start', 'Go back', 'Go back');
            if ~strcmp(answer, 'Start')
                return
            end
        end
        result = checked;
        accepted = true;
        uiresume(fig);
    end

    function onCancel(~, ~)
        accepted = false;
        if strcmp(get(fig, 'waitstatus'), 'waiting')
            uiresume(fig);
        else
            delete(fig);
        end
    end

    function handle = mkLabel(position, text, size, weight)
        handle = uicontrol(fig, 'Style', 'text', 'Units', 'pixels', 'Position', position, 'String', text, ...
            'BackgroundColor', bg, 'HorizontalAlignment', 'left', 'FontSize', size, 'FontWeight', weight);
    end

    function handle = mkEdit(position, text, callback)
        handle = uicontrol(fig, 'Style', 'edit', 'Units', 'pixels', 'Position', position, 'String', text, ...
            'BackgroundColor', [1 1 1], 'HorizontalAlignment', 'left', 'FontSize', 11, 'Callback', callback);
    end

    function handle = mkCheck(position, text, value, callback)
        handle = uicontrol(fig, 'Style', 'checkbox', 'Units', 'pixels', 'Position', position, 'String', text, ...
            'BackgroundColor', bg, 'FontSize', 10, 'Value', double(logical(value)), 'Callback', callback);
    end
end

% =========================================================================
function [launch, problem] = localCheck(launch, def, experimentDir, runGiven)
% Check the labels and the run number. Without a run number the next free
% one is taken. problem is '' when everything is right.
problem = '';
if isempty(launch.subject)
    problem = 'Enter the participant ID (letters and digits).';
    return
end
if isnumeric(launch.subject), launch.subject = sprintf('%02d', launch.subject); end
if isnumeric(launch.session), launch.session = sprintf('%02d', launch.session); end
labels = {launch.subject, launch.session};
names = {'participant ID', 'session'};
for k = 1:2
    text = regexprep(strtrim(labels{k}), '^(sub|ses)-', '', 'ignorecase');
    if isempty(regexp(text, '^[A-Za-z0-9]+$', 'once'))
        problem = sprintf('The %s "%s" is not valid: letters and digits only (no spaces, "-" or "_").', ...
            names{k}, labels{k});
        return
    end
    labels{k} = text;
end
launch.subject = labels{1};
launch.session = labels{2};
next = nw_save('NextRun', experimentDir, def.dataset, def.task, launch.subject, launch.session, launch.official);
if ~runGiven || isempty(launch.run)
    launch.run = next;
elseif ~(isnumeric(launch.run) && isscalar(launch.run) && launch.run == round(launch.run) ...
        && launch.run >= 1 && launch.run <= 99)
    problem = 'The run must be a whole number from 1 to 99.';
else
    folder = 'data_test';
    if launch.official, folder = 'data'; end
    log = fullfile(experimentDir, folder, def.dataset, 'sourcedata', ['sub-' launch.subject], ...
        ['ses-' launch.session], 'beh', sprintf('sub-%s_ses-%s_task-%s_run-%02d_desc-console_log.txt', ...
        launch.subject, launch.session, def.task, launch.run));
    if exist(log, 'file') == 2
        problem = sprintf('Run %02d already exists for this participant and session. The next free run is %02d.', ...
            launch.run, next);
    end
end
end

function text = localUnusual(launch)
% What differs from the standard official run, in words ('' when nothing does).
parts = {};
names = fieldnames(launch.use);
for k = 1:numel(names)
    if ~launch.use.(names{k})
        parts{end + 1} = [names{k} ' off']; %#ok<AGROW>
    end
end
if ~launch.fullScreen, parts{end + 1} = 'not full screen'; end
if launch.simulate, parts{end + 1} = 'simulated responses'; end
text = '';
for k = 1:numel(parts)
    if k > 1, text = [text ', ']; end %#ok<AGROW>
    text = [text parts{k}]; %#ok<AGROW>
end
end

function target = localMerge(target, source, skip)
% Copy into target the fields of source that target already has (one level
% into the structs "use" and "fields"); fields listed in skip are left.
if ~isstruct(source)
    return
end
names = fieldnames(source);
for k = 1:numel(names)
    name = names{k};
    if any(strcmp(name, skip)) || ~isfield(target, name)
        continue
    end
    if isstruct(target.(name))
        if isstruct(source.(name))
            inner = fieldnames(source.(name));
            for i = 1:numel(inner)
                if isfield(target.(name), inner{i})
                    target.(name).(inner{i}) = localLike(target.(name).(inner{i}), source.(name).(inner{i}));
                end
            end
        end
    else
        target.(name) = localLike(target.(name), source.(name));
    end
end
end

function value = localLike(old, value)
% Keep the type of the default: a switch stays true / false, a text stays text.
if islogical(old)
    value = logical(value);
elseif ischar(old)
    value = localText(value);
end
end

function text = localText(value)
if ischar(value)
    text = value;
elseif isnumeric(value) && isscalar(value)
    text = sprintf('%g', value);
else
    text = '';
end
end

function value = localGet(s, name, default)
if isfield(s, name) && ~isempty(s.(name))
    value = s.(name);
else
    value = default;
end
end

function last = localReadLast(file)
last = struct();
try
    if exist(file, 'file') == 2
        last = jsondecode(fileread(file));
    end
catch
    last = struct();
end
end

function localWriteLast(file, launch)
try
    folder = fileparts(file);
    if exist(folder, 'dir') ~= 7
        mkdir(folder);
    end
    keep = struct('subject', launch.subject, 'session', launch.session, 'fields', launch.fields);
    fid = fopen(file, 'w', 'n', 'UTF-8');
    if fid ~= -1
        fwrite(fid, unicode2native(jsonencode(keep), 'UTF-8'), 'uint8');
        fclose(fid);
    end
catch
end
end
