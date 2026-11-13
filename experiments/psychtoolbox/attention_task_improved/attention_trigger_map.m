function triggerMap = attention_trigger_map()
%ATTENTION_TRIGGER_MAP DataPixx pixel-mode events of the attention task.
%
% KIT trigger channels 224-231 are raised by the RGB value of the top-left
% video pixel while DataPixx pixel mode is enabled (single-channel coding,
% as in general/trigger_template.m).  Channels 224-227 are the four trial
% types of the original task, unchanged.  228-230 are new and mark the
% block structure.  This function is the single source of truth for the
% run, the event files and the self-test.

triggerMap = struct();
triggerMap.mode = 'single_channel';
triggerMap.trial_type = {
    'attend_left_target_right'
    'attend_left_target_left'
    'attend_right_target_right'
    'attend_right_target_left'
    'cue_attend_left'
    'cue_attend_right'
    'block_end'};
triggerMap.channels = (224:230)';
triggerMap.rgb = [
     4   0   0    % 224
    16   0   0    % 225
    64   0   0    % 226
     0   1   0    % 227
     0   4   0    % 228
     0  16   0    % 229
     0  64   0];  % 230
% EyeLink 'xDAT' message sent on the same frame (MSWM convention).
triggerMap.xdat = (1:7)';
triggerMap.descriptions = {
    'Target onset on the right while attending left.'
    'Target onset on the left while attending left.'
    'Target onset on the right while attending right.'
    'Target onset on the left while attending right.'
    'Onset of the left-pointing arrow cue (start of an attend-left block).'
    'Onset of the right-pointing arrow cue (start of an attend-right block).'
    'First frame of the text screen that ends a block.'};
% Black clears every DataPixx output line.  The window is GREY, so the
% trigger rectangle is drawn black on every frame of the experiment.
triggerMap.offRgb = [0 0 0];
end
