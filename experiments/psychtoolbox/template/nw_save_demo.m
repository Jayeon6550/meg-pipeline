function nw_save_demo(mode, devices, subject, nTrials)
%NW_SAVE_DEMO A pretend experiment that saves its files the lab's way.
%
% Nothing is shown on a screen and no hardware is needed: the "flips" are
% computed from a 120 Hz frame counter, so this runs on any computer. Replace
% the lines marked PTB with the real calls to turn it into an experiment.
%
%   nw_save_demo                                 cue / target / response, button box
%   nw_save_demo('single_channel', {'responsepixx', 'photodiode', 'eyelink', ...
%       'audio', 'microphone', 'dial'})
%   nw_save_demo('binary_coded')
%   nw_save_demo('none', {})                     a run without triggers (rest)
%
% The output goes to data_test/nw-save-demo/ next to this file. Check it with
%   python ../../psychopy/template/nw_save.py check data_test/nw-save-demo

if nargin < 1 || isempty(mode), mode = 'single_channel'; end
if nargin < 2, devices = {'responsepixx'}; end
if nargin < 3 || isempty(subject), subject = 'demo'; end
if nargin < 4 || isempty(nTrials), nTrials = 8; end
here = fileparts(mfilename('fullpath'));
frame = 1 / 120;                                  % PROPixx at 120 Hz
has = @(name) any(strcmp(devices, name));
withTriggers = ~strcmp(mode, 'none');

% 1. Which pulse means what. single_channel: one KIT line per event;
%    binary_coded: one code (1-255) per event.
triggers = struct();
constraints = {};
pulse = [];
if withTriggers
    key = 'line';
    first = 224;
    if strcmp(mode, 'binary_coded'), key = 'code'; first = 1; end
    targetModality = 'visual';
    if has('audio'), targetModality = 'auditory'; end
    triggers.cue = struct(key, first, 'modality', 'visual', 'description', 'arrow cue on screen');
    triggers.target = struct(key, first + 1, 'modality', targetModality, 'description', 'target (tone or grating)');
    triggers.response = struct(key, first + 2, 'modality', 'response', 'description', 'button press');
    constraints = { ...
        struct('Name', 'cue to target', 'From', 'cue', 'To', 'target', 'GroupBy', 'trial_index', ...
            'ExpectedMs', round(60 * frame * 1000, 2), 'ToleranceMs', round(frame * 500, 1)), ...
        struct('Name', 'response window', 'From', 'target', 'To', 'response', 'GroupBy', 'trial_index', ...
            'MaxMs', 1500, 'Required', false), ...
        nw_save('StimulusLogConstraint', round(frame * 500, 1))};
    % how long a pulse is meant to stay on: one frame. PTB: the frame duration measured on the display
    pulse = struct('Frames', 1, 'FrameMs', frame * 1000);
end

% 2. Open the run. Everything that can be wrong with the names stops the
%    script here, before the participant is in the MSR.
nw_save('Start', 'experimentDir', here, 'dataset', 'nw-save-demo', 'task', 'nwsavedemo', ...
    'subject', subject, 'session', '01', 'run', [], 'official', false, ...   % official false -> data_test/
    'triggerMode', mode, 'triggers', triggers, 'devices', devices, ...
    'taskDescription', 'Cue, then target; press the button when the target appears.', ...
    'instructions', 'Press the red button as fast as you can when you see or hear the target.', ...
    'clock', 'frame counter of the demo (in an experiment: the VBL time returned by Screen(''Flip''))', ...
    'timingConstraints', constraints, 'triggerDuration', pulse);

try                                               % an error inside is saved as a "crashed" run
    % 3. Things known before the first trial.
    nw_save('Info', 'Display', struct('RefreshRateHz', 120, 'Resolution', [1920 1080], 'Projector', 'PROPixx'));
    nw_save('Describe', 'cue_side', 'side the arrow points to', '', struct('left', 'left', 'right', 'right'));
    if has('photodiode')
        nw_save('SetDevice', 'photodiode', 'Patch', ...
            'white square, top right corner, on the frames a trigger line is high');
    end
    if has('eyelink')
        % PTB: Eyelink('OpenFile', nw_save('EyeLinkHostName')), calibrate, then:
        nw_save('SetDevice', 'eyelink', 'SamplingFrequency', 1000, 'RecordedEye', 'right', ...
            'CalibrationType', 'HV9', 'Calibration', struct('AverageErrorDeg', 0.41, 'MaxErrorDeg', 0.83));
    end
    if has('audio'), nw_save('SetDevice', 'audio', 'SamplingFrequency', 44100); end
    if has('dial'), nw_save('SetDevice', 'dial', 'Units', 'degrees'); end

    sides = {'left', 'right'};
    count = 600;                                  % frame counter standing in for the clock
    for trial = 1:nTrials
        side = sides{1 + (rand > 0.5)};

        % 4. One 'Trigger' per pulse, with the time of the flip that carries it, and how long the
        %    pulse stayed on (PTB: time of the flip that ends the pulse - time of its first flip).
        tCue = count * frame;                     % PTB: tCue = Screen('Flip', win);  (pixel-mode pixel set for this frame)
        if withTriggers
            nw_save('Trigger', 'cue', tCue, 'trial_index', trial, 'duration', 20 * frame, ...
                'trigger_duration', frame, 'cue_side', side);
        end
        count = count + 60;
        tTarget = count * frame;
        if withTriggers
            if has('audio')
                nw_save('Trigger', 'target', tTarget, 'trial_index', trial, 'duration', 12 * frame, ...
                    'trigger_duration', frame, 'cue_side', side, 'stim_file', 'tones/tone_1000Hz.wav');
            else
                nw_save('Trigger', 'target', tTarget, 'trial_index', trial, 'duration', 12 * frame, ...
                    'trigger_duration', frame, 'cue_side', side);
            end
        end

        if has('dial')
            for k = 0:4
                nw_save('Dial', tTarget + k * 0.05, round(rand * 3600) / 10, 'trial_index', trial);
            end
        end

        % 5. Responses: every press goes to the presses table; the pulse of the
        %    response leaves on the next flip, so it has a trigger_delay.
        responded = rand < 0.85;
        rt = [];
        response = [];
        if responded
            rt = 0.25 + 0.35 * rand;
            response = 'press';
            tPress = tTarget + rt;
            pressFrame = floor(tPress / frame) + 1;
            tPulse = pressFrame * frame;
            if has('responsepixx') || has('keyboard')
                nw_save('Press', tPress, 'right box/red', 'trial_index', trial, 'response_time', rt);
            end
            if withTriggers
                nw_save('Trigger', 'response', tPulse, 'trial_index', trial, 'duration', 0, ...
                    'trigger_delay', tPulse - tPress, 'trigger_duration', frame, 'cue_side', side);
            end
            count = pressFrame;
        end

        if has('microphone')
            path = nw_save('Voice', tTarget, 'trial_index', trial, 'duration', 0.5, 'sampling_frequency', 16000);
            audiowrite(path, zeros(8000, 1), 16000);      % PTB: save the real recording at `path`
        end

        % 6. One 'Trial' per trial. It also saves everything logged so far.
        nw_save('Trial', 'trial_index', trial, 'block', 1, 'condition', ['cued_' side], 'cue_side', side, ...
            'response', response, 'response_time', rt, 'correct', responded);
        count = count + 180 + floor(rand * 120);  % inter-trial interval
    end

    if has('eyelink')
        % PTB: Eyelink('ReceiveFile', nw_save('EyeLinkHostName'), nw_save('Path', 'edf'));
        fid = fopen(nw_save('Path', 'edf'), 'w');
        fprintf(fid, 'placeholder written by nw_save_demo.m - not an EyeLink recording\n');
        fclose(fid);
    end
    root = nw_save('Path', 'root');
    nw_save('Finish', 'completed');               % 7. last save and self-check
    fprintf('Demo output: %s\n', root);
catch err
    nw_save('Finish', 'crashed', err);
    rethrow(err);
end
end
