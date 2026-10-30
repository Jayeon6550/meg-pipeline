function trg = SetupTriggers(trg,screen_resolution)
% SetupTriggers establish MEG channel-trigger and response mapping
% triggers coded according to key – [experiment + condition + epoch]
% experiment start = 231 
% conditions = [pro anti]
% epoch = [warning, target onset, delay 1 onset, remap cue , delay 2 onset, response onset, feedback onset,
%   ITI onset]

screen_width=screen_resolution(1);
screen_height=screen_resolution(2);
%% -- base triggers -- %%
% triggers as color (RGB) of top-left pixel in the screen
trigger_224 = [4 0 0];  % 224 meg channel (R channel)
trigger_225 = [16 0 0]; % 225 meg channel (R channel)
trigger_226 = [64 0 0]; % 226 meg channel (R channel)
trigger_227 = [0  1 0]; % 227 meg channel (G channel)
trigger_228 = [0  4 0]; % 228 meg channel (G channel)
trigger_229 = [0 16 0]; % 229 meg channel (G channel)
trigger_230 = [0 64 0]; % 230 meg channel (G channel)
trigger_231 = [0 0  1]; % 231 meg channel (B channel)

%% -- set up coded triggers -- %%
% Create epoch triggers by summing the channels based on table
% configuration of unqiue trigger combinations
epochs = struct();
epochs.fix_ons = {trigger_224 + trigger_227 + trigger_228, ...                  
                   trigger_224 + trigger_227 + trigger_229};

epochs.stim_ons = {trigger_224 + trigger_227 + trigger_230, ...
                  trigger_224 + trigger_227 + trigger_231};

epochs.mask_ons = {trigger_224 + trigger_228 + trigger_229, ...
                 trigger_224 + trigger_228 + trigger_230};

epochs.ISI_ons = {trigger_224 + trigger_228 + trigger_231, ...
                 trigger_224 + trigger_229 + trigger_230};

epochs.cue_ons = {trigger_224 + trigger_229 + trigger_231, ...
                 trigger_224 + trigger_230 + trigger_231};

epochs.delay_ons = {trigger_225 + trigger_226 + trigger_227, ...
                  trigger_225 + trigger_226 + trigger_228};

epochs.select_ons = {trigger_225 + trigger_226 + trigger_229, ...
                   trigger_225 + trigger_226 + trigger_230};

epochs.report_ons = {trigger_225 + trigger_226 + trigger_231, ...
                   trigger_225 + trigger_227 + trigger_228};

epochs.feedback_ons = {trigger_225 + trigger_227 + trigger_229, ...
                     trigger_225 + trigger_227 + trigger_230};

% button-press (response) triggers
epochs.selResp_ons = {trigger_225 + trigger_228 + trigger_230, ...
                      trigger_225 + trigger_228 + trigger_231};

epochs.reportResp_ons = {trigger_225 + trigger_229 + trigger_230, ...
                         trigger_225 + trigger_229 + trigger_231};

epochs.ITI_ons = {trigger_225 + trigger_227 + trigger_231, ...
                     trigger_225 + trigger_228 + trigger_229};  % fixed typo (was 228+228 -> unwired G bit)

%% -- Set up conditions for taskType -- %%
conds = [1; 2]; % retro or self

%% -- generate trigger codes -- %%
trg.exp_start = trigger_224 + trigger_225 + trigger_226;
trg.run_end = trigger_224 + trigger_225 + trigger_227;
trg.cal_start = trigger_224 + trigger_225 + trigger_228;
trg.noTrg = [0 0 0]; %black for no trigger

for ii = 1:height(conds)
    trg.fix_ons{ii}      = epochs.fix_ons{ii};     
    trg.stim_ons{ii}     = epochs.stim_ons{ii};   
    trg.mask_ons{ii}     = epochs.mask_ons{ii};    
    trg.ISI_ons{ii}      = epochs.ISI_ons{ii};     
    trg.cue_ons{ii}      = epochs.cue_ons{ii};     
    trg.delay_ons{ii}    = epochs.delay_ons{ii};   
    trg.select_ons{ii}   = epochs.select_ons{ii};  
    trg.report_ons{ii}   = epochs.report_ons{ii};  
    trg.feedback_ons{ii} = epochs.feedback_ons{ii};
    trg.ITI_ons{ii}      = epochs.ITI_ons{ii};     
    trg.selResp_ons{ii}    = epochs.selResp_ons{ii};
    trg.reportResp_ons{ii} = epochs.reportResp_ons{ii};
end

%% -- convert trigger colors to normalized 0-1 range -- %%
% PsychDefaultSetup(2) uses normalized colors; values > 1 would be clamped
% to 255 and destroy the trigger codes. 4/255 etc. maps back to exact 8-bit values.
fn = {'fix_ons','stim_ons','mask_ons','ISI_ons','cue_ons','delay_ons', ...
      'select_ons','report_ons','feedback_ons','ITI_ons','selResp_ons','reportResp_ons'};
for f = 1:numel(fn)
    for ii = 1:numel(trg.(fn{f}))
        trg.(fn{f}){ii} = trg.(fn{f}){ii} / 255;
    end
end
trg.exp_start = trg.exp_start / 255;
trg.run_end   = trg.run_end / 255;
trg.cal_start = trg.cal_start / 255;

%% -- optional: make trigger patch visible by eye (debug without DataPixx only) -- %%
% Real codes (e.g. 4/255) look black on screen, and the two conditions differ by only
% one channel. With trg.visible = 1 each code is replaced by a DISPLAY color:
%   each event has its own hue; condition 1 (retro) = bright, condition 2 (self) = dark.
%   exp_start = white, run_end = grey, cal_start = dark grey.
% NEVER use with real triggers (the main script only sets visible = 1 when DataPixx is off).
if isfield(trg,'visible') && trg.visible == 1
    nEv = numel(fn);
    for f = 1:nEv
        hue = (f-1)/nEv;
        trg.(fn{f}){1} = hsv2rgb([hue 1 1]);     % condition 1: bright
        trg.(fn{f}){2} = hsv2rgb([hue 1 0.4]);   % condition 2: dark
    end
    trg.exp_start = [1 1 1];
    trg.run_end   = [0.6 0.6 0.6];
    trg.cal_start = [0.3 0.3 0.3];
end


%% -- set size and location of trigger pixel -- %%
if trg.trigger_test == 0
    baseRect_trigger = [0 0 1 1];
    trg.centeredRect_trigger = CenterRectOnPointd(baseRect_trigger, 0.5, 0.5);
elseif trg.trigger_test == 1
    baseRect_trigger = [0 0 50 50];
    trg.centeredRect_trigger = CenterRectOnPointd(baseRect_trigger, 25, 25);
end


%% -- set size and location of photodiode patch -- %%\

%initialize photodiode patch
baseRect_photoDiode = [0 0 100 100];
% Center the rectangle in the bottom-left corner
topRighX = screen_width-50;  % X position, a bit in from the left edge
topRightY = 50;  % Y position, adjusted from bottom of screen
trg.centeredRect_photoDiode = CenterRectOnPointd(baseRect_photoDiode, topRighX, topRightY);



end

% 
% %Ensure uniqueness of all the triggers

%% Initialize an empty matrix to store all triggers
% all_triggers = [];
% 
% % List of field names to extract from the trg structure
% fields = {'fix_ons', 'stim_ons', 'mask_ons', 'ISI_ons', 'cue_ons', 'delay_ons', 'select_ons', 'report_ons','feedback_ons', 'ITI_ons'};
% 
% % Loop through each field in the trg structure
% for i = 1:numel(fields)
%     field_name = fields{i};  % Get the current field name
% 
%     % Access each condition within the field and append to all_triggers
%     for j = 1:length(trg.(field_name))  % Assuming each field has a cell array of vectors
%         all_triggers = [all_triggers; trg.(field_name){j}]; % Concatenate vectors to the matrix
%     end
% end
% 
% % Ensure uniqueness: remove duplicate rows from all_triggers
% all_triggers_unique = unique(all_triggers, 'rows');
% %%
% figure; hold on
% for i = 1:size(all_triggers_unique,1)
%     scatter(i,i,60,'filled', 'MarkerFaceColor',all_triggers_unique(i,:)./255, 'MarkerEdgeColor','none')
% end
% all_triggers_unique now contains only unique rows (triggers)
