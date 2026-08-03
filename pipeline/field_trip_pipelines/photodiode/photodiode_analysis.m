function photodiode_analysis()
% PHOTODIODE_ANALYSIS  Rise-only trigger/photodiode timing for the two swapped
% KIT recordings sub-photodiode_01.con and _02.con.
%
% Focus: RISING edges only (black->white onset). Falling edges are ignored
% entirely, by request.
%
% Reads the .con via FieldTrip (ft_read_header / ft_read_data). Channels are
% identified BY CONTENT (trigger ~2.6 V, photodiodes ~5 V) so the analysis is
% immune to the +1 FieldTrip vs KIT indexing offset.
%
% Channel roles (KIT 0-indexed -> FieldTrip 1-indexed = KIT+1):
%   trigger 224 -> ftidx 225
%   HIGH-sens 232 -> ftidx 233
%   LOW-sens  233 -> ftidx 234
%   _01: HIGH=stim monitor, LOW=projector
%   _02: HIGH=projector,    LOW=stim monitor
%
% The LOW-sensitivity channel is the trustworthy instrument (clean single-sample
% onsets). The HIGH-sensitivity channel resolves sub-frame flicker and is only
% reported for comparison.
%
% Writes results_matlab.txt, results_matlab.mat and fig_matlab_onsets.png.

here   = fileparts(mfilename('fullpath'));
files  = {'sub-photodiode_01.con','sub-photodiode_02.con'};
tags   = {'01','02'};
% role of each sensitivity channel per file
lowRole  = {'proj','stim'};    % LOW-sens (ftidx 234) screen in file 01, 02
highRole = {'stim','proj'};    % HIGH-sens (ftidx 233) screen in file 01, 02

FRAC   = 0.5;      % threshold as fraction of [1st,99th] pct range
REFR_S = 0.5;      % debounce between accepted rising edges (s)
TOL_S  = 0.15;     % max trigger->screen pairing distance (s)

lines = {};
log = @(varargin) push(sprintf(varargin{:}));
    function push(s), lines{end+1}=s; disp(s); end %#ok<AGROW>

log('==============================================================');
log(' PHOTODIODE / TRIGGER TIMING  (MATLAB, rise-only)');
log('==============================================================');

R = struct();
for k = 1:2
    f = fullfile(here, files{k});
    [trig, high, low, fs] = read_three(f);      % identified by content
    log('--- %s : LOW=%s, HIGH=%s  (Fs=%g Hz) ---', files{k}, ...
        lowRole{k}, highRole{k}, fs);

    tr = rise_edges(trig, fs, FRAC, REFR_S);    % trigger rising edges
    lo = rise_edges(low,  fs, FRAC, REFR_S);    % low-sens screen rises (clean)
    if strcmp(highRole{k},'proj')
        hi = envelope_onsets(high, fs, FRAC, 0.040, REFR_S); % DLP pulse train
    else
        hi = rise_edges(high, fs, FRAC, REFR_S);
    end

    lagLow  = pair_lag_ms(tr, lo, fs, TOL_S);
    lagHigh = pair_lag_ms(tr, hi, fs, TOL_S);
    log('  trigger rises=%d  low=%d  high=%d  (screens carry +1 start flash)', ...
        numel(tr), numel(lo), numel(hi));
    log('  trig->%s  (LOW,clean)   n=%d mean %+7.3f sd %5.3f', ...
        lowRole{k}, numel(lagLow), mean(lagLow), std(lagLow));
    log('  trig->%s  (HIGH,flicker) n=%d mean %+7.3f sd %5.3f', ...
        highRole{k}, numel(lagHigh), mean(lagHigh), std(lagHigh));

    R.(['low_'  lowRole{k}])  = lagLow;
    R.(['high_' highRole{k}]) = lagHigh;
    R.fs = fs;
    if k==1, ovl = onset_segments(trig, low, high, fs); end
end

% ---- headline: low-sensitivity only --------------------------------------
tStim = mean(R.low_stim);  tProj = mean(R.low_proj);
log('==============================================================');
log(' HEADLINE  (low-sensitivity channel, rise-only)');
log('==============================================================');
log('  trigger 224 -> stimulus monitor : %+6.3f ms  (sd %.3f)', tStim, std(R.low_stim));
log('  trigger 224 -> projector        : %+6.3f ms  (sd %.3f)', tProj, std(R.low_proj));
log('  stimulus monitor -> projector   : %+6.3f ms  (%.2f frame @120Hz)', ...
    tProj-tStim, (tProj-tStim)/(1000/120));
log('  --> correct MEG events by +%.2f ms to lock to stimulus visibility.', tProj);

% ---- comparison: high-sens + counterbalance ------------------------------
cbP = 0.5*(mean(R.low_proj)+mean(R.high_proj));
cbS = 0.5*(mean(R.low_stim)+mean(R.high_stim));
log('--------------------------------------------------------------');
log(' COMPARISON (high-sensitivity is flicker-contaminated, rejected)');
log('  trig->proj: LOW %+.2f  HIGH %+.2f  counterbalance %+.2f', ...
    mean(R.low_proj), mean(R.high_proj), cbP);
log('  trig->stim: LOW %+.2f  HIGH %+.2f  counterbalance %+.2f', ...
    mean(R.low_stim), mean(R.high_stim), cbS);
log('  stim->proj: low-sens %+.2f  vs counterbalance %+.2f', ...
    tProj-tStim, cbP-cbS);

% ---- save ----------------------------------------------------------------
fid = fopen(fullfile(here,'results_matlab.txt'),'w');
fprintf(fid,'%s\n',lines{:}); fclose(fid);
save(fullfile(here,'results_matlab.mat'),'-struct','R');
make_figure(ovl, here);
log('wrote results_matlab.txt, results_matlab.mat, fig_matlab_onsets.png');
end

% ========================================================================= %
function [trig, high, low, fs] = read_three(confile)
% Read trigger + the two photodiode channels, identified BY CONTENT so the
% FieldTrip/KIT +1 indexing offset cannot cause a mix-up.
hdr = ft_read_header(confile); fs = hdr.Fs;
% probe a 30 s window to classify candidate channels
p0 = round(60*fs); p1 = min(hdr.nSamples, p0+round(30*fs))-1;
cand = 224:235;  cand = cand(cand<=hdr.nChans);
d = ft_read_data(confile,'chanindx',cand,'begsample',p0,'endsample',p1);
p2p = max(d,[],2)-min(d,[],2);
% trigger: p2p between 1.5 and 4 V ; photodiodes: p2p > 4.5 V
trigLocal = cand(find(p2p>1.5 & p2p<4, 1, 'first'));
pdLocal   = cand(p2p>4.5);
assert(~isempty(trigLocal) && numel(pdLocal)>=2, 'channel identification failed');
% HIGH-sens = KIT 232 = ftidx 233 (the LOWER of the two pd indices);
% LOW-sens  = KIT 233 = ftidx 234 (the HIGHER).
pdLocal = sort(pdLocal); highIdx = pdLocal(1); lowIdx = pdLocal(end);
fprintf('   channels: trig=ftidx %d, HIGH(232)=ftidx %d, LOW(233)=ftidx %d\n', ...
    trigLocal, highIdx, lowIdx);
trig = ft_read_data(confile,'chanindx',trigLocal);  trig = double(trig(:));
high = ft_read_data(confile,'chanindx',highIdx);    high = double(high(:));
low  = ft_read_data(confile,'chanindx',lowIdx);     low  = double(low(:));
end

% ------------------------------------------------------------------------- %
function idx = rise_edges(x, fs, frac, refr_s)
% First sample of each low->high crossing at frac of the [1,99] pct range.
lo = prctile(x,1); hi = prctile(x,99); thr = lo + frac*(hi-lo);
above = x > thr;
c = find(above(2:end) & ~above(1:end-1)) + 1;
idx = debounce(c, fs, refr_s);
end

% ------------------------------------------------------------------------- %
function idx = envelope_onsets(x, fs, frac, close_ms, refr_s)
% Block onset of a pulse-train channel (DLP projector on high sens).
% Morphological closing with base-MATLAB movmax/movmin (no toolbox needed).
lo = prctile(x,1); hi = prctile(x,99); thr = lo + frac*(hi-lo);
hot = double(x > thr);
w = max(1, round(close_ms/1000*fs));
dil = movmax(hot, 2*w+1) > 0.5;      % dilation
ero = movmin(double(dil), 2*w+1) > 0.5;  % erosion  => closing
c = find(ero(2:end) & ~ero(1:end-1)) + 1;
idx = debounce(c, fs, refr_s);
end

% ------------------------------------------------------------------------- %
function idx = debounce(c, fs, refr_s)
if isempty(c), idx = c; return; end
keep = c(1); last = c(1);
for i = 2:numel(c)
    if (c(i)-last)/fs > refr_s, keep(end+1)=c(i); last=c(i); end %#ok<AGROW>
end
idx = keep(:);
end

% ------------------------------------------------------------------------- %
function lags = pair_lag_ms(a, b, fs, tol_s)
% Nearest-neighbour lag b-a (ms) for each a within tol_s. Rise-only.
lags = [];
if isempty(a) || isempty(b), return; end
for i = 1:numel(a)
    [dmin, j] = min(abs(b - a(i)));
    if dmin/fs <= tol_s, lags(end+1) = (b(j)-a(i))/fs*1000; end %#ok<AGROW>
end
lags = lags(:);
end

% ------------------------------------------------------------------------- %
function ovl = onset_segments(trig, low, high, fs)
tr = rise_edges(trig, fs, 0.5, 0.5);
pre = round(0.012*fs); post = round(0.05*fs);
ovl.t = (-pre:post-1)/fs*1000;
grab = @(x) cell2mat(arrayfun(@(k) x(k-pre:k+post-1)', tr(6:205), 'uni', 0));
ovl.low = grab(low); ovl.high = grab(high);
end

% ------------------------------------------------------------------------- %
function make_figure(ovl, here)
f = figure('Visible','off','Position',[100 100 1100 450]);
subplot(1,2,1); plot(ovl.t, ovl.low', 'Color',[0.10 0.69 0.48 0.15]); hold on;
plot(ovl.t, mean(ovl.low,1), 'k', 'LineWidth',1.5); xline(0,'b--'); yline(2.5,'r:');
title('LOW sens (clean single-sample rise)'); xlabel('ms after trigger'); ylabel('V');
subplot(1,2,2); plot(ovl.t, ovl.high','Color',[0.92 0.41 0.20 0.15]); hold on;
plot(ovl.t, mean(ovl.high,1), 'k', 'LineWidth',1.5); xline(0,'b--'); yline(2.5,'r:');
title('HIGH sens (sub-frame flicker + jitter)'); xlabel('ms after trigger'); ylabel('V');
exportgraphics(f, fullfile(here,'fig_matlab_onsets.png'), 'Resolution',110);
close(f);
end
