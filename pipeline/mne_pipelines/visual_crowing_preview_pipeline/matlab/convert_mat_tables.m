function convert_mat_tables(manifest_csv, out_dir)
% CONVERT_MAT_TABLES  Export EXP.data (MATLAB table) from every subject's
% behavioral .mat to CSV so the Python pipeline can read it.
% Also exports DEMO (age/sex) into demographics.csv.
%
% Usage (from PowerShell):
%   matlab -batch "convert_mat_tables('<manifest.csv>','<out_dir>')"

if nargin < 2, error('need manifest_csv and out_dir'); end
if ~exist(out_dir, 'dir'), mkdir(out_dir); end

opts = detectImportOptions(manifest_csv, 'Delimiter', ',', 'TextType', 'string');
opts = setvartype(opts, {'subject','mat'}, 'string');
T = readtable(manifest_csv, opts);
demo = table();

for i = 1:height(T)
    sv = T.subject(i);
    if ismissing(sv), continue; end
    sub = sprintf('%03d', str2double(sv));
    matfile = T.mat(i);
    if ismissing(matfile), matfile = ""; end
    if strlength(matfile) == 0 || ~isfile(matfile)
        fprintf('sub-%s: no .mat, skipping\n', sub);
        continue
    end
    try
        S = load(matfile);
        E = S.EXP;
        D = E.data;
        if ~istable(D), D = struct2table(D); end
        outfile = fullfile(out_dir, sprintf('sub-%s_expTable.csv', sub));
        writetable(D, outfile);
        fprintf('sub-%s: wrote %d trials -> %s\n', sub, height(D), outfile);

        d = E.DEMO;
        row = table(string(sub), string(d.ID), string(d.sex), d.age, ...
            d.order, string(datestr(d.date)), height(D), ...
            'VariableNames', {'subject','ID','sex','age','order', ...
                              'date','n_trials'});
        demo = [demo; row]; %#ok<AGROW>
    catch ME
        fprintf('sub-%s: FAILED (%s)\n', sub, ME.message);
    end
end

writetable(demo, fullfile(out_dir, 'demographics.csv'));
fprintf('Wrote demographics for %d subjects\n', height(demo));
end
