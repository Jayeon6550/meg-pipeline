function flipped_squares_write_tsv(filePath, columns, order)
%FLIPPED_SQUARES_WRITE_TSV Write a struct of equal-length columns as BIDS TSV.
%
% Each field of COLUMNS is an n-by-1 cell array of text, numeric, or
% logical column.  ORDER lists the field names in output order.  Numeric
% NaN and empty text become the BIDS missing value 'n/a'.  Logical values
% are written as 1/0.  Integer-valued numeric columns are written without
% decimals, other numeric columns with 6 decimals (microsecond precision).

if nargin < 3 || isempty(order)
    order = fieldnames(columns);
end
nCols = numel(order);
nRows = [];
text = cell(1, nCols);
for c = 1:nCols
    values = columns.(order{c});
    text{c} = formatColumn(values(:));
    if isempty(nRows)
        nRows = numel(text{c});
    elseif numel(text{c}) ~= nRows
        error('FlippedSquares:RaggedTable', ...
            'Column %s has %d rows; expected %d.', order{c}, ...
            numel(text{c}), nRows);
    end
end
if isempty(nRows)
    nRows = 0;
end

fid = fopen(filePath, 'w', 'n', 'UTF-8');
if fid == -1
    error('FlippedSquares:CannotWriteTsv', ...
        'Could not open %s for writing.', filePath);
end
fprintf(fid, '%s\n', strjoin(order(:)', sprintf('\t')));
for r = 1:nRows
    cells = cell(1, nCols);
    for c = 1:nCols
        cells{c} = text{c}{r};
    end
    fprintf(fid, '%s\n', strjoin(cells, sprintf('\t')));
end
fclose(fid);
end

function out = formatColumn(values)
n = numel(values);
out = cell(n, 1);
if iscell(values)
    for k = 1:n
        v = values{k};
        if isempty(v)
            out{k} = 'n/a';
        elseif ischar(v)
            % Tabs/newlines would break the TSV structure.
            out{k} = regexprep(v, '[\t\r\n]', ' ');
        elseif islogical(v) || isnumeric(v)
            tmp = formatColumn(v);
            out{k} = tmp{1};
        else
            out{k} = 'n/a';
        end
    end
elseif islogical(values)
    for k = 1:n
        out{k} = sprintf('%d', values(k));
    end
else
    values = double(values);
    finite = values(isfinite(values));
    isIntegerColumn = all(finite == round(finite));
    for k = 1:n
        if ~isfinite(values(k))
            out{k} = 'n/a';
        elseif isIntegerColumn
            out{k} = sprintf('%d', values(k));
        else
            out{k} = sprintf('%.6f', values(k));
        end
    end
end
end
