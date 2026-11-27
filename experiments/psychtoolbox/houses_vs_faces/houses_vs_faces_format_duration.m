function text = houses_vs_faces_format_duration(seconds)
%HOUSES_VS_FACES_FORMAT_DURATION Human-readable run length, e.g. '4 min 02 s'.
if ~isfinite(seconds)
    text = 'n/a';
    return
end
seconds = round(seconds);
if seconds >= 60
    text = sprintf('%d min %02d s', floor(seconds / 60), mod(seconds, 60));
else
    text = sprintf('%d s', seconds);
end
end
