function triggerMap = meg_trigger_map()
%MEG_TRIGGER_MAP Define the Arabic localizer's DataPixx pixel-mode events.
%
% The KIT system exposes trigger channels 224--231.  In single-channel
% mode, one RGB value in the top-left video pixel raises one channel.  Keep
% this function as the single source of truth for both the experiment and
% the self-test; if the acquisition mapping changes, edit it here and update
% the matching table in the documentation.

conditions = ["arabic_word"; "arabic_nonword"; "face"; "house"];
channels = [224; 225; 226; 227];
rgb = [
     4   0   0  % channel 224
    16   0   0  % channel 225
    64   0   0  % channel 226
     0   1   0  % channel 227
];

triggerMap.conditions = table(conditions, channels, rgb(:, 1), rgb(:, 2), ...
    rgb(:, 3), 'VariableNames', ...
    {'condition', 'channel', 'rgb_r', 'rgb_g', 'rgb_b'});

% Channel 228 marks the beginning of the two-second pre-run baseline.
triggerMap.runStart = struct('trial_type', 'run_start', ...
    'channel', 228, 'rgb', [0 4 0]);

% Black in the trigger rectangle clears every DataPixx output line.
triggerMap.offRgb = [0 0 0];
triggerMap.mode = 'single_channel';
end
