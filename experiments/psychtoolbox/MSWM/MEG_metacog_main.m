% MEG_metacog_dial_sim.m
%
% MEG metacognition working-memory task with the Current Designs dial,
% plus an optional response simulation for testing without a participant.
%
% Trial sequence:
%   fixation -> 3 triangles -> mask -> ISI -> cue -> delay
%   -> select an item -> report its orientation with the dial -> feedback -> ITI
%   Cue condition 1 = retro-cue (one item is cued)
%   Cue condition 2 = self-selected (participant turns the dial onto an item)
%
% Run options (checkboxes in the start-up window):
%   Own computer 1 = testing on my own computer, not in the MEG room
%                    (screen 0, sync tests skipped,
%                    long (1 s) large visible trigger patch)
%   DataPixx     1 = open DataPixx (pixel-mode triggers + response-box DIN)
%                0 = no DataPixx (independent of Own computer)
%   Eye tracker  1 = record with EyeLink
%   Dial         1 = dial + response box (DataPixx DIN; SPACE only if DataPixx = 0)
%                0 = keyboard (hold t / b to turn, SPACE to confirm)
%   Simulate     1 = random responses are generated automatically
%                    (no dial / response box needed; ESC still quits)
%
% Output (Data/sub-<code>/ses-<n>/beh/; meg/ and sourcedata/ are created alongside):
%   <expt>_..._<time>.csv           one row per trial (behaviour + epoch onsets)
%   <expt>_..._<time>_triggers.csv  one row per trigger sent: event, RGB value,
%                                   MEG channels, onset / offset time, duration
%
% Dial (Current Designs HHSC-1x1-DIAL via FIU-905):
%   The FIU-905 appears as a USB keyboard: each clockwise step = 't' tap,
%   each counter-clockwise step = 'b' tap. The dial has no button, so the
%   confirm press comes from the response box (DataPixx DIN) or SPACE.
%   Before the session (gain setup): connect dial + fibre, keep turning the
%   dial while plugging in the 905 USB, keep turning a few s, then check
%   with dial_dot_demo.

close all; clear all;
rng('shuffle');   % new random trial order / orientations every run

%% ======================= 1. Settings =======================
expt     = 'MetaCog_MEG';
mainPath = [fileparts(mfilename('fullpath')) filesep];

% --- task design ---
nTrials     = 24;            % must be a multiple of 12 (2 cue conditions x 3 locations x 2)
setSize     = 3;
orientation = 20:40:360;     % base orientations (deg); 3 are drawn per trial
oriJitter   = 5;             % + uniform 0-5 deg jitter

% --- timing (ms) ---
t.expStart = 5000;           % blank fixation before the first trial
t.fix      = 500;
t.stim     = 300;
t.mask     = 50;
t.ISI      = 250;
t.cue      = 3000;
t.delay    = 3000;
t.feedback = 750;
itiOptions = [2250 3000 3750];
TR         = 750;            % ITI is padded so selection onset -> ITI end is a whole number of TRs

% --- scoring ---
maxError  = 50;              % deg; errors >= this give 0 points
maxPoints = 10;
maxBonus  = 6;               % AED

% --- stimulus geometry (deg of visual angle) ---
viewDist           = 88;     % cm, need to adjust
geo.fixSize        = 0.1325;
geo.fixSizeLarge   = 0.1988;
geo.dotDiameter    = 0.3313;
geo.circleDiameter = 3.9755; % placeholder / stimulus circle
geo.stimCenterDist = 3.9755; % distance of each item from screen centre
geo.circWidth      = 0.1656;
geo.triWidth       = 3;
geo.itemOffset     = 45;     % polar angle of item 1 (deg, counter-clockwise from right)
geo.angleSpace     = 10;     % extra margin (deg) around each item for dial selection

% --- input ---
dialStepsPerTurn = 360;      % nominal 1 deg/step; verify with dial_dot_demo
keyIncrement     = 2;        % deg per frame while t / b is held (keyboard mode)

% --- response simulation ---
sim.selectRT     = [1 2];      % s, location-selection RT = 1 s + uniform 0-1 s jitter
sim.reportRT     = [2 3];      % s, orientation-report RT = 2 s + uniform 0-1 s jitter
sim.latencyRange = [0.15 0.4]; % s, delay before the simulated dial starts turning
sim.speedRange   = [2 6];      % deg per frame (faster if needed to arrive before the RT)
sim.reportSD     = Inf;        % Inf = uniformly random report; number = Target + Gaussian noise (deg)
sim.instrWait    = 2;          % s, auto-continue on the instruction and end screens

% --- colours (normalized) ---
col.white = [1 1 1]; col.black = [0 0 0]; col.grey  = [0.5 0.5 0.5];
col.red   = [1 0 0]; col.green = [0 1 0]; col.blue  = [0 0 1];
fontName  = 'Courier New';

%% ======================= 2. Subject info and run options =======================
% start-up window (see runOptionsDialog at the end of this file)
opts = runOptionsDialog();
if isempty(opts)
    disp('Dialog cancelled - experiment not started.');
    return
end
subject     = opts.subject;
session     = opts.session;
run         = opts.run;
gender      = opts.gender;
age         = opts.age;
runNum      = str2double(run);
ownComputer = opts.ownComputer;
useDatapixx = opts.datapixx;
eyeTracker  = opts.eyeTracker;
useDial     = opts.dial;
simulate    = opts.simulate;

if simulate
    expt    = [expt '_SIM'];   % keep simulated data separate from real data
    useDial = 0;               % no dial / response box needed (ESC is still read from the keyboard)
end

% --- DataPixx (chosen in the dialog, independent of the location) ---
p.usedatapixx = useDatapixx;

% --- settings that depend on where we run (own computer vs MEG room) ---
p.photodiode.on_color  = col.white;
p.photodiode.off_color = col.black;
if ownComputer
    screenNumber           = 0;
    p.meg_trigger_duration = 1000;   % ms
    trg.trigger_test       = 1;      % 50x50 px trigger patch
else
    screenNumber           = 2;      % 2 in the MEG room
    p.meg_trigger_duration = 30;     % ms, must be shorter than the shortest epoch (mask = 50 ms)
    trg.trigger_test       = 0;      % 1 px trigger
end

try
    %% ======================= 3. Output files =======================





    % folder layout: Data/sub-001/ses-01/{beh, meg, sourcedata}
    % behavioural output goes to beh/; meg/ and sourcedata/ are created empty
    subLabel  = subject;
    sessLabel = session;
    if ~isnan(str2double(subject)), subLabel  = sprintf('%03d', str2double(subject)); end
    if ~isnan(str2double(session)), sessLabel = sprintf('%02d', str2double(session)); end
    if simulate, dataRoot = 'data_test'; else, dataRoot = 'Data'; end
    bidsBase = sprintf('sub-%s_ses-%s_task-mswm_run-%02d', subLabel, sessLabel, runNum);
    sessPath = [mainPath dataRoot filesep 'sub-' subLabel filesep 'ses-' sessLabel filesep];
    srcPath  = [mainPath dataRoot filesep 'sourcedata' filesep 'sub-' subLabel filesep 'ses-' sessLabel filesep];
    dataPath = [sessPath 'beh' filesep];
    for folder = {[sessPath 'beh'], [sessPath 'meg'], [srcPath 'beh']}
        if ~exist(folder{1}, 'dir'), mkdir(folder{1}); end
    end

    subjFile = [mainPath dataRoot filesep 'sourcedata' filesep 'task-mswm_desc-runsummary_beh.mat'];
    if exist(subjFile, 'file')
        load(subjFile, 'subjectMat');
    else
        subjectMat = table({},[],[],[],{},[],[],[], 'VariableNames', ...
            {'Expt','Subject','Session','Run','Gender','Age','TotalPts','Bonus'});
        save(subjFile, 'subjectMat');
    end

    behFile    = [dataPath bidsBase '_beh.tsv'];
    eventsFile = [sessPath 'meg' filesep bidsBase '_events.tsv'];
    trgFile    = [srcPath 'beh' filesep bidsBase '_desc-triggers_beh.csv'];
    if exist(behFile, 'file')
        error('Run %02d of sub-%s ses-%s already exists. Choose another run number.', runNum, subLabel, sessLabel);
    end

    % Add matlab output console saving log
    diary off;   % in case a previous crash left one open
    diary([srcPath 'beh' filesep bidsBase '_desc-console_log.txt']);

    % copy of the code that runs this run: every .m file of the experiment folder
    try
        codeFiles = dir([mainPath '*.m']);
        zip([srcPath 'beh' filesep bidsBase '_desc-code_beh.zip'], {codeFiles.name}, mainPath);
    catch err
        warning('The copy of the code was not saved (%s).', err.message);
    end

    % fid = fopen([dataPath sprintf('%s_%s_%s_%02d_%s.csv', expt, subject, session, runNum, timeStamp)], 'w');

    fid = fopen(behFile, 'w');
    fprintf(fid, strrep(['Subject,Session,Run,Trial,CueCondition,Stim1,Stim2,Stim3,probeLoc,SelectedPosAngle,' ...
        'Target,Estimate,SelRT,RT,Error,Points,totalPoints,tFix,tStim,tMask,tISI,tCue,tDelay,tFeedback,' ...
        'tITI,avgFrame,expStart,fixStart,stimStart,MaskStart,ISIStart,cueStart,delayStart,probeSelStart,' ...
        'probeSelEnd,oriRespStart,oriRespEnd,feedStart,feedEnd,ITIStart,ITIEnd,variableTiming\n'], ',', '\t'));

    % trigger log: one row per trigger sent (value, time, event)
    %trgFile = [dataPath sprintf('%s_%s_%s_%02d_%s_triggers.csv', expt, subject, session, runNum, timeStamp)];
    fidTrg  = fopen(trgFile, 'w');
    fprintf(fidTrg, ['Subject,Session,Run,Trial,CueCondition,Event,TrigR,TrigG,TrigB,MEGChannels,' ...
        'OnsetAbs,OnsetRel,OffsetRel,DurationMs\n']);

    %bidsBase   = sprintf('sub-%s_ses-%s_task-mswm_run-%02d', subLabel, sessLabel, runNum);
    %eventsFile = [sessPath 'meg' filesep bidsBase '_events.csv'];


    %% ======================= 4. Trial list =======================
    % column 1: cue condition (1 = retro-cue, 2 = self-selected)
    % column 2: cued location for retro-cue trials (0 for self-selected)
    condCol   = repmat([1; 2], nTrials/2, 1);
    cuedCol   = repmat([1 0 1 0 2 0 2 0 3 0 3 0]', nTrials/12, 1);
    trialList = [condCol cuedCol];
    trialList = trialList(randperm(nTrials), :);
    AllCond   = trialList; %#ok<NASGU>  (saved under its original name)

    save([srcPath 'beh' filesep bidsBase '_desc-taskmap_beh.mat'], 'AllCond');
    itiValues = repmat(itiOptions', nTrials/numel(itiOptions), 1);
    itiValues = itiValues(randperm(nTrials));

    %% ======================= 5. Screen and triggers =======================
    PsychDefaultSetup(2);
    Screen('Preference', 'SkipSyncTests', 1 + ownComputer);   % 1 in the MEG room, 2 on own computer
    [screenXpixels, screenYpixels] = Screen('WindowSize', screenNumber);
    [~, screenHeightMM]            = Screen('DisplaySize', screenNumber);
    [window, windowRect]           = PsychImaging('OpenWindow', screenNumber, col.black);
    [xCenter, yCenter]             = RectCenter(windowRect);

    Screen('BlendFunction', window, 'GL_ONE', 'GL_ZERO');
    Screen('Preference', 'TextRenderer', 1);
    Screen('TextSize', window, 25);
    Screen('TextFont', window, fontName, 1);
    topPriorityLevel = MaxPriority(window);
    Priority(topPriorityLevel);
    HideCursor();

    trg.noTrg = [0 0 0];
    trg = SetupTriggers(trg, [screenXpixels, screenYpixels]);

    % --- frames ---
    % measure the frame duration the screen really uses (the nominal FrameRate
    % can be wrong, e.g. 60 Hz reported on a 120 Hz display, which halves every epoch)
    avgFrame = measureFrameDuration(window);   % ms per frame
    f = structfun(@(ms) round(ms / avgFrame), t, 'UniformOutput', false);




    fTrigger = max(1, round(p.meg_trigger_duration / avgFrame));
    % every fixed-duration epoch needs at least one trigger-free frame,
    % so consecutive triggers are separated by a return to 0
    minEpochFrames = min([f.fix f.stim f.mask f.ISI f.cue f.delay f.feedback]);
    if fTrigger >= minEpochFrames
        fTrigger = max(1, minEpochFrames - 1);
        warning('Trigger duration shortened to %d frame(s) to leave a gap before the next trigger.', fTrigger);
    end



    % Save sidecar
    half  = round(avgFrame / 2, 3);                         % tolerance: half a frame, in ms
    fixed = @(name, a, b, frames) struct('Name', name, 'From', struct('Event', a), ...
        'To', struct('Event', b), 'GroupBy', 'Trial', 'ExpectedMs', round(frames * avgFrame, 3), 'ToleranceMs', half);
    sidecar.TriggerMode = 'binary_coded';
    sidecar.TriggerDuration = struct('Frames', fTrigger, 'FrameMs', round(avgFrame, 4));
    sidecar.RunStarted = datestr(now, 'yyyy-mm-ddTHH:MM:SS');
    % what was ticked in the start-up window for this run
    sidecar.Devices = struct('DataPixx', logical(useDatapixx), 'EyeTracker', logical(eyeTracker), ...
        'Dial', logical(useDial), 'Simulated', logical(simulate), 'OwnComputer', logical(ownComputer));
    % photodiode on KIT 232: the patch flashes with every trial trigger (not with exp_start / run_end)
    sidecar.Photodiode = struct('Used', true, 'Channel', 'KIT232', 'MNEChannel', 'MISC 009', ...
        'Patch', '100 x 100 px white square, top right corner, on the frames a trial trigger is on');

    % (read by the photodiode stage of the pipeline, 23-kit_photodiode_timing.py)
    evNames = {'exp_start', 'run_end', 'fixation', 'stimuli', 'mask', 'ISI', 'cue', 'delay', 'select', 'report', 'feedback', 'ITI'};
    evCodes = {{trg.exp_start}, {trg.run_end}, trg.fix_ons, trg.stim_ons, trg.mask_ons, trg.ISI_ons, trg.cue_ons, ...
        trg.delay_ons, trg.select_ons, trg.report_ons, trg.feedback_ons, trg.ITI_ons};
    sidecar.TriggerCodes = containers.Map('KeyType', 'char', 'ValueType', 'any');
    for k = 1:numel(evNames)
        for c = 1:numel(evCodes{k})
            sidecar.TriggerCodes(sprintf('%d', trgValue(evCodes{k}{c}))) = struct('TrialType', evNames{k}, ...
                'Modality', 'visual', 'PhotodiodePatch', ~ismember(evNames{k}, {'exp_start', 'run_end'}));
        end
    end
    sidecar.TimingConstraints = { ...
        fixed('fixation duration', 'fixation', 'stimuli', f.fix), ...
        fixed('stimulus duration', 'stimuli',  'mask',    f.stim), ...
        fixed('mask duration',     'mask',     'ISI',     f.mask), ...
        fixed('ISI duration',      'ISI',      'cue',     f.ISI), ...
        fixed('cue duration',      'cue',      'delay',   f.cue), ...
        fixed('delay duration',    'delay',    'select',  f.delay), ...
        fixed('feedback duration', 'feedback', 'ITI',     f.feedback), ...
        struct('Name', 'recording against the stimulus log', 'From', '*', 'To', '*', ...
        'ExpectedFromColumn', 'OnsetAbs', 'ColumnUnit', 's', 'ToleranceMs', half, 'OnlyBelowMs', 10000)};
    fidJ = fopen([sessPath 'meg' filesep bidsBase '_events.json'], 'w');
    fprintf(fidJ, '%s', jsonencode(sidecar, 'PrettyPrint', true));
    fclose(fidJ);


    %% ======================= 6. Stimulus geometry (pixels) =======================
    degHeight = 2 * atand((screenHeightMM/10) / 2 / viewDist);
    deg2pix   = screenYpixels / degHeight;

    % item centres (polar angle counter-clockwise from right; screen y points down)
    itemPolar  = (0:setSize-1) * 360/setSize + geo.itemOffset;
    [x, y]     = pol2cart(deg2rad(itemPolar), geo.stimCenterDist * deg2pix);
    stimCenter = [xCenter + x(:), yCenter - y(:)];

    % dial angle range (clockwise from 12 o'clock) that selects each item
    itemBearing = mod(90 - itemPolar, 360);                                  % = [45 285 165]
    halfRange   = atand(geo.circleDiameter/2 / geo.stimCenterDist) + geo.angleSpace;
    posAngles   = [itemBearing' - halfRange, mod(itemBearing' + halfRange, 360)];
    % start angles for the selection screen: anywhere not pointing at an item
    coveredAngles = [];
    for ii = 1:setSize
        coveredAngles = [coveredAngles, round(posAngles(ii,1)):round(posAngles(ii,2))]; %#ok<AGROW>
    end
    noPlaceholderAngles = setdiff(1:360, coveredAngles);

    % everything the drawing helpers need
    scr.win         = window;
    scr.xc          = xCenter;
    scr.yc          = yCenter;
    scr.col         = col;
    scr.bgRect      = [xCenter - yCenter, 0, xCenter + yCenter, 2*yCenter];   % grey disc
    scr.stimCenter  = stimCenter;
    scr.circR       = geo.circleDiameter/2 * deg2pix;
    scr.circW       = geo.circWidth * deg2pix;
    scr.fixPix      = geo.fixSize * deg2pix;
    scr.fixLargePix = geo.fixSizeLarge * deg2pix;
    scr.dotR        = geo.dotDiameter/2 * deg2pix;
    scr.triW        = geo.triWidth * deg2pix - 2*scr.circW;
    scr.triH        = (sqrt((geo.circleDiameter/2)^2 - (geo.triWidth/2)^2) + geo.circleDiameter/2) * deg2pix - 2*scr.circW;
    scr.trgRect     = trg.centeredRect_trigger;
    scr.pdRect      = trg.centeredRect_photoDiode;
    scr.pdOn        = p.photodiode.on_color;
    scr.pdOff       = p.photodiode.off_color;
    scr.noTrg       = trg.noTrg;
    scr.fTrigger    = fTrigger;

    %% ======================= 7. Input devices, eye tracker, DataPixx =======================
    KbName('UnifyKeyNames');
    io.cwKey        = KbName('t');        % dial clockwise step / keyboard clockwise
    io.ccwKey       = KbName('b');        % dial counter-clockwise step / keyboard counter-clockwise
    io.escapeKey    = KbName('ESCAPE');
    io.ansKey       = KbName('space');
    io.useDial      = useDial;
    io.useButtonBox = useDial && p.usedatapixx;   % confirm = response-box button (DataPixx DIN)
    io.increments   = keyIncrement;
    io.simulate     = simulate;

    if useDial
        % Dial taps are ~1 ms long, so KbCheck misses them: read them with a
        % keyboard queue instead (ESC/SPACE are then read from dial.otherKeys).
        % Note: the operator keyboard's t/b keys also count as dial steps.
        dial = dial_open(dialStepsPerTurn);   % also calls ListenChar(-1)
    else
        dial = [];
        ListenChar(2);
    end

    if eyeTracker
        eyeDir = [srcPath 'eyetrack' filesep];

        if ~exist(eyeDir, 'dir')
            mkdir(eyeDir);
        end
        initEyeTracker(window, col.black);
        edfHost = sprintf('%s%s%02d', subLabel, sessLabel, runNum);
        edfHost = ['M' edfHost(max(1, end-6):end) '.edf'];   % 8 characters at most
        if Eyelink('OpenFile', edfHost) ~= 0
            error('EyeLink could not open %s. Run not started.', edfHost);
        end
        %Eyelink('openfile', sprintf('M%s%s%02d.edf', subject, session, runNum));   % host needs <= 8 chars
    end

    if p.usedatapixx
        Datapixx('Open');
        Datapixx('EnablePixelMode');
        Datapixx('RegWrRd');
    end

    if simulate
        autoFrames = round(sim.instrWait * 1000 / avgFrame);   % instruction / end screens continue by themselves
    else
        autoFrames = Inf;
    end

    %% ======================= 8. Instructions and run start =======================

    quit = 0;
    if simulate
        quit = waitForOperator(scr, io);   % start the MEG recording on this screen, then press SPACE
    end
    if ~quit
        [quit, dial] = waitForPress(scr, @() drawInstructions(scr), trg.noTrg, io, dial, autoFrames);
    end

    if eyeTracker
        Eyelink('Message', 'xDAT %i', 110);
        Eyelink('StartRecording');
    end

    totalPts = 0;
    exptStart = GetSecs;
    if ~quit
        [tExpOn, exptStart, quit, dial, tOff] = runEpoch(scr, f.expStart, @() drawBackground(scr, col.white, scr.fixPix), ...
            trg.exp_start, false, io, dial);
        logTrigger(fidTrg, {subject, session, run}, 0, NaN, 'exp_start', trg.exp_start, tExpOn, tOff, exptStart);
    end

    %% ======================= 9. Trials =======================
    for trial = 1:nTrials
        if quit, break; end
        cond    = trialList(trial, 1);   % 1 = retro-cue, 2 = self-selected (also selects trigger set)
        cuedLoc = trialList(trial, 2);

        oriIdx = randperm(numel(orientation));
        stimOri = orientation(oriIdx(1:setSize)) + oriJitter * rand(1, setSize);

        if cond == 2
            cueHighlight = 1:setSize;    % all items blue: participant chooses
        else
            cueHighlight = cuedLoc;
        end

        % ---------- fixed-duration epochs: fixation -> delay ----------
        epochs = {
            'fixation', f.fix,   @() drawBackground(scr, col.black, scr.fixPix), trg.fix_ons{cond}
            'stimuli',  f.stim,  @() drawStimulus(scr, stimOri),                 trg.stim_ons{cond}
            'mask',     f.mask,  @() drawMask(scr),                              trg.mask_ons{cond}
            'ISI',      f.ISI,   @() drawDelay(scr),                             trg.ISI_ons{cond}
            'cue',      f.cue,   @() drawCue(scr, cueHighlight),                 trg.cue_ons{cond}
            'delay',    f.delay, @() drawDelay(scr),                             trg.delay_ons{cond}
            };
        onsets = nan(1, size(epochs, 1));
        for e = 1:size(epochs, 1)
            eyeStatus(eyeTracker, trial, nTrials, epochs{e,1});
            [onsets(e), ~, quit, dial, tOff] = runEpoch(scr, epochs{e,2}, epochs{e,3}, epochs{e,4}, true, io, dial);
            logTrigger(fidTrg, {subject, session, run}, trial, cond, epochs{e,1}, epochs{e,4}, onsets(e), tOff, exptStart);
            if quit, break; end
        end
        if quit, break; end
        onsets = onsets - exptStart;

        % ---------- select an item ----------
        eyeStatus(eyeTracker, trial, nTrials, 'select');
        startAngle = noPlaceholderAngles(randi(numel(noPlaceholderAngles)));
        if useDial, dial = dial_reset(dial); end   % drop taps from before this screen
        simS = [];
        if simulate
            if cond == 2   % turn the dial onto a random item
                simLoc    = randi(setSize);
                simTarget = posAngles(simLoc,1) + 3 + rand() * (diff(posAngles(simLoc,:)) - 6);
            else           % retro-cue: nothing to turn, just press after the RT
                simTarget = startAngle;
            end
            simS = simPlan(sim, sim.selectRT, simTarget, startAngle, avgFrame, fTrigger);
        end
        [selAngle, tSelOn, tSelPress, quit, dial, tOff] = runDialResponse(scr, startAngle, ...
            @(a) drawSelect(scr, a, cond, cuedLoc, posAngles), trg.select_ons{cond}, io, dial, simS);
        logTrigger(fidTrg, {subject, session, run}, trial, cond, 'select', trg.select_ons{cond}, tSelOn, tOff, exptStart);
        dial = waitForRelease(io, dial);
        if quit, break; end

        if cond == 2
            selLoc = angleToLoc(selAngle, posAngles);
        else
            selLoc = cuedLoc;
        end
        target = stimOri(selLoc);
        selRT  = round((tSelPress - tSelOn) * 1000);

        % ---------- report the orientation ----------
        eyeStatus(eyeTracker, trial, nTrials, 'orientation');
        startEst = randi(360);
        if useDial, dial = dial_reset(dial); end
        simS = [];
        if simulate
            if isinf(sim.reportSD)
                simTarget = 360 * rand();
            else
                simTarget = mod(target + sim.reportSD * randn(), 360);
            end
            simS = simPlan(sim, sim.reportRT, simTarget, startEst, avgFrame, fTrigger);
        end
        [est, tRepOn, tRepPress, quit, dial, tOff] = runDialResponse(scr, startEst, ...
            @(a) drawReport(scr, a, selLoc), trg.report_ons{cond}, io, dial, simS);
        logTrigger(fidTrg, {subject, session, run}, trial, cond, 'report', trg.report_ons{cond}, tRepOn, tOff, exptStart);
        dial = waitForRelease(io, dial);
        if quit, break; end
        RT = round((tRepPress - tRepOn) * 1000);

        % ---------- score ----------
        errDeg   = checkError(est - target);
        pts      = max(0, floor(maxPoints - abs(errDeg) * maxPoints / maxError));
        totalPts = totalPts + pts;

        % ---------- feedback ----------
        eyeStatus(eyeTracker, trial, nTrials, 'feedback');
        [tFbOn, tFbEnd, quit, dial, tOff] = runEpoch(scr, f.feedback, ...
            @() drawFeedback(scr, selLoc, est, target, pts, totalPts), trg.feedback_ons{cond}, true, io, dial);
        logTrigger(fidTrg, {subject, session, run}, trial, cond, 'feedback', trg.feedback_ons{cond}, tFbOn, tOff, exptStart);
        if quit, break; end

        % ---------- ITI (padded to a whole number of TRs) ----------
        numTRs = (tFbEnd - tSelOn) / (TR/1000);
        tITI   = itiValues(trial) + (ceil(numTRs) - numTRs) * TR;
        eyeStatus(eyeTracker, trial, nTrials, 'ITI');
        [tItiOn, tItiEnd, quit, dial, tOff] = runEpoch(scr, round(tITI / avgFrame), ...
            @() drawBackground(scr, col.white, scr.fixPix), trg.ITI_ons{cond}, true, io, dial);
        logTrigger(fidTrg, {subject, session, run}, trial, cond, 'ITI', trg.ITI_ons{cond}, tItiOn, tOff, exptStart);

        % ---------- save the trial ----------
        rel = @(tt) tt - exptStart;
        writeRow(fid, {subject, session, run, trial, cond, stimOri(1), stimOri(2), stimOri(3), ...
            selLoc, selAngle, target, est, selRT, RT, errDeg, pts, totalPts, ...
            t.fix, t.stim, t.mask, t.ISI, t.cue, t.delay, t.feedback, tITI, avgFrame, ...
            exptStart, onsets(1), onsets(2), onsets(3), onsets(4), onsets(5), onsets(6), ...
            rel(tSelOn), rel(tSelPress), rel(tRepOn), rel(tRepPress), rel(tFbOn), rel(tFbEnd), ...
            rel(tItiOn), rel(tItiEnd), round((tItiEnd - tSelOn) * 1000)}, sprintf('\t'));
    end
    exptEnd = GetSecs - exptStart;

    %% ======================= 10. Wrap up =======================
    fclose(fid);
    bonus = min(maxBonus, round(totalPts / (maxPoints * nTrials * 0.9) * maxBonus));

    disp('**************')
    if quit
        disp('It appears the program has quit')
    else
        subjectMat(end+1, :) = table({expt}, str2double(subject), str2double(session), runNum, ...
            {gender}, str2double(age), totalPts, bonus);
        disp('Experiment Successfully Completed!');
    end
    disp('**************')
    save(subjFile, 'subjectMat');

    if eyeTracker
        Eyelink('Message', 'xDAT %i', 111);
        Eyelink('StopRecording');
        Eyelink('CloseFile');
        Eyelink('ReceiveFile', [], eyeDir, 1);

        if exist([eyeDir edfHost], 'file')
            movefile([eyeDir edfHost], [eyeDir bidsBase '_eyetrack.edf']);
        else
            warning('EDF file %s was not received; copy it from the EyeLink host by hand.', edfHost);
        end
    end

    if ~quit
        [~, dial, tEndOn, tOff] = waitForPress(scr, @() drawEndScreen(scr), trg.run_end, io, dial, autoFrames);
        logTrigger(fidTrg, {subject, session, run}, 0, NaN, 'run_end', trg.run_end, tEndOn, tOff, exptStart);
    end
    fclose(fidTrg);

    if p.usedatapixx
        try
            writeEventsFile(trgFile, eventsFile);
        catch err
            warning('events.tsv was not written (%s). The trigger log is safe in %s', err.message, trgFile);
        end
    end

    cleanupExperiment(dial, p.usedatapixx);
    fprintf('*******************\nExperiment duration = %.2f min\n*******************\n', exptEnd/60);
    fprintf('*******************\nBonus = %d AED\n*******************\n', round(bonus));
    diary off;
catch error_msg
    disp('**************')
    disp('Experiment Crashed! Check _desc-error_beh.mat in the subject session folder.');
    disp('**************')
    disp(getReport(error_msg));
    if exist('srcPath', 'var')
        save([srcPath 'beh' filesep bidsBase '_desc-error_beh.mat'], 'error_msg');
    end
    if exist('fid', 'var')
        try fclose(fid); catch, end   % may already be closed
    end
    if exist('fidTrg', 'var')
        try fclose(fidTrg); catch, end
    end
    if p.usedatapixx && exist('eventsFile', 'var')
        try writeEventsFile(trgFile, eventsFile); catch, end
    end
    if ~exist('dial', 'var'), dial = []; end
    cleanupExperiment(dial, p.usedatapixx);
    cd(mainPath);
    diary off;
end


%% =====================================================================
%%                          Local functions
%% =====================================================================

%% ---------- screen loops ----------
function [tOnset, tLast, quit, dial, tTrgOff] = runEpoch(scr, nFrames, drawFcn, trigCode, flashPD, io, dial)
% Show a fixed-duration screen for nFrames frames. trigCode is sent (and the
% photodiode patch turns white if flashPD) during the first scr.fTrigger frames.
% Returns the flip times of the first and last frame, and of the first frame
% without the trigger (tTrgOff). ESC ends the epoch.
tOnset = NaN; tLast = NaN; tTrgOff = NaN; quit = 0; frame = 0;
while ~quit && frame < nFrames
    frame = frame + 1;
    [~, ~, quit, dial] = buttonCheck(io, dial);
    drawFcn();
    drawTrigger(scr, trigCode, frame <= scr.fTrigger, flashPD);
    Screen('DrawingFinished', scr.win);
    tLast = Screen('Flip', scr.win);
    if frame == 1, tOnset = tLast; end
    if frame == scr.fTrigger + 1, tTrgOff = tLast; end
end
end

function [ang, tOnset, tPress, quit, dial, tTrgOff] = runDialResponse(scr, ang, drawFcn, trigCode, io, dial, simS)
% Response screen: the dial rotates ang (+ = clockwise) until a confirm press.
% drawFcn(ang) draws the screen and returns whether a press is accepted.
% Presses during the onset trigger are ignored so two triggers never touch,
% and the screen stays (frozen) for scr.fTrigger frames after the press.
% simS (from simPlan) replaces the participant's input; [] = real input.
tOnset = NaN; tPress = NaN; tTrgOff = NaN; quit = 0; confirm = 0;
frame = 0; pressFrame = 0;
while ~quit && (pressFrame == 0 || frame < pressFrame + scr.fTrigger)
    frame = frame + 1;
    if pressFrame == 0
        [dDeg, confirm, quit, dial] = buttonCheck(io, dial);
        if ~isempty(simS)
            [dDeg, confirm] = simStep(simS, ang, frame);
        end
        if frame <= scr.fTrigger + 1
            confirm = 0;
        end
        if dDeg ~= 0
            ang = check360(ang + dDeg);
        end
    end
    valid = drawFcn(ang);
    if pressFrame == 0 && confirm && valid
        pressFrame = frame;
    end
    drawTrigger(scr, trigCode, pressFrame == 0 && frame <= scr.fTrigger, true);
    Screen('DrawingFinished', scr.win);
    vbl = Screen('Flip', scr.win);
    if frame == 1,          tOnset = vbl; end
    if frame == pressFrame, tPress = vbl; end
    if frame == scr.fTrigger + 1, tTrgOff = vbl; end
end
end

function [quit, dial, tOnset, tTrgOff] = waitForPress(scr, drawFcn, trigCode, io, dial, autoFrames)
% Show a message screen until confirm is pressed (or after autoFrames frames).
% tOnset / tTrgOff = flip times of the first frame and the first trigger-free frame.
dial = waitForRelease(io, dial);
frame = 0; confirm = 0; quit = 0; tOnset = NaN; tTrgOff = NaN;
while ~quit && ~confirm
    frame = frame + 1;
    [~, confirm, quit, dial] = buttonCheck(io, dial);
    if frame >= autoFrames
        confirm = 1;   % simulated button press
    end
    drawFcn();
    drawTrigger(scr, trigCode, frame <= scr.fTrigger, false);
    Screen('DrawingFinished', scr.win);
    vbl = Screen('Flip', scr.win);
    if frame == 1, tOnset = vbl; end
    if frame == scr.fTrigger + 1, tTrgOff = vbl; end
end
end

function quit = waitForOperator(scr, io)
% Simulation only: hold a screen until the experimenter presses SPACE or ENTER (ESC quits),
% so the MEG recording can be started before any trigger is sent.
startKeys = [io.ansKey, KbName('Return')];
KbReleaseWait;
quit = 0; go = 0;
while ~quit && ~go
    [~, ~, keyCode] = KbCheck();
    quit = double(keyCode(io.escapeKey));
    go   = any(keyCode(startKeys));
    DrawFormattedText(scr.win, 'SIMULATION', 'center', 150, scr.col.white);
    DrawFormattedText(scr.win, 'Start the MEG recording, then press SPACE to begin (ESC to quit)', 'center', 250, scr.col.white);
    drawTrigger(scr, scr.noTrg, false, false);   % trigger pixel and photodiode patch stay black
    Screen('DrawingFinished', scr.win);
    Screen('Flip', scr.win);
end
KbReleaseWait;
end

%% ---------- drawing ----------
function drawTrigger(scr, trigCode, on, flashPD)
if on
    Screen('FillRect', scr.win, trigCode, scr.trgRect);
else
    Screen('FillRect', scr.win, scr.noTrg, scr.trgRect);
end
if on && flashPD
    Screen('FillRect', scr.win, scr.pdOn, scr.pdRect);
else
    Screen('FillRect', scr.win, scr.pdOff, scr.pdRect);
end
end

function drawBackground(scr, fixColor, fixSize)
% grey disc + fixation dot
Screen('FillArc', scr.win, scr.col.grey, scr.bgRect, 0, 360);
Screen('FillOval', scr.win, fixColor, makeBox(scr.xc, scr.yc, fixSize));
end

function drawPlaceholders(scr, highlight)
% circle around every item; items listed in highlight are blue
for ii = 1:size(scr.stimCenter, 1)
    if ismember(ii, highlight)
        c = scr.col.blue;
    else
        c = scr.col.black;
    end
    Screen('FrameArc', scr.win, c, makeBox(scr.stimCenter(ii,1), scr.stimCenter(ii,2), scr.circR), 0, 360, scr.circW, []);
end
end

function drawDot(scr, loc, ang, color)
% dot on the rim of item loc at dial angle ang (clockwise from 12 o'clock)
r = scr.circR - scr.circW/2;
c = scr.stimCenter(loc, :);
Screen('FillOval', scr.win, color, makeBox(c(1) + r*sind(ang), c(2) - r*cosd(ang), scr.dotR));
end

function drawInstructions(scr)
DrawFormattedText(scr.win, 'Your task is to draw the top point of the cued/self-selected triangle', 'center', 150, scr.col.white);
DrawFormattedText(scr.win, 'Look at the fixation and press the button to continue', 'center', 250, scr.col.white);
Screen('FillOval', scr.win, scr.col.white, makeBox(scr.xc, scr.yc, scr.fixPix));
end

function drawEndScreen(scr)
Screen('TextSize', scr.win, 25);
DrawFormattedText(scr.win, 'You have completed this block.', 'center', scr.yc - 50, scr.col.white);
DrawFormattedText(scr.win, 'Press any button to stop this block and listen to the experimenter', 'center', scr.yc + 50, scr.col.white);
end

function drawStimulus(scr, ori)
drawBackground(scr, scr.col.black, scr.fixPix);
h = scr.triH/2; w = scr.triW/2;
for ii = 1:size(scr.stimCenter, 1)
    c = scr.stimCenter(ii, :);
    s = sind(ori(ii)); k = cosd(ori(ii));
    pts = [c(1) + h*s,         c(2) - h*k;          % tip (the reported point)
        c(1) - h*s - w*k,   c(2) + h*k - w*s;
        c(1) - h*s + w*k,   c(2) + h*k + w*s];
    Screen('FillPoly', scr.win, scr.col.black, pts);
end
drawPlaceholders(scr, []);
end

function drawMask(scr)
drawBackground(scr, scr.col.black, scr.fixPix);
for ii = 1:size(scr.stimCenter, 1)
    rect = makeBox(scr.stimCenter(ii,1), scr.stimCenter(ii,2), scr.circR);
    Screen('FillOval', scr.win, scr.col.black, rect);
    Screen('FillArc',  scr.win, scr.col.white, rect, 45, 90);
    Screen('FillArc',  scr.win, scr.col.white, rect, 225, 90);
end
end

function drawDelay(scr)
drawBackground(scr, scr.col.black, scr.fixPix);
drawPlaceholders(scr, []);
end

function drawCue(scr, highlight)
drawBackground(scr, scr.col.red, scr.fixLargePix);
drawPlaceholders(scr, highlight);
end

function valid = drawSelect(scr, ang, cond, cuedLoc, posAngles)
% self-selected: the item the dial points at turns blue (press only accepted on an item)
% retro-cue: the cued item stays blue
if cond == 2
    loc = angleToLoc(ang, posAngles);
else
    loc = cuedLoc;
end
drawBackground(scr, scr.col.green, scr.fixLargePix);
drawPlaceholders(scr, loc);
valid = loc > 0;
end

function valid = drawReport(scr, ang, loc)
drawBackground(scr, scr.col.green, scr.fixLargePix);
drawPlaceholders(scr, loc);
drawDot(scr, loc, ang, scr.col.white);
valid = true;
end

function drawFeedback(scr, loc, est, target, pts, totalPts)
drawBackground(scr, scr.col.black, scr.fixPix);
drawPlaceholders(scr, loc);
drawDot(scr, loc, est,    scr.col.white);   % response
drawDot(scr, loc, target, scr.col.green);   % correct answer
Screen('TextSize', scr.win, 20);
DrawFormattedText(scr.win, sprintf('+ %d pts', pts), 'center', scr.yc - 25, scr.col.black);
DrawFormattedText(scr.win, sprintf('Total pts: %d', totalPts), 'center', scr.yc + 35, scr.col.black);
end

function box = makeBox(x, y, r)
box = [x-r, y-r, x+r, y+r];
end

%% ---------- input ----------
function [dDeg, confirm, quit, dial] = buttonCheck(io, dial)
% dDeg   : rotation this frame in degrees (+ = clockwise)
% confirm: SPACE on the keyboard or a response-box button
% quit   : ESC
dDeg = 0; confirm = 0; quit = 0;
if io.simulate
    % simulated run: only ESC is read; rotation/confirm come from simStep
    [~, ~, keyCode] = KbCheck();
    quit = double(keyCode(io.escapeKey));
    return
end
if io.useDial
    % read all queued t/b taps since the last frame
    dial    = dial_poll(dial);
    dDeg    = dial.delta * 360 / dial.stepsPerTurn;
    quit    = any(dial.otherKeys == io.escapeKey);
    confirm = any(dial.otherKeys == io.ansKey);
else
    % keyboard: holding t / b rotates by io.increments deg per frame
    [~, ~, keyCode] = KbCheck();
    dDeg    = io.increments * (keyCode(io.cwKey) - keyCode(io.ccwKey));
    quit    = keyCode(io.escapeKey);
    confirm = keyCode(io.ansKey);
end
quit = double(quit); confirm = double(confirm);

if io.useButtonBox
    % response-box buttons (the dial itself has no button)
    Datapixx('RegWrRd');
    din = dec2bin(Datapixx('GetDinValues'), 24);
    % NOTE: assumes buttons are active-high (bit = 1 when pressed). Verify on the MEG button box.
    if any(din(end-9:end) == '1')
        confirm = 1;
    end
end
end

function dial = waitForRelease(io, dial)
% wait until no confirm button is held
confirm = 1;
while confirm
    [~, confirm, ~, dial] = buttonCheck(io, dial);
end
end

function loc = angleToLoc(ang, posAngles)
% item the dial angle points at (0 = none)
loc = find(ang > posAngles(:,1) & ang < posAngles(:,2), 1);
if isempty(loc), loc = 0; end
end

%% ---------- dial (Current Designs HHSC-1x1-DIAL + FIU-905) ----------
% Same behaviour as dial_open / dial_poll / dial_reset / dial_close in the
% lab's experiments/psychtoolbox/dial_test folder. Local functions take
% precedence over files on the path with the same name.
function dial = dial_open(stepsPerTurn)
KbName('UnifyKeyNames');
dial.stepsPerTurn = stepsPerTurn;
dial.keyT = KbName('t');   % clockwise step
dial.keyB = KbName('b');   % counter-clockwise step
dial.steps = 0; dial.delta = 0; dial.angle = 0;
dial.nT = 0; dial.nB = 0; dial.lastTapTime = NaN;
dial.otherKeys = [];
KbQueueCreate();           % default keyboard queue (covers all keyboards on Windows)
KbQueueStart();
KbQueueFlush([], 3);
try
    ListenChar(-1);        % keep dial taps out of the MATLAB console
catch
end
end

function dial = dial_poll(dial)
% call once per frame
dial.delta = 0; dial.otherKeys = [];
while KbEventAvail() > 0
    evt = KbEventGet();
    if ~evt.Pressed
        continue           % ignore key releases
    end
    if evt.Keycode == dial.keyT
        dial.delta = dial.delta + 1; dial.nT = dial.nT + 1; dial.lastTapTime = evt.Time;
    elseif evt.Keycode == dial.keyB
        dial.delta = dial.delta - 1; dial.nB = dial.nB + 1; dial.lastTapTime = evt.Time;
    else
        dial.otherKeys(end+1) = evt.Keycode;
    end
end
dial.steps = dial.steps + dial.delta;
dial.angle = mod(360 * dial.steps / dial.stepsPerTurn, 360);
end

function dial = dial_reset(dial)
KbQueueFlush([], 3);
dial.steps = 0; dial.delta = 0; dial.angle = 0; dial.otherKeys = [];
end

function dial_close(~)
try KbQueueRelease(); catch, end
try ListenChar(0);    catch, end
end

%% ---------- response simulation ----------
function s = simPlan(sim, rtRange, target, startAngle, avgFrame, fTrigger)
% Random parameters for one simulated response.
% rtRange = [min max] RT in s (e.g. [1 2] = 1 s + 0-1 s jitter).
r = @(lim) lim(1) + rand() * (lim(2) - lim(1));
s.target     = target;                                    % angle the simulated dial ends on
s.rt         = r(rtRange);                                % planned RT (s)
% press frame: screen onset is frame 1, so frame k is shown (k-1) frames after onset
s.rtFrame    = max(fTrigger + 2, round(s.rt * 1000 / avgFrame) + 1);
s.startFrame = min(round(r(sim.latencyRange) * 1000 / avgFrame), s.rtFrame - 2);
% turn fast enough to arrive before the planned press, so the RT is not stretched
dist         = abs(mod(target - startAngle + 180, 360) - 180);
s.speed      = max(r(sim.speedRange), dist / max(1, s.rtFrame - 1 - s.startFrame));
end

function [dDeg, confirm] = simStep(s, curAngle, frame)
% One frame of simulated input: turn toward s.target along the shortest way,
% press once the target is reached and the planned RT has passed.
dDeg = 0; confirm = 0;
d = mod(s.target - curAngle + 180, 360) - 180;   % signed distance, [-180, 180)
if frame >= s.startFrame && abs(d) > 1e-9
    dDeg = sign(d) * min(abs(d), s.speed);
end
if frame >= s.rtFrame && abs(d - dDeg) < 1e-6
    confirm = 1;
end
end

%% ---------- frame timing ----------
function avgFrame = measureFrameDuration(window)
% Measure the real flip interval by flipping repeatedly (same Screen('Flip')
% the task uses) and compare it with PTB's calibration and nominal rate.
% Returns the frame duration in ms: PTB's calibrated interval when the
% measurement agrees with it (within 2 %), else the median measured one.
nFlips   = 120;
nominalHz = Screen('FrameRate', window);            % what the OS reports (0 = unknown)
ifiPTB    = Screen('GetFlipInterval', window) * 1000; % PTB calibration (ms)

Screen('Flip', window);                              % sync to a fresh frame first
flipT = zeros(1, nFlips);
for k = 1:nFlips
    flipT(k) = Screen('Flip', window);
end
d = diff(flipT) * 1000;                              % ms between consecutive flips
avgFrame = median(d);
jitter   = std(d);

fprintf('\n*** Frame timing ***\n');
fprintf('  Nominal refresh rate     : %.2f Hz%s\n', nominalHz, ifelse(nominalHz == 0, ' (unknown)', ''));
fprintf('  PTB GetFlipInterval      : %.3f ms (%.2f Hz)\n', ifiPTB, 1000/ifiPTB);
fprintf('  Measured (%d flips)     : median %.3f ms (%.2f Hz), SD %.3f ms, range %.3f-%.3f ms\n', ...
    nFlips, avgFrame, 1000/avgFrame, jitter, min(d), max(d));

if nominalHz > 0 && abs(1000/nominalHz - avgFrame) / avgFrame > 0.05
    warning('Measured frame duration (%.2f ms) differs from the nominal refresh rate (%.2f Hz = %.2f ms). Using the measured value.', ...
        avgFrame, nominalHz, 1000/nominalHz);
end
if jitter > 0.1 * avgFrame || avgFrame < 4
    warning(['Flip timing is irregular or too fast (median %.2f ms, SD %.2f ms): flips may not be ' ...
        'synchronised to the display refresh. Epoch durations will be unreliable on this setup.'], avgFrame, jitter);
end
if abs(ifiPTB - avgFrame) / avgFrame < 0.02
    avgFrame = ifiPTB;   % same display mode: PTB's calibrated interval is more precise than the median of 120 flips
end
fprintf('  Using %.3f ms per frame\n\n', avgFrame);
end

%% ---------- angles ----------
function d = checkError(d)
% wrap a signed angular difference into (-180, 180]
% (e.g. 270 -> -90, -270 -> 90, 190 -> -170)
d = mod(d + 180, 360) - 180;
d(d == -180) = 180;
end

function d = check360(d)
% wrap an angle into (0, 360]
d(d > 360)  = d(d > 360) - 360;
d(d <= 0)   = d(d <= 0) + 360;
end

%% ---------- data, eye tracker, cleanup ----------
function writeRow(fid, values, delim)
% write one row; numbers are formatted with num2str. delim: ',' (default) or a tab
if nargin < 3, delim = ','; end
for ii = 1:numel(values)
    if isnumeric(values{ii})
        values{ii} = num2str(values{ii});
    end
end
fprintf(fid, '%s\n', strjoin(values, delim));
end


function writeEventsFile(trgFile, eventsFile)
% meg/<base>_events.tsv from the trigger log: every column of the log, with the lab's standard columns in front
T = readtable(trgFile, 'TextType', 'string');
if height(T) == 0, return; end                 % no trigger was sent: no events file
on = @(v, bit) double(bitand(v, bit) > 0);
T.onset       = repmat("n/a", height(T), 1);   % time in the recording: filled during preprocessing
T.duration         = round([diff(T.OnsetAbs); NaN], 6);   % s: each screen lasts until the next trigger
T.trigger_duration = T.DurationMs / 1000;                 % s: how long the trigger code was held
T.trial_type  = T.Event;
T.value       = on(T.TrigR,4) + 2*on(T.TrigR,16) + 4*on(T.TrigR,64) + 8*on(T.TrigG,1) + ...
    16*on(T.TrigG,4) + 32*on(T.TrigG,16) + 64*on(T.TrigG,64) + 128*on(T.TrigB,1);
T.stim_time   = T.OnsetAbs;
T.trial_index = T.Trial;
T = movevars(T, {'onset','duration','trial_type','value','stim_time','trial_index'}, 'Before', 1);
writetable(T, eventsFile, 'FileType', 'text', 'Delimiter', '\t');
txt = regexprep(fileread(eventsFile), '(?<=\t)NaN(?=\t|\r?\n)', 'n/a');   % BIDS: a missing value is n/a
fid = fopen(eventsFile, 'w'); fwrite(fid, txt); fclose(fid);
end

function logTrigger(fidTrg, subjInfo, trial, cond, eventName, code, tOn, tOff, exptStart)
% write one row of the trigger log.
%   TrigR/G/B   = 8-bit pixel value (0-255) of the trigger pixel read by DataPixx
%   MEGChannels = MEG trigger channels (224-231) that this value turns on
%   OnsetAbs    = GetSecs time of the first frame with the trigger (s)
%   OnsetRel / OffsetRel = s relative to expStart, the same zero as the
%                 behavioural CSV (so exp_start itself is about -5 s)
%   OffsetRel   = first frame without the trigger (NaN if the screen ended first)
if isnan(tOn), return; end
rgb = round(code(:)' * 255);   % SetupTriggers stores codes as value/255
if ~any(rgb), return; end
writeRow(fidTrg, [subjInfo, {trial, cond, eventName, rgb(1), rgb(2), rgb(3), ...
    trgChannels(rgb), sprintf('%.6f', tOn), sprintf('%.6f', tOn - exptStart), ...
    sprintf('%.6f', tOff - exptStart), round((tOff - tOn) * 1000)}]);
end

function ch = trgChannels(rgb)
% MEG trigger channels coded by an 8-bit RGB trigger value (see SetupTriggers.m)
bits = [ ...   % [RGB index, bit value, channel]
    1  4 224; 1 16 225; 1 64 226; ...
    2  1 227; 2  4 228; 2 16 229; 2 64 230; ...
    3  1 231];
on = arrayfun(@(k) bitand(rgb(bits(k,1)), bits(k,2)) > 0, 1:size(bits,1));
ch = strjoin(arrayfun(@num2str, bits(on,3)', 'UniformOutput', false), '+');
end

function v = trgValue(code)
% the number (1-255) that the MEG trigger lines 224-231 show for an RGB trigger
% code of SetupTriggers.m (the "value" column of the events file)
rgb  = round(code(:)' * 255);
bits = [1 4; 1 16; 1 64; 2 1; 2 4; 2 16; 2 64; 3 1];   % [RGB index, bit value] of lines 224 ... 231
v = 0;
for k = 1:size(bits, 1)
    v = v + 2^(k-1) * (bitand(rgb(bits(k,1)), bits(k,2)) > 0);
end
end

function eyeStatus(eyeTracker, trial, nTrials, label)
if eyeTracker && Eyelink('NewFloatSampleAvailable') > 0
    Eyelink('command', 'record_status_message "TRIAL %d/%d /%s"', trial, nTrials, label);
    Eyelink('Message', 'xDAT %d ', 1);
end
end

function initEyeTracker(window, bgColor)
el = EyelinkInitDefaults(window);
el.backgroundcolour        = bgColor;
el.msgfontcolour           = WhiteIndex(el.window);
el.imgtitlecolour          = WhiteIndex(el.window);
el.targetbeep              = 0;
el.calibrationtargetcolour = WhiteIndex(el.window);
el.calibrationtargetsize   = 1;
el.calibrationtargetwidth  = 0.5;
el.displayCalResults       = 1;
el.eyeimgsize              = 30;
EyelinkUpdateDefaults(el);
if ~EyelinkInit(0, 1)
    error('Eyelink Init aborted.');
end
[~, vs] = Eyelink('GetTrackerVersion');
fprintf('Running experiment on a ''%s'' tracker.\n', vs);

% Tell the tracker the real screen size; otherwise the host keeps its
% previous resolution and the calibration targets end up squeezed into
% the top-left part of the screen.
[winW, winH] = Screen('WindowSize', window);
Eyelink('command', 'screen_pixel_coords = %ld %ld %ld %ld', 0, 0, winW-1, winH-1);
Eyelink('message', 'DISPLAY_COORDS %ld %ld %ld %ld', 0, 0, winW-1, winH-1);   % for DataViewer
Eyelink('command', 'calibration_type = HV9');
% same as the lab's MGS MEG script; increase (e.g. 0.7) if stimuli extend beyond the calibrated area
Eyelink('command', 'calibration_area_proportion = 0.5 0.5');
Eyelink('command', 'validation_area_proportion = 0.5 0.5');
Eyelink('command', 'file_event_filter = LEFT,RIGHT,FIXATION,SACCADE,BLINK,MESSAGE,BUTTON');
Eyelink('command', 'link_sample_data  = LEFT,RIGHT,GAZE,AREA');
Eyelink('command', 'link_event_data = GAZE,GAZERES,HREF,AREA,VELOCITY');
Eyelink('command', 'link_event_filter = LEFT,RIGHT,FIXATION,BLINK,SACCADE,BUTTON');
EyelinkDoTrackerSetup(el);
WaitSecs(0.1);
end

function cleanupExperiment(dial, useDatapixx)
% release input devices, close DataPixx and the screen (safe to call after a crash)
if ~isempty(dial)
    dial_close(dial);
end
ListenChar(0);
if useDatapixx
    try
        Datapixx('RegWrRd');
        Datapixx('StopAllSchedules');
        Datapixx('DisablePixelMode');
        Datapixx('RegWrRd');
        Datapixx('Close');
    catch
    end
end
Priority(0);
ShowCursor;
sca;
end


function opts = runOptionsDialog()
% start-up window: text boxes for subject info, checkboxes for run options.
% Returns [] if the window is cancelled or closed.
opts = [];
W = 460; H = 470;
fig = figure('Name', 'MEG metacog - run setup', 'NumberTitle', 'off', ...
    'MenuBar', 'none', 'ToolBar', 'none', 'Resize', 'off', ...
    'Units', 'pixels', 'Position', [0 0 W H], 'WindowStyle', 'modal', ...
    'Color', [0.94 0.94 0.94], 'UserData', 'cancel', ...
    'CloseRequestFcn', @(src, ~) uiresume(src));
movegui(fig, 'center');
bg = get(fig, 'Color');

uicontrol(fig, 'Style', 'text', 'String', 'Please get the experimenter to fill this in', ...
    'Position', [20 H-40 W-40 22], 'FontSize', 11, 'FontWeight', 'bold', ...
    'BackgroundColor', bg, 'HorizontalAlignment', 'left');

% --- subject info ---
labels  = {'Subject Code:', 'Session:', 'Run:', 'Age:'};
defs    = {'101', '1', '1', '20'};
fields  = {'subject', 'session', 'run', 'age'};
y = H - 80;
for ii = 1:numel(labels)
    uicontrol(fig, 'Style', 'text', 'String', labels{ii}, 'Position', [20 y 120 20], ...
        'BackgroundColor', bg, 'HorizontalAlignment', 'left', 'FontSize', 10);
    h.(fields{ii}) = uicontrol(fig, 'Style', 'edit', 'String', defs{ii}, ...
        'Position', [150 y-2 150 24], 'BackgroundColor', 'w', 'FontSize', 10);
    y = y - 34;
end
uicontrol(fig, 'Style', 'text', 'String', 'Gender:', 'Position', [20 y 120 20], ...
    'BackgroundColor', bg, 'HorizontalAlignment', 'left', 'FontSize', 10);
h.gender = uicontrol(fig, 'Style', 'popupmenu', 'String', {'female', 'male', 'other'}, ...
    'Value', 1, 'Position', [150 y-2 150 24], 'FontSize', 10);
y = y - 44;

% --- run options (checkboxes) ---
uicontrol(fig, 'Style', 'text', 'String', 'Run options', 'Position', [20 y W-40 20], ...
    'BackgroundColor', bg, 'HorizontalAlignment', 'left', 'FontSize', 10, 'FontWeight', 'bold');
y = y - 28;
boxes = { ...
    'ownComputer', 'Testing on my own computer (not the MEG room)',          0; ...
    'datapixx',   'Use DataPixx (triggers + response box)',                  1; ...
    'eyeTracker', 'Eye tracker (EyeLink)',                                   0; ...
    'dial',       'Dial + response box (unchecked = keyboard t/b + space)',  1; ...
    'simulate',   'Simulate responses (no participant)',                     0};
for ii = 1:size(boxes, 1)
    h.(boxes{ii,1}) = uicontrol(fig, 'Style', 'checkbox', 'String', boxes{ii,2}, ...
        'Value', boxes{ii,3}, 'Position', [30 y W-60 22], 'BackgroundColor', bg, 'FontSize', 10);
    y = y - 28;
end
set(h.simulate, 'Callback', @(~, ~) simulateChanged(h));
% the Run field shows the next free run of the subject and session typed (now, and when they change)
set([h.subject h.session], 'Callback', @(~, ~) showNextRun(h));
showNextRun(h);

% --- buttons ---
uicontrol(fig, 'Style', 'pushbutton', 'String', 'Cancel', 'Position', [W-220 20 90 32], ...
    'FontSize', 10, 'Callback', @(~, ~) uiresume(fig));
uicontrol(fig, 'Style', 'pushbutton', 'String', 'Start', 'Position', [W-115 20 90 32], ...
    'FontSize', 10, 'FontWeight', 'bold', 'Callback', @(~, ~) runOptionsOK(fig, h));

uiwait(fig);
if ishandle(fig) && strcmp(get(fig, 'UserData'), 'ok')
    opts.subject    = strtrim(get(h.subject, 'String'));
    opts.session    = strtrim(get(h.session, 'String'));
    opts.run        = strtrim(get(h.run, 'String'));
    opts.age        = strtrim(get(h.age, 'String'));
    genders         = get(h.gender, 'String');
    opts.gender     = genders{get(h.gender, 'Value')};
    opts.ownComputer = get(h.ownComputer, 'Value');
    opts.datapixx   = get(h.datapixx, 'Value');
    opts.eyeTracker = get(h.eyeTracker, 'Value');
    opts.dial       = get(h.dial, 'Value');
    opts.simulate   = get(h.simulate, 'Value');
end
if ishandle(fig)
    delete(fig);
end
end

function runOptionsOK(fig, h)
% check the typed fields before closing the start-up window
subj = strtrim(get(h.subject, 'String'));
sess = strtrim(get(h.session, 'String'));
runN = str2double(get(h.run, 'String'));
ageN = str2double(get(h.age, 'String'));
if isempty(subj) || isempty(sess) || isnan(runN) || isnan(ageN) || runN < 1 || runN ~= round(runN)
    uiwait(errordlg('Subject and Session must be filled in; Run and Age must be numbers (Run: 1, 2, 3, ...).', 'Input error', 'modal'));
    return
end

% a run that already has a behaviour file cannot be used again: put the next free number in the Run field
[runsDone, subLabel, sessLabel] = savedRuns(subj, sess, get(h.simulate, 'Value'));
if ismember(runN, runsDone)
    nextRun = max(runsDone) + 1;
    set(h.run, 'String', num2str(nextRun));
    uiwait(warndlg(sprintf(['Run %02d of sub-%s ses-%s is already saved.\n' ...
        'The run number was changed to %02d. Check it and press Start again.'], ...
        runN, subLabel, sessLabel, nextRun), 'Run already exists', 'modal'));
    return
end
set(fig, 'UserData', 'ok');
uiresume(fig);
end

function [runsDone, subLabel, sessLabel] = savedRuns(subj, sess, simulate)
% run numbers of this subject and session that already have a behaviour file
% (Data/, or data_test/ for a simulated run), and the labels used in the file names
subLabel  = subj;
sessLabel = sess;
if ~isnan(str2double(subj)), subLabel  = sprintf('%03d', str2double(subj)); end
if ~isnan(str2double(sess)), sessLabel = sprintf('%02d', str2double(sess)); end
if simulate, dataRoot = 'data_test'; else, dataRoot = 'Data'; end
behDir   = [fileparts(mfilename('fullpath')) filesep dataRoot filesep 'sub-' subLabel filesep 'ses-' sessLabel filesep 'beh' filesep];
prefix   = sprintf('sub-%s_ses-%s_task-mswm_run-', subLabel, sessLabel);
saved    = dir([behDir prefix '*_beh.tsv']);
runsDone = cellfun(@(name) sscanf(name, [prefix '%d']), {saved.name});
end

function showNextRun(h)
% put the next free run number of the subject and session typed in the Run field
subj = strtrim(get(h.subject, 'String'));
sess = strtrim(get(h.session, 'String'));
if isempty(subj) || isempty(sess), return; end
runsDone = savedRuns(subj, sess, get(h.simulate, 'Value'));
set(h.run, 'String', num2str(max([0 runsDone]) + 1));
end

function simulateChanged(h)
% simulation never uses the dial (greyed out while Simulate is ticked) and is
% saved under data_test, which has its own run numbers
set(h.dial, 'Enable', ifelse(get(h.simulate, 'Value'), 'off', 'on'));
showNextRun(h);
end

function out = ifelse(cond, a, b)
if cond, out = a; else, out = b; end
end
