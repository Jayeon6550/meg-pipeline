function [polys, color, images, info] = button_lr_make_cue(params, cfg, pxPerDeg)
%BUTTON_LR_MAKE_CUE Arrow cue polygons (and images for the stimuli folder).
%
% polys{1} = left-pointing arrow, polys{2} = right-pointing arrow, as N x 2
% vertex lists in pixels relative to the screen centre (x right, y down).
% COLOR is the arrow grey: background * (1 - cueContrast).  IMAGES are
% uint8 RGB renderings (arrow + fixation dot on the grey background).

W = params.cueSizeDeg * pxPerDeg;      % arrow length
H = 0.6 * W;                           % head height
T = 0.2 * W;                           % shaft thickness
L = 0.45 * W;                          % head length
right = [ -W/2, -T/2;  W/2 - L, -T/2;  W/2 - L, -H/2;  W/2, 0; ...
           W/2 - L,  H/2;  W/2 - L,  T/2; -W/2,  T/2];
left = [-right(:, 1), right(:, 2)];
polys = {left, right};
grey = round(cfg.backgroundGrey * (1 - params.cueContrast));
color = grey * [1 1 1];

side = 2 * ceil(max(W, H) / 2) + 20;
[x, y] = meshgrid((1:side) - (side + 1) / 2, (1:side) - (side + 1) / 2);
fixR = max(cfg.fixationMinDiameterPx, cfg.fixationDiameterDeg * pxPerDeg) / 2;
images = cell(2, 1);
for k = 1:2
    inside = inpolygon(x, y, polys{k}(:, 1), polys{k}(:, 2));
    img = repmat(uint8(cfg.backgroundGrey), [side, side, 3]);
    for c = 1:3
        plane = img(:, :, c);
        plane(inside) = color(c);
        plane(x .^ 2 + y .^ 2 <= fixR ^ 2) = cfg.fixationColor(c);
        img(:, :, c) = plane;
    end
    images{k} = img;
end
info = struct('arrowLengthPx', W, 'arrowHeightPx', H, 'pxPerDeg', pxPerDeg, ...
    'arrowGrey', grey, 'backgroundGrey', cfg.backgroundGrey, ...
    'weberContrast', (grey - cfg.backgroundGrey) / cfg.backgroundGrey, ...
    'cueSizeDeg', params.cueSizeDeg);
end
