function dial_close(dial)
% DIAL_CLOSE  Stop reading the dial and release the keyboard queue.
%
%   dial_close(dial);
%
% Always call it at the end of the experiment (also in your catch block), so
% the keyboard queue and the MATLAB console are restored.

try KbQueueRelease(); catch, end
try ListenChar(0);    catch, end
if nargin > 0 && isstruct(dial)
    dial.isOpen = false; %#ok<NASGU>
end
end
