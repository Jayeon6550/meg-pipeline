function results = dial_example_rating(nTrials, screenNum)
% DIAL_EXAMPLE_RATING  Minimal rating task driven by the Current Designs dial.
%
% Each trial shows a horizontal scale from 0 to 100 with a marker. Turning the
% dial clockwise moves the marker right, counter-clockwise moves it left. The
% trial ends when the marker has not moved for 'holdSec' seconds, or at
% 'maxSec'. The rating, the reaction time and the dial steps are returned.
%
%   results = dial_example_rating()          % 3 trials, last screen
%   results = dial_example_rating(5, 1)      % 5 trials on screen 1
%
% Operator keys: ESCAPE aborts. Everything you need to reuse is marked
% "COPY" below: the dial calls and the step-to-rating conversion.
%
% Replace the "no movement for holdSec" rule by a button-box press if your
% task has a confirm button (see getButtonColor in experiments/psychtoolbox/general).

if nargin < 1 || isempty(nTrials),   nTrials = 3; end
if nargin < 2 || isempty(screenNum), screenNum = max(Screen('Screens')); end

% ---- settings you will want to change ----------------------------------
unitsPerStep = 0.5;     % rating units per dial step (1 step = 1 degree): 200 steps = full scale
holdSec      = 2.0;     % trial ends after this long without dial movement
maxSec       = 15;      % hard limit per trial
startRating  = 50;      % marker position at trial start
questions = {'How pleasant was the image?', 'How loud was the sound?', 'How confident are you?'};

% ---- window ---------------------------------------------------------------
oldSync = Screen('Preference', 'SkipSyncTests', 1);   % demo only
PsychDefaultSetup(2);
KbName('UnifyKeyNames');
keyEsc = KbName('ESCAPE');

dial = [];
cleanup = onCleanup(@() cleanupAll(oldSync)); %#ok<NASGU>

[win, rect] = PsychImaging('OpenWindow', screenNum, 0.5);
[cx, cy] = RectCenter(rect);
Screen('TextSize', win, 32);
HideCursor(win);

scaleW = 0.6 * rect(3);                 % scale width in px
x0 = cx - scaleW / 2; x1 = cx + scaleW / 2;

% ---- COPY: open the dial once -------------------------------------------
dial = dial_open();                     % 360 steps per turn

results = struct('trial', {}, 'rating', {}, 'rt', {}, 'steps', {}, 'aborted', {});

for trial = 1:nTrials
    question = questions{mod(trial - 1, numel(questions)) + 1};

    % ---- COPY: zero the dial at the start of the trial ----------------
    dial = dial_reset(dial);
    rating  = startRating;
    tStart  = Screen('Flip', win);
    tMoved  = NaN;                      % time of the first dial movement
    tLast   = tStart;                   % time of the last dial movement
    aborted = false;

    while true
        % ---- COPY: read the dial, convert steps to a rating ----------
        dial = dial_poll(dial);
        if dial.delta ~= 0
            rating = min(100, max(0, rating + unitsPerStep * dial.delta));
            tLast  = GetSecs;
            if isnan(tMoved), tMoved = tLast; end
        end
        if any(dial.otherKeys == keyEsc), aborted = true; break; end

        % ---- end-of-trial rules ------------------------------------
        tNow = GetSecs;
        if ~isnan(tMoved) && tNow - tLast > holdSec, break; end
        if tNow - tStart > maxSec, break; end

        % ---- draw the scale ----------------------------------------
        DrawFormattedText(win, question, 'center', cy - 150, [1 1 1]);
        Screen('DrawLine', win, [1 1 1], x0, cy, x1, cy, 4);
        for v = 0:25:100
            xv = x0 + scaleW * v / 100;
            Screen('DrawLine', win, [1 1 1], xv, cy - 15, xv, cy + 15, 2);
            DrawFormattedText(win, sprintf('%d', v), xv - 20, cy + 50, [1 1 1]);
        end
        xm = x0 + scaleW * rating / 100;
        Screen('FillOval', win, [1 0.85 0.2], CenterRectOnPoint([0 0 30 30], xm, cy));
        DrawFormattedText(win, sprintf('%.0f', rating), 'center', cy - 70, [1 0.85 0.2]);
        Screen('Flip', win);
    end

    results(end+1) = struct('trial', trial, 'rating', rating, 'rt', tMoved - tStart, ...
                            'steps', dial.steps, 'aborted', aborted); %#ok<AGROW>
    fprintf('Trial %d: rating %.0f, first movement after %.2f s, %+d dial steps\n', ...
        trial, rating, tMoved - tStart, dial.steps);
    if aborted, break; end

    DrawFormattedText(win, sprintf('Recorded: %.0f', rating), 'center', 'center', [1 1 1]);
    Screen('Flip', win);
    WaitSecs(1);
end

% ---- COPY: close the dial at the end (cleanupAll also does it) -----------
dial_close(dial);
end

function cleanupAll(oldSync)
try dial_close(); catch, end
try ShowCursor;   catch, end
try sca;          catch, end
try Screen('Preference', 'SkipSyncTests', oldSync); catch, end
end
