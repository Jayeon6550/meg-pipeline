function flipped_squares_write_json(filePath, value)
%FLIPPED_SQUARES_WRITE_JSON Write a MATLAB value as pretty-printed UTF-8 JSON.
try
    text = jsonencode(value, 'PrettyPrint', true);
catch
    text = jsonencode(value);   % older MATLAB/Octave without PrettyPrint
end
fid = fopen(filePath, 'w', 'n', 'UTF-8');
if fid == -1
    error('FlippedSquares:CannotWriteJson', ...
        'Could not open %s for writing.', filePath);
end
fprintf(fid, '%s\n', text);
fclose(fid);
end
