function report = self_test()
%SELF_TEST Run headless checks for assets, triggers, and randomization.
%
% This test does not open Psychtoolbox or DataPixx, so it is safe to run on
% a development computer:
%   self_test
% or:
%   main([], 'validate')

projectRoot = fileparts(mfilename('fullpath'));
manifestPath = fullfile(projectRoot, 'stimuli', 'stimulus_manifest.csv');
manifest = readtable(manifestPath, 'TextType', 'string', ...
    'Encoding', 'UTF-8', 'VariableNamingRule', 'preserve');

manifestReport = validate_arabic_localizer_manifest(manifest, projectRoot);
triggerMap = meg_trigger_map();
assert(height(triggerMap.conditions) == 4, ...
    'Expected four condition trigger mappings.');
assert(numel(unique(triggerMap.conditions.channel)) == 4, ...
    'Condition trigger channels must be unique.');
assert(~ismember(triggerMap.runStart.channel, triggerMap.conditions.channel), ...
    'The run-start channel must not overlap a condition channel.');
assert(all(triggerMap.conditions.channel >= 224 & ...
    triggerMap.conditions.channel <= 231), ...
    'Every condition trigger must use a KIT trigger channel.');

cfg = arabic_localizer_config('production');
assert(cfg.expectedRefreshHz == 120, ...
    'MEG production must target the VPixx project''s 120 Hz refresh.');
assert(cfg.nominalViewingDistanceCm == 60, ...
    'The documented nominal eye-to-screen distance must remain 60 cm.');
assert(cfg.ignoreImageAlpha, ...
    'The confirmed protocol must preserve the SEEG alpha-channel behavior.');
assert(cfg.stimulusSeconds * cfg.expectedRefreshHz == 120, ...
    'The 1 s stimulus must span a nominal 120 MEG refreshes.');
assert(cfg.blankSeconds * cfg.expectedRefreshHz == 120, ...
    'The 1 s blank must span a nominal 120 MEG refreshes.');
assert(cfg.preRunBlankSeconds * cfg.expectedRefreshHz == 240, ...
    'The 2 s pre-run baseline must span a nominal 240 MEG refreshes.');
assert(cfg.triggerPulseFrames == 1, ...
    'The MEG trigger pulse must be scheduled for one 120 Hz refresh.');
originalRng = rng;
restoreRng = onCleanup(@() rng(originalRng));
rng(20260928, 'twister');

nSchedules = 100;
for iteration = 1:nSchedules
    schedule = build_arabic_localizer_schedule(manifest, cfg, triggerMap);
    assert(height(schedule) == 160, ...
        'Production schedule must contain 160 presentations.');
    assert(numel(unique(schedule.trigger_channel)) == 4, ...
        'Every condition trigger must occur in the schedule.');

    for passNumber = 1:cfg.nPasses
        passRows = schedule.pass_number == passNumber;
        assert(nnz(passRows) == 80, 'Every pass must contain 80 items.');
        assert(numel(unique(string(schedule.stimulus_id(passRows)))) == 80, ...
            'Every stimulus must occur exactly once per pass.');
    end
    assert(string(schedule.stimulus_id(80)) ~= ...
        string(schedule.stimulus_id(81)), ...
        'The pass boundary must not immediately repeat a stimulus.');

    conditions = string(schedule.condition);
    runLength = 1;
    for row = 2:numel(conditions)
        if conditions(row) == conditions(row - 1)
            runLength = runLength + 1;
        else
            runLength = 1;
        end
        assert(runLength <= cfg.maxConditionRun, ...
            'A schedule exceeded the maximum condition run length.');
    end
end

debugCfg = arabic_localizer_config('debug');
debugSchedule = build_arabic_localizer_schedule( ...
    manifest, debugCfg, triggerMap);
assert(height(debugSchedule) == 16, ...
    'Debug schedule must contain 16 presentations.');

% Exercise the event exporter without opening Psychtoolbox.  The required
% BIDS columns must lead the table, and MNE-BIDS alignment fields remain n/a
% until preprocessing reads the corresponding raw KIT trigger stream.
eventSchedule = schedule;
eventSchedule.presented = true(height(eventSchedule), 1);
eventSchedule.trigger_emitted = true(height(eventSchedule), 1);
eventSchedule.actual_stimulus_duration = repmat( ...
    cfg.stimulusSeconds, height(eventSchedule), 1);
eventRunInfo = struct('run_start_trigger_onset', 0, ...
    'run_start_trigger_emitted', true);
[events, eventsSidecar] = build_arabic_localizer_events( ...
    eventSchedule, eventRunInfo, cfg, triggerMap);
expectedEventColumns = {'onset', 'duration', 'trial_type', 'value', ...
    'sample', 'channel', 'stim_file', 'stimulus_id', ...
    'presentation_index', 'planned_duration', 'hardware_emitted'};
assert(isequal(events.Properties.VariableNames, expectedEventColumns), ...
    'The BIDS conversion-ready event columns or order changed unexpectedly.');
assert(height(events) == 161 && events.trial_type(1) == "run_start", ...
    'A full event table must contain run-start plus 160 stimuli.');
assert(all(events.onset == "n/a") && all(events.sample == "n/a"), ...
    'Unknown acquisition-relative onset/sample values must be BIDS n/a.');
assert(all(events.value == events.channel), ...
    'MNE-BIDS value must equal the single-channel KIT trigger channel.');
assert(events.duration(1) == "0" && ...
    all(str2double(events.duration(2:end)) == cfg.stimulusSeconds), ...
    'BIDS duration must contain measured display durations.');
assert(all(events.planned_duration(2:end) == cfg.stimulusSeconds), ...
    'The staging table must retain the configured planned duration.');
assert(all(~startsWith(events.stim_file(2:end), "stimuli/")), ...
    'BIDS stim_file paths must be relative to the /stimuli directory.');
assert(isfield(eventsSidecar, 'onset') && ...
    isfield(eventsSidecar, 'hardware_emitted'), ...
    'The events JSON sidecar must describe standard and custom columns.');
assert(strcmp(eventsSidecar.TriggerMode, 'single_channel'), ...
    'The lab pipeline requires TriggerMode=single_channel in events JSON.');
assert(contains(jsonencode(eventsSidecar), 'trial_type'), ...
    'The events JSON sidecar must be serializable.');

% Exercise interrupted and pre-presentation recovery states.  A displayed
% stimulus whose blank flip never completed has an unknown measured duration,
% while the configured target remains available in planned_duration.
partialSchedule = eventSchedule;
partialSchedule.presented(:) = false;
partialSchedule.trigger_emitted(:) = false;
partialSchedule.actual_stimulus_duration(:) = NaN;
partialSchedule.presented(1) = true;
[partialEvents, ~] = build_arabic_localizer_events( ...
    partialSchedule, eventRunInfo, cfg, triggerMap);
assert(height(partialEvents) == 2 && partialEvents.duration(2) == "n/a", ...
    'Interrupted stimuli must not be assigned a fabricated BIDS duration.');
assert(partialEvents.planned_duration(2) == cfg.stimulusSeconds, ...
    'Interrupted stimuli must retain their configured planned duration.');

emptySchedule = eventSchedule([], :);
emptyRunInfo = struct('run_start_trigger_onset', NaN, ...
    'run_start_trigger_emitted', false);
[emptyEvents, ~] = build_arabic_localizer_events( ...
    emptySchedule, emptyRunInfo, cfg, triggerMap);
assert(height(emptyEvents) == 0 && ...
    isequal(emptyEvents.Properties.VariableNames, expectedEventColumns), ...
    'A startup crash must still produce a header-only event table.');

% Verify the actual tab-delimited bytes, not only the in-memory table.  This
% catches accidental CSV output and column-order regressions before a session.
serializationDir = tempname;
mkdir(serializationDir);
serializationGuard = onCleanup(@() removeTestDirectory(serializationDir));
fullEventsPath = fullfile(serializationDir, 'full_events.tsv');
emptyEventsPath = fullfile(serializationDir, 'empty_events.tsv');
writetable(events, fullEventsPath, 'FileType', 'text', ...
    'Delimiter', '\t', 'Encoding', 'UTF-8');
writetable(emptyEvents, emptyEventsPath, 'FileType', 'text', ...
    'Delimiter', '\t', 'Encoding', 'UTF-8');
expectedHeader = strjoin(expectedEventColumns, sprintf('\t'));
fullEventsText = fileread(fullEventsPath);
emptyEventsText = fileread(emptyEventsPath);
assert(startsWith(fullEventsText, expectedHeader), ...
    'Persisted events output must use a tab-delimited BIDS header.');
assert(startsWith(emptyEventsText, expectedHeader), ...
    'Header-only recovery output must preserve the BIDS column header.');
assert(contains(fullEventsText, sprintf('\tn/a\t')), ...
    'Persisted events output must retain explicit BIDS n/a values.');
clear serializationGuard

report = struct();
report.manifest = manifestReport;
report.trigger_map = triggerMap;
report.production_schedules_tested = nSchedules;
report.debug_presentations = height(debugSchedule);
report.bids_event_rows_tested = height(events);
report.passed = true;

fprintf(['Arabic localizer self-test passed: %d assets, %d randomized ' ...
    'production schedules, %d debug presentations, %d event rows.\n'], ...
    manifestReport.asset_count, nSchedules, height(debugSchedule), ...
    height(events));
end

function removeTestDirectory(directoryPath)
% Remove only the unique temporary directory created by this self-test.
if exist(directoryPath, 'dir') == 7
    rmdir(directoryPath, 's');
end
end
