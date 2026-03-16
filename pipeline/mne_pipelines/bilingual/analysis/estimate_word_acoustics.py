"""
Estimate deconvolution of the spectrogram depending on function and content words. Keep results for each test-partition, so as to be able to statistically assess the models.
"""
from pathlib import Path

import eelbrain
import glob

segment_list = glob.glob('/home/tempuser/Data_TRF_wray/Bidialect/*.wav')


stimuli_list = ['MSA_ENG_20', "MSA_MSA_35", "MSA_MSA_11", "ECA_ECA_33", "MSA_ENG_41", "MSA_MSA_12", "ECA_ENG_18", "ECA_ECA_17", "MSA_MSA_19", "ECA_MSA_1", "MSA_MSA_15", "MSA_MSA_27", "ECA_ECA_12", "MSA_ENG_32", "MSA_ECA_35", "ECA_ENG_11", "ECA_ENG_24", "ECA_ENG_27", "ECA_ENG_30", "ECA_ECA_36", "ECA_ECA_9", "MSA_ENG_13", "MSA_ENG_25", "ECA_ECA_15", "ECA_ECA_25", "ECA_ECA_21", "MSA_MSA_3", "MSA_ENG_17", "ECA_ECA_8", "MSA_ECA_36", "ECA_MSA_36", "MSA_ECA_40", "ECA_ENG_35", "ECA_MSA_4", "ECA_MSA_34", "ECA_ECA_41", "ECA_MSA_41", "MSA_ECA_11", "MSA_ECA_14", "ECA_MSA_30", "ECA_ENG_40", "MSA_MSA_10", "MSA_ENG_5", "ECA_ENG_6", "ECA_ENG_2", "MSA_ENG_2", "MSA_ECA_10", "ECA_ENG_3", "MSA_MSA_29", "ECA_ECA_5", "MSA_ENG_26", "MSA_ENG_29", "MSA_ENG_10", "MSA_ECA_26", "MSA_ENG_1", "ECA_ECA_1", "ECA_ENG_23", "ECA_MSA_35", "MSA_ECA_33", "MSA_MSA_33", "ECA_ENG_10", "ECA_MSA_11", "MSA_MSA_38", "ECA_MSA_8", "ECA_ENG_36", "ECA_MSA_29", "MSA_ECA_23", "ECA_ENG_34", "MSA_ENG_22", "ECA_MSA_2", "ECA_ECA_27", "MSA_MSA_7", "MSA_ENG_30", "MSA_ECA_41", "MSA_ENG_14", "ECA_MSA_17", "ECA_MSA_22", "MSA_MSA_36", "MSA_ECA_20", "ECA_MSA_38", "ECA_ENG_31", "MSA_MSA_5", "ECA_ENG_16", "MSA_ECA_5", "MSA_ECA_17", "MSA_ENG_6", "ECA_ENG_37", "MSA_MSA_13", "MSA_ENG_31", "MSA_MSA_30", "ECA_MSA_28", "MSA_ECA_8", "MSA_ENG_23", "MSA_MSA_18", "MSA_ECA_30", "ECA_ENG_14", "ECA_ECA_20", "ECA_MSA_3", "ECA_ECA_37", "MSA_MSA_6", "ECA_MSA_18", "MSA_MSA_16", "MSA_MSA_28", "MSA_ENG_35", "MSA_ENG_21", "MSA_ECA_28", "MSA_MSA_41", "ECA_ENG_29", "ECA_ECA_3", "MSA_ENG_40", "ECA_ENG_32", "ECA_ECA_11", "ECA_ECA_30", "MSA_ENG_4", "ECA_ENG_20", "MSA_ECA_37", "ECA_MSA_23", "MSA_ECA_13", "ECA_ENG_38", "ECA_ECA_2", "MSA_MSA_9", "ECA_ENG_12", "MSA_ECA_38", "ECA_ECA_4", "MSA_ECA_19", "MSA_ENG_37", "MSA_ENG_28", "ECA_ECA_31", "MSA_MSA_22", "ECA_ENG_39", "ECA_ENG_13", "MSA_ECA_39", "MSA_ENG_16", "MSA_MSA_39", "ECA_ECA_19", "ECA_ECA_35", "MSA_ENG_8", "MSA_MSA_4", "ECA_MSA_16", "ECA_MSA_13", "ECA_ECA_26", "ECA_MSA_6", "ECA_ENG_4", "MSA_ECA_27", "MSA_ECA_32", "ECA_MSA_33", "ECA_ECA_16", "ECA_ECA_24", "ECA_MSA_40", "MSA_MSA_14", "MSA_ENG_33", "MSA_MSA_40", "ECA_MSA_12", "MSA_MSA_24", "ECA_ENG_28", "MSA_ECA_9", "ECA_ECA_14", "MSA_MSA_20", "MSA_MSA_2", "ECA_ECA_22", "MSA_ECA_1", "ECA_MSA_7", "ECA_ENG_17", "MSA_MSA_1", "MSA_ECA_3", "MSA_ECA_6", "ECA_ENG_33", "MSA_ECA_21", "ECA_ECA_18", "ECA_ENG_8", "MSA_ECA_34", "ECA_MSA_14", "ECA_ECA_28", "ECA_MSA_27", "MSA_ECA_29", "ECA_ENG_15", "MSA_ECA_4", "MSA_MSA_37", "MSA_ENG_39", "MSA_ECA_16", "ECA_ECA_38", "MSA_ENG_36", "MSA_MSA_34", "ECA_ECA_40", "MSA_MSA_8", "ECA_MSA_31", "MSA_MSA_25", "ECA_MSA_39", "ECA_ENG_22", "MSA_ENG_38", "ECA_ENG_26", "ECA_ECA_7", "ECA_ECA_13", "ECA_MSA_21", "ECA_ECA_6", "ECA_MSA_37", "MSA_ENG_11", "MSA_MSA_21", "ECA_ECA_29", "ECA_MSA_19", "MSA_ENG_9", "MSA_ENG_19", "MSA_ECA_22", "MSA_MSA_31", "MSA_ECA_25", "ECA_MSA_10", "ECA_ENG_41", "ECA_MSA_26", "MSA_ENG_24", "ECA_ENG_21", "ECA_ECA_23", "ECA_ENG_9", "MSA_ECA_31", "MSA_ECA_12", "MSA_MSA_23", "ECA_ECA_10", "MSA_MSA_26", "ECA_MSA_25", "ECA_ECA_32", "ECA_ENG_1", "ECA_MSA_24", "ECA_ECA_34", "ECA_ENG_19", "MSA_MSA_17", "MSA_ECA_7", "MSA_ECA_15", "ECA_MSA_32", "ECA_ENG_7", "ECA_MSA_9", "MSA_ECA_24", "MSA_MSA_32", "ECA_ENG_25", "MSA_ENG_34", "MSA_ECA_2", "MSA_ECA_18", "MSA_ENG_12", "ECA_ENG_5", "ECA_MSA_5", "ECA_MSA_20", "MSA_ENG_7", "MSA_ENG_15", "ECA_MSA_15", "MSA_ENG_27", "ECA_ECA_39", "MSA_ENG_18", "MSA_ENG_3"]


# Data locations
DATA_ROOT = Path("~").expanduser() / 'Data_TRF_wray' / 'Bidialect'
PREDICTOR_DIR = DATA_ROOT / 'predictors'
STIMULI_DIR = DATA_ROOT / 'stimuli'
TRF_DIR = DATA_ROOT / 'TRFs'

# Collect stimulus data from all trials
gammatone_trials = []
word_trials = []
switch_trials = []
non_switch_trials = []
costswitch_easy_trials = []
costswitch_hard_trials= []
costswitch_nonswitch_trials = []
# loop through trials to load all stimuli
for trial in stimuli_list:
    gammatone = eelbrain.load.unpickle(STIMULI_DIR / f'{trial}.wav~gammatone-8.pickle')
    gammatone = gammatone.bin(0.01)
    events = eelbrain.load.unpickle(PREDICTOR_DIR / f'{trial}~word.pickle')
    print(events)
    # turn categorial predictors into time-series matching the spectrogram
    #word = eelbrain.event_impulse_predictor(gammatone, time='time', value=1, data=events, name='word')
    
    switch = eelbrain.event_impulse_predictor(gammatone, time='time', value='switch', data=events, name='switch')
    non_switch = eelbrain.event_impulse_predictor(gammatone, time='time', value='nswitch', data=events, name='non_switch')
    '''
    costswitch_easy = eelbrain.event_impulse_predictor(gammatone, time='time', value='costswitch_easy', data=events, name='1')
    costswitch_hard = eelbrain.event_impulse_predictor(gammatone, time='time', value='costswitch_hard', data=events, name='2')
    costswitch_nonswitch = eelbrain.event_impulse_predictor(gammatone, time='time', value='costswitch_nonswitch', data=events, name='0')
    '''
    # store ndvars in lists
    gammatone_trials.append(gammatone)
    #word_trials.append(word)
    
    switch_trials.append(switch)
    non_switch_trials.append(non_switch)
    '''
    costswitch_easy_trials.append(costswitch_easy)
    costswitch_hard_trials.append(costswitch_hard)
    costswitch_nonswitch_trials.append(costswitch_nonswitch)
    '''
# concatenate trials
gammatone = eelbrain.concatenate(gammatone_trials)
#word = eelbrain.concatenate(word_trials)
'''
switch = eelbrain.concatenate(switch_trials)
non_switch = eelbrain.concatenate(non_switch_trials)
costswitch_easy = eelbrain.concatenate(costswitch_easy_trials)
costswitch_hard = eelbrain.concatenate(costswitch_hard_trials)
costswtich_nonswitch = eelbrain.concatenate(costswitch_nonswitch_trials)
'''

trf_word = eelbrain.boosting(gammatone, word, 1.65, 2.50)#, partitions=15, partition_results=True, test=True)
eelbrain.save.pickle(trf_word, TRF_DIR / 'gammatone~word.pickle')

#trf_switch = eelbrain.boosting(gammatone, [word, switch, non_switch], 1.65, 2.50) #, partitions=15, partition_results=True, test=True)
#eelbrain.save.pickle(trf_lexical, TRF_DIR / 'gammatone~word+switch.pickle')

#trf_costswitch = eelbrain.boosting(gammatone, [word, costswitch_easy, costswitch_hard,costswitch_nonswitch], 1.65, 2.50) #, partitions=15, partition_results=True, test=True)
#eelbrain.save.pickle(trf_lexical, TRF_DIR / 'gammatone~word+langsens.pickle')
