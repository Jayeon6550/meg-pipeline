function main(launch)
%MAIN Experiment template (Psychtoolbox), NYUAD MEG lab.
%
% To start a new experiment, copy this whole folder, rename it, and then:
%
%   1. edit experiment.json   what the experiment is: dataset, task, trigger
%                             mode and triggers, devices, responses
%   2. edit make_trials       the list of trials of a run        (below)
%   3. edit run_trial         what happens in one trial          (below)
%
% Everything marked MANDATORY stays as it is. Do not edit nw_save.m,
% nw_launcher.m and nw_ptb.m: they are the lab's files (type "help nw_ptb").
% Run it with the folder of this file as current folder:  >> main
% (main(launch) skips the start-up window: see "help nw_launcher", 'answers'.)
%
% As it is, the template is a complete small experiment: the word LEFT or
% RIGHT appears and the participant presses the button on that side.
% Documentation: docs > MEG KIT system > Experiment design.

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
    %% 3. EDIT (in the function below): the trials of this run
    rng('shuffle');                          % MANDATORY: a different random order in every run
    seed = rng;
    nw_save('Info', 'RandomSeed', seed.Seed);
    trials = make_trials(launch);

    %% 4. MANDATORY: window, DataPixx, button box, eye tracker, as ticked in the start-up window
    hw = nw_ptb('Open', launch);

    %% 5. MANDATORY: introduction page. The operator starts the MEG recording, then presses SPACE.
    %     EDIT the text.
    nw_ptb('IntroductionPage', ['Press the LEFT button when you read LEFT\n' ...
        'and the RIGHT button when you read RIGHT.\n\n' ...
        'Please wait for the experimenter.']);

    %% 6. The trials
    for k = 1:numel(trials)
        result = run_trial(hw, trials(k), k);            % EDIT (in the function below)
        nw_save('Trial', 'trial_index', k, result);      % MANDATORY: one row of beh.tsv, written to disk

        % OPTIONAL: a break every 10 trials, ended by the participant
        % if mod(k, 10) == 0 && k < numel(trials)
        %     nw_ptb('Page', 'Short break.\n\nPress a button to continue.', 'participant');
        % end
    end

    %% 7. MANDATORY: end of the run
    nw_ptb('Page', 'End of this part. Thank you!', 2);   % EDIT the text; 2 = shown for 2 seconds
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
%  EDIT: the trials of a run
%  ========================================================================
function trials = make_trials(launch)
% Returns a struct array, one element per trial, with whatever your trial
% needs. launch.fields holds the extra fields of the start-up window
% (experiment.json, Launcher), as text.
nTrials = str2double(launch.fields.n_trials);
words = {'LEFT', 'RIGHT'};
trials = struct('word', {}, 'iti', {});
for k = 1:nTrials
    trials(k).word = words{randi(2)};
    trials(k).iti = 1 + 0.5 * rand();                    % seconds
end
end

%% ========================================================================
%  EDIT: one trial
%  ========================================================================
function result = run_trial(hw, trial, k)
% Draw with Screen(...) on hw.win as usual, then show it with
%   nw_ptb('Flip')                    no trigger
%   nw_ptb('FlipTrigger', name, ...)  with the trigger <name> of experiment.json
% Return a struct: its fields are the columns of this trial in beh.tsv.

% fixation cross, no trigger
nw_ptb('Text', '+');
tFixation = nw_ptb('Flip');

% the word, 500 ms after the fixation, with the trigger "stimulus".
% 'word' is a column of your own: it goes into events.tsv.
DrawFormattedText(hw.win, trial.word, 'center', 'center', hw.textColor);
tWord = nw_ptb('FlipTrigger', 'stimulus', 'when', tFixation + 0.5, 'trial_index', k, 'word', trial.word);

% the response: one of the "Responses" of experiment.json, for up to 2 seconds
r = nw_ptb('WaitResponse', 2, 'reference', tWord, 'trial_index', k);
if r.pressed
    % mark the press in the MEG recording with the trigger "response".
    % Nothing was drawn since the last flip, so this flip also removes the word.
    nw_ptb('FlipTrigger', 'response', 'event_time', r.time, 'trial_index', k, 'word', trial.word);
end

% blank screen for the inter-trial interval
tBlank = nw_ptb('Flip');
nw_ptb('Wait', tBlank + trial.iti);

% OPTIONAL devices, when they are in experiment.json (see the documentation):
%   sound       nw_save('Trigger', 'tone', t, 'stim_file', 'tones/1000Hz.wav', ...) after playing it
%   microphone  file = nw_save('Voice', t, 'trial_index', k, 'duration', 2); then save the sound there
%   dial        nw_save('Dial', t, angle, 'trial_index', k);

result = struct('block', 1, 'condition', trial.word, 'word', trial.word, ...
    'response', r.name, 'response_time', r.rt, 'correct', strcmpi(r.name, trial.word));
end
