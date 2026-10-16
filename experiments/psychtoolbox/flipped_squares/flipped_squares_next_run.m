function nextRun = flipped_squares_next_run(bidsRoot, subject, session, cfg)
%FLIPPED_SQUARES_NEXT_RUN First run number with no existing output.
%
% Looks at meg/ events files and sourcedata/ snapshots (a crashed run may
% only have the latter), so a new run never overwrites an earlier one.
nextRun = 1;
try
    paths = flipped_squares_bids_paths(bidsRoot, subject, session, 1, cfg, false);
catch
    return
end
pattern = sprintf('^sub-%s_ses-%s_task-%s_run-(\\d+)_', ...
    paths.subject, paths.session, cfg.taskName);
used = [];
dirsToScan = {paths.megDir, paths.behDir, paths.sourceDir};
for k = 1:numel(dirsToScan)
    if exist(dirsToScan{k}, 'dir') ~= 7
        continue
    end
    listing = dir(dirsToScan{k});
    for f = 1:numel(listing)
        tokens = regexp(listing(f).name, pattern, 'tokens', 'once');
        if ~isempty(tokens)
            used(end + 1) = str2double(tokens{1}); %#ok<AGROW>
        end
    end
end
if ~isempty(used)
    nextRun = max(used) + 1;
end
end
