

close all; clear all;
% get the path of the script
scriptpath = mfilename('fullpath');
scriptname = mfilename();
mainPath = scriptpath(1:length(scriptpath)-length(scriptname));
% test Ying
% test again Ying
% experiment name
expt = 'MetaCog_MEG';
% whether it is in debug (change durations to save time)
debug = 0;
% whether dial will be used (0 = use the Current Designs HHSC-1x1-DIAL via FIU-905)
% The FIU-905 shows up as a USB keyboard: each clockwise step = 't' tap,
% each counter-clockwise step = 'b' tap. The dial has NO button, so the
% confirm press comes from the response box (DataPixx DIN) or SPACE.
% BEFORE THE SESSION (gain setup): connect dial + fibre, keep turning the dial
% while plugging in the 905 USB, keep turning a few s, then check with dial_dot_demo.
no_dial = 0;
dialStepsPerTurn = 360;   % nominal 1 deg/step; verify with dial_dot_demo and change if needed
% whether eyetracker is used
eyeTracker = 0;

% ===== MEG related parameters =====
if debug == 1
    screenNumber = 0; % 2 in the MEG room
    p.usedatapixx = 0;               % debug = 0; actual experiment = 1
    p.meg_trigger_duration = 1000;   % shorter than every debug epoch (2000 ms) so triggers return to 0
    trg.trigger_test = 1;   % 0 = voxel size = 1（actual experiment）；1 = voxel size = 50x50（debug）
    viewDist = 88; % need to adjust
else
    p.usedatapixx = 1;
    p.meg_trigger_duration = 30;     % must be shorter than the shortest epoch (mask = 50 ms)
    trg.trigger_test = 0;   % 0 = voxel size = 1（actual experiment）；1 = voxel size = 50x50（debug）
    screenNumber = 2; % 2 in the MEG room
    viewDist = 88; % need to adjust
end
p.photodiode.on_color  = [1 1 1];       % white (normalized colors)
p.photodiode.off_color = [0 0 0];       % black
% =========================

% set font
sel_font = 'Courier New';

% set maximum bonus
maxBonus = 6;
total_pts = 0; TR = 750;
increments = 2;

try
%% Get subject information and save it
input = 0; quit = 0;
while input  == 0 && quit == 0
    prompt = {'Subject Code:','Session:','Run:','Gender:','Age:'};
    titlen = 'Welcome! Please get the experimenter to input the following:';
    dims = [1 100];
    definput = {'101','1','1', 'female', '20'};
    answer = inputdlg(prompt,titlen,dims,definput);
    try
        subject = answer{1};
        session = answer{2};
        run = answer{3};
        runNum = str2double(run);
        gender = answer{4};
        age = answer{5};
        input = 1;
    catch
        quit = 1;
        disp('Error with input. Try again.')
    end
end

if exist('subjectMat.mat')
    load('subjectMat.mat');
else
    subjectMat = table({},[],[],[],{},[],[],[],'VariableNames',{'Expt','Subject','Session','Run', 'Gender', 'Age', 'TotalPts', 'Bonus'});
    save('subjectMat.mat','subjectMat')
end

dataPath = strcat(mainPath,'Data/Subj',subject,'/Session',session,'/');
if exist(dataPath,'dir')==0
    mkdir(dataPath)
end

filename = sprintf('%s_%s_%s_%02d_%s', expt, subject, session, runNum, datestr(now,'ddmmmyy_HHMM'));
csvname = strcat(dataPath,filename,'.csv');
bevID = fopen(csvname,'w');
headerString = 'Subject,Session,Run,Trial,CueCondition,Stim1,Stim2,Stim3,probeLoc,SelectedPosAngle,Target,Estimate,SelRT,RT,Error,Points,totalPoints,tFix,tStim,tMask,tISI,tCue,tDelay,tFeedback,tITI,avgFrame,expStart,fixStart,stimStart,MaskStart,ISIStart,cueStart,delayStart,probeSelStart,probeSelEnd,oriRespStart,oriRespEnd,feedStart,feedEnd,ITIStart,ITIEnd,variableTiming\n';
fprintf(bevID,headerString); file_closed = 0;

%% task map
nTrials = 24;
nBlock = 1;
Cond = repmat([1:2]', nTrials*nBlock/2, 1);
ProbeLoc = repmat([1,0,1,0,2,0,2,0,3,0,3,0]', nTrials*nBlock/(4*3), 1);
AllCond = [Cond, ProbeLoc];
idx = randperm(nTrials*nBlock)';
AllCond = AllCond(idx,:);
save([dataPath, sprintf('Subj%s_%s_run%02d_taskMap_%s.mat', subject, session, runNum, datestr(now,'ddmmmyy_HHMM'))], 'AllCond');

%% set experiment parameters
texpstart = 5000;
tfix = 500;
tstim = 300;
tmask = 50;
tISI = 250;
tfeedback = 750;
itiOptions = [2250, 3000, 3750];
tcue = 3000;
tdelay = 3000;
tselect = 100000;
treport = 100000;

itiValues = repmat(itiOptions', nTrials/numel(itiOptions),1);
itiValues = itiValues(randperm(nTrials));

white = [1,1,1]; black = [0,0,0]; grey = [0.5,0.5,0.5]; unselected_grey = [0.7,0.7,0.7];
red = [1,0,0]; green = [0,1,0]; conf_grey = [0.7 0.7 0.7]; blue = [0,0,1];

orientation = 20:40:360;
jitter = 5;


%% display setup
PsychDefaultSetup(2);

[screenXpixels, screenYpixels] = Screen('WindowSize',screenNumber);
[screenWidth, screenHeight] = Screen('DisplaySize',screenNumber);
if debug == 0
    Screen('Preference', 'SkipSyncTests', 1);
    [window, windowRect] = PsychImaging('OpenWindow', screenNumber, black);
else
    Screen('Preference', 'SkipSyncTests', 2);
    [window, windowRect] = PsychImaging('OpenWindow', screenNumber, black);
end

[xCenter, yCenter] = RectCenter(windowRect);
topPriorityLevel = MaxPriority(window);

Screen('BlendFunction', window, 'GL_ONE', 'GL_ZERO');
Screen('Preference', 'TextRenderer', 1);
Screen('TextSize', window, 25);
Screen('TextFont', window, sel_font,1);
Priority(topPriorityLevel);

% ===== initialize triggers（using SetupTriggers）=====
trg.noTrg = [0 0 0];
trg.visible = (p.usedatapixx == 0) && (trg.trigger_test == 1);   % bright patch only when no real triggers are sent
trg = SetupTriggers(trg, [screenXpixels, screenYpixels]);
trg_rect = trg.centeredRect_trigger;
pd_rect  = trg.centeredRect_photoDiode;
% =================================================


%% task set up
frameRate = round(FrameRate(window));
avgFrame = 1000/frameRate;
fexpstart = round(texpstart/avgFrame);
ffix = round(tfix/avgFrame);
fstim = round(tstim/avgFrame);
fmask = round (tmask/avgFrame);
fISI = round(tISI/avgFrame);
fcue = round(tcue/avgFrame);
fdelay = round(tdelay/avgFrame);
fselect = round(tselect/avgFrame);
freport = round(treport/avgFrame);
ffeedback = round(tfeedback/avgFrame);

fTrigger = max(1, round(p.meg_trigger_duration/avgFrame));
% make sure every fixed-duration epoch has at least one trigger-free frame,
% so consecutive triggers are separated by a return to 0
minEpochFrames = min([ffix fstim fmask fISI fcue fdelay ffeedback]);
if fTrigger >= minEpochFrames
    fTrigger = max(1, minEpochFrames - 1);
    warning('Trigger duration shortened to %d frame(s) to leave a gap before the next trigger.', fTrigger);
end

% calculate the size in pixel in MEG experiment with the actual size in
% the scanner
fixSize = 0.1325;
fixSizeLarge = 0.1988;
dotDiameter = 0.3313;
StimDiameter = 3.9755;
CircleDiameter = 3.9755;
stimCenterDist = 3.9755;
CircWidth = 0.1656;
CuedCircWidth = 0.2650;

screenHeight = screenHeight/10;
deg_height = atand(screenHeight/2 / viewDist) * 2;
degToPixY = screenYpixels / deg_height;

fixSizePix = fixSize * degToPixY;
fixSizeLargePix = fixSizeLarge * degToPixY;

dotDiameterPix = dotDiameter * degToPixY;
StimDiameterPix = StimDiameter*degToPixY;

CircWidth = CircWidth* degToPixY;
CuedCircWidth = CuedCircWidth * degToPixY;

CircleDiameterPix = CircleDiameter*degToPixY;
stimCenterDistPix = stimCenterDist*degToPixY;

%%
setSize = 3;
offSet = 45;
arrangementCenter = [xCenter, yCenter];
maxError = 50;
maxPoints = 10;
for i = 1:setSize
    [x, y] = pol2cart(deg2rad((i-1)*(360/setSize) + offSet), stimCenterDistPix);
    stimCenter(i,:) = [arrangementCenter(1) + x, arrangementCenter(2) - y];
end

AngleSpace = 10;

PosAngles = [45-atand(CircleDiameter/2/stimCenterDist)-AngleSpace, 45+atand(CircleDiameter/2/stimCenterDist)+AngleSpace; ...
    285-atand(CircleDiameter/2/stimCenterDist)-AngleSpace, mod(285+atand(CircleDiameter/2/stimCenterDist)+AngleSpace,360); ...
    165-atand(CircleDiameter/2/stimCenterDist)-AngleSpace, 165+atand(CircleDiameter/2/stimCenterDist)+AngleSpace];

[NoPlaceHolderAngles,~] = setdiff(1:360, [round(PosAngles(1,1)):round(PosAngles(1,2)), round(PosAngles(2,1)):round(PosAngles(2,2)), round(PosAngles(3,1)):round(PosAngles(3,2))]);

TriAngWidth = 3;
TriAngWidthPix = TriAngWidth*degToPixY - 2*CircWidth;
TriAngHeight = ((StimDiameter/2).^2 - (TriAngWidth/2).^2).^0.5 + StimDiameter/2;
TriAngHeightPix = TriAngHeight*degToPixY - 2*CircWidth;

%% Input devices
KbName('UnifyKeyNames');
io.cwKey      = KbName('t');       % dial clockwise step / keyboard clockwise
io.ccwKey     = KbName('b');       % dial counter-clockwise step / keyboard counter-clockwise
io.escapeKey  = KbName('ESCAPE');
io.ansKey     = KbName('space');
io.no_dial    = no_dial;
io.useButtonBox = (no_dial == 0) && (p.usedatapixx == 1);   % with the dial, confirm = response-box button (DataPixx DIN); needs DataPixx open
io.increments = increments;        % deg per frame when a keyboard key is held (no_dial = 1)

if no_dial == 0
    % Dial taps are ~1 ms long, so KbCheck misses them: read them with a
    % keyboard queue instead (one queue per keyboard -> ESC/SPACE are read
    % from dial.otherKeys, not KbCheck). Note: the operator keyboard's t/b
    % keys also count as dial steps.
    dial = dial_open(dialStepsPerTurn);   % also calls ListenChar(-1)
else
    dial = [];
    ListenChar(2);
end

InitializePsychSound(1);



%% initialize Eye tracker (need to check the eyetracker in MEG experiment)
if eyeTracker == 1
    eyeDir = strcat(mainPath,'Data/Subj',subject,'/Session',session,'/Eye/');
    if exist(eyeDir,'file') == 0
       mkdir(eyeDir);
    end
    initEyeTracker_costomCalTargets(eyeTracker,window,black);
    edfFile_thisRun = sprintf('M%s%s%02d.edf', subject, session, runNum);   % EyeLink host needs <= 8 chars before .edf
    Eyelink('openfile',edfFile_thisRun);
end

%% DataPixx
Priority(topPriorityLevel);
HideCursor();

if p.usedatapixx == 1
    Datapixx('Open');
    Datapixx('EnablePixelMode');
    Datapixx('RegWrRd');
end

%% Instructions
[~,confirm,quit,dial] = buttonCheck(io,dial);
while confirm == 1
    [~,confirm,quit,dial] = buttonCheck(io,dial);
end

while (quit == 0) && (confirm ==0)
    [~,confirm,quit,dial] = buttonCheck(io,dial);
    DrawFormattedText(window, 'Your task is to draw the top point of the cued/self-selected triangle', 'center', 150, white);
    DrawFormattedText(window, 'Look at the fixation and press the button to continue', 'center', 250, white);
    Screen('FillOval', window, white, makeBox(xCenter,yCenter,fixSizePix));
    Screen('FillRect', window, trg.noTrg, trg_rect);
    Screen('FillRect', window, p.photodiode.off_color, pd_rect);
    Screen('DrawingFinished', window);
    Screen('Flip', window);
end
confirm = 0;

%% a long ITI before the first trial of the actual experiment 
if eyeTracker == 1
    Eyelink('Message','xDAT %i', 110);
    Eyelink('StartRecording');
end

frame = 0;
while  (quit == 0) && (frame < fexpstart)
    frame = frame + 1;
    [~,~,quit,dial] = buttonCheck(io,dial);
    Screen('FillArc',window,grey,[xCenter-yCenter, 0, xCenter+yCenter, 2*yCenter],0,360);
    Screen('FillOval', window, white, makeBox(xCenter,yCenter,fixSizePix));
    if frame <= fTrigger
        Screen('FillRect', window, trg.exp_start, trg_rect);   % run-start trigger
    else
        Screen('FillRect', window, trg.noTrg, trg_rect);
    end
    Screen('FillRect', window, p.photodiode.off_color, pd_rect);
    Screen('DrawingFinished', window);
    vbl = Screen('Flip', window);
end

exptStart = vbl;
%% ================= main experiment =================
for trial = 1:nTrials

    % ===== the trial condition in current trial (for selecting trigger's color)=====
    trgID = AllCond(trial,1);   % 1 = retro-cue, 2 = self-report
    % ========================================================

    %% fixation
    if eyeTracker == 1
        if Eyelink('NewFloatSampleAvailable') > 0
            Eyelink('command', 'record_status_message "TRIAL %d/%d /fixation"', trial, nTrials);
            Eyelink('Message', 'xDAT %d ', 1);
        end
    end
    frame = 0; fixStart = 0;
    while  (quit == 0) && (frame < ffix)
        frame = frame + 1;
        [~,~,quit,dial] = buttonCheck(io,dial);
        Screen('FillArc',window,grey,[xCenter-yCenter, 0, xCenter+yCenter, 2*yCenter],0,360);
        Screen('FillOval', window, black, makeBox(xCenter,yCenter,fixSizePix));
        if frame <= fTrigger
            Screen('FillRect', window, trg.fix_ons{trgID}, trg_rect);
            Screen('FillRect', window, p.photodiode.on_color, pd_rect);
        else
            Screen('FillRect', window, trg.noTrg, trg_rect);
            Screen('FillRect', window, p.photodiode.off_color, pd_rect);
        end
        Screen('DrawingFinished', window);
        vbl = Screen('Flip', window);
        if fixStart == 0
            fixStart  = vbl - exptStart; tbegin = GetSecs;
        end
    end

    %% stim
    if eyeTracker == 1
        if Eyelink('NewFloatSampleAvailable') > 0
            Eyelink('command', 'record_status_message "TRIAL %d/%d /stimuli"', trial, nTrials);
            Eyelink('Message', 'xDAT %d ', 1);
        end
    end
    OriIdx = randperm(length(orientation));
    iOrientation = [orientation(OriIdx(1))+jitter*rand(), ...
            orientation(OriIdx(2))+jitter*rand(), ...
            orientation(OriIdx(3))+jitter*rand()];
    frame = 0; stimStart = 0;
    while  (quit == 0) && (frame < fstim)
        frame = frame + 1;
        [~,~,quit,dial] = buttonCheck(io,dial);
        Screen('FillArc',window,grey,[xCenter-yCenter, 0, xCenter+yCenter, 2*yCenter],0,360);
        Screen('FillOval', window, black, makeBox(xCenter,yCenter,fixSizePix));
        for ii = 1:3
            iCenter = stimCenter(ii,:);
            iangle = deg2rad(iOrientation(ii));
            drawPoints = [iCenter(1)+TriAngHeightPix/2*sin(iangle),iCenter(2)-TriAngHeightPix/2*cos(iangle); ...
                    iCenter(1)-TriAngHeightPix/2*sin(iangle)-TriAngWidthPix/2*cos(iangle),iCenter(2)+TriAngHeightPix/2*cos(iangle)-TriAngWidthPix/2*sin(iangle); ...
                    iCenter(1)-TriAngHeightPix/2*sin(iangle)+TriAngWidthPix/2*cos(iangle),iCenter(2)+TriAngHeightPix/2*cos(iangle)+TriAngWidthPix/2*sin(iangle)];
            Screen('FillPoly', window, black, drawPoints);
            Screen('FrameArc',window,black,makeBox(stimCenter(ii,1), stimCenter(ii,2), StimDiameterPix/2),0,360,CircWidth,[]);
        end
        if frame <= fTrigger
            Screen('FillRect', window, trg.stim_ons{trgID}, trg_rect);
            Screen('FillRect', window, p.photodiode.on_color, pd_rect);
        else
            Screen('FillRect', window, trg.noTrg, trg_rect);
            Screen('FillRect', window, p.photodiode.off_color, pd_rect);
        end
        Screen('DrawingFinished', window);
        vbl = Screen('Flip', window);
        if stimStart == 0
            stimStart  = vbl - exptStart; tbegin = GetSecs;
        end
    end

    %% Mask
    if eyeTracker == 1
        if Eyelink('NewFloatSampleAvailable') > 0
            Eyelink('command', 'record_status_message "TRIAL %d/%d /ISI"', trial, nTrials);
            Eyelink('Message', 'xDAT %d ', 1);
        end
    end
    frame = 0; MaskStart = 0;
    while (quit == 0) && (frame < fmask)
        frame = frame + 1;
        [~,~,quit,dial] = buttonCheck(io,dial);
        Screen('FillArc',window,grey,[xCenter-yCenter, 0, xCenter+yCenter, 2*yCenter],0,360);
        Screen('FillOval', window, black, makeBox(xCenter,yCenter,fixSizePix));
        maskRadiusPix = CircleDiameterPix / 2;
        maskColor = black;
        sectorColor = white;
        for i = 1:size(stimCenter, 1)
            currentCenter = stimCenter(i, :);
            maskRect = [currentCenter(1) - maskRadiusPix, currentCenter(2) - maskRadiusPix, ...
                    currentCenter(1) + maskRadiusPix, currentCenter(2) + maskRadiusPix];
            Screen('FillOval', window, maskColor, maskRect);
            Screen('FillArc', window, sectorColor, maskRect, 45, 90);
            Screen('FillArc', window, sectorColor, maskRect, 225, 90);
        end
        if frame <= fTrigger
            Screen('FillRect', window, trg.mask_ons{trgID}, trg_rect);
            Screen('FillRect', window, p.photodiode.on_color, pd_rect);
        else
            Screen('FillRect', window, trg.noTrg, trg_rect);
            Screen('FillRect', window, p.photodiode.off_color, pd_rect);
        end
        Screen('DrawingFinished', window);
        vbl = Screen('Flip', window);
        if MaskStart == 0
            MaskStart = vbl - exptStart;
        end
    end

    %% ISI
    if eyeTracker == 1
        if Eyelink('NewFloatSampleAvailable') > 0
            Eyelink('command', 'record_status_message "TRIAL %d/%d /ISI"', trial, nTrials);
            Eyelink('Message', 'xDAT %d ', 1);
        end
    end
    frame = 0; ISIStart = 0;
    while  (quit == 0) && (frame < fISI)
        frame = frame + 1;
        [~,~,quit,dial] = buttonCheck(io,dial);
        Screen('FillArc',window,grey,[xCenter-yCenter, 0, xCenter+yCenter, 2*yCenter],0,360);
        Screen('FillOval', window, black, makeBox(xCenter,yCenter,fixSizePix));
        for ii = 1:3
            Screen('FrameArc',window,black,makeBox(stimCenter(ii,1), stimCenter(ii,2), CircleDiameterPix/2),0,360,CircWidth,[]);
        end
        if frame <= fTrigger
            Screen('FillRect', window, trg.ISI_ons{trgID}, trg_rect);
            Screen('FillRect', window, p.photodiode.on_color, pd_rect);
        else
            Screen('FillRect', window, trg.noTrg, trg_rect);
            Screen('FillRect', window, p.photodiode.off_color, pd_rect);
        end
        Screen('DrawingFinished', window);
        vbl = Screen('Flip', window);
        if ISIStart == 0
            ISIStart  = vbl - exptStart;
        end
    end

    %% Cue
    if eyeTracker == 1
        if Eyelink('NewFloatSampleAvailable') > 0
            Eyelink('command', 'record_status_message "TRIAL %d/%d /cue"', trial, nTrials);
            Eyelink('Message', 'xDAT %d ', 1);
        end
    end
    frame = 0; CueStart = 0;
    while  (quit == 0) && (frame < fcue)
        frame = frame + 1;
        [~,~,quit,dial] = buttonCheck(io,dial);
        Screen('FillArc',window,grey,[xCenter-yCenter, 0, xCenter+yCenter, 2*yCenter],0,360);
        Screen('FillOval', window, red, makeBox(xCenter,yCenter,fixSizeLargePix));
        if AllCond(trial,1) == 2
            for ii = 1:3
                Screen('FrameArc',window,blue,makeBox(stimCenter(ii,1), stimCenter(ii,2), CircleDiameterPix/2),0,360,CircWidth,[]);
            end
        elseif AllCond(trial,1) == 1
            for ii = 1:3
                if ii == AllCond(trial,2)
                    Screen('FrameArc',window,blue,makeBox(stimCenter(ii,1), stimCenter(ii,2), CircleDiameterPix/2),0,360,CircWidth,[]);
                else
                    Screen('FrameArc',window,black,makeBox(stimCenter(ii,1), stimCenter(ii,2), CircleDiameterPix/2),0,360,CircWidth,[]);
                end
            end
        end
        if frame <= fTrigger
            Screen('FillRect', window, trg.cue_ons{trgID}, trg_rect);
            Screen('FillRect', window, p.photodiode.on_color, pd_rect);
        else
            Screen('FillRect', window, trg.noTrg, trg_rect);
            Screen('FillRect', window, p.photodiode.off_color, pd_rect);
        end
        Screen('DrawingFinished', window);
        vbl = Screen('Flip', window);
        if CueStart == 0
            CueStart  = vbl - exptStart;
        end
    end

    %% delay
    if eyeTracker == 1
        if Eyelink('NewFloatSampleAvailable') > 0
            Eyelink('command', 'record_status_message "TRIAL %d/%d /delay"', trial, nTrials);
            Eyelink('Message', 'xDAT %d ', 1);
        end
    end
    frame = 0; DelayStart = 0;
    while  (quit == 0) && (frame < fdelay)
        frame = frame + 1;
        [~,~,quit,dial] = buttonCheck(io,dial);
        Screen('FillArc',window,grey,[xCenter-yCenter, 0, xCenter+yCenter, 2*yCenter],0,360);
        Screen('FillOval', window, black, makeBox(xCenter,yCenter,fixSizePix));
        for ii = 1:3
            Screen('FrameArc',window,black,makeBox(stimCenter(ii,1), stimCenter(ii,2), CircleDiameterPix/2),0,360,CircWidth,[]);
        end
        if frame <= fTrigger
            Screen('FillRect', window, trg.delay_ons{trgID}, trg_rect);
            Screen('FillRect', window, p.photodiode.on_color, pd_rect);
        else
            Screen('FillRect', window, trg.noTrg, trg_rect);
            Screen('FillRect', window, p.photodiode.off_color, pd_rect);
        end
        Screen('DrawingFinished', window);
        vbl = Screen('Flip', window);
        if DelayStart == 0
            DelayStart  = vbl - exptStart;
        end
    end

    %% select one item to report
    if eyeTracker == 1
        if Eyelink('NewFloatSampleAvailable') > 0
            Eyelink('command', 'record_status_message "TRIAL %d/%d /select"', trial, nTrials);
            Eyelink('Message', 'xDAT %d ', 1);
        end
    end
    frame = 0; SelLoc = 0; probeSelStart = 0; probeSelEnd = 0; PosAngle = NoPlaceHolderAngles(randi(numel(NoPlaceHolderAngles)));
    if no_dial == 0
        dial = dial_reset(dial);   % drop taps accumulated before this screen (incl. rest chatter)
    end

    pressFrame = 0;   % frame on which the confirm press was registered
    while  (quit == 0) && (pressFrame == 0 || frame < pressFrame + fTrigger)
        frame = frame + 1;
        Screen('FillArc',window,grey,[xCenter-yCenter, 0, xCenter+yCenter, 2*yCenter],0,360);
        Screen('FillOval', window, green, makeBox(xCenter,yCenter,fixSizeLargePix));

        if pressFrame == 0
            [dDeg,confirm,quit,dial] = buttonCheck(io,dial);
            if frame <= fTrigger + 1   % ignore presses during the onset trigger so two triggers never touch
                confirm = 0;
            end
        else
            dDeg = 0;                  % display frozen while the press trigger is shown
        end
        if dDeg ~= 0
            PosAngle = check360(PosAngle + dDeg);   % + = clockwise
        end

        if AllCond(trial,1) == 2
            if PosAngle > PosAngles(1,1) && PosAngle < PosAngles(1,2)
                SelLoc = 1;
            elseif PosAngle > PosAngles(2,1) && PosAngle < PosAngles(2,2)
                SelLoc = 2;
            elseif PosAngle > PosAngles(3,1) && PosAngle < PosAngles(3,2)
                SelLoc = 3;
            else
                SelLoc = 0;
            end
            if SelLoc == 0
                for ii = 1:3
                    Screen('FrameArc',window,black,makeBox(stimCenter(ii,1), stimCenter(ii,2), CircleDiameterPix/2),0,360,CircWidth,[]);
                end
                confirm = 0;
            else
                for ii = 1:3
                    if ii == SelLoc
                        Screen('FrameArc',window,blue,makeBox(stimCenter(ii,1), stimCenter(ii,2), CircleDiameterPix/2),0,360,CircWidth,[]);
                    else
                        Screen('FrameArc',window,black,makeBox(stimCenter(ii,1), stimCenter(ii,2), CircleDiameterPix/2),0,360,CircWidth,[]);
                    end
                end
            end
        elseif AllCond(trial,1) == 1
            for ii = 1:3
                if ii == AllCond(trial,2)
                    Screen('FrameArc',window,blue,makeBox(stimCenter(ii,1), stimCenter(ii,2), CircleDiameterPix/2),0,360,CircWidth,[]);
                else
                    Screen('FrameArc',window,black,makeBox(stimCenter(ii,1), stimCenter(ii,2), CircleDiameterPix/2),0,360,CircWidth,[]);
                end
            end
        end

        if pressFrame == 0 && frame <= fTrigger
            Screen('FillRect', window, trg.select_ons{trgID}, trg_rect);
            Screen('FillRect', window, p.photodiode.on_color, pd_rect);
        else
            Screen('FillRect', window, trg.noTrg, trg_rect);
            Screen('FillRect', window, p.photodiode.off_color, pd_rect);
        end
        
        if pressFrame == 0 && confirm == 1
            pressFrame = frame;
        end
        

        Screen('DrawingFinished', window);
        vbl = Screen('Flip', window);
        if probeSelStart == 0
            probeSelStart  = vbl - exptStart;
        end
        if frame == pressFrame
            probeSelEnd = vbl - exptStart;   % time the press trigger appeared
        end
    end

    selRT = round((probeSelEnd - probeSelStart)*1000);
    while confirm == 1
        [~,confirm,~,dial] = buttonCheck(io,dial);
    end

    if quit == 1   % Esc pressed: leave cleanly instead of indexing SelLoc = 0
        break
    end

    if AllCond(trial,1) == 2
        Target = iOrientation(SelLoc);
    elseif AllCond(trial,1) == 1
        Target = iOrientation(AllCond(trial,2)); SelLoc = AllCond(trial,2);
    end

    %% report orientation
    if eyeTracker == 1
        if Eyelink('NewFloatSampleAvailable') > 0
            Eyelink('command', 'record_status_message "TRIAL %d/%d /orientation"', trial, nTrials);
            Eyelink('Message', 'xDAT %d ', 1);
        end
    end
    RT = 999; error = 360; frame = 0; est = randi(360); oriRespStart = 0; oriRespEnd = 0;
    probePos = stimCenter(SelLoc,:);
    if no_dial == 0
        dial = dial_reset(dial);   % start the report with a clean dial count
    end

    pressFrame = 0;   % frame on which the confirm press was registered
    while (quit == 0) && (pressFrame == 0 || frame < pressFrame + fTrigger)
        frame = frame+1;
        Screen('FillArc',window,grey,[xCenter-yCenter, 0, xCenter+yCenter, 2*yCenter],0,360);
        Screen('FillOval', window, green, makeBox(xCenter,yCenter,fixSizeLargePix));
        for ii = 1:3
            if ii == SelLoc
                Screen('FrameArc',window,blue,makeBox(stimCenter(ii,1), stimCenter(ii,2), CircleDiameterPix/2),0,360,CircWidth,[]);
            else
                Screen('FrameArc',window,black,makeBox(stimCenter(ii,1), stimCenter(ii,2), CircleDiameterPix/2),0,360,CircWidth,[]);
            end
        end

        if pressFrame == 0
            [dDeg,confirm,quit,dial] = buttonCheck(io,dial);
            if frame <= fTrigger + 1   % ignore presses during the onset trigger so two triggers never touch
                confirm = 0;
            end
        else
            dDeg = 0;                  % display frozen while the press trigger is shown
        end
        if dDeg ~= 0
            est = check360(est + dDeg);   % + = clockwise (one dial turn = one turn of the dot)
        end

        dotLoc = [probePos(1)+(CircleDiameterPix/2-CircWidth/2)*sin(deg2rad(est)), probePos(2)-(CircleDiameterPix/2-CircWidth/2)*cos(deg2rad(est))];
        Screen('FillOval', window, white, makeBox(dotLoc(1),dotLoc(2),dotDiameterPix/2));

        if pressFrame == 0 && confirm == 1
            pressFrame = frame;
        end
        if pressFrame == 0 && frame <= fTrigger
            Screen('FillRect', window, trg.report_ons{trgID}, trg_rect);
            Screen('FillRect', window, p.photodiode.on_color, pd_rect);
        else
            Screen('FillRect', window, trg.noTrg, trg_rect);
            Screen('FillRect', window, p.photodiode.off_color, pd_rect);
        end
        Screen('DrawingFinished', window);
        vbl = Screen('Flip', window);
        if oriRespStart == 0
            oriRespStart  = vbl - exptStart;
        end
        if frame == pressFrame
            oriRespEnd = vbl - exptStart;   % time the press trigger appeared
        end
    end

    RT = round((oriRespEnd - oriRespStart)*1000);
    while confirm == 1
        [~,confirm,~,dial] = buttonCheck(io,dial);
    end

    error = checkError(est - Target);

    if abs(error) < maxError
        pts = floor(maxPoints - (abs(error) * (maxPoints / maxError)));
    else
        pts = 0;
    end
    pts = max(pts, 0);
    total_pts = total_pts + pts;

    %% feedback
    if eyeTracker == 1
        if Eyelink('NewFloatSampleAvailable') > 0
            Eyelink('command', 'record_status_message "TRIAL %d/%d /feedback"', trial, nTrials);
            Eyelink('Message', 'xDAT %d ', 1);
        end
    end
    frame = 0; feedStart = 0; feedEnd = 0;
    while (quit == 0) && (frame < ffeedback)
        frame = frame + 1;
        Screen('FillArc',window,grey,[xCenter-yCenter, 0, xCenter+yCenter, 2*yCenter],0,360);
        Screen('FillOval', window, black, makeBox(xCenter,yCenter,fixSizePix));
        for ii = 1:3
            if ii == SelLoc
                Screen('FrameArc',window,blue,makeBox(stimCenter(ii,1), stimCenter(ii,2), CircleDiameterPix/2),0,360,CircWidth,[]);
            else
                Screen('FrameArc',window,black,makeBox(stimCenter(ii,1), stimCenter(ii,2), CircleDiameterPix/2),0,360,CircWidth,[]);
            end
        end
        dotLoc = [probePos(1)+(CircleDiameterPix/2-CircWidth/2)*sin(deg2rad(est)), probePos(2)-(CircleDiameterPix/2-CircWidth/2)*cos(deg2rad(est))];
        Screen('FillOval', window, white, makeBox(dotLoc(1),dotLoc(2),dotDiameterPix/2));
        dotLoc = [probePos(1)+(CircleDiameterPix/2-CircWidth/2)*sin(deg2rad(Target)), probePos(2)-(CircleDiameterPix/2-CircWidth/2)*cos(deg2rad(Target))];
        Screen('FillOval', window, green, makeBox(dotLoc(1),dotLoc(2),dotDiameterPix/2));
        Screen('TextSize', window, 20);
        DrawFormattedText(window, sprintf('+ %d pts', pts), 'center', yCenter-25, black);
        DrawFormattedText(window, sprintf('Total pts: %d', total_pts), 'center', yCenter+35, black);
        if frame <= fTrigger
            Screen('FillRect', window, trg.feedback_ons{trgID}, trg_rect);
            Screen('FillRect', window, p.photodiode.on_color, pd_rect);
        else
            Screen('FillRect', window, trg.noTrg, trg_rect);
            Screen('FillRect', window, p.photodiode.off_color, pd_rect);
        end
        Screen('DrawingFinished', window);
        vbl = Screen('Flip', window);
        if feedStart == 0
            feedStart  = vbl - exptStart;
        end
    end

    %% End Trial
    feedEnd  = vbl - exptStart;
    numTRs = (feedEnd - probeSelStart)/(TR/1000);
    tITI(trial) = itiValues(trial) + ((ceil(numTRs) - numTRs) * TR);
    fITI(trial) = round(tITI(trial)/avgFrame);

    if quit == 1
        break
    end

    %% ITI
    if eyeTracker == 1
        if Eyelink('NewFloatSampleAvailable') > 0
            Eyelink('command', 'record_status_message "TRIAL %d/%d /ITI"', trial, nTrials);
            Eyelink('Message', 'xDAT %d ', 1);
        end
    end
    frame = 0; ITIStart = 0; ITIEnd = 0;
    while  (quit == 0) && (frame < fITI(trial))
        frame = frame + 1;
        Screen('FillArc',window,grey,[xCenter-yCenter, 0, xCenter+yCenter, 2*yCenter],0,360);
        Screen('FillOval', window, white, makeBox(xCenter,yCenter,fixSizePix));
        if frame <= fTrigger
            Screen('FillRect', window, trg.ITI_ons{trgID}, trg_rect);
            Screen('FillRect', window, p.photodiode.on_color, pd_rect);
        else
            Screen('FillRect', window, trg.noTrg, trg_rect);
            Screen('FillRect', window, p.photodiode.off_color, pd_rect);
        end
        Screen('DrawingFinished', window);
        vbl = Screen('Flip', window);
        if ITIStart == 0
            ITIStart  = vbl - exptStart;
        end
    end
    ITIEnd  = vbl - exptStart;

    %% Savedata
    variableTiming = round((ITIEnd - probeSelStart)*1000);
    toWrite = toString(subject,session,run,num2str(trial), num2str(AllCond(trial,1)),num2str(iOrientation(1)),num2str(iOrientation(2)),num2str(iOrientation(3)),num2str(SelLoc),num2str(PosAngle),num2str(Target),num2str(est),num2str(selRT),num2str(RT),num2str(error),num2str(pts), num2str(total_pts), ...
        num2str(tfix), num2str(tstim), num2str(tmask) ,num2str(tISI), num2str(tcue),  num2str(tdelay),num2str(tfeedback),num2str(tITI(trial)), num2str(avgFrame),  num2str(exptStart),  num2str(fixStart), num2str(stimStart), num2str(MaskStart),num2str(ISIStart),  num2str(CueStart), num2str(DelayStart), num2str(probeSelStart), num2str(probeSelEnd) , num2str(oriRespStart),  num2str(oriRespEnd),num2str(feedStart), num2str(feedEnd),  num2str(ITIStart),  num2str(ITIEnd),  num2str(variableTiming));
    fprintf(bevID,toWrite);
end

bonus = min(maxBonus, round(total_pts/(10*(nTrials)*0.9) * maxBonus));

%% End
if exist('bevID','var')
    fclose(bevID); file_closed = 1;
end

if (quit == 1) && (input == 1)
    disp('**************')
    disp('It appears the program has quit')
    disp('**************')
elseif (quit == 0) && (input == 1)
    disp('**************')
    x = length(subjectMat.Subject);
    subjectMat(x+1,:) = table({''}, 0 ,0, 0,{''},0 ,0 ,0 );
    subjectMat.Expt{x+1} = expt;
    subjectMat.Subject(x+1) = str2num(subject);
    subjectMat.Session(x+1) = str2num(session);
    subjectMat.Run(x+1) = str2num(run);
    subjectMat.Gender{x+1} = gender;
    subjectMat.Age(x+1) = str2num(age);
    subjectMat.TotalPts(x+1) = total_pts;
    subjectMat.Bonus(x+1) = bonus;
    disp('Experiment Successfully Completed!');
    disp('**************')
end

save('subjectMat.mat','subjectMat');

%% end eyetracking
if eyeTracker == 1
    Eyelink('Message','xDAT %i',111);
    Eyelink('StopRecording');
    Eyelink('CloseFile');
    Eyelink('ReceiveFile',[],eyeDir,1);
end

%% End screen
[~,confirm,quit,dial] = buttonCheck(io,dial);
while confirm == 1
    [~,confirm,quit,dial] = buttonCheck(io,dial);
end
frame = 0; confirm = 0;
while (quit == 0) && (confirm == 0)
    frame = frame + 1;
    DrawFormattedText(window, 'You have completed this block.' , 'center', yCenter - 50, white);
    DrawFormattedText(window, 'Press any botton to stop this block and listen to the experimenter', 'center', yCenter+50, white);
    if frame <= fTrigger
        Screen('FillRect', window, trg.run_end, trg_rect);   % run-end trigger
    else
        Screen('FillRect', window, trg.noTrg, trg_rect);
    end
    Screen('DrawingFinished', window);
    Screen('Flip', window);
    [~,confirm,quit,dial] = buttonCheck(io,dial);
end
exptEnd  = vbl - exptStart;

confirm = 0;
if no_dial == 0
    dial_close(dial);   % release the keyboard queue and restore console input
end
Priority(0); sca; ShowCursor;
ListenChar(0);

fprintf('*******************\nExperiment duration = %.2f min\n*******************\n', round(exptEnd/60,2));
fprintf('*******************\nBonus = %d AED\n*******************\n', round(bonus));

% ===== 关闭 DataPixx =====
if p.usedatapixx == 1
    Datapixx('RegWrRd');
    Datapixx('StopAllSchedules');
    Datapixx('DisablePixelMode');
    Datapixx('RegWrRd');
    Datapixx('Close');
end
% =========================

catch error_msg
save([dataPath, 'error_msg.mat'],'error_msg')
if file_closed == 0
    fclose(bevID); file_closed = 1;
end
disp('**************')
disp('Experiment Crashed! Check the err_msg structure in subject session folder. ');
disp('**************')
if exist('dial','var') && ~isempty(dial)
    dial_close(dial);   % must be called with the struct, otherwise the queue is not released
end
ListenChar(0);
if p.usedatapixx == 1
    try
        Datapixx('DisablePixelMode'); Datapixx('RegWrRd'); Datapixx('Close');
    catch
    end
end
Priority(0); sca;
cd(mainPath)
end

%% helper function
function box = makeBox(x,y,r)
box = [x-r, y-r, x+r, y+r];
end

function Angle = getAngle(x,y,xref,yref)
    Angle = atan2d(x-xref, yref-y);
    if Angle < 0
        Angle = 360+Angle;
    end
end

function [dDeg,confirm,quit,dial] = buttonCheck(io,dial)
% dDeg   : rotation this frame in degrees (+ = clockwise)
% confirm: SPACE on the keyboard or a response-box button
% quit   : ESC
    dDeg = 0; confirm = 0; quit = 0;
    if io.no_dial == 1
        % keyboard: holding t / b rotates by io.increments deg per frame
        [~,~, keyCode] = KbCheck();
        if keyCode(io.cwKey)
            dDeg = dDeg + io.increments;
        end
        if keyCode(io.ccwKey)
            dDeg = dDeg - io.increments;
        end
        quit    = keyCode(io.escapeKey);
        confirm = keyCode(io.ansKey);
    else
        % dial: read all queued t/b taps since the last frame
        dial = dial_poll(dial);
        dDeg = dial.delta * 360 / dial.stepsPerTurn;
        % ESC / SPACE arrive through the same queue as other keys (press events only)
        quit    = any(dial.otherKeys == io.escapeKey);
        confirm = any(dial.otherKeys == io.ansKey);
    end
    quit = double(quit); confirm = double(confirm);

    if io.useButtonBox
        % response-box buttons (the dial itself has no button)
        Datapixx('RegWrRd');
        kbcheck = dec2bin(Datapixx('GetDinValues'), 24);   % pad so end-9 always exists
        % NOTE: assumes buttons are active-high (bit = 1 when pressed). Verify on the MEG button box.
        if any(kbcheck(end-9:end) == '1')
            confirm = 1;
        end
    end
end

%% ===== dial helpers (Current Designs HHSC-1x1-DIAL + FIU-905) =====
% Same behaviour as dial_open / dial_poll / dial_reset / dial_close in the
% lab's experiments/psychtoolbox/dial_test folder (neurowaves.science, "dial").
% Local functions take precedence over files on the path with the same name.
function dial = dial_open(stepsPerTurn)
    if nargin < 1 || isempty(stepsPerTurn)
        stepsPerTurn = 360;
    end
    KbName('UnifyKeyNames');
    dial.stepsPerTurn = stepsPerTurn;
    dial.keyT = KbName('t');   % clockwise step
    dial.keyB = KbName('b');   % counter-clockwise step
    dial.steps = 0; dial.delta = 0; dial.angle = 0;
    dial.nT = 0; dial.nB = 0; dial.lastTapTime = NaN;
    dial.otherKeys = [];
    dial.isOpen = true;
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

function dial_close(dial) %#ok<INUSD>
    try KbQueueRelease(); catch, end
    try ListenChar(0);    catch, end
end

function d = checkError(d)
% wrap a signed angular difference into (-180, 180]
% (e.g. 270 -> -90, -270 -> 90, 190 -> -170)
d = mod(d + 180, 360) - 180;
d(d == -180) = 180;
end

function d = check360(d)
d(d > 360) = d(d > 360) - 360;
d(d <= 0) = d(d <= 0)  + 360;
end

function  string = toString(varargin)
string = strcat(strjoin(varargin,','),'\n');
end


function initEyeTracker_costomCalTargets(eyeTracker,window,black)
% Eyelink('SetAddress','192.168.1.5')
if eyeTracker == 1
    eyeTracker = 1;
    el=EyelinkInitDefaults(window);
    el.backgroundcolour = black;
    el.msgfontcolour    = WhiteIndex(el.window);
    el.imgtitlecolour = WhiteIndex(el.window);
    el.targetbeep = 0;
    el.calibrationtargetcolour= WhiteIndex(el.window);
    el.calibrationtargetsize= 1;
    el.calibrationtargetwidth=0.5;
    el.displayCalResults = 1;
    el.eyeimgsize=30;
    EyelinkUpdateDefaults(el);
    if ~EyelinkInit(~eyeTracker, 1)
        fprintf('Eyelink Init aborted.\n');
        cleanup;
        return;
    end
    [v vs]=Eyelink('GetTrackerVersion');
    fprintf('Running experiment on a ''%s'' tracker.\n', vs );

    % Tell the tracker the real screen size. Without this the host keeps whatever
    % resolution it last had (often smaller), so all calibration targets are computed
    % in that smaller space and end up squeezed into the left/top part of the screen.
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
    eye_used = Eyelink('EyeAvailable');
    if eye_used == el.BINOCULAR
       eye_used = el.LEFT_EYE;
    end
end
end