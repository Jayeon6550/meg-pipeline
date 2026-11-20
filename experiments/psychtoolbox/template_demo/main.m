function main(launch)
%MAIN Demo of the experiment template: spatial cueing (Psychtoolbox).
%
% This is the template (experiments/psychtoolbox/template) after its three
% edits: experiment.json, make_trials and run_trial. Everything else is
% unchanged. Compared with the template it shows binary-coded triggers, an
% eye tracker, two extra fields in the start-up window, a break, and
% timing constraints for the pipeline.
%
% A trial: fixation cross, an arrow (cue) for 200 ms, and 500 ms after the
% cue a dot on the left or on the right; the participant presses the button.
%
% To try it on any computer: run main, untick the triggers, the button box
% and the eye tracker, untick "Official run" and "Full screen", tick
% "Simulate the responses".

here = fileparts(mfilename('fullpath'));
cd(here);

%% 1. MANDATORY: start-up window (participant, session, run, options)
if nargin < 1
    launch = nw_launcher(fullfile(here, 'experiment.json'));
end
if isempty(launch)
    return                                   % the window was cancelled
end

%% 2. MANDATORY: start saving. Wrong labels stop the script here.
nw_save('Start', 'experimentDir', here, 'definition', 'experiment.json', 'launch', launch, ...
    'clock', 'Psychtoolbox GetSecs (the times returned by Screen Flip)');

try
    %% 3. The trials of this run
    rng('shuffle');                          % MANDATORY: a different random order in every run
    seed = rng;
    nw_save('Info', 'RandomSeed', seed.Seed);
    trials = make_trials(launch);

    %% 4. MANDATORY: window, DataPixx, button box, eye tracker, as ticked in the start-up window
    hw = nw_ptb('Open', launch);

    %% 5. MANDATORY: introduction page. The operator starts the MEG recording, then presses SPACE.
    nw_ptb('IntroductionPage', ['Keep looking at the cross.\n\n' ...
        'Press the button as fast as you can when the dot appears.\n\n' ...
        'Please wait for the experimenter.']);

    %% 6. The trials
    for k = 1:numel(trials)
        result = run_trial(hw, trials(k), k);
        nw_save('Trial', 'trial_index', k, result);      % MANDATORY: one row of beh.tsv, written to disk

        % a break every 20 trials, ended by the participant
        if mod(k, 20) == 0 && k < numel(trials)
            nw_ptb('Page', 'Short break.\n\nPress the button to continue.', 'participant');
        end
    end

    %% 7. MANDATORY: end of the run
    nw_ptb('Page', 'End of this part. Thank you!', 2);
    nw_ptb('Close');
    nw_save('Finish', 'completed');

catch err
    % MANDATORY: whatever happens, close the devices and save the run
    nw_ptb('Close');
    if strcmp(err.identifier, 'nw_ptb:Quit')             % ESC was pressed
        nw_save('Finish', 'aborted');
    else
        nw_save('Finish', 'crashed', err);
        rethrow(err);
    end
end
end

%% ========================================================================
%  The trials of a run
%  ========================================================================
function trials = make_trials(launch)
% The two extra fields of the start-up window arrive as text in launch.fields.
nTrials = str2double(launch.fields.n_trials);
nValid = round(nTrials * str2double(launch.fields.percent_valid) / 100);
sides = {'left', 'right'};
trials = struct('cue_side', {}, 'target_side', {}, 'validity', {}, 'iti', {});
order = randperm(nTrials);
for k = 1:nTrials
    cue = randi(2);
    valid = order(k) <= nValid;
    trials(k).cue_side = sides{cue};
    if valid
        trials(k).target_side = sides{cue};
        trials(k).validity = 'valid';
    else
        trials(k).target_side = sides{3 - cue};
        trials(k).validity = 'invalid';
    end
    trials(k).iti = 1 + 0.5 * rand();                    % seconds
end
end

%% ========================================================================
%  One trial
%  ========================================================================
function result = run_trial(hw, trial, k)
arrows = struct('left', '<', 'right', '>');
% the same three columns go with every pulse of the trial
columns = {'trial_index', k, 'cue_side', trial.cue_side, 'target_side', trial.target_side, ...
    'validity', trial.validity};

% fixation cross, no trigger
nw_ptb('Text', '+');
tFixation = nw_ptb('Flip');

% cue: the arrow, 500 ms after the fixation; trigger cue_left or cue_right
nw_ptb('Text', arrows.(trial.cue_side));
tCue = nw_ptb('FlipTrigger', ['cue_' trial.cue_side], 'when', tFixation + 0.5, columns{:});

% back to the fixation cross 200 ms after the cue, no trigger
nw_ptb('Text', '+');
nw_ptb('Flip', 'when', tCue + 0.2);

% target: a dot, 500 ms after the cue; trigger target_valid or target_invalid
nw_ptb('Text', '+');
draw_dot(hw, trial.target_side);
tTarget = nw_ptb('FlipTrigger', ['target_' trial.validity], 'when', tCue + 0.5, columns{:});

% response: the button, for up to 1.5 s
r = nw_ptb('WaitResponse', 1.5, 'reference', tTarget, 'trial_index', k);
if r.pressed
    nw_ptb('Text', '+');                                 % the dot disappears, the cross stays
    nw_ptb('FlipTrigger', 'response', 'event_time', r.time, columns{:});
end

% fixation cross for the inter-trial interval
nw_ptb('Text', '+');
tBlank = nw_ptb('Flip');
nw_ptb('Wait', tBlank + trial.iti);

result = struct('block', 1, 'condition', trial.validity, 'cue_side', trial.cue_side, ...
    'target_side', trial.target_side, 'validity', trial.validity, ...
    'response', r.name, 'response_time', r.rt, 'correct', r.pressed);
end

function draw_dot(hw, side)
% a white dot, a quarter of the window width to the left or right of the centre
offset = hw.width / 4;
if strcmp(side, 'left'), offset = -offset; end
radius = 12;
x = hw.center(1) + offset;
y = hw.center(2);
Screen('FillOval', hw.win, hw.textColor, [x - radius, y - radius, x + radius, y + radius]);
end
