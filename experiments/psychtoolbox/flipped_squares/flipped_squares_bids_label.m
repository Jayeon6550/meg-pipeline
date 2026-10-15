function label = flipped_squares_bids_label(value, entity)
%FLIPPED_SQUARES_BIDS_LABEL Validate a BIDS label (alphanumeric only).
%
%   label = flipped_squares_bids_label('sub-P01', 'sub')  -> 'P01'
%
% BIDS labels may contain only letters and digits.  A leading '<entity>-'
% prefix is accepted and removed.  Anything else raises an error rather
% than being silently rewritten, so file names always match what the
% operator typed.
if isnumeric(value) && isscalar(value)
    value = sprintf('%02d', value);
end
if ~ischar(value)
    try
        value = char(value);
    catch
        error('FlippedSquares:InvalidLabel', ...
            'The %s label must be text.', entity);
    end
end
label = strtrim(value);
prefix = [entity '-'];
if numel(label) > numel(prefix) && strcmpi(label(1:numel(prefix)), prefix)
    label = label(numel(prefix) + 1:end);
end
if isempty(label)
    error('FlippedSquares:InvalidLabel', ...
        'Enter a %s label (letters and digits only, e.g. 01 or P01).', ...
        entity);
end
if isempty(regexp(label, '^[A-Za-z0-9]+$', 'once'))
    error('FlippedSquares:InvalidLabel', ...
        ['The %s label "%s" is not valid BIDS: use letters and digits ' ...
        'only (no spaces, "-" or "_").'], entity, strtrim(value));
end
end
