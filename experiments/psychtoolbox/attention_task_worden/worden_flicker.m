function greenValue = worden_flicker(subject, session, opts)
%WORDEN_FLICKER Red/green isoluminance by heterochromatic flicker photometry.
%
%   greenValue = worden_flicker('01', '01', opts)
%
% The paper made the red and green of the cue "approximately isoluminant by
% flicker photometry" for each participant.  A disc at fixation alternates
% between the cue red and a green of adjustable intensity (15 cycles per
% second).  The participant changes the green until the flicker is weakest;
% that green is saved for the participant and used by main.
%
% Participant: RIGHT response box = brighter green, LEFT box = darker
% (with DataPixx).  Operator keyboard: UP / DOWN = +-5, RIGHT / LEFT = +-1,
% SPACE = accept and save, ESC = cancel.
%
% SAFETY: this is a small (2 deg) red/green flicker at 15 Hz.  Do not run
% it with a participant who has, or may have, photosensitive epilepsy; use
% the default green instead.

if nargin < 3
    opts = struct();
end
opts.autopilot = false;
cfg = worden_config(opts);
projectRoot = fileparts(mfilename('fullpath'));
previous = worden_calibration('load', projectRoot, subject, session);
green = cfg.stimulus.defaultGreenValue;
if ~isempty(previous.greenValue)
    green = previous.greenValue;
end
greenValue = [];
D = struct('oldSync', [], 'oldDebug', []);
dpOpen = false;
try
    AssertOpenGL;
    PsychDefaultSetup(1);
    keyNames = {'UpArrow', 'DownArrow', 'LeftArrow', 'RightArrow', 'space', 'ESCAPE'};
    codes = cellfun(@KbName, keyNames);
    keyList = zeros(1, 256);
    keyList(codes) = 1;
    KbQueueCreate([], keyList);
    KbQueueStart();
    ListenChar(-1);
    lastDin = 0;
    if cfg.opts.useDataPixx
        Datapixx('Open');
        dpOpen = true;
        Datapixx('SetPropixxDlpSequenceProgram', 0);
        Datapixx('DisablePixelMode');
        Datapixx('RegWrRd');
        lastDin = Datapixx('GetDinValues');
    end
    D = worden_open_window(cfg);
    G = worden_geometry(cfg, D.windowRect, D.screenWidthPx, green);
    radius = cfg.viewingDistanceCm * tand(cfg.flicker.discDiameterDeg / 2) * G.pxPerCm;
    disc = [G.cx - radius, G.cy - radius, G.cx + radius, G.cy + radius];
    halfFrames = max(1, round(1 / (2 * cfg.flicker.rateHz) / D.ifi));
    text = ['Look at the flickering disc.\n' ...
        'RIGHT button: brighter green.   LEFT button: darker green.\n' ...
        'Stop when the flicker is weakest and tell the experimenter.'];
    frame = 0;
    done = false;
    accepted = false;
    while ~done
        frame = frame + 1;
        if mod(floor((frame - 1) / halfFrames), 2) == 0
            rgb = cfg.stimulus.redRgb;
        else
            rgb = [0 green 0];
        end
        Screen('FillOval', D.window, rgb, disc);
        DrawFormattedText(D.window, text, 'center', G.cy + 4 * radius, ...
            [150 150 150], [], [], [], 1.4);
        Screen('Flip', D.window);
        step = 0;
        [pressed, first] = KbQueueCheck();
        if pressed
            if first(codes(6)) > 0, done = true; end
            if first(codes(5)) > 0, done = true; accepted = true; end
            step = step + cfg.flicker.coarseStep * ((first(codes(1)) > 0) - (first(codes(2)) > 0)) ...
                + cfg.flicker.fineStep * ((first(codes(4)) > 0) - (first(codes(3)) > 0));
        end
        if dpOpen && mod(frame, 2) == 0
            Datapixx('RegWrRd');
            din = Datapixx('GetDinValues');
            rising = bitand(din, bitcmp(lastDin, 'uint32'));
            if ~cfg.response.buttonActiveHigh
                rising = bitand(lastDin, bitcmp(din, 'uint32'));
            end
            lastDin = din;
            step = step + cfg.flicker.fineStep * 2 * ((bitand(rising, 31) > 0) - (bitand(rising, 992) > 0));
        end
        if step ~= 0
            green = min(255, max(0, green + step));
            fprintf('green = %d\n', green);
        end
    end
    if accepted
        greenValue = green;
        details = struct('Method', 'heterochromatic flicker photometry', ...
            'RedRgb', cfg.stimulus.redRgb, 'FlickerRateHz', 1 / (2 * halfFrames * D.ifi), ...
            'DiscDiameterDeg', cfg.flicker.discDiameterDeg, 'RefreshRateHz', 1 / D.ifi, ...
            'FullScreen', cfg.opts.fullScreen, 'DataPixx', cfg.opts.useDataPixx);
        file = worden_calibration('save', projectRoot, subject, session, green, details);
        fprintf('Flicker calibration saved: green = %d (%s)\n', green, file);
    else
        fprintf('Flicker calibration cancelled; nothing saved.\n');
    end
catch err
    cleanup();
    rethrow(err);
end
cleanup();

    function cleanup()
        try if dpOpen, Datapixx('Close'); dpOpen = false; end, catch, end
        try KbQueueStop(); KbQueueRelease(); catch, end
        try ListenChar(0); catch, end
        try Priority(0); catch, end
        try ShowCursor(); catch, end
        try Screen('CloseAll'); catch, end
        try
            if ~isempty(D.oldSync), Screen('Preference', 'SkipSyncTests', D.oldSync); end
            if ~isempty(D.oldDebug), Screen('Preference', 'VisualDebugLevel', D.oldDebug); end
        catch
        end
    end
end
