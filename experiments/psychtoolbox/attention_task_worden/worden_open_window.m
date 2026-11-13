function D = worden_open_window(cfg)
%WORDEN_OPEN_WINDOW Open the black stimulus window; return display info.
%
% D.window, D.windowRect, D.ifi, D.screenNumber, D.screenWidthPx, and the
% previous Screen preferences in D.oldSync / D.oldDebug, for the caller to
% restore after Screen('CloseAll').

opts = cfg.opts;
D = struct();
D.oldSync = Screen('Preference', 'SkipSyncTests', 2 * double(opts.skipSyncTests));
D.oldDebug = Screen('Preference', 'VisualDebugLevel', 1);
screenNumber = opts.screenNumber;
if isempty(screenNumber)
    screenNumber = max(Screen('Screens'));
end
sr = Screen('Rect', screenNumber);
if opts.fullScreen
    winRect = [];
else
    w = min(cfg.windowSizePx(1), sr(3) - 100);
    h = min(cfg.windowSizePx(2), sr(4) - 100);
    winRect = CenterRectOnPointd([0 0 w h], sr(3) / 2, sr(4) / 2);
end
[D.window, D.windowRect] = Screen('OpenWindow', screenNumber, ...
    cfg.stimulus.backgroundRgb, winRect);
Screen('BlendFunction', D.window, 'GL_SRC_ALPHA', 'GL_ONE_MINUS_SRC_ALPHA');
Screen('TextSize', D.window, cfg.stimulus.textSize);
try Screen('TextFont', D.window, 'Arial'); catch, end
Priority(MaxPriority(D.window));
if opts.fullScreen
    % A cursor on the top-left pixel would raise trigger lines.
    HideCursor(screenNumber);
    try SetMouse(round(sr(3) / 2), round(sr(4) / 2), screenNumber); catch, end
end
D.screenNumber = screenNumber;
D.screenWidthPx = sr(3) - sr(1);
D.ifi = Screen('GetFlipInterval', D.window);
D.fullScreen = opts.fullScreen;
end
