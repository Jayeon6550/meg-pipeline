function triggerMap = button_lr_trigger_map()
%BUTTON_LR_TRIGGER_MAP DataPixx pixel-mode events for this task.
%
% Single-channel coding, same RGB values as general/trigger_template.m.
% Cue triggers are on the first frame of the arrow.  Each button press gets
% its own trigger on the first free frame after the press is read from the
% DataPixx DIN log (a frame that is not adjacent to another trigger frame);
% the press-to-trigger delay is logged as trigger_delay.

triggerMap = struct();
triggerMap.mode = 'single_channel';
triggerMap.conditions = {'cue_left'; 'cue_right'};
triggerMap.hands = {'left'; 'right'};
triggerMap.channels = [224; 225];
triggerMap.rgb = [4 0 0; 16 0 0];
triggerMap.descriptions = {
    'Left-pointing arrow: press with the LEFT hand.'
    'Right-pointing arrow: press with the RIGHT hand.'};
triggerMap.press = struct( ...
    'trial_type', {{'press_left'; 'press_right'}}, ...
    'hand', {{'left'; 'right'}}, ...
    'channel', [226; 227], ...
    'rgb', [64 0 0; 0 1 0]);
triggerMap.runStart = struct('trial_type', 'run_start', 'channel', 228, ...
    'rgb', [0 4 0]);
triggerMap.runEnd = struct('trial_type', 'run_end', 'channel', 229, ...
    'rgb', [0 16 0]);
% Black clears every line; the background is GREY, so the trigger pixel is
% drawn explicitly black on every frame while pixel mode is enabled.
triggerMap.offRgb = [0 0 0];
end
