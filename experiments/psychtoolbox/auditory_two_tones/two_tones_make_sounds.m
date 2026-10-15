function [sounds, info] = two_tones_make_sounds(params, cfg)
%TWO_TONES_MAKE_SOUNDS Ramped pure tones as nChannels x nSamples buffers.
%
% sounds{1} = low tone, sounds{2} = high tone.  Each tone is a sine of the
% requested frequency with raised-cosine on/off ramps, peak amplitude
% 10^(levelDbfs/20), identical in all channels.  The tone starts at phase
% 0 so its onset is exactly the first sample.

fs = cfg.audioSampleRate;
n = round(params.toneSeconds * fs);
nRamp = round(params.rampSeconds * fs);
t = (0:n - 1) / fs;
env = ones(1, n);
if nRamp > 0
    rampUp = 0.5 * (1 - cos(pi * (0:nRamp - 1) / nRamp));
    env(1:nRamp) = rampUp;
    env(end - nRamp + 1:end) = fliplr(rampUp);
end
amp = 10 ^ (params.levelDbfs / 20);
if amp > 1
    error('TwoTones:Clipping', 'Level %.1f dBFS would clip.', params.levelDbfs);
end
freqs = [params.lowFreqHz, params.highFreqHz];
sounds = cell(2, 1);
for k = 1:2
    y = amp * env .* sin(2 * pi * freqs(k) * t);
    sounds{k} = repmat(y, cfg.audioChannels, 1);
end
info = struct();
info.sampleRate = fs;
info.nSamples = n;
info.rampSamples = nRamp;
info.durationSeconds = n / fs;
info.frequenciesHz = freqs;
info.peakAmplitude = amp;
info.levelDbfs = params.levelDbfs;
info.rmsDbfs = 20 * log10(sqrt(mean(sounds{1}(1, :) .^ 2)));
info.channels = cfg.audioChannels;
end
