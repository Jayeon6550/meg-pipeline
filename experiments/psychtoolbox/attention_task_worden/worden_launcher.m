function spec = worden_launcher()
%WORDEN_LAUNCHER Start-up window: who is running and under which settings.
%
% Returns a struct with fields subject, session, run and opts (see
% worden_config), or [] if the window was cancelled.  The preset list fills
% the option boxes; changing any box switches the preset to "Custom".  The
% status line says whether the run counts as PRODUCTION (saved in data/) or
% as a TEST (saved in data_rehearsal/).

spec = [];
accepted = false;
runEdited = false;
projectRoot = fileparts(mfilename('fullpath'));
bg = [0.94 0.94 0.94];

%            label                                             DataPixx eye      full   skip   patch  practice blocks
presets = { ...
    'MEG production, with EyeLink',                             true,  'on',    true,  false, false, false, 8; ...
    'MEG production, without EyeLink',                          true,  'off',   true,  false, false, false, 8; ...
    'Practice in the MEG: 2 blocks with feedback',              true,  'off',   true,  false, false, true,  2; ...
    'Trigger test: DataPixx on, 2 blocks, visible patch',       true,  'off',   true,  false, true,  true,  2; ...
    'EyeLink test: no DataPixx, keyboard J, 2 blocks',          false, 'on',    true,  false, false, true,  2; ...
    'Full rehearsal: no DataPixx, keyboard J, full length',     false, 'off',   true,  false, false, false, 8; ...
    'Debug on any computer: windowed, 2 blocks, EyeLink dummy', false, 'dummy', false, true,  true,  true,  2; ...
    'Debug on any computer: windowed, 2 blocks, no devices',    false, 'off',   false, true,  true,  true,  2; ...
    'Custom',                                                   [],    '',      [],    [],    [],    [],    []};
eyeValues = {'off', 'on', 'dummy'};
eyeLabels = {'Off', 'On (EyeLink connected, calibration first)', ...
    'Dummy mode (EyeLink code runs, no tracker)'};
screenList = 0;
try
    screenList = Screen('Screens');
catch
end
screenLabels = arrayfun(@(s) sprintf('Screen %d', s), screenList, 'UniformOutput', false);

fig = figure('Name', 'MEG Attention Task (Worden et al. 2000)', 'NumberTitle', 'off', ...
    'MenuBar', 'none', 'ToolBar', 'none', 'Resize', 'off', 'Visible', 'off', ...
    'Color', bg, 'Units', 'pixels', 'Position', [100 100 700 690], ...
    'CloseRequestFcn', @onCancel);
movegui(fig, 'center');
mkLabel([20 646 660 30], 'Spatial cueing task of Worden et al. (2000)', 16, 'bold', 'center');

mkLabel([20 598 60 22], 'Subject', 11, 'normal', 'left');
subjectEdit = mkEdit([85 596 110 28], '', @onIdentity);
mkLabel([215 598 60 22], 'Session', 11, 'normal', 'left');
sessionEdit = mkEdit([280 596 60 28], '01', @onIdentity);
mkLabel([360 598 35 22], 'Run', 11, 'normal', 'left');
runEdit = mkEdit([395 596 50 28], '1', @onRunEdited);
mkLabel([455 598 230 22], '(next free run is suggested)', 9, 'normal', 'left');

mkLabel([20 552 60 22], 'Preset', 11, 'normal', 'left');
presetPopup = mkPopup([85 550 595 28], presets(:, 1), 2, @onPreset);

panel = uipanel(fig, 'Title', 'Settings', 'Units', 'pixels', ...
    'Position', [20 255 660 280], 'BackgroundColor', bg, 'FontSize', 10, ...
    'FontWeight', 'bold');
dpBox = mkCheck([15 226 630 24], ['DataPixx: triggers (KIT 224-230) and response ' ...
    'box. Untick to use the keyboard (J = response).']);
mkLabel([15 192 110 22], 'Eye tracker', 10, 'normal', 'left', panel);
eyePopup = mkPopup([130 192 515 26], eyeLabels, 1, @onOption, panel);
fullBox = mkCheck([15 158 630 24], 'Full screen (untick for a 1200 x 800 window)');
syncBox = mkCheck([15 128 630 24], ['Skip Psychtoolbox sync tests (testing only: ' ...
    'timing is not guaranteed)']);
patchBox = mkCheck([15 98 630 24], ['Large visible trigger patch, 50 px ' ...
    '(testing only: the participant would see it)']);
practiceBox = mkCheck([15 68 630 24], ['Practice run: performance shown to the ' ...
    'participant after each block (saved as a test)']);
mkLabel([15 36 230 22], 'Blocks of 16 trials in this run', 10, 'normal', 'left', panel);
blocksEdit = mkEdit([250 34 50 28], '8', @onOption, panel);
mkLabel([310 36 335 22], '(multiple of 4 for production; about 1 min each)', 9, 'normal', 'left', panel);
mkLabel([15 6 110 22], 'Screen', 10, 'normal', 'left', panel);
screenPopup = mkPopup([130 6 200 26], screenLabels, numel(screenList), @onOption, panel);

colorPanel = uipanel(fig, 'Title', 'Cue colours (red / green isoluminance)', ...
    'Units', 'pixels', 'Position', [20 180 660 68], 'BackgroundColor', bg, ...
    'FontSize', 10, 'FontWeight', 'bold');
greenText = mkLabel([15 12 420 28], '', 10, 'normal', 'left', colorPanel);
uicontrol(colorPanel, 'Style', 'pushbutton', 'Units', 'pixels', ...
    'Position', [445 10 200 32], 'String', 'Flicker calibration...', ...
    'FontSize', 10, 'Callback', @onFlicker);

statusText = mkLabel([20 116 660 56], '', 12, 'bold', 'center');
detailText = mkLabel([20 70 660 44], '', 10, 'normal', 'center');
startButton = uicontrol(fig, 'Style', 'pushbutton', 'Units', 'pixels', ...
    'Position', [390 20 170 40], 'String', 'Start', 'FontSize', 12, ...
    'FontWeight', 'bold', 'Callback', @onStart);
uicontrol(fig, 'Style', 'pushbutton', 'Units', 'pixels', ...
    'Position', [570 20 110 40], 'String', 'Cancel', 'FontSize', 11, ...
    'Callback', @onCancel);
uicontrol(fig, 'Style', 'pushbutton', 'Units', 'pixels', ...
    'Position', [20 20 170 40], 'String', 'Run self-test', 'FontSize', 10, ...
    'Callback', @(~, ~) self_test());

applyPreset(2);
updateStatus();
set(fig, 'Visible', 'on');
uicontrol(subjectEdit);
if ishandle(fig)
    uiwait(fig);
end
if ishandle(fig)
    if accepted
        spec = collect();
    end
    delete(fig);
end

    % ---- callbacks -------------------------------------------------------
    function onPreset(~, ~)
        applyPreset(get(presetPopup, 'Value'));
        updateStatus();
    end

    function applyPreset(index)
        if index >= size(presets, 1)
            return                                  % Custom: leave the boxes
        end
        set(dpBox, 'Value', presets{index, 2});
        set(eyePopup, 'Value', find(strcmp(eyeValues, presets{index, 3})));
        set(fullBox, 'Value', presets{index, 4});
        set(syncBox, 'Value', presets{index, 5});
        set(patchBox, 'Value', presets{index, 6});
        set(practiceBox, 'Value', presets{index, 7});
        set(blocksEdit, 'String', sprintf('%d', presets{index, 8}));
    end

    function onOption(~, ~)
        set(presetPopup, 'Value', size(presets, 1));
        updateStatus();
    end

    function onIdentity(~, ~)
        updateStatus();
    end

    function onRunEdited(~, ~)
        runEdited = true;
        updateStatus();
    end

    function onFlicker(~, ~)
        try
            subject = worden_bids_label(get(subjectEdit, 'String'), 'sub');
            session = worden_bids_label(get(sessionEdit, 'String'), 'ses');
        catch err
            errordlg(err.message, 'Flicker calibration');
            return
        end
        answer = questdlg(sprintf(['Flicker calibration shows a small (2 deg) disc ' ...
            'flickering between red and green at 15 Hz.\n\nConfirm that this participant ' ...
            'does NOT have, and is not suspected of having, photosensitive epilepsy.\n\n' ...
            'It uses the DataPixx, full-screen and screen settings chosen in this window.']), ...
            'Flicker calibration', 'Participant has no epilepsy: start', 'Cancel', 'Cancel');
        if ~strcmp(answer, 'Participant has no epilepsy: start')
            return
        end
        try
            o = readOptions();
            worden_flicker(subject, session, struct('useDataPixx', o.useDataPixx, ...
                'fullScreen', o.fullScreen, 'skipSyncTests', o.skipSyncTests, ...
                'screenNumber', o.screenNumber));
        catch err
            errordlg(err.message, 'Flicker calibration');
        end
        updateStatus();
    end

    function onStart(~, ~)
        [ok, cfg] = updateStatus();
        if ~ok
            return
        end
        if cfg.isProduction
            info = worden_calibration('load', projectRoot, get(subjectEdit, 'String'), ...
                get(sessionEdit, 'String'));
            if isempty(info.greenValue)
                answer = questdlg(['No flicker calibration for this participant: the ' ...
                    'cue will use the nominal default green. Start anyway?'], ...
                    'Cue colours', 'Start with the default green', 'Cancel', 'Cancel');
                if ~strcmp(answer, 'Start with the default green')
                    return
                end
            end
        end
        accepted = true;
        uiresume(fig);
    end

    function onCancel(~, ~)
        accepted = false;
        if strcmp(get(fig, 'waitstatus'), 'waiting')
            uiresume(fig);
        else
            delete(fig);
        end
    end

    % ---- state -----------------------------------------------------------
    function opts = readOptions()
        opts = struct();
        opts.useDataPixx = logical(get(dpBox, 'Value'));
        opts.eyeTracker = eyeValues{get(eyePopup, 'Value')};
        opts.fullScreen = logical(get(fullBox, 'Value'));
        opts.skipSyncTests = logical(get(syncBox, 'Value'));
        opts.bigTriggerPatch = logical(get(patchBox, 'Value'));
        opts.practice = logical(get(practiceBox, 'Value'));
        opts.nBlocks = str2double(get(blocksEdit, 'String'));
        opts.screenNumber = screenList(get(screenPopup, 'Value'));
    end

    function s = collect()
        s = struct();
        s.subject = strtrim(get(subjectEdit, 'String'));
        s.session = strtrim(get(sessionEdit, 'String'));
        s.run = str2double(get(runEdit, 'String'));
        s.opts = readOptions();
    end

    function [ok, cfg] = updateStatus()
        ok = false;
        cfg = [];
        problem = '';
        greenLine = 'Enter subject and session to see the calibration.';
        try
            cfg = worden_config(readOptions());
            subject = worden_bids_label(get(subjectEdit, 'String'), 'sub');
            session = worden_bids_label(get(sessionEdit, 'String'), 'ses');
            info = worden_calibration('load', projectRoot, subject, session);
            if isempty(info.greenValue)
                greenLine = sprintf(['No calibration for sub-%s ses-%s: nominal default ' ...
                    'green %d of 255.'], subject, session, cfg.stimulus.defaultGreenValue);
            else
                greenLine = sprintf('Flicker calibration of sub-%s ses-%s: green %d of 255.', ...
                    subject, session, round(info.greenValue));
            end
            bidsRoot = fullfile(projectRoot, cfg.outputRootName);
            nextRun = worden_next_run(bidsRoot, subject, session, cfg);
            if ~runEdited
                set(runEdit, 'String', sprintf('%d', nextRun));
            end
            run = str2double(get(runEdit, 'String'));
            if ~(isfinite(run) && run == round(run) && run >= 1 && run <= 99)
                error('Worden:InvalidRun', 'Run must be a whole number 1-99.');
            end
            if run < nextRun
                error('Worden:RunExists', ['Run %d already has output for ' ...
                    'this subject and session; use run %d.'], run, nextRun);
            end
            ok = true;
        catch err
            problem = err.message;
        end
        set(greenText, 'String', greenLine);
        if isempty(cfg)
            set(statusText, 'String', problem, 'ForegroundColor', [0.75 0 0]);
            set(detailText, 'String', '');
        else
            minutes = cfg.design.totalSeconds / 60;
            if cfg.isProduction
                set(statusText, 'String', sprintf(['PRODUCTION run, about %.0f min ' ...
                    'plus instruction screens. Saved in data/'], minutes), ...
                    'ForegroundColor', [0 0.45 0]);
            else
                set(statusText, 'String', sprintf(['TEST run, about %.0f min plus ' ...
                    'instruction screens. Saved in data_rehearsal/'], minutes), ...
                    'ForegroundColor', [0.80 0.40 0]);
            end
            if ok
                set(detailText, 'String', sprintf(['%d blocks, %d trials. Participant: ' ...
                    'button to continue and to respond. Operator: SPACE also ' ...
                    'continues, ESC or Q stops and saves.'], cfg.design.nBlocks, ...
                    cfg.design.nBlocks * cfg.design.trialsPerBlock), 'ForegroundColor', [0 0 0]);
            else
                set(detailText, 'String', problem, 'ForegroundColor', [0.75 0 0]);
            end
        end
        if ok
            set(startButton, 'Enable', 'on');
        else
            set(startButton, 'Enable', 'off');
        end
    end

    % ---- small builders ---------------------------------------------------
    function h = mkLabel(position, text, fontSize, weight, align, parent)
        if nargin < 6
            parent = fig;
        end
        h = uicontrol(parent, 'Style', 'text', 'Units', 'pixels', ...
            'Position', position, 'String', text, 'FontSize', fontSize, ...
            'FontWeight', weight, 'HorizontalAlignment', align, ...
            'BackgroundColor', bg);
    end

    function h = mkEdit(position, text, callback, parent)
        if nargin < 4
            parent = fig;
        end
        h = uicontrol(parent, 'Style', 'edit', 'Units', 'pixels', ...
            'Position', position, 'String', text, 'FontSize', 11, ...
            'BackgroundColor', [1 1 1], 'Callback', callback);
    end

    function h = mkPopup(position, items, value, callback, parent)
        if nargin < 5
            parent = fig;
        end
        h = uicontrol(parent, 'Style', 'popupmenu', 'Units', 'pixels', ...
            'Position', position, 'String', items, 'Value', value, ...
            'FontSize', 10, 'BackgroundColor', [1 1 1], 'Callback', callback);
    end

    function h = mkCheck(position, text)
        h = uicontrol(panel, 'Style', 'checkbox', 'Units', 'pixels', ...
            'Position', position, 'String', text, 'FontSize', 10, ...
            'BackgroundColor', bg, 'Callback', @onOption);
    end
end
