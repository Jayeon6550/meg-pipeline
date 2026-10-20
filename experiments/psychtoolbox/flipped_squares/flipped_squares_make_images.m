function [imageA, imageB, info] = flipped_squares_make_images(params, cfg, sizePx, checkPx)
%FLIPPED_SQUARES_MAKE_IMAGES Build the two polarity-flipped checkerboards.
%
%   Square board:      flipped_squares_make_images(params, cfg, squarePx)
%   Full-screen board: flipped_squares_make_images(params, cfg, [w h], checkPx)
%
% Square board: uint8 RGB square of params.checksPerSide checks (squarePx
% rounded to a whole number of checks).  Full-screen board: a w x h image
% of checkPx checks with a check corner at the centre (the fixation dot);
% the board is mirror-symmetric about the vertical centre line with
% opposite polarity, so for an even width light and dark areas are exactly
% equal even with partial checks at the screen edges.
% Light and dark checks are placed symmetrically around the background
% luminance in normalized LUMINANCE units and converted to pixel values
% through cfg.displayGamma.  Because every image has equal light and dark
% area, the mean luminance of the screen is the background luminance
% whether pattern A, pattern B, or only the grey background is shown.

fullScreen = numel(sizePx) == 2;
if fullScreen
    widthPx = sizePx(1);
    heightPx = sizePx(2);
    checkPx = max(2, round(checkPx));
    n = NaN;
else
    n = params.checksPerSide;
    checkPx = max(1, round(sizePx / n));
    widthPx = checkPx * n;
    heightPx = widthPx;
end

Lbg = cfg.backgroundLuminance;
Llight = Lbg * (1 + params.contrast);
Ldark = Lbg * (1 - params.contrast);
if Llight > 1 || Ldark < 0 || params.contrast < 0
    error('FlippedSquares:ContrastTooHigh', ...
        'Contrast %.3f exceeds the display range at this background.', ...
        params.contrast);
end
toPixel = @(L) round(255 * L .^ (1 / cfg.displayGamma));
bgValue = toPixel(Lbg);
lightValue = toPixel(Llight);
darkValue = toPixel(Ldark);

[col, row] = meshgrid(0:widthPx - 1, 0:heightPx - 1);
if fullScreen
    % Coordinates relative to the screen centre (a check corner).
    col = col - floor(widthPx / 2);
    row = row - floor(heightPx / 2);
end
isLightA = mod(floor(row / checkPx) + floor(col / checkPx), 2) == 0;

planeA = darkValue * ones(heightPx, widthPx);
planeA(isLightA) = lightValue;
planeB = lightValue * ones(heightPx, widthPx);
planeB(isLightA) = darkValue;

imageA = uint8(repmat(planeA, [1 1 3]));
imageB = uint8(repmat(planeB, [1 1 3]));

% Contrast actually realized after 8-bit rounding (in luminance units).
toLum = @(v) (double(v) / 255) .^ cfg.displayGamma;
info = struct();
info.fullScreen = fullScreen;
info.squarePx = widthPx;          % square side; image width when full screen
info.widthPx = widthPx;
info.heightPx = heightPx;
info.checkPx = checkPx;
info.checksPerSide = n;           % NaN for the full-screen board
info.backgroundValue = bgValue;
info.lightValue = lightValue;
info.darkValue = darkValue;
info.requestedContrast = params.contrast;
info.actualContrast = (toLum(lightValue) - toLum(darkValue)) / ...
    (toLum(lightValue) + toLum(darkValue));
info.meanLuminanceA = mean(toLum(planeA(:)));
info.meanLuminanceB = mean(toLum(planeB(:)));
info.backgroundLuminance = toLum(bgValue);
info.displayGamma = cfg.displayGamma;
end
