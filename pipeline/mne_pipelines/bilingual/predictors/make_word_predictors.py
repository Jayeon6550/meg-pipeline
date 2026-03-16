"""
Generate predictors for word-level variables

See the `explore_word_predictors.py` notebook for more background
"""
from pathlib import Path

import eelbrain
import glob

#segment_list = glob.glob('/home/tempuser/Data_TRF_wray/Bidialect/stimuli/*.wav')
#print(segment_list)

stimuli_list = ['MSA_ENG_20', "MSA_MSA_35", "MSA_MSA_11", "ECA_ECA_33", "MSA_ENG_41", "MSA_MSA_12", "ECA_ENG_18", "ECA_ECA_17", "MSA_MSA_19", "ECA_MSA_1", "MSA_MSA_15", "MSA_MSA_27", "ECA_ECA_12", "MSA_ENG_32", "MSA_ECA_35", "ECA_ENG_11", "ECA_ENG_24", "ECA_ENG_27", "ECA_ENG_30", "ECA_ECA_36", "ECA_ECA_9", "MSA_ENG_13", "MSA_ENG_25", "ECA_ECA_15", "ECA_ECA_25", "ECA_ECA_21", "MSA_MSA_3", "MSA_ENG_17", "ECA_ECA_8", "MSA_ECA_36", "ECA_MSA_36", "MSA_ECA_40", "ECA_ENG_35", "ECA_MSA_4", "ECA_MSA_34", "ECA_ECA_41", "ECA_MSA_41", "MSA_ECA_11", "MSA_ECA_14", "ECA_MSA_30", "ECA_ENG_40", "MSA_MSA_10", "MSA_ENG_5", "ECA_ENG_6", "ECA_ENG_2", "MSA_ENG_2", "MSA_ECA_10", "ECA_ENG_3", "MSA_MSA_29", "ECA_ECA_5", "MSA_ENG_26", "MSA_ENG_29", "MSA_ENG_10", "MSA_ECA_26", "MSA_ENG_1", "ECA_ECA_1", "ECA_ENG_23", "ECA_MSA_35", "MSA_ECA_33", "MSA_MSA_33", "ECA_ENG_10", "ECA_MSA_11", "MSA_MSA_38", "ECA_MSA_8", "ECA_ENG_36", "ECA_MSA_29", "MSA_ECA_23", "ECA_ENG_34", "MSA_ENG_22", "ECA_MSA_2", "ECA_ECA_27", "MSA_MSA_7", "MSA_ENG_30", "MSA_ECA_41", "MSA_ENG_14", "ECA_MSA_17", "ECA_MSA_22", "MSA_MSA_36", "MSA_ECA_20", "ECA_MSA_38", "ECA_ENG_31", "MSA_MSA_5", "ECA_ENG_16", "MSA_ECA_5", "MSA_ECA_17", "MSA_ENG_6", "ECA_ENG_37", "MSA_MSA_13", "MSA_ENG_31", "MSA_MSA_30", "ECA_MSA_28", "MSA_ECA_8", "MSA_ENG_23", "MSA_MSA_18", "MSA_ECA_30", "ECA_ENG_14", "ECA_ECA_20", "ECA_MSA_3", "ECA_ECA_37", "MSA_MSA_6", "ECA_MSA_18", "MSA_MSA_16", "MSA_MSA_28", "MSA_ENG_35", "MSA_ENG_21", "MSA_ECA_28", "MSA_MSA_41", "ECA_ENG_29", "ECA_ECA_3", "MSA_ENG_40", "ECA_ENG_32", "ECA_ECA_11", "ECA_ECA_30", "MSA_ENG_4", "ECA_ENG_20", "MSA_ECA_37", "ECA_MSA_23", "MSA_ECA_13", "ECA_ENG_38", "ECA_ECA_2", "MSA_MSA_9", "ECA_ENG_12", "MSA_ECA_38", "ECA_ECA_4", "MSA_ECA_19", "MSA_ENG_37", "MSA_ENG_28", "ECA_ECA_31", "MSA_MSA_22", "ECA_ENG_39", "ECA_ENG_13", "MSA_ECA_39", "MSA_ENG_16", "MSA_MSA_39", "ECA_ECA_19", "ECA_ECA_35", "MSA_ENG_8", "MSA_MSA_4", "ECA_MSA_16", "ECA_MSA_13", "ECA_ECA_26", "ECA_MSA_6", "ECA_ENG_4", "MSA_ECA_27", "MSA_ECA_32", "ECA_MSA_33", "ECA_ECA_16", "ECA_ECA_24", "ECA_MSA_40", "MSA_MSA_14", "MSA_ENG_33", "MSA_MSA_40", "ECA_MSA_12", "MSA_MSA_24", "ECA_ENG_28", "MSA_ECA_9", "ECA_ECA_14", "MSA_MSA_20", "MSA_MSA_2", "ECA_ECA_22", "MSA_ECA_1", "ECA_MSA_7", "ECA_ENG_17", "MSA_MSA_1", "MSA_ECA_3", "MSA_ECA_6", "ECA_ENG_33", "MSA_ECA_21", "ECA_ECA_18", "ECA_ENG_8", "MSA_ECA_34", "ECA_MSA_14", "ECA_ECA_28", "ECA_MSA_27", "MSA_ECA_29", "ECA_ENG_15", "MSA_ECA_4", "MSA_MSA_37", "MSA_ENG_39", "MSA_ECA_16", "ECA_ECA_38", "MSA_ENG_36", "MSA_MSA_34", "ECA_ECA_40", "MSA_MSA_8", "ECA_MSA_31", "MSA_MSA_25", "ECA_MSA_39", "ECA_ENG_22", "MSA_ENG_38", "ECA_ENG_26", "ECA_ECA_7", "ECA_ECA_13", "ECA_MSA_21", "ECA_ECA_6", "ECA_MSA_37", "MSA_ENG_11", "MSA_MSA_21", "ECA_ECA_29", "ECA_MSA_19", "MSA_ENG_9", "MSA_ENG_19", "MSA_ECA_22", "MSA_MSA_31", "MSA_ECA_25", "ECA_MSA_10", "ECA_ENG_41", "ECA_MSA_26", "MSA_ENG_24", "ECA_ENG_21", "ECA_ECA_23", "ECA_ENG_9", "MSA_ECA_31", "MSA_ECA_12", "MSA_MSA_23", "ECA_ECA_10", "MSA_MSA_26", "ECA_MSA_25", "ECA_ECA_32", "ECA_ENG_1", "ECA_MSA_24", "ECA_ECA_34", "ECA_ENG_19", "MSA_MSA_17", "MSA_ECA_7", "MSA_ECA_15", "ECA_MSA_32", "ECA_ENG_7", "ECA_MSA_9", "MSA_ECA_24", "MSA_MSA_32", "ECA_ENG_25", "MSA_ENG_34", "MSA_ECA_2", "MSA_ECA_18", "MSA_ENG_12", "ECA_ENG_5", "ECA_MSA_5", "ECA_MSA_20", "MSA_ENG_7", "MSA_ENG_15", "ECA_MSA_15", "MSA_ENG_27", "ECA_ECA_39", "MSA_ENG_18", "MSA_ENG_3"]



# Define paths to source data, and destination for predictors
DATA_ROOT = Path("~").expanduser() / 'Data_TRF_wray' / 'Bidialect'
STIMULUS_DIR = DATA_ROOT / 'stimuli'
PREDICTOR_DIR = DATA_ROOT / 'predictors'

# Load the text file with word-by-word predictor variables
word_table = eelbrain.load.tsv(STIMULUS_DIR / 'Bidialect-predictors.csv')
# Add word frequency as variable that scales with the expected response (in
# impulse-based continuous predictor variables, impulses quantify the difference
# from the baseline, 0, i.e. larger magnitude impulses always predict larger
# magnitude of responses; however, based on previous research, we expect larger
# responses to less frequent words)
#word_table['InvLogFreq'] = 17 - word_table['LogFreq'] #SW 3-24-25 needs reinstated

# Loop through the stimuli
for segment in stimuli_list:
    # Take the subset of the table corresponding to the current stimulus
    segment_table = word_table.sub(word_table["Segment"] == segment)
    #segment_table = word_table.sub(f"Segment == {segment}")
    # Initialize a new Dataset with just the time-stamp of the words; add an
    # info dictionary with the duration of the stimulus ('tstop')
    data = eelbrain.Dataset({'time': segment_table['Onset']}, info={'tstop': segment_table[-1, 'Offset']})
    print(data)
    # Add predictor variables to the new Dataset
    #data['LogFreq'] = segment_table['InvLogFreq'] #SW 3-24-25 needs reinstated
    for key in ['LangSensitiveSwitch','Switch','DialectSwitch','LangOrDialect']:
    #for key in ['Switch']:
        data[key] = segment_table[key]
    # Create and add boolean masks for lexical and non-lexical words
    data['switch'] = segment_table['Switch'] == True
    data['nswitch'] = segment_table['Switch'] == False
    data['language_switch'] = segment_table['DialectSwitch'] == False
    data['dialect_switch'] = segment_table['DialectSwitch'] == True
    print(data)
    # Save the Dataset for this stimulus
    eelbrain.save.pickle(data, PREDICTOR_DIR / f'{segment}~word.pickle')
