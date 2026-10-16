function triggerMap = two_tones_trigger_map()
%TWO_TONES_TRIGGER_MAP DataPixx pixel-mode events for this task.
%
% Single-channel coding (top-left pixel RGB -> KIT channel), same values as
% experiments/psychtoolbox/general/trigger_template.m.  Each sound is
% scheduled with PsychPortAudio to START ON THE VIDEO FRAME that carries
% its onset trigger, so the trigger marks the sound onset.

triggerMap = struct();
triggerMap.mode = 'single_channel';
triggerMap.conditions = {'tone_low'; 'tone_high'};
triggerMap.channels = [224; 225];
triggerMap.rgb = [
     4   0   0    % channel 224
    16   0   0    % channel 225
];
triggerMap.descriptions = {
    'Low pure tone onset (lowFreqHz).'
    'High pure tone onset (highFreqHz).'};

% Tone offset: end of the sound (both tones; the events table names the
% tone).  The trigger is on the frame nearest the end of the sound; the
% residual is logged as trigger_delay.
triggerMap.offset = struct('trial_type', 'tone_offset', ...
    'channel', 226, 'rgb', [64 0 0]);
triggerMap.runStart = struct('trial_type', 'run_start', ...
    'channel', 228, 'rgb', [0 4 0]);
triggerMap.runEnd = struct('trial_type', 'run_end', ...
    'channel', 229, 'rgb', [0 16 0]);
% Black clears every line.  The background is GREY, so the trigger pixel
% is drawn explicitly black on every frame while pixel mode is enabled.
triggerMap.offRgb = [0 0 0];
end
