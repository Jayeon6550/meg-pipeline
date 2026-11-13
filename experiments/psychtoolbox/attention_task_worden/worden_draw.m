function worden_draw(action, G, varargin)
%WORDEN_DRAW Draw one frame, or one stimulus glyph, of the Worden task.
%
%   worden_draw('frame', G, spec, trigRgb)
%       SPEC fields: field   'upper' | 'lower' | '' (no location markers)
%                    center  'fixation' | 'cue' | 'none'
%                    cueSide 'left' | 'right', cueArrowColor 'red' | 'green'
%                    item    'none' | 'T' | 'dot1' | 'dot2'
%                    side    'left' | 'right', identity e.g. 'T_090', 'motion_up'
%       The trigger rectangle is drawn last, in TRIGRGB.
%   worden_draw('glyph', G, identity, x, y, scale)
%       A T, or a motion pictogram (start dot, arrow), for instruction screens.

w = G.window;
switch action
    case 'frame'
        [spec, trigRgb] = varargin{:};
        mx = 0;
        my = 0;
        if ~isempty(spec.field)
            my = G.cy + G.markerY * (1 - 2 * strcmp(spec.field, 'upper'));
            for sx = [-1 1]
                Screen('FillRect', w, G.markerColor, box(G.cx + sx * G.markerX, my, G.markerHalf));
            end
            mx = G.cx + G.markerX * (1 - 2 * strcmp(spec.side, 'left'));
        end
        switch spec.center
            case 'fixation'
                Screen('FillOval', w, G.fixationColor, box(G.cx, G.cy, G.fixationRadius));
            case 'cue'
                if strcmp(spec.cueArrowColor, 'red')
                    arrowRgb = G.redRgb;
                    discRgb = G.greenRgb;
                else
                    arrowRgb = G.greenRgb;
                    discRgb = G.redRgb;
                end
                Screen('FillOval', w, discRgb, box(G.cx, G.cy, G.cueRadius));
                % block arrow inside the disc, in units of the disc radius
                px = [-0.62 0.08 0.08 0.68 0.08 0.08 -0.62];
                py = [-0.17 -0.17 -0.44 0 0.44 0.17 0.17];
                if strcmp(spec.cueSide, 'left')
                    px = -px;
                end
                Screen('FillPoly', w, arrowRgb, [G.cx + px(:) * G.cueRadius, ...
                    G.cy + py(:) * G.cueRadius], 0);
        end
        switch spec.item
            case 'T'
                drawT(w, mx, my, identityAngle(spec.identity), G.tHalf, G.tWidth, G.stimulusColor);
            case {'dot1', 'dot2'}
                v = identityVector(spec.identity);
                step = G.dotStep * (2 * strcmp(spec.item, 'dot2') - 1);
                Screen('FillOval', w, G.stimulusColor, ...
                    box(mx + v(1) * step, my + v(2) * step, G.dotRadius));
        end
        Screen('FillRect', w, trigRgb, G.trigRect);

    case 'glyph'
        [identity, x, y, scale] = varargin{:};
        if strncmp(identity, 'T_', 2)
            drawT(w, x, y, identityAngle(identity), scale * G.tHalf, ...
                max(2, round(scale * G.tWidth)), G.stimulusColor);
        else
            v = identityVector(identity);
            len = scale * G.tHalf;
            a = [x y] - v * len;
            b = [x y] + v * len;
            n = [-v(2) v(1)];
            lw = max(2, round(scale * G.tWidth / 2));
            Screen('FillOval', w, G.stimulusColor, box(a(1), a(2), 1.6 * scale * G.dotRadius));
            Screen('FillRect', w, G.stimulusColor, [min(a(1), b(1)) - lw / 2, ...
                min(a(2), b(2)) - lw / 2, max(a(1), b(1)) + lw / 2, max(a(2), b(2)) + lw / 2]);
            head = 0.45 * len;
            Screen('FillPoly', w, G.stimulusColor, [b + v * head; b + n * head; b - n * head], 1);
        end
    otherwise
        error('Worden:DrawAction', 'Unknown action %s.', action);
end
end

function r = box(x, y, half)
r = [x - half, y - half, x + half, y + half];
end

function drawT(w, x, y, angleDeg, half, width, color)
% Upright T (angle 0): bar on top, stem down the middle.  Rotated clockwise
% in steps of 90 degrees, so both segments stay axis-aligned rectangles.
c = round(cosd(angleDeg));
s = round(sind(angleDeg));
R = [c -s; s c];                       % clockwise on a y-down screen
bar = (R * [-half half; -half -half])';       % rows: the two end points
stem = (R * [0 0; -half half])';
for seg = {bar, stem}
    p = seg{1};
    Screen('FillRect', w, color, [x + min(p(:, 1)) - width / 2, y + min(p(:, 2)) - width / 2, ...
        x + max(p(:, 1)) + width / 2, y + max(p(:, 2)) + width / 2]);
end
end

function a = identityAngle(identity)
a = str2double(identity(3:end));
end

function v = identityVector(identity)
switch identity
    case 'motion_up',    v = [0 -1];
    case 'motion_down',  v = [0 1];
    case 'motion_left',  v = [-1 0];
    case 'motion_right', v = [1 0];
    otherwise, error('Worden:Identity', 'Unknown stimulus %s.', identity);
end
end
