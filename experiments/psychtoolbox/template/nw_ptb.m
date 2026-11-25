function varargout = nw_ptb(command, varargin)
%NW_PTB Window, triggers, buttons and eye tracker of an experiment (Psychtoolbox).
%
% Part of the experiment template of the NYUAD MEG lab. It does the hardware
% work that is the same in every experiment, and tells nw_save what it did,
% so that what is sent and what is logged cannot differ. What the experiment
% is comes from experiment.json; what is switched on comes from the launcher.
%
% You draw with Screen(...) on hw.win as usual. You do not call Screen('Flip')
% yourself: one of the two flips below puts your drawing on the screen.
%
%   hw = nw_ptb('Open', launch)
%       Opens the window, the DataPixx (Pixel Mode stays off until the
%       introduction page), the button box and the eye tracker, as chosen in
%       the launcher. hw.win, hw.rect, hw.center, hw.ifi (seconds per frame),
%       hw.textColor and hw.background are for your drawing code.
%
%   nw_ptb('IntroductionPage', text)
%       Shows the text, then switches Pixel Mode on, and waits until the
%       operator presses SPACE. Start the MEG recording while it is shown.
%
%   t = nw_ptb('Flip')            t = nw_ptb('Flip', 'when', time)
%       Shows what you drew, with no trigger. Returns the time of the flip.
%
%   t = nw_ptb('FlipTrigger', name, 'column', value, ...)
%       Shows what you drew and sends the trigger <name> of experiment.json:
%       the pulse (and the photodiode patch) is on for PulseFrames frames,
%       then off, while your drawing stays on the screen. The pulse is logged
%       with nw_save('Trigger'), with the columns you give. Returns the time
%       of the first frame; the call itself ends PulseFrames frames later.
%       Special names: 'when', time (flip at that time), 'event_time', time
%       (the pulse marks something that happened earlier, a button press:
%       trigger_delay is worked out), 'trial_index', k.
%
%   r = nw_ptb('WaitResponse', seconds, 'reference', t0, 'trial_index', k)
%       Waits for one of the responses of experiment.json (button box, or the
%       keyboard keys when the button box is off). r.pressed, r.name (the name
%       in experiment.json), r.button, r.time, r.rt (from 'reference', default
%       the moment of the call). Every press is logged with nw_save('Press').
%       'names', {'left'} restricts the accepted responses.
%
%   nw_ptb('Page', text, waitFor)
%       Shows a text. waitFor: 'operator' (SPACE, default), 'participant' (any
%       response) or a number of seconds.
%
%   nw_ptb('Text', text)          draws a centred text (it appears at the next flip)
%   nw_ptb('Wait', untilTime)     waits until that time, watching for ESC
%   hw = nw_ptb('Get')            the hw struct again
%   nw_ptb('Close')               closes everything; safe to call twice
%
% ESC at any moment stops the run: the call in progress throws the error
% 'nw_ptb:Quit', which main.m turns into an "aborted" run.
%
% Colours are 0-255. Times are GetSecs times (the clock of Screen('Flip')).

persistent S
if isempty(S)
    S = localEmpty();
end
if nargin < 1
    help nw_ptb
    return
end

switch lower(command)
    case 'open'
        if S.open
            S = localClose(S);
        end
        S = localOpen(varargin{1});
        varargout{1} = S.hw;

    case 'get'
        localNeedOpen(S);
        varargout{1} = S.hw;

    case 'introductionpage'
        localNeedOpen(S);
        S = localShowText(S, varargin{1});
        if S.use.triggers && ~S.pixelMode
            % the trigger pixel is black on the screen now: Pixel Mode can be switched on
            Datapixx('EnablePixelMode');
            Datapixx('RegWrRd');
            S.pixelMode = true;
            fprintf('nw_ptb: DataPixx Pixel Mode is on.\n');
        end
        S.introShown = true;
        fprintf('nw_ptb: introduction page. Start the MEG recording, then press SPACE (ESC stops the run).\n');
        S = localWaitFor(S, 'operator');
        nw_save('Write', 'running');            % the complete save happens here, not during the first trial

    case 'flip'
        localNeedOpen(S);
        o = localOptions(varargin, {'when'});
        S = localKeyboard(S);
        varargout{1} = localFlip(S, o.when, [0 0 0], false, 0);

    case 'fliptrigger'
        localNeedOpen(S);
        if isempty(varargin) || ~ischar(varargin{1})
            error('nw_ptb:Arguments', 'Use nw_ptb(''FlipTrigger'', name, ...).');
        end
        name = varargin{1};
        if ~isfield(S.triggers, name)
            error('nw_ptb:Trigger', 'Trigger "%s" is not in experiment.json. Triggers: %s.', name, ...
                strjoin(fieldnames(S.triggers)', ', '));
        end
        if ~S.introShown
            error('nw_ptb:Order', ['Call nw_ptb(''IntroductionPage'', text) before the first trigger: ' ...
                'Pixel Mode is switched on there.']);
        end
        [o, columns] = localOptions(varargin(2:end), {'when', 'event_time'});
        S = localKeyboard(S);
        trigger = S.triggers.(name);
        t = localFlip(S, o.when, trigger.rgb, S.photodiode && trigger.patch, 1);
        if S.eyelink
            Eyelink('Message', 'TRIGGER %s', name);
        end
        % the pulse ends after pulseFrames frames; the drawing stays on the screen
        tOff = localFlip(S, t + S.pulseFrames * S.hw.ifi, [0 0 0], false, 0);
        if ~isempty(o.event_time)
            columns = [columns, {'trigger_delay', t - o.event_time}];
        end
        nw_save('Trigger', name, t, 'sent', S.use.triggers, 'trigger_duration', tOff - t, columns{:});
        varargout{1} = t;

    case 'waitresponse'
        localNeedOpen(S);
        [S, varargout{1}] = localWaitResponse(S, varargin{:});

    case 'page'
        localNeedOpen(S);
        waitFor = 'operator';
        if numel(varargin) > 1, waitFor = varargin{2}; end
        S = localShowText(S, varargin{1});
        S = localWaitFor(S, waitFor);

    case 'text'
        localNeedOpen(S);
        DrawFormattedText(S.hw.win, varargin{1}, 'center', 'center', S.hw.textColor, [], [], [], 1.4);

    case 'wait'
        localNeedOpen(S);
        while GetSecs() < varargin{1}
            S = localKeyboard(S);
            WaitSecs(min(0.005, max(0, varargin{1} - GetSecs())));
        end

    case 'close'
        S = localClose(S);

    otherwise
        error('nw_ptb:Command', 'Unknown command "%s". See "help nw_ptb".', command);
end
end

% =========================================================================
% Open and close
% =========================================================================
function S = localEmpty()
S = struct('open', false, 'hw', struct(), 'use', struct(), 'datapixx', false, 'pixelMode', false, ...
    'eyelink', false, 'kbQueue', false, 'listenChar', false, 'introShown', false, 'photodiode', false, ...
    'simulate', false, 'dinLog', false, 'lastDin', 0, 'dpOffset', 0, 'oldSync', [], 'oldDebug', []);
S.pending = struct('time', {}, 'button', {}, 'device', {});
end

function localNeedOpen(S)
if ~S.open
    error('nw_ptb:NotOpen', 'Call hw = nw_ptb(''Open'', launch) first.');
end
end

function S = localOpen(launch)
def = nw_save('Definition');
if isempty(def)
    error('nw_ptb:Definition', ['nw_ptb needs the experiment definition: start the run with ' ...
        'nw_save(''Start'', ..., ''definition'', ''experiment.json'', ''launch'', launch) first.']);
end
S = localEmpty();
S.simulate = logical(launch.simulate);
S.pulseFrames = def.pulseFrames;

% what is switched on for this run
S.use = struct('triggers', false, 'responsepixx', false, 'eyelink', false, 'photodiode', false);
names = fieldnames(launch.use);
for k = 1:numel(names)
    S.use.(names{k}) = logical(launch.use.(names{k}));
end
S.use.triggers = S.use.triggers && ~strcmp(def.triggerMode, 'none');
S.use.responsepixx = S.use.responsepixx && isfield(def.devices, 'responsepixx');
S.use.eyelink = S.use.eyelink && isfield(def.devices, 'eyelink');
S.photodiode = S.use.photodiode && isfield(def.devices, 'photodiode');

AssertOpenGL;
PsychDefaultSetup(1);                           % unified key names, colours 0-255

% ---- triggers: the pixel colour of every trigger of experiment.json -------
% Pixel Mode: the colour of the top left pixel sets the trigger lines.
lineRgb = [4 0 0; 16 0 0; 64 0 0; 0 1 0; 0 4 0; 0 16 0; 0 64 0; 0 0 1];   % KIT 224 ... 231
S.triggers = struct();
names = fieldnames(def.triggers);
for k = 1:numel(names)
    spec = def.triggers.(names{k});
    if strcmp(def.triggerMode, 'single_channel')
        lines = spec.line;
    else
        lines = 223 + find(bitget(spec.code, 1:8));
    end
    S.triggers.(names{k}) = struct('rgb', sum(lineRgb(lines - 223, :), 1), 'patch', logical(spec.photodiode_patch));
end

% ---- responses: name -> button of the box, or key of the keyboard ---------
bitOf = struct('right_red', 0, 'right_yellow', 1, 'right_green', 2, 'right_blue', 3, 'right_white', 4, ...
    'left_red', 5, 'left_yellow', 6, 'left_green', 7, 'left_blue', 8, 'left_white', 9);
S.responses = struct('name', {}, 'button', {}, 'bit', {}, 'key', {}, 'keyCode', {});
names = fieldnames(def.responses);
for k = 1:numel(names)
    spec = def.responses.(names{k});
    r = struct('name', names{k}, 'button', '', 'bit', NaN, 'key', '', 'keyCode', NaN);
    if isfield(spec, 'Button') && ~isempty(spec.Button)
        r.button = spec.Button;
        token = regexp(lower(spec.Button), '^(left|right) box/(red|yellow|green|blue|white)$', 'tokens', 'once');
        if isempty(token)
            error('nw_ptb:Responses', ['experiment.json, Responses "%s": Button "%s" is not a button of the ' ...
                'ResponsePixx. Write it as "<left|right> box/<red|yellow|green|blue|white>".'], names{k}, spec.Button);
        end
        r.bit = bitOf.([token{1} '_' token{2}]);
    end
    if isfield(spec, 'Key') && ~isempty(spec.Key)
        r.key = spec.Key;
        r.keyCode = KbName(spec.Key);
    end
    S.responses(end + 1) = r; %#ok<AGROW>
end
S.keys.space = KbName('space');
S.keys.escape = KbName('ESCAPE');
S.space = false;

% ---- keyboard queue (operator keys; response keys without the button box) -
keyList = zeros(1, 256);
keyList([S.keys.space S.keys.escape]) = 1;
codes = [S.responses.keyCode];
keyList(codes(~isnan(codes))) = 1;
KbQueueCreate([], keyList);
KbQueueStart();
S.kbQueue = true;
if launch.fullScreen
    ListenChar(-1);                             % key presses do not end up in the Command Window
    S.listenChar = true;
end

% ---- DataPixx: open with Pixel Mode OFF, start the button log -------------
if S.use.triggers || S.use.responsepixx
    Datapixx('Open');
    S.datapixx = true;
    Datapixx('SetPropixxDlpSequenceProgram', 0);
    Datapixx('DisablePixelMode');
    Datapixx('RegWr');
    if S.use.responsepixx
        try
            Datapixx('SetDinLog');
            Datapixx('StartDinLog');
            Datapixx('EnableDinDebounce');
            Datapixx('RegWrRd');
            S.dinLog = true;
        catch err
            fprintf(2, 'nw_ptb: WARNING - button log unavailable (%s); the buttons are read by polling.\n', err.message);
        end
        Datapixx('RegWrRd');
        S.lastDin = double(Datapixx('GetDinValues'));
    end
end

% ---- window ---------------------------------------------------------------
display = def.display;
S.oldSync = Screen('Preference', 'SkipSyncTests', 2 * double(~launch.fullScreen));
S.oldDebug = Screen('Preference', 'VisualDebugLevel', 1);
screenNumber = display.Screen;
if isempty(screenNumber)
    screenNumber = max(Screen('Screens'));
end
screenRect = Screen('Rect', screenNumber);
if launch.fullScreen
    windowRect = [];
else
    w = min(display.DebugWindowSize(1), screenRect(3) - 100);
    h = min(display.DebugWindowSize(2), screenRect(4) - 100);
    windowRect = CenterRectOnPointd([0 0 w h], screenRect(3) / 2, screenRect(4) / 2);
end
[win, rect] = Screen('OpenWindow', screenNumber, display.BackgroundColor, windowRect);
S.open = true;
Screen('BlendFunction', win, 'GL_SRC_ALPHA', 'GL_ONE_MINUS_SRC_ALPHA');
Screen('TextSize', win, display.TextSize);
try Screen('TextFont', win, 'Arial'); catch, end
Priority(MaxPriority(win));
if launch.fullScreen
    HideCursor(screenNumber);                   % a cursor on the top left pixel would raise trigger lines
    try SetMouse(round(screenRect(3) / 2), round(screenRect(4) / 2), screenNumber); catch, end
end
ifi = Screen('GetFlipInterval', win);
if abs(1 / ifi - display.RefreshRateHz) > 0.5
    message = sprintf('the display runs at %.2f Hz, not %g Hz (experiment.json, Display.RefreshRateHz)', ...
        1 / ifi, display.RefreshRateHz);
    if launch.official && launch.fullScreen
        Screen('CloseAll');
        error('nw_ptb:RefreshRate', 'An official run cannot start: %s.', message);
    end
    fprintf('nw_ptb: note - %s.\n', message);
end

hw = struct('win', win, 'rect', rect, 'center', [mean(rect([1 3])) mean(rect([2 4]))], ...
    'width', rect(3) - rect(1), 'height', rect(4) - rect(2), 'ifi', ifi, 'frameRate', 1 / ifi, ...
    'background', display.BackgroundColor, 'textColor', display.TextColor, ...
    'fullScreen', logical(launch.fullScreen), 'simulate', S.simulate, 'screenNumber', screenNumber);
hw.use = S.use;
S.hw = hw;

% trigger pixel (a visible square in a debugging window) and photodiode patch
S.trigRect = [0 0 1 1];
if ~launch.fullScreen
    S.trigRect = [0 0 40 40];
end
S.pdRect = [0 0 0 0];
if S.photodiode
    side = 100;
    if isfield(def.devices.photodiode, 'SizePx'), side = def.devices.photodiode.SizePx; end
    S.pdRect = [hw.width - side, 0, hw.width, side];          % top right corner
end

% ---- eye tracker: set-up and calibration, while Pixel Mode is still off ---
if S.use.eyelink
    S = localEyelinkOpen(S, def.devices.eyelink);
end

if ~isempty(fieldnames(S.triggers))
    % how long a pulse is meant to stay on, with the frame duration measured on this display
    nw_save('SetTriggerDuration', 'frames', S.pulseFrames, 'frameMs', ifi * 1000);
end
nw_save('Info', 'Display', struct('ScreenNumber', screenNumber, 'WindowRect', rect, ...
    'FullScreen', hw.fullScreen, 'MeasuredRefreshRateHz', 1 / ifi, 'FrameDurationS', ifi, ...
    'TriggerPixelRect', S.trigRect, 'PhotodiodeRect', S.pdRect, 'PulseFrames', S.pulseFrames));
on = fieldnames(S.use);
on = on(cellfun(@(n) S.use.(n), on));
fprintf('nw_ptb: window open, %.2f Hz. On for this run: %s.%s\n', 1 / ifi, strjoin(on', ', '), ...
    localIf(S.simulate, ' Responses are SIMULATED.', ''));
end

function S = localClose(S)
if S.eyelink
    try Eyelink('Message', 'RUN_END'); catch, end
    try Eyelink('StopRecording'); catch, end
    try
        Eyelink('CloseFile');
        target = nw_save('Path', 'edf');
        folder = fileparts(target);
        host = nw_save('EyeLinkHostName');
        received = Eyelink('ReceiveFile', host, folder, 1);
        if received > 0 && exist(fullfile(folder, host), 'file') == 2
            movefile(fullfile(folder, host), target);
            fprintf('nw_ptb: eye-tracking data saved to %s\n', target);
        else
            fprintf(2, 'nw_ptb: WARNING - %s was not received from the EyeLink host. Copy it from the host PC by hand.\n', host);
        end
    catch err
        fprintf(2, 'nw_ptb: WARNING - EyeLink file transfer failed: %s\n', err.message);
    end
    try Eyelink('Shutdown'); catch, end
    S.eyelink = false;
end
if S.datapixx
    try
        if S.dinLog, try Datapixx('StopDinLog'); catch, end, end
        Datapixx('DisablePixelMode');
        Datapixx('RegWr');
        Datapixx('Close');
    catch
    end
    S.datapixx = false;
    S.pixelMode = false;
end
if S.kbQueue
    try KbQueueStop(); KbQueueRelease(); catch, end
    S.kbQueue = false;
end
if S.listenChar
    try ListenChar(0); catch, end
    S.listenChar = false;
end
if S.open
    try Priority(0); catch, end
    try ShowCursor(); catch, end
    try Screen('CloseAll'); catch, end
    try
        if ~isempty(S.oldSync), Screen('Preference', 'SkipSyncTests', S.oldSync); end
        if ~isempty(S.oldDebug), Screen('Preference', 'VisualDebugLevel', S.oldDebug); end
    catch
    end
end
S = localEmpty();
end

% =========================================================================
% Flips
% =========================================================================
function t = localFlip(S, when, triggerRgb, patchOn, dontClear)
% Draw the trigger pixel and the photodiode patch over what the experiment
% drew, then flip. when = [] flips at the next frame; otherwise at that time.
Screen('FillRect', S.hw.win, triggerRgb, S.trigRect);
if S.photodiode
    Screen('FillRect', S.hw.win, 255 * double(patchOn) * [1 1 1], S.pdRect);
end
if isempty(when)
    t = Screen('Flip', S.hw.win, [], dontClear);
else
    t = Screen('Flip', S.hw.win, when - 0.5 * S.hw.ifi, dontClear);
end
end

function S = localShowText(S, text)
DrawFormattedText(S.hw.win, text, 'center', 'center', S.hw.textColor, 70, [], [], 1.4);
S = localKeyboard(S);
localFlip(S, [], [0 0 0], false, 0);
end

function S = localWaitFor(S, waitFor)
% 'operator': SPACE. 'participant': any response. A number: that many seconds.
% In a simulated run a key press is not needed: the page goes on after 1 s.
start = GetSecs();
if isnumeric(waitFor)
    until = start + waitFor;
    while GetSecs() < until
        S = localKeyboard(S);
        WaitSecs(0.005);
    end
    return
end
S.space = false;
S.pending(:) = [];
S = localFlushButtons(S);
while true
    S = localKeyboard(S);
    if S.simulate && GetSecs() - start > 1
        return
    end
    if strcmp(waitFor, 'operator')
        if S.space, return, end
    else
        S = localButtons(S);
        if ~isempty(S.pending) || S.space
            S.pending(:) = [];
            return
        end
    end
    WaitSecs(0.005);
end
end

% =========================================================================
% Responses
% =========================================================================
function [S, r] = localWaitResponse(S, varargin)
if isempty(varargin) || ~isnumeric(varargin{1})
    error('nw_ptb:Arguments', 'Use nw_ptb(''WaitResponse'', seconds, ...).');
end
start = GetSecs();
deadline = start + varargin{1};
o = localOptions(varargin(2:end), {'reference', 'trial_index', 'names', 'since'});
if isempty(o.reference), o.reference = start; end
accepted = {S.responses.name};
if ~isempty(o.names)
    if ischar(o.names), o.names = {o.names}; end
    unknown = setdiff(o.names, accepted);
    if ~isempty(unknown)
        error('nw_ptb:Responses', 'Response "%s" is not in experiment.json. Responses: %s.', unknown{1}, ...
            strjoin(accepted, ', '));
    end
    accepted = o.names;
end
if isempty(accepted)
    error('nw_ptb:Responses', 'experiment.json has no "Responses": nothing to wait for.');
end
r = struct('pressed', false, 'name', '', 'button', '', 'time', NaN, 'rt', NaN);

if isempty(o.since)
    S.pending(:) = [];                          % presses from before this call do not count
    S = localFlushButtons(S);
else
    S.pending = S.pending([S.pending.time] >= o.since);
end
if S.use.responsepixx
    S = localSyncClock(S);
end
simulated = [];
if S.simulate && rand() < 0.9                   % a simulated participant answers 9 times out of 10
    simulated = start + min(0.3 + 0.5 * rand(), 0.8 * varargin{1});
end

while true
    S = localKeyboard(S);
    S = localButtons(S);
    if ~isempty(simulated) && GetSecs() >= simulated
        pick = S.responses(strcmp({S.responses.name}, accepted{randi(numel(accepted))}));
        S.pending(end + 1) = struct('time', simulated, 'button', localIf(isempty(pick.button), pick.key, pick.button), ...
            'device', 'simulated');
        simulated = [];
    end
    while ~isempty(S.pending)
        press = S.pending(1);
        S.pending(1) = [];
        which = find(strcmp({S.responses.button}, press.button) | strcmp({S.responses.key}, press.button), 1);
        name = '';
        if ~isempty(which), name = S.responses(which).name; end
        isAnswer = ~isempty(name) && any(strcmp(name, accepted)) && press.time <= deadline;
        if isAnswer
            rt = press.time - o.reference;
        else
            rt = [];
        end
        nw_save('Press', press.time, press.button, 'trial_index', o.trial_index, 'response_time', rt, ...
            'device', press.device, 'response', name);
        if isAnswer
            r = struct('pressed', true, 'name', name, 'button', press.button, 'time', press.time, 'rt', rt);
            return
        end
    end
    if GetSecs() >= deadline
        return
    end
    WaitSecs(0.001);
end
end

function S = localKeyboard(S)
% Keys pressed since the last call. ESC stops the run; SPACE is remembered for
% the pages; the response keys count when the button box is off.
[pressed, first] = KbQueueCheck();
if ~pressed
    return
end
if first(S.keys.escape) > 0
    error('nw_ptb:Quit', 'The run was stopped with ESC.');
end
if first(S.keys.space) > 0
    S.space = true;
end
if ~S.use.responsepixx
    for k = 1:numel(S.responses)
        code = S.responses(k).keyCode;
        if ~isnan(code) && first(code) > 0
            S.pending(end + 1) = struct('time', first(code), 'button', S.responses(k).key, 'device', 'keyboard');
        end
    end
end
end

function S = localButtons(S)
% Presses of the button box since the last call, with their time on the
% GetSecs clock (the DataPixx time stamps minus the offset of the two clocks).
if ~S.use.responsepixx
    return
end
Datapixx('RegWrRd');
if S.dinLog
    status = Datapixx('GetDinStatus');
    if status.newLogFrames > 0
        [values, times] = Datapixx('ReadDinLog', status.newLogFrames);
    else
        values = [];
        times = [];
    end
else
    values = Datapixx('GetDinValues');
    times = Datapixx('GetTime');
end
colours = {'red', 'yellow', 'green', 'blue', 'white'};
for i = 1:numel(values)
    value = double(values(i));
    for bit = 0:9
        was = bitand(floor(S.lastDin / 2 ^ bit), 1) == 1;
        is = bitand(floor(value / 2 ^ bit), 1) == 1;
        if is && ~was
            box = localIf(bit < 5, 'right', 'left');
            S.pending(end + 1) = struct('time', times(i) - S.dpOffset, ...
                'button', sprintf('%s box/%s', box, colours{mod(bit, 5) + 1}), 'device', 'responsepixx');
        end
    end
    S.lastDin = value;
end
end

function S = localFlushButtons(S)
% Forget the button presses that are waiting in the DataPixx log.
if S.use.responsepixx
    S = localButtons(S);
    S.pending(:) = [];
end
KbQueueFlush();
S.space = false;
end

function S = localSyncClock(S)
% DataPixx clock minus GetSecs clock, from the tightest of 5 reads.
best = inf;
for i = 1:5
    t1 = GetSecs();
    Datapixx('RegWrRd');
    td = Datapixx('GetTime');
    t2 = GetSecs();
    if t2 - t1 < best
        best = t2 - t1;
        S.dpOffset = td - (t1 + t2) / 2;
    end
end
end

% =========================================================================
% Eye tracker (same steps as the lab's attention and MSWM experiments)
% =========================================================================
function S = localEyelinkOpen(S, settings)
dummy = isfield(settings, 'Dummy') && logical(settings.Dummy);
calibration = 'HV9';
if isfield(settings, 'CalibrationType') && ~strcmp(settings.CalibrationType, 'n/a')
    calibration = settings.CalibrationType;
end
win = S.hw.win;
el = EyelinkInitDefaults(win);
el.backgroundcolour = BlackIndex(win);
el.msgfontcolour = WhiteIndex(win);
el.imgtitlecolour = WhiteIndex(win);
el.targetbeep = 0;
el.calibrationtargetcolour = WhiteIndex(win);
el.calibrationtargetsize = 1;
el.calibrationtargetwidth = 0.5;
el.displayCalResults = 1;
el.eyeimgsize = 30;
EyelinkUpdateDefaults(el);
if ~EyelinkInit(double(dummy), 1)
    error('nw_ptb:EyeLink', ['EyeLink initialisation failed. Check the tracker and the network cable, ' ...
        'or untick the eye tracker in the start-up window.']);
end
S.eyelink = true;
tracker = 'n/a';
try
    [~, tracker] = Eyelink('GetTrackerVersion');
catch
end
Eyelink('command', 'screen_pixel_coords = %ld %ld %ld %ld', 0, 0, S.hw.width - 1, S.hw.height - 1);
Eyelink('message', 'DISPLAY_COORDS %ld %ld %ld %ld', 0, 0, S.hw.width - 1, S.hw.height - 1);
Eyelink('command', ['calibration_type = ' calibration]);
Eyelink('command', 'calibration_area_proportion = 0.5 0.5');
Eyelink('command', 'validation_area_proportion = 0.5 0.5');
Eyelink('command', 'file_event_filter = LEFT,RIGHT,FIXATION,SACCADE,BLINK,MESSAGE,BUTTON');
Eyelink('command', 'link_sample_data  = LEFT,RIGHT,GAZE,AREA');
Eyelink('command', 'link_event_data = GAZE,GAZERES,HREF,AREA,VELOCITY');
Eyelink('command', 'link_event_filter = LEFT,RIGHT,FIXATION,BLINK,SACCADE,BUTTON');
if ~dummy
    EyelinkDoTrackerSetup(el);                  % calibration and validation
    WaitSecs(0.1);
end
host = nw_save('EyeLinkHostName');
status = Eyelink('openfile', host);
if status ~= 0 && ~dummy
    error('nw_ptb:EyeLink', 'Could not open %s on the EyeLink host.', host);
end
Eyelink('Message', 'RUN_START');
Eyelink('StartRecording');
WaitSecs(0.1);
nw_save('SetDevice', 'eyelink', 'CalibrationType', calibration, 'Tracker', tracker, 'Dummy', dummy, ...
    'Messages', 'RUN_START, RUN_END, and TRIGGER <name> on the frame of every trigger pulse');
% the calibration changed the drawing settings of the window: put ours back
Screen('BlendFunction', win, 'GL_SRC_ALPHA', 'GL_ONE_MINUS_SRC_ALPHA');
Screen('FillRect', win, S.hw.background);
end

% =========================================================================
% Small helpers
% =========================================================================
function [o, rest] = localOptions(args, names)
% Take the named options out of {'name', value, ...}; the other pairs are returned.
o = struct();
for k = 1:numel(names)
    o.(names{k}) = [];
end
rest = {};
if mod(numel(args), 2) ~= 0
    if numel(args) == 1 && isnumeric(args{1}) && any(strcmp(names, 'when'))
        o.when = args{1};                       % nw_ptb('Flip', time)
        return
    end
    error('nw_ptb:Arguments', 'Options are given as name, value pairs; one value is missing.');
end
for k = 1:2:numel(args)
    if ischar(args{k}) && isfield(o, args{k})
        o.(args{k}) = args{k + 1};
    else
        rest = [rest, args(k:k + 1)]; %#ok<AGROW>
    end
end
if nargout < 2 && ~isempty(rest)
    error('nw_ptb:Arguments', 'Unknown option "%s".', rest{1});
end
end

function value = localIf(condition, a, b)
if condition
    value = a;
else
    value = b;
end
end
