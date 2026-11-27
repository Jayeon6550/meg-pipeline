function dial_dot_demo(stepsPerTurn, screenNum)
% DIAL_DOT_DEMO  Visualise the Current Designs dial: a dot moves on a circle.
%
% The FIU-905 reports the dial as keyboard taps: 't' = one step clockwise,
% 'b' = one step counter-clockwise (1 degree per step as specified). The
% dot's angle is simply (t taps - b taps) * 360 / stepsPerTurn, measured
% clockwise from 12 o'clock. Rest chatter (alternating t b t b ...) cancels
% out in that difference, so the dot stays put.
%
% Usage:  dial_dot_demo            % 360 steps per turn, on the last screen
%         dial_dot_demo(400)       % if the probe measured 400 steps/turn
%         dial_dot_demo(360, 1)    % on screen 1
%
% Keys (operator keyboard):  SPACE = reset dot to 12 o'clock,  ESC = quit.
%
% Before running: the 905 must have had its gain set with the dial turning
% (attach the dial, then plug in the 905's USB while turning the dial).

if nargin < 1 || isempty(stepsPerTurn), stepsPerTurn = 360; end
if nargin < 2 || isempty(screenNum),    screenNum = max(Screen('Screens')); end

KbName('UnifyKeyNames');
keyT = KbName('t'); keyB = KbName('b');
keyEsc = KbName('ESCAPE'); keySpace = KbName('space');

% Demo only: do not stall on the display timing tests of this PC.
oldSync = Screen('Preference', 'SkipSyncTests', 1);
PsychDefaultSetup(2);

win = []; %#ok<NASGU>
cleanup = onCleanup(@() cleanupAll(oldSync)); %#ok<NASGU>

[win, rect] = PsychImaging('OpenWindow', screenNum, 0.5);
Screen('BlendFunction', win, 'GL_SRC_ALPHA', 'GL_ONE_MINUS_SRC_ALPHA');
[cx, cy] = RectCenter(rect);
R    = 0.35 * min(rect(3:4));   % circle radius (px)
dotD = 0.05 * min(rect(3:4));   % dot diameter (px)
Screen('TextSize', win, 28);
HideCursor(win);

white = [1 1 1]; black = [0 0 0]; dotCol = [1 0.85 0.2];

KbQueueCreate();
KbQueueStart();
KbQueueFlush([], 3);
ListenChar(-1);   % keep the dial's taps out of the MATLAB console

steps = 0; nT = 0; nB = 0;
taps = zeros(2, 0);     % [time; +1 or -1] of the taps in the last second

% tick marks every 30 degrees
tick = zeros(2, 24);
for k = 0:11
    a = deg2rad(30 * k);
    tick(:, 2*k+1) = [cx + R * sin(a);        cy - R * cos(a)];
    tick(:, 2*k+2) = [cx + 0.93 * R * sin(a); cy - 0.93 * R * cos(a)];
end

while true
    % ---- decode dial taps -------------------------------------------
    while KbEventAvail() > 0
        e = KbEventGet();
        if ~e.Pressed, continue; end
        switch e.Keycode
            case keyT,     steps = steps + 1; nT = nT + 1; taps(:, end+1) = [e.Time; +1]; %#ok<AGROW>
            case keyB,     steps = steps - 1; nB = nB + 1; taps(:, end+1) = [e.Time; -1]; %#ok<AGROW>
            case keySpace, steps = 0; nT = 0; nB = 0;
            case keyEsc,   return;
        end
    end
    tNow = GetSecs;
    taps(:, taps(1, :) < tNow - 1) = [];
    rate    = size(taps, 2);          % taps in the last second
    netRate = sum(taps(2, :));        % net steps in the last second

    % ---- geometry: angle clockwise from 12 o'clock -------------------
    ang = 360 * steps / stepsPerTurn;
    a   = deg2rad(ang);
    x   = cx + R * sin(a);
    y   = cy - R * cos(a);
    turns = floor(steps / stepsPerTurn);

    % ---- draw ---------------------------------------------------------
    Screen('FrameOval', win, white, CenterRectOnPoint([0 0 2*R 2*R], cx, cy), 3);
    Screen('DrawLines', win, tick, 2, white);
    Screen('DrawLine', win, white * 0.7, cx, cy, x, y, 2);
    Screen('DrawDots', win, [x; y], dotD, dotCol, [], 2);
    Screen('DrawDots', win, [cx; cy], 8, white, [], 2);

    if rate > 30 && abs(netRate) < rate / 4
        chat = '  (rest chatter: taps cancel out)';
    else
        chat = '';
    end
    txt = sprintf('%6.1f deg      steps %+d  (t %d, b %d)      turns %+d      %d taps/s%s', ...
        mod(ang, 360), steps, nT, nB, turns, rate, chat);
    DrawFormattedText(win, txt, 'center', rect(4) * 0.08, white);
    DrawFormattedText(win, 'Turn the dial.   t = clockwise, b = counter-clockwise.   SPACE = reset   ESC = quit', ...
        'center', rect(4) * 0.93, black);

    Screen('Flip', win);
end
end

function cleanupAll(oldSync)
try ListenChar(0);    catch, end
try KbQueueRelease(); catch, end
try ShowCursor;       catch, end
try sca;              catch, end
try Screen('Preference', 'SkipSyncTests', oldSync); catch, end
end
