function dial = dial_reset(dial)
% DIAL_RESET  Set the current dial position as zero (angle 0, steps 0).
%
%   dial = dial_reset(dial);
%
% Use it at the start of every trial, so dial.angle / dial.steps measure the
% rotation made during that trial. Pending taps are discarded.

KbQueueFlush([], 3);
dial.steps = 0;
dial.delta = 0;
dial.angle = 0;
dial.otherKeys = [];
end
