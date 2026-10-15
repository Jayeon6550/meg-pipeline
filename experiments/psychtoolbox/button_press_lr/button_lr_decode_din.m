function [presses, lastValue] = button_lr_decode_din(lastValue, values, times, cfg)
%BUTTON_LR_DECODE_DIN Button presses from successive DIN words.
%
%   [presses, lastValue] = button_lr_decode_din(lastValue, values, times, cfg)
%
% VALUES are DIN words in time order (from Datapixx('ReadDinLog') or
% successive Datapixx('GetDinValues') reads) and TIMES their timestamps.
% A press is a button bit going from released to pressed (rising edge if
% cfg.buttonActiveHigh, falling edge otherwise).  Releases are ignored.
% PRESSES is a struct array with fields time, bit, hand, button.

presses = struct('time', {}, 'bit', {}, 'hand', {}, 'button', {});
for k = 1:numel(values)
    v = double(values(k));
    for b = 1:numel(cfg.dinBits)
        bit = cfg.dinBits(b);
        wasDown = bitand(floor(lastValue / 2 ^ bit), 1) == 1;
        isDown = bitand(floor(v / 2 ^ bit), 1) == 1;
        if ~cfg.buttonActiveHigh
            wasDown = ~wasDown;
            isDown = ~isDown;
        end
        if isDown && ~wasDown
            presses(end + 1) = struct('time', times(k), 'bit', bit, ...
                'hand', cfg.dinHand{b}, 'button', cfg.dinButton{b}); %#ok<AGROW>
        end
    end
    lastValue = v;
end
end
