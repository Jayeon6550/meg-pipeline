function triggerMap = worden_trigger_map()
%WORDEN_TRIGGER_MAP DataPixx pixel-mode events of the Worden task.
%
% Single-channel coding (one KIT channel per event type), same RGB values
% as general/trigger_template.m.  Everything else about an event (block
% type, target, stimulus identity, outcome) is in the events.tsv row that
% fill_events_onsets.py aligns with the pulse.

triggerMap = struct();
triggerMap.mode = 'single_channel';
triggerMap.trial_type = {
    'cue_left'
    'cue_right'
    'stimulus_left'
    'stimulus_right'
    'block_start'
    'block_end'
    'response'};
triggerMap.channels = (224:230)';
triggerMap.rgb = [
     4   0   0    % 224
    16   0   0    % 225
    64   0   0    % 226
     0   1   0    % 227
     0   4   0    % 228
     0  16   0    % 229
     0  64   0];  % 230
triggerMap.xdat = (1:7)';       % EyeLink 'xDAT' message on the same frame
triggerMap.descriptions = {
    'First frame of the arrow cue pointing left.'
    'First frame of the arrow cue pointing right.'
    'First frame of the stimulus at the left location marker.'
    'First frame of the stimulus at the right location marker.'
    'First frame of the fixation and location-marker display of a block.'
    'End of a block, after the response window of its last trial.'
    'Right-hand button press, on the first free frame after the press (see trigger_delay).'};
triggerMap.offRgb = [0 0 0];
end
