function [imageA, imageB, info] = flipped_squares_make_images(params, cfg, squarePx)
%FLIPPED_SQUARES_MAKE_IMAGES Build the two polarity-flipped checkerboards.
%
%   [imageA, imageB, info] = flipped_squares_make_images(params, cfg, squarePx)
%
% Returns uint8 RGB images (squarePx rounded to a whole number of checks).
% Light and dark checks are placed symmetrically around the background
% luminance in normalized LUMINANCE units and converted to pixel values
% through cfg.displayGamma.  Because every image has equal light and dark
% area, the mean luminance of the screen is the background luminance
% whether pattern A, pattern B, or only the grey background is shown.

n = params.checksPerSide;
checkPx = max(1, round(squarePx / n));
sidePx = checkPx * n;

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

[col, row] = meshgrid(0:sidePx - 1, 0:sidePx - 1);
isLightA = mod(floor(row / checkPx) + floor(col / checkPx), 2) == 0;

planeA = darkValue * ones(sidePx, sidePx);
planeA(isLightA) = lightValue;
planeB = lightValue * ones(sidePx, sidePx);
planeB(isLightA) = darkValue;

imageA = uint8(repmat(planeA, [1 1 3]));
imageB = uint8(repmat(planeB, [1 1 3]));

% Contrast actually realized after 8-bit rounding (in luminance units).
toLum = @(v) (double(v) / 255) .^ cfg.displayGamma;
info = struct();
info.squarePx = sidePx;
info.checkPx = checkPx;
info.checksPerSide = n;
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
