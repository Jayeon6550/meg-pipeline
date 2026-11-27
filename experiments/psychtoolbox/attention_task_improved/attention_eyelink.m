function varargout = attention_eyelink(action, varargin)
%ATTENTION_EYELINK EyeLink handling, following MSWM/MEG_metacog.m.
%
%   info = attention_eyelink('init', mode, window, cfg, edfHostName)
%       Same steps as initEyeTracker_costomCalTargets in MSWM: EyeLink
%       defaults (black background, white targets, no beep), EyelinkInit,
%       screen_pixel_coords, DISPLAY_COORDS, HV9 calibration on the central
%       50 % of the screen, the same file/link filters, tracker set-up
%       (calibration and validation), then the EDF file is opened.
%       MODE is 'on' or 'dummy' (EyelinkInit dummy mode, no tracker needed).
%   attention_eyelink('start', cfg)      'xDAT 110' message + StartRecording
%   attention_eyelink('message', code)   'xDAT <code>' message
%   attention_eyelink('status', text)    record_status_message on the host
%   info = attention_eyelink('stop', cfg, info, localEdfPath)
%       'xDAT 111' message, StopRecording, CloseFile, ReceiveFile
%
% Call 'init' while DataPixx pixel mode is DISABLED: the calibration
% screens put arbitrary colours on the trigger pixel.

switch lower(action)
    case 'init'
        [mode, window, cfg, edfHostName] = varargin{:};
        info = struct('mode', mode, 'connected', false, 'tracker', 'n/a', ...
            'edf_host_name', edfHostName, 'edf_local_file', 'n/a', ...
            'recording', false, 'file_received', false, 'eye_used', NaN);
        dummy = strcmp(mode, 'dummy');
        el = EyelinkInitDefaults(window);
        if strcmp(cfg.eyelink.calibrationBackground, 'task')
            el.backgroundcolour = round(cfg.stimulus.backgroundRgb(1));
        else
            el.backgroundcolour = BlackIndex(el.window);
        end
        el.msgfontcolour = WhiteIndex(el.window);
        el.imgtitlecolour = WhiteIndex(el.window);
        el.targetbeep = 0;
        el.calibrationtargetcolour = WhiteIndex(el.window);
        el.calibrationtargetsize = 1;
        el.calibrationtargetwidth = 0.5;
        el.displayCalResults = 1;
        el.eyeimgsize = 30;
        EyelinkUpdateDefaults(el);
        if ~EyelinkInit(double(dummy), 1)
            error('Attention:EyeLinkInit', ['EyeLink initialisation failed. ' ...
                'Check the tracker and the network cable, or untick the eye ' ...
                'tracker in the launcher.']);
        end
        info.connected = true;
        try
            [~, vs] = Eyelink('GetTrackerVersion');
            info.tracker = vs;
            fprintf('EyeLink tracker: %s\n', vs);
        catch
        end
        % Tell the tracker the real screen size (see the note in MSWM).
        [winW, winH] = Screen('WindowSize', window);
        Eyelink('command', 'screen_pixel_coords = %ld %ld %ld %ld', 0, 0, winW - 1, winH - 1);
        Eyelink('message', 'DISPLAY_COORDS %ld %ld %ld %ld', 0, 0, winW - 1, winH - 1);
        Eyelink('command', ['calibration_type = ' cfg.eyelink.calibrationType]);
        Eyelink('command', 'calibration_area_proportion = %.2f %.2f', ...
            cfg.eyelink.calibrationAreaProportion(1), cfg.eyelink.calibrationAreaProportion(2));
        Eyelink('command', 'validation_area_proportion = %.2f %.2f', ...
            cfg.eyelink.validationAreaProportion(1), cfg.eyelink.validationAreaProportion(2));
        Eyelink('command', 'file_event_filter = LEFT,RIGHT,FIXATION,SACCADE,BLINK,MESSAGE,BUTTON');
        Eyelink('command', 'link_sample_data  = LEFT,RIGHT,GAZE,AREA');
        Eyelink('command', 'link_event_data = GAZE,GAZERES,HREF,AREA,VELOCITY');
        Eyelink('command', 'link_event_filter = LEFT,RIGHT,FIXATION,BLINK,SACCADE,BUTTON');
        EyelinkDoTrackerSetup(el);
        WaitSecs(0.1);
        try
            eyeUsed = Eyelink('EyeAvailable');
            if eyeUsed == el.BINOCULAR
                eyeUsed = el.LEFT_EYE;
            end
            info.eye_used = eyeUsed;
        catch
        end
        status = Eyelink('openfile', edfHostName);
        if status ~= 0 && ~dummy
            error('Attention:EyeLinkFile', ...
                'Could not open %s on the EyeLink host.', edfHostName);
        end
        varargout{1} = info;

    case 'start'
        cfg = varargin{1};
        Eyelink('Message', 'xDAT %i', cfg.eyelink.xdatRecordingStart);
        Eyelink('StartRecording');
        WaitSecs(0.1);

    case 'message'
        Eyelink('Message', 'xDAT %d', varargin{1});

    case 'status'
        Eyelink('command', 'record_status_message "%s"', varargin{1});

    case 'stop'
        [cfg, info, localEdfPath] = varargin{:};
        try Eyelink('Message', 'xDAT %i', cfg.eyelink.xdatRecordingEnd); catch, end
        try Eyelink('StopRecording'); catch, end
        info.recording = false;
        try
            Eyelink('CloseFile');
            [folder, name, ext] = fileparts(localEdfPath);
            received = Eyelink('ReceiveFile', info.edf_host_name, folder, 1);
            hostCopy = fullfile(folder, info.edf_host_name);
            if received > 0 && exist(hostCopy, 'file') == 2
                movefile(hostCopy, fullfile(folder, [name ext]));
                info.file_received = true;
                info.edf_local_file = [name ext];
                fprintf('EyeLink data saved to %s\n', localEdfPath);
            elseif ~strcmp(info.mode, 'dummy')
                fprintf(2, ['WARNING: %s was not received from the EyeLink ' ...
                    'host. Copy it from the host PC by hand.\n'], info.edf_host_name);
            end
        catch err
            fprintf(2, 'WARNING: EyeLink file transfer failed: %s\n', err.message);
        end
        try Eyelink('Shutdown'); catch, end
        info.connected = false;
        varargout{1} = info;

    otherwise
        error('Attention:EyeLinkAction', 'Unknown action %s.', action);
end
end
