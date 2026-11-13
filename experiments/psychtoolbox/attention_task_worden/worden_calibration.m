function out = worden_calibration(action, projectRoot, subject, session, value, details)
%WORDEN_CALIBRATION Per-participant red/green isoluminance value.
%
%   info = worden_calibration('load', projectRoot, subject, session)
%       info.greenValue ([] if none), info.file, info.source
%   file = worden_calibration('save', projectRoot, subject, session, value, details)
%
% The value comes from worden_flicker and is kept in
% calibration/sub-<label>_ses-<label>_flickerphotometry.json.

subject = worden_bids_label(subject, 'sub');
session = worden_bids_label(session, 'ses');
folder = fullfile(projectRoot, 'calibration');
file = fullfile(folder, sprintf('sub-%s_ses-%s_flickerphotometry.json', subject, session));
switch action
    case 'load'
        out = struct('greenValue', [], 'file', file, 'source', 'default');
        if exist(file, 'file') == 2
            try
                data = jsondecode(fileread(file));
                out.greenValue = data.GreenValue;
                out.source = 'flicker photometry';
            catch
            end
        end
    case 'save'
        if exist(folder, 'dir') ~= 7
            mkdir(folder);
        end
        details.GreenValue = value;
        details.Subject = subject;
        details.Session = session;
        details.SavedAt = datestr(now, 'yyyy-mm-ddTHH:MM:SS');
        worden_write_json(file, details);
        out = file;
    otherwise
        error('Worden:Calibration', 'Unknown action %s.', action);
end
end
