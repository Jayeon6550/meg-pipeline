function dial = dial_open(stepsPerTurn)
% DIAL_OPEN  Start reading the Current Designs dial (HHSC-1x1-DIAL via FIU-905).
%
%   dial = dial_open()        % 360 steps per turn (1 degree per step)
%   dial = dial_open(400)     % if dial_dot_demo showed another number of steps per turn
%
% The FIU-905 interface shows up as a USB keyboard and types one key per step:
%   't' = one step clockwise        'b' = one step counter-clockwise
% dial_open starts a Psychtoolbox keyboard queue that collects these keys in
% the background, so no step is lost while your experiment draws a frame.
%
% Typical use in an experiment:
%
%   dial = dial_open();                 % once, after opening the PTB window
%   while ~done
%       dial = dial_poll(dial);         % once per frame
%       x = dial.angle;                 % 0..360 degrees, clockwise from start
%       ...draw something at x...
%       Screen('Flip', win);
%   end
%   dial_close(dial);                   % once, at the end
%
% Notes
%   * Call dial_open AFTER your own KbQueueCreate/KbQueueRelease calls, if any:
%     there is only one keyboard queue per keyboard, and dial_open takes the
%     default one. Other keys pressed meanwhile are returned by dial_poll in
%     dial.otherKeys, so you can still detect e.g. ESCAPE through the dial.
%   * The operator keyboard's 't' and 'b' keys also count as dial steps.
%   * The 905 sets its optical gain when its USB cable is plugged in: attach
%     the dial first, then plug the USB in WHILE SOMEONE TURNS THE DIAL.
%     See the lab documentation page "Current Designs dial".

if nargin < 1 || isempty(stepsPerTurn), stepsPerTurn = 360; end

KbName('UnifyKeyNames');

dial.stepsPerTurn = stepsPerTurn;
dial.keyT  = KbName('t');       % clockwise step
dial.keyB  = KbName('b');       % counter-clockwise step
dial.steps = 0;                 % net steps since dial_open / dial_reset (+ = clockwise)
dial.delta = 0;                 % steps since the previous dial_poll
dial.angle = 0;                 % dial.steps in degrees, wrapped to 0..360
dial.nT    = 0;                 % total clockwise taps
dial.nB    = 0;                 % total counter-clockwise taps
dial.lastTapTime = NaN;         % GetSecs time of the last step
dial.otherKeys   = [];          % keycodes of non-dial keys pressed since last poll
dial.isOpen = true;

KbQueueCreate();                % default keyboard = all keyboards on Windows
KbQueueStart();
KbQueueFlush([], 3);            % discard anything already waiting
try
    ListenChar(-1);             % keep the dial's taps out of the MATLAB console
catch
end
end
