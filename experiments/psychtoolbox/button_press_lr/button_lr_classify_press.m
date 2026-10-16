function [trial, responseType, correct, rt] = button_lr_classify_press( ...
        pressTime, hand, cueTimes, cueHands, windowSeconds, responded)
%BUTTON_LR_CLASSIFY_PRESS Assign one press to a trial.
%
% CUETIMES are cue onset times on the SAME clock as PRESSTIME (NaN for
% cues not shown yet); CUEHANDS the cued hands; RESPONDED marks trials that
% already have a response.  The press belongs to the latest cue with
% onset <= pressTime:
%   'first'    first press within the response window -> the trial's response
%   'extra'    a further press within the same window
%   'outside'  no cue yet, or after the window closed (trial = 0)
% CORRECT is 1/0 for 'first' and 'extra' (hand matches the cue), NaN for
% 'outside'.  RT is pressTime - cue onset (NaN for 'outside').

trial = 0;
responseType = 'outside';
correct = NaN;
rt = NaN;
shown = find(isfinite(cueTimes(:)) & cueTimes(:) <= pressTime);
if isempty(shown)
    return
end
k = shown(end);
if pressTime - cueTimes(k) > windowSeconds
    return
end
trial = k;
rt = pressTime - cueTimes(k);
correct = double(strcmp(hand, cueHands{k}));
if responded(k)
    responseType = 'extra';
else
    responseType = 'first';
end
end
