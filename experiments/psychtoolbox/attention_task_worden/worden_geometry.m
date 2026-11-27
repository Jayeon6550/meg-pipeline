function G = worden_geometry(cfg, windowRect, screenWidthPx, greenValue)
%WORDEN_GEOMETRY Pixel sizes and positions of every stimulus element.
%
% Degrees are converted with the full screen width and the viewing
% distance of the KIT PROPixx set-up (cfg.screenWidthCm, viewingDistanceCm),
% so a debug window shows the same pixel sizes as the full screen.
% No Psychtoolbox call is made here (used by the headless self-test).

s = cfg.stimulus;
pxPerCm = screenWidthPx / cfg.screenWidthCm;
sizePx = @(deg) 2 * cfg.viewingDistanceCm * tand(deg / 2) * pxPerCm;   % extent
offsetPx = @(deg) cfg.viewingDistanceCm * tand(deg) * pxPerCm;        % eccentricity

G = struct();
G.window = [];
G.pxPerCm = pxPerCm;
G.cx = (windowRect(1) + windowRect(3)) / 2;
G.cy = (windowRect(2) + windowRect(4)) / 2;
G.windowRect = windowRect;
G.fixationRadius = max(2, sizePx(s.fixationDiameterDeg) / 2);
G.markerHalf = sizePx(s.markerSizeDeg) / 2;
G.markerX = round(offsetPx(s.markerLateralDeg));
G.markerY = round(offsetPx(s.markerVerticalDeg));
G.cueRadius = sizePx(s.cueDiameterDeg) / 2;
G.tHalf = sizePx(s.tSizeDeg) / 2;
G.tWidth = max(2, round(sizePx(s.tLineWidthDeg)));
G.dotRadius = max(2, sizePx(s.dotDiameterDeg) / 2);
G.dotStep = sizePx(s.dotDisplacementDeg) / 2;      % each dot: this far from the centre
G.backgroundRgb = s.backgroundRgb;
G.fixationColor = s.fixationColor;
G.markerColor = s.markerColor;
G.stimulusColor = s.stimulusColor;
G.textColor = s.textColor;
G.redRgb = s.redRgb;
G.greenRgb = [0 greenValue 0];
G.trigRect = [0 0 cfg.triggerRectSizePx cfg.triggerRectSizePx];
G.offRgb = [0 0 0];
end
