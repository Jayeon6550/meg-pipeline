function spec = attention_launcher()
%ATTENTION_LAUNCHER Start-up window: who is running and under which settings.
%
% Returns a struct with fields subject, session, run and opts (see
% attention_config), or [] if the window was cancelled.  The preset list
% fills the option boxes; every box can then be changed, which switches the
% preset to "Custom".  The status line says whether the run counts as
% PRODUCTION (saved in data/) or as a TEST (saved in data_rehearsal/).

spec = [];
accepted = false;
runEdited = false;
projectRoot = fileparts(mfilename('fullpath'));
bg = [0.94 0.94 0.94];

%            label                                          DataPixx eye      full  skip  patch short
presets = { ...
    'MEG production, with EyeLink',                          true,  'on',    true,  false, false, false; ...
    'MEG production, without EyeLink',                       true,  'off',   true,  false, false, false; ...
    'Trigger test: DataPixx on, short run, visible patch',   true,  'off',   true,  false, true,  true;  ...
    'EyeLink test: no DataPixx, short run',                  false, 'on',    true,  false, false, true;  ...
    'Full rehearsal: no DataPixx, no EyeLink, full length',  false, 'off',   true,  false, false, false; ...
    'Debug on any computer: windowed, short, EyeLink dummy', false, 'dummy', false, true,  true,  true;  ...
    'Debug on any computer: windowed, short, no devices',    false, 'off',   false, true,  true,  true;  ...
    'Custom',                                                [],    '',      [],    [],    [],    []};
eyeValues = {'off', 'on', 'dummy'};
eyeLabels = {'Off', 'On (EyeLink connected, calibration first)', ...
    'Dummy mode (EyeLink code runs, no tracker)'};
blockValues = {'both', 'left', 'right'};
blockLabels = {'Both blocks: attend left, then attend right', ...
    'Attend-left block only', 'Attend-right block only'};
screenList = 0;
try
    screenList = Screen('Screens');
catch
end
screenLabels = arrayfun(@(s) sprintf('Screen %d', s), screenList, 'UniformOutput', false);

fig = figure('Name', 'MEG Attention Task', 'NumberTitle', 'off', ...
    'MenuBar', 'none', 'ToolBar', 'none', 'Resize', 'off', 'Visible', 'off', ...
    'Color', bg, 'Units', 'pixels', 'Position', [100 100 700 640], ...
    'CloseRequestFcn', @onCancel);
movegui(fig, 'center');
mkLabel([20 596 660 30], 'Sustained visuospatial attention task', 16, 'bold', 'center');

mkLabel([20 548 60 22], 'Subject', 11, 'normal', 'left');
subjectEdit = mkEdit([85 546 110 28], '', @onIdentity);
mkLabel([215 548 60 22], 'Session', 11, 'normal', 'left');
sessionEdit = mkEdit([280 546 60 28], '01', @onIdentity);
mkLabel([360 548 35 22], 'Run', 11, 'normal', 'left');
runEdit = mkEdit([395 546 50 28], '1', @onRunEdited);
mkLabel([455 548 230 22], '(next free run is suggested)', 9, 'normal', 'left');

mkLabel([20 502 60 22], 'Preset', 11, 'normal', 'left');
presetPopup = mkPopup([85 500 595 28], presets(:, 1), 2, @onPreset);

panel = uipanel(fig, 'Title', 'Settings', 'Units', 'pixels', ...
    'Position', [20 190 660 295], 'BackgroundColor', bg, 'FontSize', 10, ...
    'FontWeight', 'bold');
dpBox = mkCheck([15 240 630 24], ['DataPixx triggers (pixel mode, KIT channels ' ...
    '224-230). Untick when no DataPixx is connected.']);
mkLabel([15 206 110 22], 'Eye tracker', 10, 'normal', 'left', panel);
eyePopup = mkPopup([130 206 515 26], eyeLabels, 1, @onOption, panel);
fullBox = mkCheck([15 172 630 24], 'Full screen (untick for a 1200 x 800 window)');
syncBox = mkCheck([15 142 630 24], ['Skip Psychtoolbox sync tests (testing only: ' ...
    'timing is not guaranteed)']);
patchBox = mkCheck([15 112 630 24], ['Large visible trigger patch, 50 px ' ...
    '(testing only: the participant would see it)']);
shortBox = mkCheck([15 82 300 24], 'Short test run, targets per block:');
shortEdit = mkEdit([320 80 60 28], '20', @onOption, panel);
mkLabel([15 46 110 22], 'Blocks', 10, 'normal', 'left', panel);
blockPopup = mkPopup([130 46 515 26], blockLabels, 1, @onOption, panel);
mkLabel([15 12 110 22], 'Screen', 10, 'normal', 'left', panel);
screenPopup = mkPopup([130 12 200 26], screenLabels, numel(screenList), @onOption, panel);

statusText = mkLabel([20 120 660 56], '', 12, 'bold', 'center');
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
        set(shortBox, 'Value', presets{index, 7});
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

    function onStart(~, ~)
        [ok, ~] = updateStatus();
        if ok
            accepted = true;
            uiresume(fig);
        end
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
        if get(shortBox, 'Value')
            opts.nTargetsPerBlock = str2double(get(shortEdit, 'String'));
        else
            opts.nTargetsPerBlock = [];
        end
        opts.blocks = blockValues{get(blockPopup, 'Value')};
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
        try
            cfg = attention_config(readOptions());
            subject = attention_bids_label(get(subjectEdit, 'String'), 'sub');
            session = attention_bids_label(get(sessionEdit, 'String'), 'ses');
            bidsRoot = fullfile(projectRoot, cfg.outputRootName);
            nextRun = attention_next_run(bidsRoot, subject, session, cfg);
            if ~runEdited
                set(runEdit, 'String', sprintf('%d', nextRun));
            end
            run = str2double(get(runEdit, 'String'));
            if ~(isfinite(run) && run == round(run) && run >= 1 && run <= 99)
                error('Attention:InvalidRun', 'Run must be a whole number 1-99.');
            end
            if run < nextRun
                error('Attention:RunExists', ['Run %d already has output for ' ...
                    'this subject and session; use run %d.'], run, nextRun);
            end
            ok = true;
        catch err
            problem = err.message;
        end
        if isempty(cfg)
            set(statusText, 'String', problem, 'ForegroundColor', [0.75 0 0]);
            set(detailText, 'String', '');
        else
            minutes = cfg.design.totalSeconds / 60;
            if cfg.isProduction
                set(statusText, 'String', sprintf(['PRODUCTION run, %.1f min ' ...
                    'of stimulation. Saved in data/'], minutes), ...
                    'ForegroundColor', [0 0.45 0]);
            else
                set(statusText, 'String', sprintf(['TEST run, %.1f min of ' ...
                    'stimulation. Saved in data_rehearsal/'], minutes), ...
                    'ForegroundColor', [0.80 0.40 0]);
            end
            if ok
                set(detailText, 'String', sprintf(['%d targets per block, %d ' ...
                    'block(s). Operator keys: SPACE starts and continues, ' ...
                    'ESC or Q stops and saves.'], cfg.design.nTargetsPerBlock, ...
                    numel(cfg.design.blockOrder)), 'ForegroundColor', [0 0 0]);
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
