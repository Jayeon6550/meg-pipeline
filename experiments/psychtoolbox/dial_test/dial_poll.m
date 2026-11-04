function dial = dial_poll(dial)
% DIAL_POLL  Read the new dial steps since the last call. Call once per frame.
%
%   dial = dial_poll(dial);
%
% Updates these fields of the struct returned by dial_open:
%   dial.delta        steps since the previous dial_poll (+ clockwise, - counter-clockwise)
%   dial.steps        net steps since dial_open / dial_reset
%   dial.angle        dial.steps converted to degrees, wrapped to 0..360
%   dial.lastTapTime  GetSecs time of the most recent step (NaN if none yet)
%   dial.otherKeys    keycodes of any other keys pressed since the last poll,
%                     e.g. any(dial.otherKeys == KbName('ESCAPE'))
%
% Rest chatter: when the dial sits exactly on an encoder edge the 905 can send
% alternating t b t b ... taps at over 100 per second. They cancel out in
% dial.steps, so the position does not drift; only dial.delta may jitter by +-1.

dial.delta = 0;
dial.otherKeys = [];

while KbEventAvail() > 0
    ev = KbEventGet();
    if ~ev.Pressed, continue; end           % the 905 taps keys: only count presses
    if ev.Keycode == dial.keyT
        dial.delta = dial.delta + 1;
        dial.nT = dial.nT + 1;
        dial.lastTapTime = ev.Time;
    elseif ev.Keycode == dial.keyB
        dial.delta = dial.delta - 1;
        dial.nB = dial.nB + 1;
        dial.lastTapTime = ev.Time;
    else
        dial.otherKeys(end+1) = ev.Keycode; %#ok<AGROW>
    end
end

dial.steps = dial.steps + dial.delta;
dial.angle = mod(360 * dial.steps / dial.stepsPerTurn, 360);
end
