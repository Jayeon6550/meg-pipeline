function dial_probe(phaseSec, leadInSec)
% DIAL_PROBE  Record and assess what the Current Designs dial sends via the 905.
%
% What the 905 does with the dial (from the 905 Getting Started manual and
% the 932 manual)
% -----------------------------------------------------------------------
% Buttons on a 905 send the digits 1-5 and the trigger sends 't'. The only
% Current Designs output that uses the letters 't' and 'b' is their
% scroll-wheel / dial mode ("T for up, B for down"). So the 905 recognises
% the dial and decodes direction itself: each 1 degree step is one short
% key tap, 't' for one direction and 'b' for the other.
%
% A clean decode therefore means: one full turn clockwise = ~360 taps of
% one letter and almost none of the other. Mixed letters inside a single
% turn mean the 905 is mis-decoding, most likely because its optical gain
% was set while the dial was not moving (the 905 sets gain at the moment
% the USB cable is attached, manual tip 4) so a threshold sits in the
% wrong place for one encoder channel.
%
% This script records every key event with timestamps, saves them to a CSV
% next to this file, and reports per phase: counts of t and b, the net
% steps (t - b), the decode quality |net| / total, and the taps grouped
% into clicks.
%
% Phases (announced on the console and by beeps):
%   instructions       read them, press ENTER when ready
%   lead-in            walk to the dial                         (leadInSec)
%   1 beep    LEFT     ONE FULL TURN counter-clockwise, slowly  (phaseSec)
%   2 beeps   RIGHT    ONE FULL TURN clockwise, slowly          (phaseSec)
%   3 beeps   STILL    let go, do not touch the dial            (phaseSec/2)
%   4 beeps   done, come back to the PC
%
% Usage:  dial_probe            % 15 s per turn, 10 s lead-in
%         dial_probe(20)        % 20 s per turn
%         dial_probe(20, 15)    % 20 s per turn, 15 s lead-in
%
% Before running: attach the dial (and bundle, if used) to the 905 FIRST,
% then plug in the USB cable WHILE SOMEONE TURNS THE DIAL, so that the
% auto-gain sees both light levels of each channel.
% Nobody should type on the PC keyboard while it records.

if nargin < 1 || isempty(phaseSec),  phaseSec  = 15; end
if nargin < 2 || isempty(leadInSec), leadInSec = 10; end

KbName('UnifyKeyNames');
keyT = KbName('t');
keyB = KbName('b');

phaseName = {'LEFT', 'RIGHT', 'STILL'};
phaseDur  = [phaseSec, phaseSec, phaseSec / 2];

% Listen to all keyboards: on Windows the dial's own keyboard interface
% cannot be opened on its own reliably, but the default queue receives it.
KbQueueCreate();
KbQueueStart();
cleanup = onCleanup(@() KbQueueRelease()); %#ok<NASGU>

fprintf('\n=============================================================\n');
fprintf(' DIAL PROBE (one full turn each way)\n');
fprintf('-------------------------------------------------------------\n');
fprintf(' Put a mark on the dial so you can see one full turn.\n');
fprintf(' After you press ENTER, a %d s countdown starts: walk to the dial.\n', leadInSec);
fprintf(' Then follow the beeps:\n');
fprintf(' 1 beep  : LEFT  - exactly ONE FULL TURN counter-clockwise,\n');
fprintf('                   slow and smooth, then stop (%d s available)\n', round(phaseDur(1)));
fprintf(' 2 beeps : RIGHT - exactly ONE FULL TURN clockwise,\n');
fprintf('                   slow and smooth, then stop (%d s available)\n', round(phaseDur(2)));
fprintf(' 3 beeps : STILL - let go of the dial, do not touch it (%d s)\n', round(phaseDur(3)));
fprintf(' 4 beeps : done, come back to the PC.\n');
fprintf(' Nobody should type on the PC keyboard after pressing ENTER.\n');
fprintf('=============================================================\n\n');

input('Press ENTER when you are ready to start the countdown... ', 's');
fprintf('\n');

% Stop the 905's key taps from being typed into the MATLAB console while we
% record (ListenChar(-1) suppresses console input without touching the
% keyboard queue). Restored by the cleanup object below.
try
    ListenChar(-1);
    restoreChars = onCleanup(@() ListenChar(0)); %#ok<NASGU>
catch
    fprintf('(could not suppress console input; taps will be echoed at the prompt)\n');
end

for s = leadInSec:-1:1
    fprintf('Starting in %2d s...\n', s);
    WaitSecs(1);
end
KbQueueFlush([], 3);   % drop anything that arrived during the walk

% ---- record -----------------------------------------------------------
T = zeros(0, 1); K = zeros(0, 1); P = false(0, 1); PH = zeros(0, 1);
tStart = GetSecs;
for p = 1:3
    beeps(p);
    fprintf('>>> %-5s phase (%d s) <<<\n', phaseName{p}, round(phaseDur(p)));
    t0 = GetSecs;
    while GetSecs - t0 < phaseDur(p)
        while KbEventAvail() > 0
            e = KbEventGet();
            T(end+1, 1)  = e.Time - tStart; %#ok<AGROW>
            K(end+1, 1)  = e.Keycode;       %#ok<AGROW>
            P(end+1, 1)  = logical(e.Pressed); %#ok<AGROW>
            PH(end+1, 1) = p;               %#ok<AGROW>
        end
        WaitSecs(0.002);
    end
end
beeps(4);
fprintf('\n>>> RECORDING OVER. You can come back to the PC. <<<\n\n');

% ---- save raw log -----------------------------------------------------
letter = repmat('?', size(K));
letter(K == keyT) = 't';
letter(K == keyB) = 'b';
here = fileparts(mfilename('fullpath'));
logName = fullfile(here, sprintf('dial_probe_log_%s.csv', datestr(now, 'yyyymmdd_HHMMSS')));
fid = fopen(logName, 'w');
fprintf(fid, 'time_s,phase,key,keycode,pressed\n');
for i = 1:numel(T)
    fprintf(fid, '%.6f,%s,%s,%d,%d\n', T(i), phaseName{PH(i)}, letter(i), K(i), P(i));
end
fclose(fid);
fprintf('Raw log (%d events) saved to:\n  %s\n\n', numel(T), logName);

if isempty(T)
    fprintf('No key events at all. Check the 905 LEDs react to the dial, replug the USB.\n');
    return;
end

% ---- de-repeat: drop a press of a key that is already down -------------
keep = true(size(K));
down = struct('t', false, 'b', false);
for i = 1:numel(K)
    L = letter(i);
    if L == '?', continue; end
    if P(i)
        if down.(L), keep(i) = false; else, down.(L) = true; end
    else
        down.(L) = false;
    end
end
nRepeat = sum(~keep);
press = keep & P;

% ---- 1. counts, net steps, decode quality ------------------------------
fprintf('STEP COUNTS  (one tap = one step; a clean decode gives ~360 of ONE letter per turn)\n');
fprintf('  %-5s     t     b  other    net(t-b)   quality |net|/(t+b)\n', 'phase');
net = zeros(1, 3); qual = nan(1, 3);
for p = 1:3
    m = PH == p & press;
    nt = sum(m & letter == 't'); nb = sum(m & letter == 'b'); no = sum(m & letter == '?');
    net(p) = nt - nb;
    if nt + nb > 0, qual(p) = abs(net(p)) / (nt + nb); end
    fprintf('  %-5s %5d %5d %6d  %+9d   %s\n', phaseName{p}, nt, nb, no, net(p), pct(qual(p)));
end
if nRepeat > 0, fprintf('  (%d auto-repeat presses removed)\n', nRepeat); end

held = [];
for L = 'tb'
    pr = find(press & letter == L);
    for i = pr'
        nxt = find(~P & letter == L & (1:numel(T))' > i, 1);
        if ~isempty(nxt), held(end+1) = T(nxt) - T(i); end %#ok<AGROW>
    end
end
if ~isempty(held), fprintf('  key held per tap, median %.1f ms\n', 1000 * median(held)); end

% Threshold chatter: long runs of strictly alternating t/b taps only a few
% ms apart are not hand motion; they mean one encoder channel is sitting
% exactly on its threshold and noise is flipping it.
for p = 1:3
    i = find(PH == p & press & letter ~= '?');
    if numel(i) < 3, continue; end
    dt = diff(T(i)); alt = letter(i(2:end)) ~= letter(i(1:end-1));
    chatter = sum(dt < 0.006 & alt);
    if chatter > 20
        fprintf('  %-5s: %d taps are fast alternating t/b chatter (< 6 ms apart): a channel is on its threshold.\n', ...
            phaseName{p}, chatter);
    end
end
fprintf('\n');

% ---- 2. taps grouped into clicks / bursts -------------------------------
frameGap = 0.10;   % s of silence that separates two groups of taps
fprintf('TAP GROUPS  (taps separated by silences > %.0f ms; net per group, 0 = wasted motion)\n', 1000 * frameGap);
for p = 1:2
    i = find(PH == p & press & letter ~= '?');
    if isempty(i), fprintf('  %-5s: no taps\n', phaseName{p}); continue; end
    cut = [1; find(diff(T(i)) > frameGap) + 1; numel(i) + 1];
    nG = numel(cut) - 1; gnet = zeros(1, nG); gsize = zeros(1, nG);
    lines = cell(1, nG);
    for f = 1:nG
        sel = i(cut(f):cut(f+1) - 1);
        s = letter(sel)';
        gnet(f) = sum(s == 't') - sum(s == 'b');
        gsize(f) = numel(sel);
        lines{f} = sprintf('%s  (net %+d)', s, gnet(f));
    end
    fprintf('  %-5s: %d groups, median %d taps/group, groups with net 0: %d of %d\n', ...
        phaseName{p}, nG, median(gsize), sum(gnet == 0), nG);
    for f = 1:min(10, nG), fprintf('    %2d: %s\n', f, lines{f}); end
    if nG > 10, fprintf('    ... (%d more)\n', nG - 10); end
end
fprintf('\n');

% ---- 3. verdict ---------------------------------------------------------
fprintf('VERDICT\n');
ok = true;
for p = 1:2
    if isnan(qual(p))
        fprintf('  %-5s: no taps recorded (were you at the dial?)\n', phaseName{p}); ok = false;
    elseif qual(p) >= 0.9
        fprintf('  %-5s: clean decode, %s one letter: %+d steps for one turn (expect about %s360).\n', ...
            phaseName{p}, pct(qual(p)), net(p), sgn(net(p)));
    else
        fprintf('  %-5s: MIXED letters (%s). The 905 is mis-decoding the dial.\n', phaseName{p}, pct(qual(p)));
        ok = false;
    end
end
if ok
    if sign(net(1)) ~= sign(net(2)) && net(1) ~= 0
        if net(1) < 0, fprintf('  Mapping: LEFT (counter-clockwise) = ''b'', RIGHT (clockwise) = ''t''.\n');
        else,          fprintf('  Mapping: LEFT (counter-clockwise) = ''t'', RIGHT (clockwise) = ''b''.\n'); end
    else
        fprintf('  Both turns gave the same letter: check that you turned opposite ways.\n');
    end
else
    fprintf(['  Fix the 905 optical gain before going further (905 manual, user tip 4):\n' ...
             '   1. Attach the dial (and bundle) to P4 first.\n' ...
             '   2. Unplug the 905 USB, then plug it back in WHILE SOMEONE TURNS THE DIAL,\n' ...
             '      and keep turning for a few seconds.\n' ...
             '   3. Run dial_probe again. If still mixed, repeat with the dial plugged\n' ...
             '      straight into P4 without the bundle extension.\n']);
end
if sum(PH == 3 & press) > 0
    fprintf('  Note: %d taps arrived during STILL (dial still settling, or noise).\n', sum(PH == 3 & press));
end

% ---- helpers ------------------------------------------------------------
    function beeps(n)
        for k = 1:n
            try
                Beeper(900, 0.6, 0.12);
            catch
                beep;
            end
            WaitSecs(0.15);
        end
    end
end

function s = pct(q)
if isnan(q), s = 'n/a'; else, s = sprintf('%3.0f%%', 100 * q); end
end

function s = sgn(x)
if x < 0, s = '-'; else, s = '+'; end
end
