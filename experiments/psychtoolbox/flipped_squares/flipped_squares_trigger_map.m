function triggerMap = flipped_squares_trigger_map()
%FLIPPED_SQUARES_TRIGGER_MAP DataPixx pixel-mode events for this task.
%
% KIT trigger channels 224-231 are raised by the RGB value of the top-left
% video pixel when DataPixx pixel mode is enabled (single-channel coding,
% same values as experiments/psychtoolbox/general/trigger_template.m and
% the arabic_localizer).  This function is the single source of truth for
% the run, the event files, and the self-test.
%
% Pattern A: the top-left check of the square is LIGHT.
% Pattern B: the same checkerboard with polarity flipped (top-left DARK).

triggerMap = struct();
triggerMap.mode = 'single_channel';
triggerMap.conditions = {'pattern_a'; 'pattern_b'};
triggerMap.channels = [224; 225];
triggerMap.rgb = [
     4   0   0    % channel 224
    16   0   0    % channel 225
];
triggerMap.descriptions = {
    'Checkerboard square, top-left check light (polarity A).'
    'Same checkerboard with polarity flipped, top-left check dark (polarity B).'};

% Pattern offset: first frame on which the pattern's contrast starts to
% fall (first offset-ramp frame; the first grey frame when the ramp is 0).
% One channel for both patterns; the events table names the pattern.
triggerMap.offset = struct('trial_type', 'pattern_offset', ...
    'channel', 226, 'rgb', [64 0 0]);

% Channel 228 marks the first frame of the pre-run grey baseline.
triggerMap.runStart = struct('trial_type', 'run_start', ...
    'channel', 228, 'rgb', [0 4 0]);

% Channel 229 marks the end of the final ISI of a COMPLETED run.  A
% recording without it was aborted or crashed.
triggerMap.runEnd = struct('trial_type', 'run_end', ...
    'channel', 229, 'rgb', [0 16 0]);

% Black in the trigger rectangle clears every DataPixx output line.  The
% background of this task is GREY, so the trigger rectangle must be drawn
% explicitly black on every frame while pixel mode is enabled.
triggerMap.offRgb = [0 0 0];
end
