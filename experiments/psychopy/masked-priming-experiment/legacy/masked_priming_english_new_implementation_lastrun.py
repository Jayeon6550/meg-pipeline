#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
This experiment was created using PsychoPy3 Experiment Builder (v2024.2.4),
    on April 24, 2025, at 11:49
If you publish work using this script the most relevant publication is:

    Peirce J, Gray JR, Simpson S, MacAskill M, Höchenberger R, Sogo H, Kastman E, Lindeløv JK. (2019) 
        PsychoPy2: Experiments in behavior made easy Behav Res 51: 195. 
        https://doi.org/10.3758/s13428-018-01193-y

"""

import psychopy
psychopy.useVersion('2024.2.4')


# --- Import packages ---
from psychopy import locale_setup
from psychopy import prefs
from psychopy import plugins
plugins.activatePlugins()
prefs.hardware['audioLib'] = 'ptb'
prefs.hardware['audioLatencyMode'] = '3'
from psychopy import sound, gui, visual, core, data, event, logging, clock, colors, layout, hardware
from psychopy.tools import environmenttools
from psychopy.constants import (NOT_STARTED, STARTED, PLAYING, PAUSED,
                                STOPPED, FINISHED, PRESSED, RELEASED, FOREVER, priority)

import numpy as np  # whole numpy lib is available, prepend 'np.'
from numpy import (sin, cos, tan, log, log10, pi, average,
                   sqrt, std, deg2rad, rad2deg, linspace, asarray)
from numpy.random import random, randint, normal, shuffle, choice as randchoice
import os  # handy system and path functions
import sys  # to get file system encoding

from psychopy.hardware import keyboard

# Run 'Before Experiment' code from Initialise_Vpixx
USE_VPIXX = True
TRIGGER_TEST_NO_RESPONSE_BOX = False
SIMULATED_RESPONSE_TIME = 0.5


if USE_VPIXX:

    from pypixxlib._libdpx import DPxOpen, DPxClose, DPxWriteRegCache, DPxUpdateRegCache, DPxGetTime, DPxStopDinLog, DPxGetDinValue
    from utilities import *


    print('Establishing connection with Vpixx')
    from pypixxlib import _libdpx as dp


    RESPONSE_BOX_WAIT_TIME = 4
    
    dp.DPxOpen()
    dp.DPxDisableDoutPixelMode()
    dp.DPxWriteRegCache()
    dp.DPxSetDoutValue(RGB2Trigger(black), 0xFFFFFF)
    dp.DPxUpdateRegCache()


else:
    print('Vpixx is set to OFF')

# --- Setup global variables (available in all functions) ---
# create a device manager to handle hardware (keyboards, mice, mirophones, speakers, etc.)
deviceManager = hardware.DeviceManager()
# ensure that relative paths start from the same directory as this script
_thisDir = os.path.dirname(os.path.abspath(__file__))
# store info about the experiment session
psychopyVersion = '2024.2.4'
expName = 'masked_priming_english_new_implementation'  # from the Builder filename that created this script
# information about this experiment
expInfo = {
    'participant': f"{randint(0, 999999):06.0f}",
    'list': '01a_Debug',
    'date|hid': data.getDateStr(),
    'expName|hid': expName,
    'psychopyVersion|hid': psychopyVersion,
}

# --- Define some variables which will change depending on pilot mode ---
'''
To run in pilot mode, either use the run/pilot toggle in Builder, Coder and Runner, 
or run the experiment with `--pilot` as an argument. To change what pilot 
#mode does, check out the 'Pilot mode' tab in preferences.
'''
# work out from system args whether we are running in pilot mode
PILOTING = core.setPilotModeFromArgs()
# start off with values from experiment settings
_fullScr = False
_winSize = [1919, 1079]
# if in pilot mode, apply overrides according to preferences
if PILOTING:
    # force windowed mode
    if prefs.piloting['forceWindowed']:
        _fullScr = False
        # set window size
        _winSize = prefs.piloting['forcedWindowSize']

def showExpInfoDlg(expInfo):
    """
    Show participant info dialog.
    Parameters
    ==========
    expInfo : dict
        Information about this experiment.
    
    Returns
    ==========
    dict
        Information about this experiment.
    """
    # show participant info dialog
    dlg = gui.DlgFromDict(
        dictionary=expInfo, sortKeys=False, title=expName, alwaysOnTop=True
    )
    if dlg.OK == False:
        core.quit()  # user pressed cancel
    # return expInfo
    return expInfo


def setupData(expInfo, dataDir=None):
    """
    Make an ExperimentHandler to handle trials and saving.
    
    Parameters
    ==========
    expInfo : dict
        Information about this experiment, created by the `setupExpInfo` function.
    dataDir : Path, str or None
        Folder to save the data to, leave as None to create a folder in the current directory.    
    Returns
    ==========
    psychopy.data.ExperimentHandler
        Handler object for this experiment, contains the data to save and information about 
        where to save it to.
    """
    # remove dialog-specific syntax from expInfo
    for key, val in expInfo.copy().items():
        newKey, _ = data.utils.parsePipeSyntax(key)
        expInfo[newKey] = expInfo.pop(key)
    
    # data file name stem = absolute path + name; later add .psyexp, .csv, .log, etc
    if dataDir is None:
        dataDir = _thisDir
    filename = u'data/%s_%s_%s' % (expInfo['participant'], expName, expInfo['date'])
    # make sure filename is relative to dataDir
    if os.path.isabs(filename):
        dataDir = os.path.commonprefix([dataDir, filename])
        filename = os.path.relpath(filename, dataDir)
    
    # an ExperimentHandler isn't essential but helps with data saving
    thisExp = data.ExperimentHandler(
        name=expName, version='',
        extraInfo=expInfo, runtimeInfo=None,
        originPath='C:\\Users\\vpixx\\PycharmProjects\\meg-pipeline\\experiments\\psychopy\\masked-priming-experiment\\masked_priming_english_new_implementation_lastrun.py',
        savePickle=True, saveWideText=True,
        dataFileName=dataDir + os.sep + filename, sortColumns='time'
    )
    thisExp.setPriority('thisRow.t', priority.CRITICAL)
    thisExp.setPriority('expName', priority.LOW)
    # return experiment handler
    return thisExp


def setupLogging(filename):
    """
    Setup a log file and tell it what level to log at.
    
    Parameters
    ==========
    filename : str or pathlib.Path
        Filename to save log file and data files as, doesn't need an extension.
    
    Returns
    ==========
    psychopy.logging.LogFile
        Text stream to receive inputs from the logging system.
    """
    # set how much information should be printed to the console / app
    if PILOTING:
        logging.console.setLevel(
            prefs.piloting['pilotConsoleLoggingLevel']
        )
    else:
        logging.console.setLevel('warning')
    # save a log file for detail verbose info
    logFile = logging.LogFile(filename+'.log')
    if PILOTING:
        logFile.setLevel(
            prefs.piloting['pilotLoggingLevel']
        )
    else:
        logFile.setLevel(
            logging.getLevel('debug')
        )
    
    return logFile


def setupWindow(expInfo=None, win=None):
    """
    Setup the Window
    
    Parameters
    ==========
    expInfo : dict
        Information about this experiment, created by the `setupExpInfo` function.
    win : psychopy.visual.Window
        Window to setup - leave as None to create a new window.
    
    Returns
    ==========
    psychopy.visual.Window
        Window in which to run this experiment.
    """
    if win is None:
        # if not given a window to setup, make one
        win = visual.Window(
            size=_winSize, fullscr=_fullScr, screen=1,
            winType='pyglet', allowGUI=True, allowStencil=False,
            monitor='stimulusComputer', color=[0,0,0], colorSpace='rgb',
            backgroundImage='', backgroundFit='none',
            blendMode='avg', useFBO=True,
            units='height',
            checkTiming=False  # we're going to do this ourselves in a moment
        )
    else:
        # if we have a window, just set the attributes which are safe to set
        win.color = [0,0,0]
        win.colorSpace = 'rgb'
        win.backgroundImage = ''
        win.backgroundFit = 'none'
        win.units = 'height'
    if expInfo is not None:
        # get/measure frame rate if not already in expInfo
        if win._monitorFrameRate is None:
            win._monitorFrameRate = win.getActualFrameRate(infoMsg='Attempting to measure frame rate of screen, please wait...')
        expInfo['frameRate'] = win._monitorFrameRate
    win.hideMessage()
    # show a visual indicator if we're in piloting mode
    if PILOTING and prefs.piloting['showPilotingIndicator']:
        win.showPilotingIndicator()
    
    return win


def setupDevices(expInfo, thisExp, win):
    """
    Setup whatever devices are available (mouse, keyboard, speaker, eyetracker, etc.) and add them to 
    the device manager (deviceManager)
    
    Parameters
    ==========
    expInfo : dict
        Information about this experiment, created by the `setupExpInfo` function.
    thisExp : psychopy.data.ExperimentHandler
        Handler object for this experiment, contains the data to save and information about 
        where to save it to.
    win : psychopy.visual.Window
        Window in which to run this experiment.
    Returns
    ==========
    bool
        True if completed successfully.
    """
    # --- Setup input devices ---
    ioConfig = {}
    ioSession = ioServer = eyetracker = None
    
    # store ioServer object in the device manager
    deviceManager.ioServer = ioServer
    
    # create a default keyboard (e.g. to check for escape)
    if deviceManager.getDevice('defaultKeyboard') is None:
        deviceManager.addDevice(
            deviceClass='keyboard', deviceName='defaultKeyboard', backend='ptb'
        )
    if deviceManager.getDevice('key_resp') is None:
        # initialise key_resp
        key_resp = deviceManager.addDevice(
            deviceClass='keyboard',
            deviceName='key_resp',
        )
    if deviceManager.getDevice('start_exp') is None:
        # initialise start_exp
        start_exp = deviceManager.addDevice(
            deviceClass='keyboard',
            deviceName='start_exp',
        )
    if deviceManager.getDevice('get_exp') is None:
        # initialise get_exp
        get_exp = deviceManager.addDevice(
            deviceClass='keyboard',
            deviceName='get_exp',
        )
    if deviceManager.getDevice('finish_break') is None:
        # initialise finish_break
        finish_break = deviceManager.addDevice(
            deviceClass='keyboard',
            deviceName='finish_break',
        )
    if deviceManager.getDevice('end_experiment') is None:
        # initialise end_experiment
        end_experiment = deviceManager.addDevice(
            deviceClass='keyboard',
            deviceName='end_experiment',
        )
    # return True if completed successfully
    return True

def pauseExperiment(thisExp, win=None, timers=[], playbackComponents=[]):
    """
    Pause this experiment, preventing the flow from advancing to the next routine until resumed.
    
    Parameters
    ==========
    thisExp : psychopy.data.ExperimentHandler
        Handler object for this experiment, contains the data to save and information about 
        where to save it to.
    win : psychopy.visual.Window
        Window for this experiment.
    timers : list, tuple
        List of timers to reset once pausing is finished.
    playbackComponents : list, tuple
        List of any components with a `pause` method which need to be paused.
    """
    # if we are not paused, do nothing
    if thisExp.status != PAUSED:
        return
    
    # start a timer to figure out how long we're paused for
    pauseTimer = core.Clock()
    # pause any playback components
    for comp in playbackComponents:
        comp.pause()
    # make sure we have a keyboard
    defaultKeyboard = deviceManager.getDevice('defaultKeyboard')
    if defaultKeyboard is None:
        defaultKeyboard = deviceManager.addKeyboard(
            deviceClass='keyboard',
            deviceName='defaultKeyboard',
            backend='PsychToolbox',
        )
    # run a while loop while we wait to unpause
    while thisExp.status == PAUSED:
        # check for quit (typically the Esc key)
        if defaultKeyboard.getKeys(keyList=['escape']):
            endExperiment(thisExp, win=win)
        # sleep 1ms so other threads can execute
        clock.time.sleep(0.001)
    # if stop was requested while paused, quit
    if thisExp.status == FINISHED:
        endExperiment(thisExp, win=win)
    # resume any playback components
    for comp in playbackComponents:
        comp.play()
    # reset any timers
    for timer in timers:
        timer.addTime(-pauseTimer.getTime())


def run(expInfo, thisExp, win, globalClock=None, thisSession=None):
    """
    Run the experiment flow.
    
    Parameters
    ==========
    expInfo : dict
        Information about this experiment, created by the `setupExpInfo` function.
    thisExp : psychopy.data.ExperimentHandler
        Handler object for this experiment, contains the data to save and information about 
        where to save it to.
    psychopy.visual.Window
        Window in which to run this experiment.
    globalClock : psychopy.core.clock.Clock or None
        Clock to get global time from - supply None to make a new one.
    thisSession : psychopy.session.Session or None
        Handle of the Session object this experiment is being run from, if any.
    """
    # mark experiment as started
    thisExp.status = STARTED
    # make sure window is set to foreground to prevent losing focus
    win.winHandle.activate()
    # make sure variables created by exec are available globally
    exec = environmenttools.setExecEnvironment(globals())
    # get device handles from dict of input devices
    ioServer = deviceManager.ioServer
    # get/create a default keyboard (e.g. to check for escape)
    defaultKeyboard = deviceManager.getDevice('defaultKeyboard')
    if defaultKeyboard is None:
        deviceManager.addDevice(
            deviceClass='keyboard', deviceName='defaultKeyboard', backend='PsychToolbox'
        )
    eyetracker = deviceManager.getDevice('eyetracker')
    # make sure we're running in the directory for this experiment
    os.chdir(_thisDir)
    # get filename from ExperimentHandler for convenience
    filename = thisExp.dataFileName
    frameTolerance = 0.001  # how close to onset before 'same' frame
    endExpNow = False  # flag for 'escape' or other condition => quit the exp
    # get frame duration from frame rate in expInfo
    if 'frameRate' in expInfo and expInfo['frameRate'] is not None:
        frameDur = 1.0 / round(expInfo['frameRate'])
    else:
        frameDur = 1.0 / 60.0  # could not measure, so guess
    
    # Start Code - component code to be run after the window creation
    
    # --- Initialize components for Routine "Initialise_Vpixx" ---
    
    # --- Initialize components for Routine "MEG_Recording_Preparation" ---
    preparation_text = visual.TextStim(win=win, name='preparation_text',
        text='Please hold while the MEG recording is being setup',
        font='Arial',
        pos=(0, 0), draggable=False, height=0.05, wrapWidth=None, ori=0.0, 
        color='white', colorSpace='rgb', opacity=None, 
        languageStyle='LTR',
        depth=0.0);
    key_resp = keyboard.Keyboard(deviceName='key_resp')
    
    # --- Initialize components for Routine "Instructions" ---
    instructions = visual.TextStim(win=win, name='instructions',
        text='In this experiment, you will be reading strings of letters on the screen.\n\nSometimes they will spell a word in English, like FOREST. \n\nSometimes they will not, like BLICKET.\n\nYour task is to judge, for each string, whether it spells a word in English.\n\nIf you think the string spells a word, press the GREEN button.\n\nIf you think it does not spell a word, press the RED button.\n',
        font='Arial',
        pos=(0, 0), draggable=False, height=0.05, wrapWidth=None, ori=0.0, 
        color='white', colorSpace='rgb', opacity=None, 
        languageStyle='LTR',
        depth=-1.0);
    start_exp = keyboard.Keyboard(deviceName='start_exp')
    
    # --- Initialize components for Routine "StartPractice" ---
    start_practice = visual.TextStim(win=win, name='start_practice',
        text='You are now ready to start the practice.\n\nRemember, your task is to judge whether each string you read spells a word of English.\n\nPress the Red button, if you think it is a word.\n\nPress the Green button, if you think it is not a word.\n\nPress any key to start the practice.',
        font='Arial',
        pos=(0, 0), draggable=False, height=0.05, wrapWidth=None, ori=0.0, 
        color='white', colorSpace='rgb', opacity=None, 
        languageStyle='LTR',
        depth=0.0);
    
    # --- Initialize components for Routine "mask_practice" ---
    mask_practic = visual.TextStim(win=win, name='mask_practic',
        text='######',
        font='Courier',
        pos=(0, 0), draggable=False, height=0.05, wrapWidth=None, ori=0.0, 
        color='white', colorSpace='rgb', opacity=None, 
        languageStyle='LTR',
        depth=0.0);
    
    # --- Initialize components for Routine "prime_practice" ---
    prime_practie = visual.TextStim(win=win, name='prime_practie',
        text='',
        font='Courier',
        pos=(0, 0), draggable=False, height=0.05, wrapWidth=None, ori=0.0, 
        color='white', colorSpace='rgb', opacity=None, 
        languageStyle='LTR',
        depth=0.0);
    
    # --- Initialize components for Routine "target_practice" ---
    target_practice_2 = visual.TextStim(win=win, name='target_practice_2',
        text='',
        font='Courier',
        pos=(0, 0), draggable=False, height=0.05, wrapWidth=None, ori=0.0, 
        color='white', colorSpace='rgb', opacity=None, 
        languageStyle='LTR',
        depth=0.0);
    
    # --- Initialize components for Routine "StartExp" ---
    start_experiment = visual.TextStim(win=win, name='start_experiment',
        text='Any questions? Please let us know now.\n\nOtherwise, let the experimenter know you are ready to start.',
        font='Arial',
        pos=(0, 0), draggable=False, height=0.05, wrapWidth=None, ori=0.0, 
        color='white', colorSpace='rgb', opacity=None, 
        languageStyle='LTR',
        depth=0.0);
    get_exp = keyboard.Keyboard(deviceName='get_exp')
    
    # --- Initialize components for Routine "ParticipantStartExp" ---
    text = visual.TextStim(win=win, name='text',
        text='Press any key to start the experiment.',
        font='Arial',
        pos=(0, 0), draggable=False, height=0.05, wrapWidth=None, ori=0.0, 
        color='white', colorSpace='rgb', opacity=None, 
        languageStyle='LTR',
        depth=0.0);
    
    # --- Initialize components for Routine "is_break" ---
    take_break = visual.TextStim(win=win, name='take_break',
        text='Please take a quick break now.\n\nRemember, your task is to judge, for each string you read, whether it spells a word of English.\n\nPress GREEN if it is an English word, and RED if it is not an English word.\n\nYou can continue by pressing any button.',
        font='Arial',
        pos=(0, 0), draggable=False, height=0.05, wrapWidth=None, ori=0.0, 
        color='white', colorSpace='rgb', opacity=None, 
        languageStyle='LTR',
        depth=0.0);
    finish_break = keyboard.Keyboard(deviceName='finish_break')
    
    # --- Initialize components for Routine "testing_delay" ---
    delay_for_testing_temporary = visual.TextStim(win=win, name='delay_for_testing_temporary',
        text=None,
        font='Arial',
        pos=(0, 0), draggable=False, height=0.05, wrapWidth=None, ori=0.0, 
        color='white', colorSpace='rgb', opacity=None, 
        languageStyle='LTR',
        depth=0.0);
    
    # --- Initialize components for Routine "mask" ---
    mask_2 = visual.TextStim(win=win, name='mask_2',
        text='######',
        font='Courier',
        pos=(0, 0), draggable=False, height=0.05, wrapWidth=None, ori=0.0, 
        color='white', colorSpace='rgb', opacity=None, 
        languageStyle='LTR',
        depth=-1.0);
    
    # --- Initialize components for Routine "prime" ---
    prime_text = visual.TextStim(win=win, name='prime_text',
        text='',
        font='Courier',
        pos=(0, 0), draggable=False, height=0.05, wrapWidth=None, ori=0.0, 
        color='white', colorSpace='rgb', opacity=None, 
        languageStyle='LTR',
        depth=-1.0);
    
    # --- Initialize components for Routine "target_2" ---
    target = visual.TextStim(win=win, name='target',
        text='',
        font='Courier',
        pos=(0, 0), draggable=False, height=0.05, wrapWidth=None, ori=0.0, 
        color='white', colorSpace='rgb', opacity=None, 
        languageStyle='LTR',
        depth=-1.0);
    
    # --- Initialize components for Routine "EndExp" ---
    end_exp = visual.TextStim(win=win, name='end_exp',
        text='The experiment is over!\n\nThank you for your participation.\n\nPlease remain still and wait until the experimenter come help you out of the room.\n\n[Press the space bar to exit this screen]',
        font='Arial',
        pos=(0, 0), draggable=False, height=0.05, wrapWidth=None, ori=0.0, 
        color='white', colorSpace='rgb', opacity=None, 
        languageStyle='LTR',
        depth=0.0);
    end_experiment = keyboard.Keyboard(deviceName='end_experiment')
    
    # create some handy timers
    
    # global clock to track the time since experiment started
    if globalClock is None:
        # create a clock if not given one
        globalClock = core.Clock()
    if isinstance(globalClock, str):
        # if given a string, make a clock accoridng to it
        if globalClock == 'float':
            # get timestamps as a simple value
            globalClock = core.Clock(format='float')
        elif globalClock == 'iso':
            # get timestamps in ISO format
            globalClock = core.Clock(format='%Y-%m-%d_%H:%M:%S.%f%z')
        else:
            # get timestamps in a custom format
            globalClock = core.Clock(format=globalClock)
    if ioServer is not None:
        ioServer.syncClock(globalClock)
    logging.setDefaultClock(globalClock)
    # routine timer to track time remaining of each (possibly non-slip) routine
    routineTimer = core.Clock()
    win.flip()  # flip window to reset last flip timer
    # store the exact time the global clock started
    expInfo['expStart'] = data.getDateStr(
        format='%Y-%m-%d %Hh%M.%S.%f %z', fractionalSecondDigits=6
    )
    
    # --- Prepare to start Routine "Initialise_Vpixx" ---
    # create an object to store info about Routine Initialise_Vpixx
    Initialise_Vpixx = data.Routine(
        name='Initialise_Vpixx',
        components=[],
    )
    Initialise_Vpixx.status = NOT_STARTED
    continueRoutine = True
    # update component parameters for each repeat
    # store start times for Initialise_Vpixx
    Initialise_Vpixx.tStartRefresh = win.getFutureFlipTime(clock=globalClock)
    Initialise_Vpixx.tStart = globalClock.getTime(format='float')
    Initialise_Vpixx.status = STARTED
    Initialise_Vpixx.maxDuration = None
    # keep track of which components have finished
    Initialise_VpixxComponents = Initialise_Vpixx.components
    for thisComponent in Initialise_Vpixx.components:
        thisComponent.tStart = None
        thisComponent.tStop = None
        thisComponent.tStartRefresh = None
        thisComponent.tStopRefresh = None
        if hasattr(thisComponent, 'status'):
            thisComponent.status = NOT_STARTED
    # reset timers
    t = 0
    _timeToFirstFrame = win.getFutureFlipTime(clock="now")
    frameN = -1
    
    # --- Run Routine "Initialise_Vpixx" ---
    Initialise_Vpixx.forceEnded = routineForceEnded = not continueRoutine
    while continueRoutine:
        # get current time
        t = routineTimer.getTime()
        tThisFlip = win.getFutureFlipTime(clock=routineTimer)
        tThisFlipGlobal = win.getFutureFlipTime(clock=None)
        frameN = frameN + 1  # number of completed frames (so 0 is the first frame)
        # update/draw components on each frame
        
        # check for quit (typically the Esc key)
        if defaultKeyboard.getKeys(keyList=["escape"]):
            thisExp.status = FINISHED
        if thisExp.status == FINISHED or endExpNow:
            endExperiment(thisExp, win=win)
            return
        # pause experiment here if requested
        if thisExp.status == PAUSED:
            pauseExperiment(
                thisExp=thisExp, 
                win=win, 
                timers=[routineTimer], 
                playbackComponents=[]
            )
            # skip the frame we paused on
            continue
        
        # check if all components have finished
        if not continueRoutine:  # a component has requested a forced-end of Routine
            Initialise_Vpixx.forceEnded = routineForceEnded = True
            break
        continueRoutine = False  # will revert to True if at least one component still running
        for thisComponent in Initialise_Vpixx.components:
            if hasattr(thisComponent, "status") and thisComponent.status != FINISHED:
                continueRoutine = True
                break  # at least one component has not yet finished
        
        # refresh the screen
        if continueRoutine:  # don't flip if this routine is over or we'll get a blank screen
            win.flip()
    
    # --- Ending Routine "Initialise_Vpixx" ---
    for thisComponent in Initialise_Vpixx.components:
        if hasattr(thisComponent, "setAutoDraw"):
            thisComponent.setAutoDraw(False)
    # store stop times for Initialise_Vpixx
    Initialise_Vpixx.tStop = globalClock.getTime(format='float')
    Initialise_Vpixx.tStopRefresh = tThisFlipGlobal
    thisExp.nextEntry()
    # the Routine "Initialise_Vpixx" was not non-slip safe, so reset the non-slip timer
    routineTimer.reset()
    
    # --- Prepare to start Routine "MEG_Recording_Preparation" ---
    # create an object to store info about Routine MEG_Recording_Preparation
    MEG_Recording_Preparation = data.Routine(
        name='MEG_Recording_Preparation',
        components=[preparation_text, key_resp],
    )
    MEG_Recording_Preparation.status = NOT_STARTED
    continueRoutine = True
    # update component parameters for each repeat
    # create starting attributes for key_resp
    key_resp.keys = []
    key_resp.rt = []
    _key_resp_allKeys = []
    # store start times for MEG_Recording_Preparation
    MEG_Recording_Preparation.tStartRefresh = win.getFutureFlipTime(clock=globalClock)
    MEG_Recording_Preparation.tStart = globalClock.getTime(format='float')
    MEG_Recording_Preparation.status = STARTED
    MEG_Recording_Preparation.maxDuration = None
    # keep track of which components have finished
    MEG_Recording_PreparationComponents = MEG_Recording_Preparation.components
    for thisComponent in MEG_Recording_Preparation.components:
        thisComponent.tStart = None
        thisComponent.tStop = None
        thisComponent.tStartRefresh = None
        thisComponent.tStopRefresh = None
        if hasattr(thisComponent, 'status'):
            thisComponent.status = NOT_STARTED
    # reset timers
    t = 0
    _timeToFirstFrame = win.getFutureFlipTime(clock="now")
    frameN = -1
    
    # --- Run Routine "MEG_Recording_Preparation" ---
    MEG_Recording_Preparation.forceEnded = routineForceEnded = not continueRoutine
    while continueRoutine:
        # get current time
        t = routineTimer.getTime()
        tThisFlip = win.getFutureFlipTime(clock=routineTimer)
        tThisFlipGlobal = win.getFutureFlipTime(clock=None)
        frameN = frameN + 1  # number of completed frames (so 0 is the first frame)
        # update/draw components on each frame
        
        # *preparation_text* updates
        
        # if preparation_text is starting this frame...
        if preparation_text.status == NOT_STARTED and tThisFlip >= 0.0-frameTolerance:
            # keep track of start time/frame for later
            preparation_text.frameNStart = frameN  # exact frame index
            preparation_text.tStart = t  # local t and not account for scr refresh
            preparation_text.tStartRefresh = tThisFlipGlobal  # on global time
            win.timeOnFlip(preparation_text, 'tStartRefresh')  # time at next scr refresh
            # add timestamp to datafile
            thisExp.timestampOnFlip(win, 'preparation_text.started')
            # update status
            preparation_text.status = STARTED
            preparation_text.setAutoDraw(True)
        
        # if preparation_text is active this frame...
        if preparation_text.status == STARTED:
            # update params
            pass
        
        # *key_resp* updates
        waitOnFlip = False
        
        # if key_resp is starting this frame...
        if key_resp.status == NOT_STARTED and tThisFlip >= 0.0-frameTolerance:
            # keep track of start time/frame for later
            key_resp.frameNStart = frameN  # exact frame index
            key_resp.tStart = t  # local t and not account for scr refresh
            key_resp.tStartRefresh = tThisFlipGlobal  # on global time
            win.timeOnFlip(key_resp, 'tStartRefresh')  # time at next scr refresh
            # add timestamp to datafile
            thisExp.timestampOnFlip(win, 'key_resp.started')
            # update status
            key_resp.status = STARTED
            # keyboard checking is just starting
            waitOnFlip = True
            win.callOnFlip(key_resp.clock.reset)  # t=0 on next screen flip
            win.callOnFlip(key_resp.clearEvents, eventType='keyboard')  # clear events on next screen flip
        if key_resp.status == STARTED and not waitOnFlip:
            theseKeys = key_resp.getKeys(keyList=['space'], ignoreKeys=["escape"], waitRelease=False)
            _key_resp_allKeys.extend(theseKeys)
            if len(_key_resp_allKeys):
                key_resp.keys = _key_resp_allKeys[-1].name  # just the last key pressed
                key_resp.rt = _key_resp_allKeys[-1].rt
                key_resp.duration = _key_resp_allKeys[-1].duration
                # a response ends the routine
                continueRoutine = False
        
        # check for quit (typically the Esc key)
        if defaultKeyboard.getKeys(keyList=["escape"]):
            thisExp.status = FINISHED
        if thisExp.status == FINISHED or endExpNow:
            endExperiment(thisExp, win=win)
            return
        # pause experiment here if requested
        if thisExp.status == PAUSED:
            pauseExperiment(
                thisExp=thisExp, 
                win=win, 
                timers=[routineTimer], 
                playbackComponents=[]
            )
            # skip the frame we paused on
            continue
        
        # check if all components have finished
        if not continueRoutine:  # a component has requested a forced-end of Routine
            MEG_Recording_Preparation.forceEnded = routineForceEnded = True
            break
        continueRoutine = False  # will revert to True if at least one component still running
        for thisComponent in MEG_Recording_Preparation.components:
            if hasattr(thisComponent, "status") and thisComponent.status != FINISHED:
                continueRoutine = True
                break  # at least one component has not yet finished
        
        # refresh the screen
        if continueRoutine:  # don't flip if this routine is over or we'll get a blank screen
            win.flip()
    
    # --- Ending Routine "MEG_Recording_Preparation" ---
    for thisComponent in MEG_Recording_Preparation.components:
        if hasattr(thisComponent, "setAutoDraw"):
            thisComponent.setAutoDraw(False)
    # store stop times for MEG_Recording_Preparation
    MEG_Recording_Preparation.tStop = globalClock.getTime(format='float')
    MEG_Recording_Preparation.tStopRefresh = tThisFlipGlobal
    # check responses
    if key_resp.keys in ['', [], None]:  # No response was made
        key_resp.keys = None
    thisExp.addData('key_resp.keys',key_resp.keys)
    if key_resp.keys != None:  # we had a response
        thisExp.addData('key_resp.rt', key_resp.rt)
        thisExp.addData('key_resp.duration', key_resp.duration)
    thisExp.nextEntry()
    # the Routine "MEG_Recording_Preparation" was not non-slip safe, so reset the non-slip timer
    routineTimer.reset()
    
    # --- Prepare to start Routine "Instructions" ---
    # create an object to store info about Routine Instructions
    Instructions = data.Routine(
        name='Instructions',
        components=[instructions, start_exp],
    )
    Instructions.status = NOT_STARTED
    continueRoutine = True
    # update component parameters for each repeat
    # Run 'Begin Routine' code from trigger_insructions_ch231
    dp.DPxSetDoutValue(trigger_channels_dictionary[231], 0xFFFFFF)
    dp.DPxUpdateRegCache()
    core.wait(0.03)
    dp.DPxSetDoutValue(RGB2Trigger(black), 0xFFFFFF)
    dp.DPxUpdateRegCache()
    # create starting attributes for start_exp
    start_exp.keys = []
    start_exp.rt = []
    _start_exp_allKeys = []
    # store start times for Instructions
    Instructions.tStartRefresh = win.getFutureFlipTime(clock=globalClock)
    Instructions.tStart = globalClock.getTime(format='float')
    Instructions.status = STARTED
    thisExp.addData('Instructions.started', Instructions.tStart)
    Instructions.maxDuration = None
    # keep track of which components have finished
    InstructionsComponents = Instructions.components
    for thisComponent in Instructions.components:
        thisComponent.tStart = None
        thisComponent.tStop = None
        thisComponent.tStartRefresh = None
        thisComponent.tStopRefresh = None
        if hasattr(thisComponent, 'status'):
            thisComponent.status = NOT_STARTED
    # reset timers
    t = 0
    _timeToFirstFrame = win.getFutureFlipTime(clock="now")
    frameN = -1
    
    # --- Run Routine "Instructions" ---
    Instructions.forceEnded = routineForceEnded = not continueRoutine
    while continueRoutine:
        # get current time
        t = routineTimer.getTime()
        tThisFlip = win.getFutureFlipTime(clock=routineTimer)
        tThisFlipGlobal = win.getFutureFlipTime(clock=None)
        frameN = frameN + 1  # number of completed frames (so 0 is the first frame)
        # update/draw components on each frame
        
        # *instructions* updates
        
        # if instructions is starting this frame...
        if instructions.status == NOT_STARTED and tThisFlip >= 0.0-frameTolerance:
            # keep track of start time/frame for later
            instructions.frameNStart = frameN  # exact frame index
            instructions.tStart = t  # local t and not account for scr refresh
            instructions.tStartRefresh = tThisFlipGlobal  # on global time
            win.timeOnFlip(instructions, 'tStartRefresh')  # time at next scr refresh
            # add timestamp to datafile
            thisExp.timestampOnFlip(win, 'instructions.started')
            # update status
            instructions.status = STARTED
            instructions.setAutoDraw(True)
        
        # if instructions is active this frame...
        if instructions.status == STARTED:
            # update params
            pass
        
        # *start_exp* updates
        waitOnFlip = False
        
        # if start_exp is starting this frame...
        if start_exp.status == NOT_STARTED and tThisFlip >= 0.0-frameTolerance:
            # keep track of start time/frame for later
            start_exp.frameNStart = frameN  # exact frame index
            start_exp.tStart = t  # local t and not account for scr refresh
            start_exp.tStartRefresh = tThisFlipGlobal  # on global time
            win.timeOnFlip(start_exp, 'tStartRefresh')  # time at next scr refresh
            # add timestamp to datafile
            thisExp.timestampOnFlip(win, 'start_exp.started')
            # update status
            start_exp.status = STARTED
            # keyboard checking is just starting
            waitOnFlip = True
            win.callOnFlip(start_exp.clock.reset)  # t=0 on next screen flip
            win.callOnFlip(start_exp.clearEvents, eventType='keyboard')  # clear events on next screen flip
        if start_exp.status == STARTED and not waitOnFlip:
            theseKeys = start_exp.getKeys(keyList=['space'], ignoreKeys=["escape"], waitRelease=False)
            _start_exp_allKeys.extend(theseKeys)
            if len(_start_exp_allKeys):
                start_exp.keys = _start_exp_allKeys[-1].name  # just the last key pressed
                start_exp.rt = _start_exp_allKeys[-1].rt
                start_exp.duration = _start_exp_allKeys[-1].duration
                # a response ends the routine
                continueRoutine = False
        
        # check for quit (typically the Esc key)
        if defaultKeyboard.getKeys(keyList=["escape"]):
            thisExp.status = FINISHED
        if thisExp.status == FINISHED or endExpNow:
            endExperiment(thisExp, win=win)
            return
        # pause experiment here if requested
        if thisExp.status == PAUSED:
            pauseExperiment(
                thisExp=thisExp, 
                win=win, 
                timers=[routineTimer], 
                playbackComponents=[]
            )
            # skip the frame we paused on
            continue
        
        # check if all components have finished
        if not continueRoutine:  # a component has requested a forced-end of Routine
            Instructions.forceEnded = routineForceEnded = True
            break
        continueRoutine = False  # will revert to True if at least one component still running
        for thisComponent in Instructions.components:
            if hasattr(thisComponent, "status") and thisComponent.status != FINISHED:
                continueRoutine = True
                break  # at least one component has not yet finished
        
        # refresh the screen
        if continueRoutine:  # don't flip if this routine is over or we'll get a blank screen
            win.flip()
    
    # --- Ending Routine "Instructions" ---
    for thisComponent in Instructions.components:
        if hasattr(thisComponent, "setAutoDraw"):
            thisComponent.setAutoDraw(False)
    # store stop times for Instructions
    Instructions.tStop = globalClock.getTime(format='float')
    Instructions.tStopRefresh = tThisFlipGlobal
    thisExp.addData('Instructions.stopped', Instructions.tStop)
    # check responses
    if start_exp.keys in ['', [], None]:  # No response was made
        start_exp.keys = None
    thisExp.addData('start_exp.keys',start_exp.keys)
    if start_exp.keys != None:  # we had a response
        thisExp.addData('start_exp.rt', start_exp.rt)
        thisExp.addData('start_exp.duration', start_exp.duration)
    thisExp.nextEntry()
    # the Routine "Instructions" was not non-slip safe, so reset the non-slip timer
    routineTimer.reset()
    
    # --- Prepare to start Routine "StartPractice" ---
    # create an object to store info about Routine StartPractice
    StartPractice = data.Routine(
        name='StartPractice',
        components=[start_practice],
    )
    StartPractice.status = NOT_STARTED
    continueRoutine = True
    # update component parameters for each repeat
    # store start times for StartPractice
    StartPractice.tStartRefresh = win.getFutureFlipTime(clock=globalClock)
    StartPractice.tStart = globalClock.getTime(format='float')
    StartPractice.status = STARTED
    thisExp.addData('StartPractice.started', StartPractice.tStart)
    StartPractice.maxDuration = None
    # keep track of which components have finished
    StartPracticeComponents = StartPractice.components
    for thisComponent in StartPractice.components:
        thisComponent.tStart = None
        thisComponent.tStop = None
        thisComponent.tStartRefresh = None
        thisComponent.tStopRefresh = None
        if hasattr(thisComponent, 'status'):
            thisComponent.status = NOT_STARTED
    # reset timers
    t = 0
    _timeToFirstFrame = win.getFutureFlipTime(clock="now")
    frameN = -1
    
    # --- Run Routine "StartPractice" ---
    StartPractice.forceEnded = routineForceEnded = not continueRoutine
    while continueRoutine:
        # get current time
        t = routineTimer.getTime()
        tThisFlip = win.getFutureFlipTime(clock=routineTimer)
        tThisFlipGlobal = win.getFutureFlipTime(clock=None)
        frameN = frameN + 1  # number of completed frames (so 0 is the first frame)
        # update/draw components on each frame
        
        # *start_practice* updates
        
        # if start_practice is starting this frame...
        if start_practice.status == NOT_STARTED and tThisFlip >= 0.0-frameTolerance:
            # keep track of start time/frame for later
            start_practice.frameNStart = frameN  # exact frame index
            start_practice.tStart = t  # local t and not account for scr refresh
            start_practice.tStartRefresh = tThisFlipGlobal  # on global time
            win.timeOnFlip(start_practice, 'tStartRefresh')  # time at next scr refresh
            # add timestamp to datafile
            thisExp.timestampOnFlip(win, 'start_practice.started')
            # update status
            start_practice.status = STARTED
            start_practice.setAutoDraw(True)
        
        # if start_practice is active this frame...
        if start_practice.status == STARTED:
            # update params
            pass
        # Run 'Each Frame' code from reponsepixx_start_practice
        if USE_VPIXX:
            
            if TRIGGER_TEST_NO_RESPONSE_BOX:
                core.wait(SIMULATED_RESPONSE_TIME)
                response = 7
            else:
                response = getbutton_frame()
            
            if response != None:
                core.wait(1.0)
                continueRoutine = False
        
        # check for quit (typically the Esc key)
        if defaultKeyboard.getKeys(keyList=["escape"]):
            thisExp.status = FINISHED
        if thisExp.status == FINISHED or endExpNow:
            endExperiment(thisExp, win=win)
            return
        # pause experiment here if requested
        if thisExp.status == PAUSED:
            pauseExperiment(
                thisExp=thisExp, 
                win=win, 
                timers=[routineTimer], 
                playbackComponents=[]
            )
            # skip the frame we paused on
            continue
        
        # check if all components have finished
        if not continueRoutine:  # a component has requested a forced-end of Routine
            StartPractice.forceEnded = routineForceEnded = True
            break
        continueRoutine = False  # will revert to True if at least one component still running
        for thisComponent in StartPractice.components:
            if hasattr(thisComponent, "status") and thisComponent.status != FINISHED:
                continueRoutine = True
                break  # at least one component has not yet finished
        
        # refresh the screen
        if continueRoutine:  # don't flip if this routine is over or we'll get a blank screen
            win.flip()
    
    # --- Ending Routine "StartPractice" ---
    for thisComponent in StartPractice.components:
        if hasattr(thisComponent, "setAutoDraw"):
            thisComponent.setAutoDraw(False)
    # store stop times for StartPractice
    StartPractice.tStop = globalClock.getTime(format='float')
    StartPractice.tStopRefresh = tThisFlipGlobal
    thisExp.addData('StartPractice.stopped', StartPractice.tStop)
    thisExp.nextEntry()
    # the Routine "StartPractice" was not non-slip safe, so reset the non-slip timer
    routineTimer.reset()
    
    # set up handler to look after randomisation of conditions etc
    practice = data.TrialHandler2(
        name='practice',
        nReps=1.0, 
        method='random', 
        extraInfo=expInfo, 
        originPath=-1, 
        trialList=data.importConditions('Practice_DEBUG.csv'), 
        seed=None, 
    )
    thisExp.addLoop(practice)  # add the loop to the experiment
    thisPractice = practice.trialList[0]  # so we can initialise stimuli with some values
    # abbreviate parameter names if possible (e.g. rgb = thisPractice.rgb)
    if thisPractice != None:
        for paramName in thisPractice:
            globals()[paramName] = thisPractice[paramName]
    if thisSession is not None:
        # if running in a Session with a Liaison client, send data up to now
        thisSession.sendExperimentData()
    
    for thisPractice in practice:
        currentLoop = practice
        thisExp.timestampOnFlip(win, 'thisRow.t', format=globalClock.format)
        if thisSession is not None:
            # if running in a Session with a Liaison client, send data up to now
            thisSession.sendExperimentData()
        # abbreviate parameter names if possible (e.g. rgb = thisPractice.rgb)
        if thisPractice != None:
            for paramName in thisPractice:
                globals()[paramName] = thisPractice[paramName]
        
        # --- Prepare to start Routine "mask_practice" ---
        # create an object to store info about Routine mask_practice
        mask_practice = data.Routine(
            name='mask_practice',
            components=[mask_practic],
        )
        mask_practice.status = NOT_STARTED
        continueRoutine = True
        # update component parameters for each repeat
        # store start times for mask_practice
        mask_practice.tStartRefresh = win.getFutureFlipTime(clock=globalClock)
        mask_practice.tStart = globalClock.getTime(format='float')
        mask_practice.status = STARTED
        thisExp.addData('mask_practice.started', mask_practice.tStart)
        mask_practice.maxDuration = None
        # keep track of which components have finished
        mask_practiceComponents = mask_practice.components
        for thisComponent in mask_practice.components:
            thisComponent.tStart = None
            thisComponent.tStop = None
            thisComponent.tStartRefresh = None
            thisComponent.tStopRefresh = None
            if hasattr(thisComponent, 'status'):
                thisComponent.status = NOT_STARTED
        # reset timers
        t = 0
        _timeToFirstFrame = win.getFutureFlipTime(clock="now")
        frameN = -1
        
        # --- Run Routine "mask_practice" ---
        # if trial has changed, end Routine now
        if isinstance(practice, data.TrialHandler2) and thisPractice.thisN != practice.thisTrial.thisN:
            continueRoutine = False
        mask_practice.forceEnded = routineForceEnded = not continueRoutine
        while continueRoutine and routineTimer.getTime() < 0.5:
            # get current time
            t = routineTimer.getTime()
            tThisFlip = win.getFutureFlipTime(clock=routineTimer)
            tThisFlipGlobal = win.getFutureFlipTime(clock=None)
            frameN = frameN + 1  # number of completed frames (so 0 is the first frame)
            # update/draw components on each frame
            
            # *mask_practic* updates
            
            # if mask_practic is starting this frame...
            if mask_practic.status == NOT_STARTED and frameN >= 0.0:
                # keep track of start time/frame for later
                mask_practic.frameNStart = frameN  # exact frame index
                mask_practic.tStart = t  # local t and not account for scr refresh
                mask_practic.tStartRefresh = tThisFlipGlobal  # on global time
                win.timeOnFlip(mask_practic, 'tStartRefresh')  # time at next scr refresh
                # add timestamp to datafile
                thisExp.timestampOnFlip(win, 'mask_practic.started')
                # update status
                mask_practic.status = STARTED
                mask_practic.setAutoDraw(True)
            
            # if mask_practic is active this frame...
            if mask_practic.status == STARTED:
                # update params
                pass
            
            # if mask_practic is stopping this frame...
            if mask_practic.status == STARTED:
                if frameN >= 60:
                    # keep track of stop time/frame for later
                    mask_practic.tStop = t  # not accounting for scr refresh
                    mask_practic.tStopRefresh = tThisFlipGlobal  # on global time
                    mask_practic.frameNStop = frameN  # exact frame index
                    # add timestamp to datafile
                    thisExp.timestampOnFlip(win, 'mask_practic.stopped')
                    # update status
                    mask_practic.status = FINISHED
                    mask_practic.setAutoDraw(False)
            
            # check for quit (typically the Esc key)
            if defaultKeyboard.getKeys(keyList=["escape"]):
                thisExp.status = FINISHED
            if thisExp.status == FINISHED or endExpNow:
                endExperiment(thisExp, win=win)
                return
            # pause experiment here if requested
            if thisExp.status == PAUSED:
                pauseExperiment(
                    thisExp=thisExp, 
                    win=win, 
                    timers=[routineTimer], 
                    playbackComponents=[]
                )
                # skip the frame we paused on
                continue
            
            # check if all components have finished
            if not continueRoutine:  # a component has requested a forced-end of Routine
                mask_practice.forceEnded = routineForceEnded = True
                break
            continueRoutine = False  # will revert to True if at least one component still running
            for thisComponent in mask_practice.components:
                if hasattr(thisComponent, "status") and thisComponent.status != FINISHED:
                    continueRoutine = True
                    break  # at least one component has not yet finished
            
            # refresh the screen
            if continueRoutine:  # don't flip if this routine is over or we'll get a blank screen
                win.flip()
        
        # --- Ending Routine "mask_practice" ---
        for thisComponent in mask_practice.components:
            if hasattr(thisComponent, "setAutoDraw"):
                thisComponent.setAutoDraw(False)
        # store stop times for mask_practice
        mask_practice.tStop = globalClock.getTime(format='float')
        mask_practice.tStopRefresh = tThisFlipGlobal
        thisExp.addData('mask_practice.stopped', mask_practice.tStop)
        # using non-slip timing so subtract the expected duration of this Routine (unless ended on request)
        if mask_practice.maxDurationReached:
            routineTimer.addTime(-mask_practice.maxDuration)
        elif mask_practice.forceEnded:
            routineTimer.reset()
        else:
            routineTimer.addTime(-0.500000)
        
        # --- Prepare to start Routine "prime_practice" ---
        # create an object to store info about Routine prime_practice
        prime_practice = data.Routine(
            name='prime_practice',
            components=[prime_practie],
        )
        prime_practice.status = NOT_STARTED
        continueRoutine = True
        # update component parameters for each repeat
        prime_practie.setText(PRIME)
        # store start times for prime_practice
        prime_practice.tStartRefresh = win.getFutureFlipTime(clock=globalClock)
        prime_practice.tStart = globalClock.getTime(format='float')
        prime_practice.status = STARTED
        thisExp.addData('prime_practice.started', prime_practice.tStart)
        prime_practice.maxDuration = None
        # keep track of which components have finished
        prime_practiceComponents = prime_practice.components
        for thisComponent in prime_practice.components:
            thisComponent.tStart = None
            thisComponent.tStop = None
            thisComponent.tStartRefresh = None
            thisComponent.tStopRefresh = None
            if hasattr(thisComponent, 'status'):
                thisComponent.status = NOT_STARTED
        # reset timers
        t = 0
        _timeToFirstFrame = win.getFutureFlipTime(clock="now")
        frameN = -1
        
        # --- Run Routine "prime_practice" ---
        # if trial has changed, end Routine now
        if isinstance(practice, data.TrialHandler2) and thisPractice.thisN != practice.thisTrial.thisN:
            continueRoutine = False
        prime_practice.forceEnded = routineForceEnded = not continueRoutine
        while continueRoutine and routineTimer.getTime() < 0.05:
            # get current time
            t = routineTimer.getTime()
            tThisFlip = win.getFutureFlipTime(clock=routineTimer)
            tThisFlipGlobal = win.getFutureFlipTime(clock=None)
            frameN = frameN + 1  # number of completed frames (so 0 is the first frame)
            # update/draw components on each frame
            
            # *prime_practie* updates
            
            # if prime_practie is starting this frame...
            if prime_practie.status == NOT_STARTED and frameN >= 0:
                # keep track of start time/frame for later
                prime_practie.frameNStart = frameN  # exact frame index
                prime_practie.tStart = t  # local t and not account for scr refresh
                prime_practie.tStartRefresh = tThisFlipGlobal  # on global time
                win.timeOnFlip(prime_practie, 'tStartRefresh')  # time at next scr refresh
                # add timestamp to datafile
                thisExp.timestampOnFlip(win, 'prime_practie.started')
                # update status
                prime_practie.status = STARTED
                prime_practie.setAutoDraw(True)
            
            # if prime_practie is active this frame...
            if prime_practie.status == STARTED:
                # update params
                pass
            
            # if prime_practie is stopping this frame...
            if prime_practie.status == STARTED:
                if frameN >= 6:
                    # keep track of stop time/frame for later
                    prime_practie.tStop = t  # not accounting for scr refresh
                    prime_practie.tStopRefresh = tThisFlipGlobal  # on global time
                    prime_practie.frameNStop = frameN  # exact frame index
                    # add timestamp to datafile
                    thisExp.timestampOnFlip(win, 'prime_practie.stopped')
                    # update status
                    prime_practie.status = FINISHED
                    prime_practie.setAutoDraw(False)
            
            # check for quit (typically the Esc key)
            if defaultKeyboard.getKeys(keyList=["escape"]):
                thisExp.status = FINISHED
            if thisExp.status == FINISHED or endExpNow:
                endExperiment(thisExp, win=win)
                return
            # pause experiment here if requested
            if thisExp.status == PAUSED:
                pauseExperiment(
                    thisExp=thisExp, 
                    win=win, 
                    timers=[routineTimer], 
                    playbackComponents=[]
                )
                # skip the frame we paused on
                continue
            
            # check if all components have finished
            if not continueRoutine:  # a component has requested a forced-end of Routine
                prime_practice.forceEnded = routineForceEnded = True
                break
            continueRoutine = False  # will revert to True if at least one component still running
            for thisComponent in prime_practice.components:
                if hasattr(thisComponent, "status") and thisComponent.status != FINISHED:
                    continueRoutine = True
                    break  # at least one component has not yet finished
            
            # refresh the screen
            if continueRoutine:  # don't flip if this routine is over or we'll get a blank screen
                win.flip()
        
        # --- Ending Routine "prime_practice" ---
        for thisComponent in prime_practice.components:
            if hasattr(thisComponent, "setAutoDraw"):
                thisComponent.setAutoDraw(False)
        # store stop times for prime_practice
        prime_practice.tStop = globalClock.getTime(format='float')
        prime_practice.tStopRefresh = tThisFlipGlobal
        thisExp.addData('prime_practice.stopped', prime_practice.tStop)
        # using non-slip timing so subtract the expected duration of this Routine (unless ended on request)
        if prime_practice.maxDurationReached:
            routineTimer.addTime(-prime_practice.maxDuration)
        elif prime_practice.forceEnded:
            routineTimer.reset()
        else:
            routineTimer.addTime(-0.050000)
        
        # --- Prepare to start Routine "target_practice" ---
        # create an object to store info about Routine target_practice
        target_practice = data.Routine(
            name='target_practice',
            components=[target_practice_2],
        )
        target_practice.status = NOT_STARTED
        continueRoutine = True
        # update component parameters for each repeat
        target_practice_2.setText(TARGET)
        # store start times for target_practice
        target_practice.tStartRefresh = win.getFutureFlipTime(clock=globalClock)
        target_practice.tStart = globalClock.getTime(format='float')
        target_practice.status = STARTED
        thisExp.addData('target_practice.started', target_practice.tStart)
        target_practice.maxDuration = None
        # keep track of which components have finished
        target_practiceComponents = target_practice.components
        for thisComponent in target_practice.components:
            thisComponent.tStart = None
            thisComponent.tStop = None
            thisComponent.tStartRefresh = None
            thisComponent.tStopRefresh = None
            if hasattr(thisComponent, 'status'):
                thisComponent.status = NOT_STARTED
        # reset timers
        t = 0
        _timeToFirstFrame = win.getFutureFlipTime(clock="now")
        frameN = -1
        
        # --- Run Routine "target_practice" ---
        # if trial has changed, end Routine now
        if isinstance(practice, data.TrialHandler2) and thisPractice.thisN != practice.thisTrial.thisN:
            continueRoutine = False
        target_practice.forceEnded = routineForceEnded = not continueRoutine
        while continueRoutine and routineTimer.getTime() < 0.3:
            # get current time
            t = routineTimer.getTime()
            tThisFlip = win.getFutureFlipTime(clock=routineTimer)
            tThisFlipGlobal = win.getFutureFlipTime(clock=None)
            frameN = frameN + 1  # number of completed frames (so 0 is the first frame)
            # update/draw components on each frame
            
            # *target_practice_2* updates
            
            # if target_practice_2 is starting this frame...
            if target_practice_2.status == NOT_STARTED and frameN >= 0:
                # keep track of start time/frame for later
                target_practice_2.frameNStart = frameN  # exact frame index
                target_practice_2.tStart = t  # local t and not account for scr refresh
                target_practice_2.tStartRefresh = tThisFlipGlobal  # on global time
                win.timeOnFlip(target_practice_2, 'tStartRefresh')  # time at next scr refresh
                # add timestamp to datafile
                thisExp.timestampOnFlip(win, 'target_practice_2.started')
                # update status
                target_practice_2.status = STARTED
                target_practice_2.setAutoDraw(True)
            
            # if target_practice_2 is active this frame...
            if target_practice_2.status == STARTED:
                # update params
                pass
            
            # if target_practice_2 is stopping this frame...
            if target_practice_2.status == STARTED:
                if frameN >= (target_practice_2.frameNStart + 36):
                    # keep track of stop time/frame for later
                    target_practice_2.tStop = t  # not accounting for scr refresh
                    target_practice_2.tStopRefresh = tThisFlipGlobal  # on global time
                    target_practice_2.frameNStop = frameN  # exact frame index
                    # add timestamp to datafile
                    thisExp.timestampOnFlip(win, 'target_practice_2.stopped')
                    # update status
                    target_practice_2.status = FINISHED
                    target_practice_2.setAutoDraw(False)
            
            # check for quit (typically the Esc key)
            if defaultKeyboard.getKeys(keyList=["escape"]):
                thisExp.status = FINISHED
            if thisExp.status == FINISHED or endExpNow:
                endExperiment(thisExp, win=win)
                return
            # pause experiment here if requested
            if thisExp.status == PAUSED:
                pauseExperiment(
                    thisExp=thisExp, 
                    win=win, 
                    timers=[routineTimer], 
                    playbackComponents=[]
                )
                # skip the frame we paused on
                continue
            
            # check if all components have finished
            if not continueRoutine:  # a component has requested a forced-end of Routine
                target_practice.forceEnded = routineForceEnded = True
                break
            continueRoutine = False  # will revert to True if at least one component still running
            for thisComponent in target_practice.components:
                if hasattr(thisComponent, "status") and thisComponent.status != FINISHED:
                    continueRoutine = True
                    break  # at least one component has not yet finished
            
            # refresh the screen
            if continueRoutine:  # don't flip if this routine is over or we'll get a blank screen
                win.flip()
        
        # --- Ending Routine "target_practice" ---
        for thisComponent in target_practice.components:
            if hasattr(thisComponent, "setAutoDraw"):
                thisComponent.setAutoDraw(False)
        # store stop times for target_practice
        target_practice.tStop = globalClock.getTime(format='float')
        target_practice.tStopRefresh = tThisFlipGlobal
        thisExp.addData('target_practice.stopped', target_practice.tStop)
        # Run 'End Routine' code from response_pixx_3
        
        
        if USE_VPIXX:
            
            if TRIGGER_TEST_NO_RESPONSE_BOX:
                core.wait(SIMULATED_RESPONSE_TIME)
                response = 7
            else:
                response = getbutton_timed([1,3], RESPONSE_BOX_WAIT_TIME) #Check the description of getButton, 1 and 3 are the red and green buttons of the RIGHT BOX
            
            thisExp.addData('response', response)
            # get the proper clock to get the relative time
            #
            #responseTime = trialClock.getTime()
            #thisExp.addData('reponse_time_relative_target', responseTime)
            #currentTime = response_clock.getTime()
            #print('Response Time at end of target routine', currentTime)
        # using non-slip timing so subtract the expected duration of this Routine (unless ended on request)
        if target_practice.maxDurationReached:
            routineTimer.addTime(-target_practice.maxDuration)
        elif target_practice.forceEnded:
            routineTimer.reset()
        else:
            routineTimer.addTime(-0.300000)
        thisExp.nextEntry()
        
    # completed 1.0 repeats of 'practice'
    
    if thisSession is not None:
        # if running in a Session with a Liaison client, send data up to now
        thisSession.sendExperimentData()
    # get names of stimulus parameters
    if practice.trialList in ([], [None], None):
        params = []
    else:
        params = practice.trialList[0].keys()
    # save data for this loop
    practice.saveAsExcel(filename + '.xlsx', sheetName='practice',
        stimOut=params,
        dataOut=['n','all_mean','all_std', 'all_raw'])
    practice.saveAsText(filename + 'practice.csv', delim=',',
        stimOut=params,
        dataOut=['n','all_mean','all_std', 'all_raw'])
    
    # --- Prepare to start Routine "StartExp" ---
    # create an object to store info about Routine StartExp
    StartExp = data.Routine(
        name='StartExp',
        components=[start_experiment, get_exp],
    )
    StartExp.status = NOT_STARTED
    continueRoutine = True
    # update component parameters for each repeat
    # create starting attributes for get_exp
    get_exp.keys = []
    get_exp.rt = []
    _get_exp_allKeys = []
    # store start times for StartExp
    StartExp.tStartRefresh = win.getFutureFlipTime(clock=globalClock)
    StartExp.tStart = globalClock.getTime(format='float')
    StartExp.status = STARTED
    thisExp.addData('StartExp.started', StartExp.tStart)
    StartExp.maxDuration = None
    # keep track of which components have finished
    StartExpComponents = StartExp.components
    for thisComponent in StartExp.components:
        thisComponent.tStart = None
        thisComponent.tStop = None
        thisComponent.tStartRefresh = None
        thisComponent.tStopRefresh = None
        if hasattr(thisComponent, 'status'):
            thisComponent.status = NOT_STARTED
    # reset timers
    t = 0
    _timeToFirstFrame = win.getFutureFlipTime(clock="now")
    frameN = -1
    
    # --- Run Routine "StartExp" ---
    StartExp.forceEnded = routineForceEnded = not continueRoutine
    while continueRoutine:
        # get current time
        t = routineTimer.getTime()
        tThisFlip = win.getFutureFlipTime(clock=routineTimer)
        tThisFlipGlobal = win.getFutureFlipTime(clock=None)
        frameN = frameN + 1  # number of completed frames (so 0 is the first frame)
        # update/draw components on each frame
        
        # *start_experiment* updates
        
        # if start_experiment is starting this frame...
        if start_experiment.status == NOT_STARTED and tThisFlip >= 0.0-frameTolerance:
            # keep track of start time/frame for later
            start_experiment.frameNStart = frameN  # exact frame index
            start_experiment.tStart = t  # local t and not account for scr refresh
            start_experiment.tStartRefresh = tThisFlipGlobal  # on global time
            win.timeOnFlip(start_experiment, 'tStartRefresh')  # time at next scr refresh
            # add timestamp to datafile
            thisExp.timestampOnFlip(win, 'start_experiment.started')
            # update status
            start_experiment.status = STARTED
            start_experiment.setAutoDraw(True)
        
        # if start_experiment is active this frame...
        if start_experiment.status == STARTED:
            # update params
            pass
        
        # *get_exp* updates
        waitOnFlip = False
        
        # if get_exp is starting this frame...
        if get_exp.status == NOT_STARTED and tThisFlip >= 0.0-frameTolerance:
            # keep track of start time/frame for later
            get_exp.frameNStart = frameN  # exact frame index
            get_exp.tStart = t  # local t and not account for scr refresh
            get_exp.tStartRefresh = tThisFlipGlobal  # on global time
            win.timeOnFlip(get_exp, 'tStartRefresh')  # time at next scr refresh
            # add timestamp to datafile
            thisExp.timestampOnFlip(win, 'get_exp.started')
            # update status
            get_exp.status = STARTED
            # keyboard checking is just starting
            waitOnFlip = True
            win.callOnFlip(get_exp.clock.reset)  # t=0 on next screen flip
            win.callOnFlip(get_exp.clearEvents, eventType='keyboard')  # clear events on next screen flip
        if get_exp.status == STARTED and not waitOnFlip:
            theseKeys = get_exp.getKeys(keyList=['space'], ignoreKeys=["escape"], waitRelease=False)
            _get_exp_allKeys.extend(theseKeys)
            if len(_get_exp_allKeys):
                get_exp.keys = _get_exp_allKeys[-1].name  # just the last key pressed
                get_exp.rt = _get_exp_allKeys[-1].rt
                get_exp.duration = _get_exp_allKeys[-1].duration
                # a response ends the routine
                continueRoutine = False
        
        # check for quit (typically the Esc key)
        if defaultKeyboard.getKeys(keyList=["escape"]):
            thisExp.status = FINISHED
        if thisExp.status == FINISHED or endExpNow:
            endExperiment(thisExp, win=win)
            return
        # pause experiment here if requested
        if thisExp.status == PAUSED:
            pauseExperiment(
                thisExp=thisExp, 
                win=win, 
                timers=[routineTimer], 
                playbackComponents=[]
            )
            # skip the frame we paused on
            continue
        
        # check if all components have finished
        if not continueRoutine:  # a component has requested a forced-end of Routine
            StartExp.forceEnded = routineForceEnded = True
            break
        continueRoutine = False  # will revert to True if at least one component still running
        for thisComponent in StartExp.components:
            if hasattr(thisComponent, "status") and thisComponent.status != FINISHED:
                continueRoutine = True
                break  # at least one component has not yet finished
        
        # refresh the screen
        if continueRoutine:  # don't flip if this routine is over or we'll get a blank screen
            win.flip()
    
    # --- Ending Routine "StartExp" ---
    for thisComponent in StartExp.components:
        if hasattr(thisComponent, "setAutoDraw"):
            thisComponent.setAutoDraw(False)
    # store stop times for StartExp
    StartExp.tStop = globalClock.getTime(format='float')
    StartExp.tStopRefresh = tThisFlipGlobal
    thisExp.addData('StartExp.stopped', StartExp.tStop)
    # check responses
    if get_exp.keys in ['', [], None]:  # No response was made
        get_exp.keys = None
    thisExp.addData('get_exp.keys',get_exp.keys)
    if get_exp.keys != None:  # we had a response
        thisExp.addData('get_exp.rt', get_exp.rt)
        thisExp.addData('get_exp.duration', get_exp.duration)
    thisExp.nextEntry()
    # the Routine "StartExp" was not non-slip safe, so reset the non-slip timer
    routineTimer.reset()
    
    # --- Prepare to start Routine "ParticipantStartExp" ---
    # create an object to store info about Routine ParticipantStartExp
    ParticipantStartExp = data.Routine(
        name='ParticipantStartExp',
        components=[text],
    )
    ParticipantStartExp.status = NOT_STARTED
    continueRoutine = True
    # update component parameters for each repeat
    # store start times for ParticipantStartExp
    ParticipantStartExp.tStartRefresh = win.getFutureFlipTime(clock=globalClock)
    ParticipantStartExp.tStart = globalClock.getTime(format='float')
    ParticipantStartExp.status = STARTED
    thisExp.addData('ParticipantStartExp.started', ParticipantStartExp.tStart)
    ParticipantStartExp.maxDuration = None
    # keep track of which components have finished
    ParticipantStartExpComponents = ParticipantStartExp.components
    for thisComponent in ParticipantStartExp.components:
        thisComponent.tStart = None
        thisComponent.tStop = None
        thisComponent.tStartRefresh = None
        thisComponent.tStopRefresh = None
        if hasattr(thisComponent, 'status'):
            thisComponent.status = NOT_STARTED
    # reset timers
    t = 0
    _timeToFirstFrame = win.getFutureFlipTime(clock="now")
    frameN = -1
    
    # --- Run Routine "ParticipantStartExp" ---
    ParticipantStartExp.forceEnded = routineForceEnded = not continueRoutine
    while continueRoutine:
        # get current time
        t = routineTimer.getTime()
        tThisFlip = win.getFutureFlipTime(clock=routineTimer)
        tThisFlipGlobal = win.getFutureFlipTime(clock=None)
        frameN = frameN + 1  # number of completed frames (so 0 is the first frame)
        # update/draw components on each frame
        
        # *text* updates
        
        # if text is starting this frame...
        if text.status == NOT_STARTED and tThisFlip >= 0.0-frameTolerance:
            # keep track of start time/frame for later
            text.frameNStart = frameN  # exact frame index
            text.tStart = t  # local t and not account for scr refresh
            text.tStartRefresh = tThisFlipGlobal  # on global time
            win.timeOnFlip(text, 'tStartRefresh')  # time at next scr refresh
            # add timestamp to datafile
            thisExp.timestampOnFlip(win, 'text.started')
            # update status
            text.status = STARTED
            text.setAutoDraw(True)
        
        # if text is active this frame...
        if text.status == STARTED:
            # update params
            pass
        # Run 'Each Frame' code from responsepixx_participant_start
        if USE_VPIXX:
        
            if TRIGGER_TEST_NO_RESPONSE_BOX:
                core.wait(SIMULATED_RESPONSE_TIME)
                response = 7
            else:
                response = getbutton_frame()
                print('Start response', response)
            
            if response != None:
                core.wait(1.0)
                continueRoutine = False
        
        # check for quit (typically the Esc key)
        if defaultKeyboard.getKeys(keyList=["escape"]):
            thisExp.status = FINISHED
        if thisExp.status == FINISHED or endExpNow:
            endExperiment(thisExp, win=win)
            return
        # pause experiment here if requested
        if thisExp.status == PAUSED:
            pauseExperiment(
                thisExp=thisExp, 
                win=win, 
                timers=[routineTimer], 
                playbackComponents=[]
            )
            # skip the frame we paused on
            continue
        
        # check if all components have finished
        if not continueRoutine:  # a component has requested a forced-end of Routine
            ParticipantStartExp.forceEnded = routineForceEnded = True
            break
        continueRoutine = False  # will revert to True if at least one component still running
        for thisComponent in ParticipantStartExp.components:
            if hasattr(thisComponent, "status") and thisComponent.status != FINISHED:
                continueRoutine = True
                break  # at least one component has not yet finished
        
        # refresh the screen
        if continueRoutine:  # don't flip if this routine is over or we'll get a blank screen
            win.flip()
    
    # --- Ending Routine "ParticipantStartExp" ---
    for thisComponent in ParticipantStartExp.components:
        if hasattr(thisComponent, "setAutoDraw"):
            thisComponent.setAutoDraw(False)
    # store stop times for ParticipantStartExp
    ParticipantStartExp.tStop = globalClock.getTime(format='float')
    ParticipantStartExp.tStopRefresh = tThisFlipGlobal
    thisExp.addData('ParticipantStartExp.stopped', ParticipantStartExp.tStop)
    thisExp.nextEntry()
    # the Routine "ParticipantStartExp" was not non-slip safe, so reset the non-slip timer
    routineTimer.reset()
    
    # set up handler to look after randomisation of conditions etc
    experiment = data.TrialHandler2(
        name='experiment',
        nReps=1.0, 
        method='random', 
        extraInfo=expInfo, 
        originPath=-1, 
        trialList=data.importConditions("LIST" + expInfo['list'] + ".csv"), 
        seed=None, 
    )
    thisExp.addLoop(experiment)  # add the loop to the experiment
    thisExperiment = experiment.trialList[0]  # so we can initialise stimuli with some values
    # abbreviate parameter names if possible (e.g. rgb = thisExperiment.rgb)
    if thisExperiment != None:
        for paramName in thisExperiment:
            globals()[paramName] = thisExperiment[paramName]
    if thisSession is not None:
        # if running in a Session with a Liaison client, send data up to now
        thisSession.sendExperimentData()
    
    for thisExperiment in experiment:
        currentLoop = experiment
        thisExp.timestampOnFlip(win, 'thisRow.t', format=globalClock.format)
        if thisSession is not None:
            # if running in a Session with a Liaison client, send data up to now
            thisSession.sendExperimentData()
        # abbreviate parameter names if possible (e.g. rgb = thisExperiment.rgb)
        if thisExperiment != None:
            for paramName in thisExperiment:
                globals()[paramName] = thisExperiment[paramName]
        
        # --- Prepare to start Routine "is_break" ---
        # create an object to store info about Routine is_break
        is_break = data.Routine(
            name='is_break',
            components=[take_break, finish_break],
        )
        is_break.status = NOT_STARTED
        continueRoutine = True
        # update component parameters for each repeat
        # create starting attributes for finish_break
        finish_break.keys = []
        finish_break.rt = []
        _finish_break_allKeys = []
        # Run 'Begin Routine' code from code
        if experiment.thisN == 0 or experiment.thisN % 20 != 0:
            continueRoutine = False
        # store start times for is_break
        is_break.tStartRefresh = win.getFutureFlipTime(clock=globalClock)
        is_break.tStart = globalClock.getTime(format='float')
        is_break.status = STARTED
        thisExp.addData('is_break.started', is_break.tStart)
        is_break.maxDuration = None
        # keep track of which components have finished
        is_breakComponents = is_break.components
        for thisComponent in is_break.components:
            thisComponent.tStart = None
            thisComponent.tStop = None
            thisComponent.tStartRefresh = None
            thisComponent.tStopRefresh = None
            if hasattr(thisComponent, 'status'):
                thisComponent.status = NOT_STARTED
        # reset timers
        t = 0
        _timeToFirstFrame = win.getFutureFlipTime(clock="now")
        frameN = -1
        
        # --- Run Routine "is_break" ---
        # if trial has changed, end Routine now
        if isinstance(experiment, data.TrialHandler2) and thisExperiment.thisN != experiment.thisTrial.thisN:
            continueRoutine = False
        is_break.forceEnded = routineForceEnded = not continueRoutine
        while continueRoutine:
            # get current time
            t = routineTimer.getTime()
            tThisFlip = win.getFutureFlipTime(clock=routineTimer)
            tThisFlipGlobal = win.getFutureFlipTime(clock=None)
            frameN = frameN + 1  # number of completed frames (so 0 is the first frame)
            # update/draw components on each frame
            
            # *take_break* updates
            
            # if take_break is starting this frame...
            if take_break.status == NOT_STARTED and tThisFlip >= 0.0-frameTolerance:
                # keep track of start time/frame for later
                take_break.frameNStart = frameN  # exact frame index
                take_break.tStart = t  # local t and not account for scr refresh
                take_break.tStartRefresh = tThisFlipGlobal  # on global time
                win.timeOnFlip(take_break, 'tStartRefresh')  # time at next scr refresh
                # add timestamp to datafile
                thisExp.timestampOnFlip(win, 'take_break.started')
                # update status
                take_break.status = STARTED
                take_break.setAutoDraw(True)
            
            # if take_break is active this frame...
            if take_break.status == STARTED:
                # update params
                pass
            
            # *finish_break* updates
            waitOnFlip = False
            
            # if finish_break is starting this frame...
            if finish_break.status == NOT_STARTED and tThisFlip >= 0.0-frameTolerance:
                # keep track of start time/frame for later
                finish_break.frameNStart = frameN  # exact frame index
                finish_break.tStart = t  # local t and not account for scr refresh
                finish_break.tStartRefresh = tThisFlipGlobal  # on global time
                win.timeOnFlip(finish_break, 'tStartRefresh')  # time at next scr refresh
                # add timestamp to datafile
                thisExp.timestampOnFlip(win, 'finish_break.started')
                # update status
                finish_break.status = STARTED
                # keyboard checking is just starting
                waitOnFlip = True
                win.callOnFlip(finish_break.clock.reset)  # t=0 on next screen flip
                win.callOnFlip(finish_break.clearEvents, eventType='keyboard')  # clear events on next screen flip
            if finish_break.status == STARTED and not waitOnFlip:
                theseKeys = finish_break.getKeys(keyList=['space'], ignoreKeys=["escape"], waitRelease=False)
                _finish_break_allKeys.extend(theseKeys)
                if len(_finish_break_allKeys):
                    finish_break.keys = _finish_break_allKeys[-1].name  # just the last key pressed
                    finish_break.rt = _finish_break_allKeys[-1].rt
                    finish_break.duration = _finish_break_allKeys[-1].duration
                    # a response ends the routine
                    continueRoutine = False
            
            # check for quit (typically the Esc key)
            if defaultKeyboard.getKeys(keyList=["escape"]):
                thisExp.status = FINISHED
            if thisExp.status == FINISHED or endExpNow:
                endExperiment(thisExp, win=win)
                return
            # pause experiment here if requested
            if thisExp.status == PAUSED:
                pauseExperiment(
                    thisExp=thisExp, 
                    win=win, 
                    timers=[routineTimer], 
                    playbackComponents=[]
                )
                # skip the frame we paused on
                continue
            
            # check if all components have finished
            if not continueRoutine:  # a component has requested a forced-end of Routine
                is_break.forceEnded = routineForceEnded = True
                break
            continueRoutine = False  # will revert to True if at least one component still running
            for thisComponent in is_break.components:
                if hasattr(thisComponent, "status") and thisComponent.status != FINISHED:
                    continueRoutine = True
                    break  # at least one component has not yet finished
            
            # refresh the screen
            if continueRoutine:  # don't flip if this routine is over or we'll get a blank screen
                win.flip()
        
        # --- Ending Routine "is_break" ---
        for thisComponent in is_break.components:
            if hasattr(thisComponent, "setAutoDraw"):
                thisComponent.setAutoDraw(False)
        # store stop times for is_break
        is_break.tStop = globalClock.getTime(format='float')
        is_break.tStopRefresh = tThisFlipGlobal
        thisExp.addData('is_break.stopped', is_break.tStop)
        # check responses
        if finish_break.keys in ['', [], None]:  # No response was made
            finish_break.keys = None
        experiment.addData('finish_break.keys',finish_break.keys)
        if finish_break.keys != None:  # we had a response
            experiment.addData('finish_break.rt', finish_break.rt)
            experiment.addData('finish_break.duration', finish_break.duration)
        # the Routine "is_break" was not non-slip safe, so reset the non-slip timer
        routineTimer.reset()
        
        # --- Prepare to start Routine "testing_delay" ---
        # create an object to store info about Routine testing_delay
        testing_delay = data.Routine(
            name='testing_delay',
            components=[delay_for_testing_temporary],
        )
        testing_delay.status = NOT_STARTED
        continueRoutine = True
        # update component parameters for each repeat
        # store start times for testing_delay
        testing_delay.tStartRefresh = win.getFutureFlipTime(clock=globalClock)
        testing_delay.tStart = globalClock.getTime(format='float')
        testing_delay.status = STARTED
        thisExp.addData('testing_delay.started', testing_delay.tStart)
        testing_delay.maxDuration = None
        # keep track of which components have finished
        testing_delayComponents = testing_delay.components
        for thisComponent in testing_delay.components:
            thisComponent.tStart = None
            thisComponent.tStop = None
            thisComponent.tStartRefresh = None
            thisComponent.tStopRefresh = None
            if hasattr(thisComponent, 'status'):
                thisComponent.status = NOT_STARTED
        # reset timers
        t = 0
        _timeToFirstFrame = win.getFutureFlipTime(clock="now")
        frameN = -1
        
        # --- Run Routine "testing_delay" ---
        # if trial has changed, end Routine now
        if isinstance(experiment, data.TrialHandler2) and thisExperiment.thisN != experiment.thisTrial.thisN:
            continueRoutine = False
        testing_delay.forceEnded = routineForceEnded = not continueRoutine
        while continueRoutine and routineTimer.getTime() < 1.0:
            # get current time
            t = routineTimer.getTime()
            tThisFlip = win.getFutureFlipTime(clock=routineTimer)
            tThisFlipGlobal = win.getFutureFlipTime(clock=None)
            frameN = frameN + 1  # number of completed frames (so 0 is the first frame)
            # update/draw components on each frame
            
            # *delay_for_testing_temporary* updates
            
            # if delay_for_testing_temporary is starting this frame...
            if delay_for_testing_temporary.status == NOT_STARTED and tThisFlip >= 0.0-frameTolerance:
                # keep track of start time/frame for later
                delay_for_testing_temporary.frameNStart = frameN  # exact frame index
                delay_for_testing_temporary.tStart = t  # local t and not account for scr refresh
                delay_for_testing_temporary.tStartRefresh = tThisFlipGlobal  # on global time
                win.timeOnFlip(delay_for_testing_temporary, 'tStartRefresh')  # time at next scr refresh
                # add timestamp to datafile
                thisExp.timestampOnFlip(win, 'delay_for_testing_temporary.started')
                # update status
                delay_for_testing_temporary.status = STARTED
                delay_for_testing_temporary.setAutoDraw(True)
            
            # if delay_for_testing_temporary is active this frame...
            if delay_for_testing_temporary.status == STARTED:
                # update params
                pass
            
            # if delay_for_testing_temporary is stopping this frame...
            if delay_for_testing_temporary.status == STARTED:
                # is it time to stop? (based on global clock, using actual start)
                if tThisFlipGlobal > delay_for_testing_temporary.tStartRefresh + 1-frameTolerance:
                    # keep track of stop time/frame for later
                    delay_for_testing_temporary.tStop = t  # not accounting for scr refresh
                    delay_for_testing_temporary.tStopRefresh = tThisFlipGlobal  # on global time
                    delay_for_testing_temporary.frameNStop = frameN  # exact frame index
                    # add timestamp to datafile
                    thisExp.timestampOnFlip(win, 'delay_for_testing_temporary.stopped')
                    # update status
                    delay_for_testing_temporary.status = FINISHED
                    delay_for_testing_temporary.setAutoDraw(False)
            
            # check for quit (typically the Esc key)
            if defaultKeyboard.getKeys(keyList=["escape"]):
                thisExp.status = FINISHED
            if thisExp.status == FINISHED or endExpNow:
                endExperiment(thisExp, win=win)
                return
            # pause experiment here if requested
            if thisExp.status == PAUSED:
                pauseExperiment(
                    thisExp=thisExp, 
                    win=win, 
                    timers=[routineTimer], 
                    playbackComponents=[]
                )
                # skip the frame we paused on
                continue
            
            # check if all components have finished
            if not continueRoutine:  # a component has requested a forced-end of Routine
                testing_delay.forceEnded = routineForceEnded = True
                break
            continueRoutine = False  # will revert to True if at least one component still running
            for thisComponent in testing_delay.components:
                if hasattr(thisComponent, "status") and thisComponent.status != FINISHED:
                    continueRoutine = True
                    break  # at least one component has not yet finished
            
            # refresh the screen
            if continueRoutine:  # don't flip if this routine is over or we'll get a blank screen
                win.flip()
        
        # --- Ending Routine "testing_delay" ---
        for thisComponent in testing_delay.components:
            if hasattr(thisComponent, "setAutoDraw"):
                thisComponent.setAutoDraw(False)
        # store stop times for testing_delay
        testing_delay.tStop = globalClock.getTime(format='float')
        testing_delay.tStopRefresh = tThisFlipGlobal
        thisExp.addData('testing_delay.stopped', testing_delay.tStop)
        # using non-slip timing so subtract the expected duration of this Routine (unless ended on request)
        if testing_delay.maxDurationReached:
            routineTimer.addTime(-testing_delay.maxDuration)
        elif testing_delay.forceEnded:
            routineTimer.reset()
        else:
            routineTimer.addTime(-1.000000)
        
        # --- Prepare to start Routine "mask" ---
        # create an object to store info about Routine mask
        mask = data.Routine(
            name='mask',
            components=[mask_2],
        )
        mask.status = NOT_STARTED
        continueRoutine = True
        # update component parameters for each repeat
        # Run 'Begin Routine' code from trigger_mask_ch224
        # Set trigger ON at screen flip
        win.callOnFlip(dp.DPxSetDoutValue, trigger_channels_dictionary[224], 0xFFFFFF)
        win.callOnFlip(dp.DPxUpdateRegCache)
        
        # Set trigger OFF after short delay on next frame
        win.callOnFlip(core.wait, 0.003)  # or use a separate code component right after with wait
        win.callOnFlip(dp.DPxSetDoutValue, RGB2Trigger(black), 0xFFFFFF)
        win.callOnFlip(dp.DPxUpdateRegCache)
        # store start times for mask
        mask.tStartRefresh = win.getFutureFlipTime(clock=globalClock)
        mask.tStart = globalClock.getTime(format='float')
        mask.status = STARTED
        thisExp.addData('mask.started', mask.tStart)
        mask.maxDuration = None
        # keep track of which components have finished
        maskComponents = mask.components
        for thisComponent in mask.components:
            thisComponent.tStart = None
            thisComponent.tStop = None
            thisComponent.tStartRefresh = None
            thisComponent.tStopRefresh = None
            if hasattr(thisComponent, 'status'):
                thisComponent.status = NOT_STARTED
        # reset timers
        t = 0
        _timeToFirstFrame = win.getFutureFlipTime(clock="now")
        frameN = -1
        
        # --- Run Routine "mask" ---
        # if trial has changed, end Routine now
        if isinstance(experiment, data.TrialHandler2) and thisExperiment.thisN != experiment.thisTrial.thisN:
            continueRoutine = False
        mask.forceEnded = routineForceEnded = not continueRoutine
        while continueRoutine and routineTimer.getTime() < 0.5:
            # get current time
            t = routineTimer.getTime()
            tThisFlip = win.getFutureFlipTime(clock=routineTimer)
            tThisFlipGlobal = win.getFutureFlipTime(clock=None)
            frameN = frameN + 1  # number of completed frames (so 0 is the first frame)
            # update/draw components on each frame
            
            # *mask_2* updates
            
            # if mask_2 is starting this frame...
            if mask_2.status == NOT_STARTED and frameN >= 0.0:
                # keep track of start time/frame for later
                mask_2.frameNStart = frameN  # exact frame index
                mask_2.tStart = t  # local t and not account for scr refresh
                mask_2.tStartRefresh = tThisFlipGlobal  # on global time
                win.timeOnFlip(mask_2, 'tStartRefresh')  # time at next scr refresh
                # add timestamp to datafile
                thisExp.timestampOnFlip(win, 'mask_2.started')
                # update status
                mask_2.status = STARTED
                mask_2.setAutoDraw(True)
            
            # if mask_2 is active this frame...
            if mask_2.status == STARTED:
                # update params
                pass
            
            # if mask_2 is stopping this frame...
            if mask_2.status == STARTED:
                if frameN >= 60:
                    # keep track of stop time/frame for later
                    mask_2.tStop = t  # not accounting for scr refresh
                    mask_2.tStopRefresh = tThisFlipGlobal  # on global time
                    mask_2.frameNStop = frameN  # exact frame index
                    # add timestamp to datafile
                    thisExp.timestampOnFlip(win, 'mask_2.stopped')
                    # update status
                    mask_2.status = FINISHED
                    mask_2.setAutoDraw(False)
            
            # check for quit (typically the Esc key)
            if defaultKeyboard.getKeys(keyList=["escape"]):
                thisExp.status = FINISHED
            if thisExp.status == FINISHED or endExpNow:
                endExperiment(thisExp, win=win)
                return
            # pause experiment here if requested
            if thisExp.status == PAUSED:
                pauseExperiment(
                    thisExp=thisExp, 
                    win=win, 
                    timers=[routineTimer], 
                    playbackComponents=[]
                )
                # skip the frame we paused on
                continue
            
            # check if all components have finished
            if not continueRoutine:  # a component has requested a forced-end of Routine
                mask.forceEnded = routineForceEnded = True
                break
            continueRoutine = False  # will revert to True if at least one component still running
            for thisComponent in mask.components:
                if hasattr(thisComponent, "status") and thisComponent.status != FINISHED:
                    continueRoutine = True
                    break  # at least one component has not yet finished
            
            # refresh the screen
            if continueRoutine:  # don't flip if this routine is over or we'll get a blank screen
                win.flip()
        
        # --- Ending Routine "mask" ---
        for thisComponent in mask.components:
            if hasattr(thisComponent, "setAutoDraw"):
                thisComponent.setAutoDraw(False)
        # store stop times for mask
        mask.tStop = globalClock.getTime(format='float')
        mask.tStopRefresh = tThisFlipGlobal
        thisExp.addData('mask.stopped', mask.tStop)
        # using non-slip timing so subtract the expected duration of this Routine (unless ended on request)
        if mask.maxDurationReached:
            routineTimer.addTime(-mask.maxDuration)
        elif mask.forceEnded:
            routineTimer.reset()
        else:
            routineTimer.addTime(-0.500000)
        
        # --- Prepare to start Routine "prime" ---
        # create an object to store info about Routine prime
        prime = data.Routine(
            name='prime',
            components=[prime_text],
        )
        prime.status = NOT_STARTED
        continueRoutine = True
        # update component parameters for each repeat
        # Run 'Begin Routine' code from trigger_prime_ch_triggerCode
        # Code should be red from the CSV file
        
        win.callOnFlip(dp.DPxSetDoutValue, trigger_channels_dictionary[triggerCode], 0xFFFFFF)
        win.callOnFlip(dp.DPxUpdateRegCache)
        
        win.callOnFlip(core.wait, 0.003)  # or use a separate code component right after with wait
        
        win.callOnFlip(dp.DPxSetDoutValue, RGB2Trigger(black), 0xFFFFFF)
        win.callOnFlip(dp.DPxUpdateRegCache)
        
        prime_text.setText(PRIME)
        # store start times for prime
        prime.tStartRefresh = win.getFutureFlipTime(clock=globalClock)
        prime.tStart = globalClock.getTime(format='float')
        prime.status = STARTED
        thisExp.addData('prime.started', prime.tStart)
        prime.maxDuration = None
        # keep track of which components have finished
        primeComponents = prime.components
        for thisComponent in prime.components:
            thisComponent.tStart = None
            thisComponent.tStop = None
            thisComponent.tStartRefresh = None
            thisComponent.tStopRefresh = None
            if hasattr(thisComponent, 'status'):
                thisComponent.status = NOT_STARTED
        # reset timers
        t = 0
        _timeToFirstFrame = win.getFutureFlipTime(clock="now")
        frameN = -1
        
        # --- Run Routine "prime" ---
        # if trial has changed, end Routine now
        if isinstance(experiment, data.TrialHandler2) and thisExperiment.thisN != experiment.thisTrial.thisN:
            continueRoutine = False
        prime.forceEnded = routineForceEnded = not continueRoutine
        while continueRoutine and routineTimer.getTime() < 0.05:
            # get current time
            t = routineTimer.getTime()
            tThisFlip = win.getFutureFlipTime(clock=routineTimer)
            tThisFlipGlobal = win.getFutureFlipTime(clock=None)
            frameN = frameN + 1  # number of completed frames (so 0 is the first frame)
            # update/draw components on each frame
            
            # *prime_text* updates
            
            # if prime_text is starting this frame...
            if prime_text.status == NOT_STARTED and frameN >= 0:
                # keep track of start time/frame for later
                prime_text.frameNStart = frameN  # exact frame index
                prime_text.tStart = t  # local t and not account for scr refresh
                prime_text.tStartRefresh = tThisFlipGlobal  # on global time
                win.timeOnFlip(prime_text, 'tStartRefresh')  # time at next scr refresh
                # add timestamp to datafile
                thisExp.timestampOnFlip(win, 'prime_text.started')
                # update status
                prime_text.status = STARTED
                prime_text.setAutoDraw(True)
            
            # if prime_text is active this frame...
            if prime_text.status == STARTED:
                # update params
                pass
            
            # if prime_text is stopping this frame...
            if prime_text.status == STARTED:
                if frameN >= 6:
                    # keep track of stop time/frame for later
                    prime_text.tStop = t  # not accounting for scr refresh
                    prime_text.tStopRefresh = tThisFlipGlobal  # on global time
                    prime_text.frameNStop = frameN  # exact frame index
                    # add timestamp to datafile
                    thisExp.timestampOnFlip(win, 'prime_text.stopped')
                    # update status
                    prime_text.status = FINISHED
                    prime_text.setAutoDraw(False)
            
            # check for quit (typically the Esc key)
            if defaultKeyboard.getKeys(keyList=["escape"]):
                thisExp.status = FINISHED
            if thisExp.status == FINISHED or endExpNow:
                endExperiment(thisExp, win=win)
                return
            # pause experiment here if requested
            if thisExp.status == PAUSED:
                pauseExperiment(
                    thisExp=thisExp, 
                    win=win, 
                    timers=[routineTimer], 
                    playbackComponents=[]
                )
                # skip the frame we paused on
                continue
            
            # check if all components have finished
            if not continueRoutine:  # a component has requested a forced-end of Routine
                prime.forceEnded = routineForceEnded = True
                break
            continueRoutine = False  # will revert to True if at least one component still running
            for thisComponent in prime.components:
                if hasattr(thisComponent, "status") and thisComponent.status != FINISHED:
                    continueRoutine = True
                    break  # at least one component has not yet finished
            
            # refresh the screen
            if continueRoutine:  # don't flip if this routine is over or we'll get a blank screen
                win.flip()
        
        # --- Ending Routine "prime" ---
        for thisComponent in prime.components:
            if hasattr(thisComponent, "setAutoDraw"):
                thisComponent.setAutoDraw(False)
        # store stop times for prime
        prime.tStop = globalClock.getTime(format='float')
        prime.tStopRefresh = tThisFlipGlobal
        thisExp.addData('prime.stopped', prime.tStop)
        # using non-slip timing so subtract the expected duration of this Routine (unless ended on request)
        if prime.maxDurationReached:
            routineTimer.addTime(-prime.maxDuration)
        elif prime.forceEnded:
            routineTimer.reset()
        else:
            routineTimer.addTime(-0.050000)
        
        # --- Prepare to start Routine "target_2" ---
        # create an object to store info about Routine target_2
        target_2 = data.Routine(
            name='target_2',
            components=[target],
        )
        target_2.status = NOT_STARTED
        continueRoutine = True
        # update component parameters for each repeat
        # Run 'Begin Routine' code from trigger_target_ch231
        # Code prior to target is set to 231
        
        response_clock = core.Clock()  # start a fresh clock
        currentTime = response_clock.getTime()
        print('Begin response clock', currentTime)
        win.callOnFlip(dp.DPxSetDoutValue, trigger_channels_dictionary[231], 0xFFFFFF)
        win.callOnFlip(dp.DPxUpdateRegCache)
        win.callOnFlip(core.wait, 0.003)
        win.callOnFlip(dp.DPxSetDoutValue, RGB2Trigger(black), 0xFFFFFF)
        win.callOnFlip(dp.DPxUpdateRegCache)
        target.setText(TARGET)
        # store start times for target_2
        target_2.tStartRefresh = win.getFutureFlipTime(clock=globalClock)
        target_2.tStart = globalClock.getTime(format='float')
        target_2.status = STARTED
        thisExp.addData('target_2.started', target_2.tStart)
        target_2.maxDuration = None
        # keep track of which components have finished
        target_2Components = target_2.components
        for thisComponent in target_2.components:
            thisComponent.tStart = None
            thisComponent.tStop = None
            thisComponent.tStartRefresh = None
            thisComponent.tStopRefresh = None
            if hasattr(thisComponent, 'status'):
                thisComponent.status = NOT_STARTED
        # reset timers
        t = 0
        _timeToFirstFrame = win.getFutureFlipTime(clock="now")
        frameN = -1
        
        # --- Run Routine "target_2" ---
        # if trial has changed, end Routine now
        if isinstance(experiment, data.TrialHandler2) and thisExperiment.thisN != experiment.thisTrial.thisN:
            continueRoutine = False
        target_2.forceEnded = routineForceEnded = not continueRoutine
        while continueRoutine and routineTimer.getTime() < 0.3:
            # get current time
            t = routineTimer.getTime()
            tThisFlip = win.getFutureFlipTime(clock=routineTimer)
            tThisFlipGlobal = win.getFutureFlipTime(clock=None)
            frameN = frameN + 1  # number of completed frames (so 0 is the first frame)
            # update/draw components on each frame
            
            # *target* updates
            
            # if target is starting this frame...
            if target.status == NOT_STARTED and frameN >= 0:
                # keep track of start time/frame for later
                target.frameNStart = frameN  # exact frame index
                target.tStart = t  # local t and not account for scr refresh
                target.tStartRefresh = tThisFlipGlobal  # on global time
                win.timeOnFlip(target, 'tStartRefresh')  # time at next scr refresh
                # add timestamp to datafile
                thisExp.timestampOnFlip(win, 'target.started')
                # update status
                target.status = STARTED
                target.setAutoDraw(True)
            
            # if target is active this frame...
            if target.status == STARTED:
                # update params
                pass
            
            # if target is stopping this frame...
            if target.status == STARTED:
                if frameN >= (target.frameNStart + 36):
                    # keep track of stop time/frame for later
                    target.tStop = t  # not accounting for scr refresh
                    target.tStopRefresh = tThisFlipGlobal  # on global time
                    target.frameNStop = frameN  # exact frame index
                    # add timestamp to datafile
                    thisExp.timestampOnFlip(win, 'target.stopped')
                    # update status
                    target.status = FINISHED
                    target.setAutoDraw(False)
            
            # check for quit (typically the Esc key)
            if defaultKeyboard.getKeys(keyList=["escape"]):
                thisExp.status = FINISHED
            if thisExp.status == FINISHED or endExpNow:
                endExperiment(thisExp, win=win)
                return
            # pause experiment here if requested
            if thisExp.status == PAUSED:
                pauseExperiment(
                    thisExp=thisExp, 
                    win=win, 
                    timers=[routineTimer], 
                    playbackComponents=[]
                )
                # skip the frame we paused on
                continue
            
            # check if all components have finished
            if not continueRoutine:  # a component has requested a forced-end of Routine
                target_2.forceEnded = routineForceEnded = True
                break
            continueRoutine = False  # will revert to True if at least one component still running
            for thisComponent in target_2.components:
                if hasattr(thisComponent, "status") and thisComponent.status != FINISHED:
                    continueRoutine = True
                    break  # at least one component has not yet finished
            
            # refresh the screen
            if continueRoutine:  # don't flip if this routine is over or we'll get a blank screen
                win.flip()
        
        # --- Ending Routine "target_2" ---
        for thisComponent in target_2.components:
            if hasattr(thisComponent, "setAutoDraw"):
                thisComponent.setAutoDraw(False)
        # store stop times for target_2
        target_2.tStop = globalClock.getTime(format='float')
        target_2.tStopRefresh = tThisFlipGlobal
        thisExp.addData('target_2.stopped', target_2.tStop)
        # Run 'End Routine' code from response_pixx_2
        
        
        if USE_VPIXX:
            
            if TRIGGER_TEST_NO_RESPONSE_BOX:
                core.wait(SIMULATED_RESPONSE_TIME)
                response = 7
            else:
                response = getbutton_timed([1,3], RESPONSE_BOX_WAIT_TIME) #Check the description of getButton, 1 and 3 are the red and green buttons of the RIGHT BOX
            
            
            if response!=None:
                
                win.callOnFlip(dp.DPxSetDoutValue, trigger_channels_dictionary[231], 0xFFFFFF)
                win.callOnFlip(dp.DPxUpdateRegCache)
                win.callOnFlip(core.wait, 0.003)
                win.callOnFlip(dp.DPxSetDoutValue, RGB2Trigger(black), 0xFFFFFF)
                win.callOnFlip(dp.DPxUpdateRegCache)
            
            thisExp.addData('response', response)
            # get the proper clock to get the relative time
            #
            #responseTime = trialClock.getTime()
            #thisExp.addData('reponse_time_relative_target', responseTime)
            #currentTime = response_clock.getTime()
            #print('Response Time at end of target routine', currentTime)
        # using non-slip timing so subtract the expected duration of this Routine (unless ended on request)
        if target_2.maxDurationReached:
            routineTimer.addTime(-target_2.maxDuration)
        elif target_2.forceEnded:
            routineTimer.reset()
        else:
            routineTimer.addTime(-0.300000)
        thisExp.nextEntry()
        
    # completed 1.0 repeats of 'experiment'
    
    if thisSession is not None:
        # if running in a Session with a Liaison client, send data up to now
        thisSession.sendExperimentData()
    # get names of stimulus parameters
    if experiment.trialList in ([], [None], None):
        params = []
    else:
        params = experiment.trialList[0].keys()
    # save data for this loop
    experiment.saveAsExcel(filename + '.xlsx', sheetName='experiment',
        stimOut=params,
        dataOut=['n','all_mean','all_std', 'all_raw'])
    experiment.saveAsText(filename + 'experiment.csv', delim=',',
        stimOut=params,
        dataOut=['n','all_mean','all_std', 'all_raw'])
    
    # --- Prepare to start Routine "EndExp" ---
    # create an object to store info about Routine EndExp
    EndExp = data.Routine(
        name='EndExp',
        components=[end_exp, end_experiment],
    )
    EndExp.status = NOT_STARTED
    continueRoutine = True
    # update component parameters for each repeat
    # create starting attributes for end_experiment
    end_experiment.keys = []
    end_experiment.rt = []
    _end_experiment_allKeys = []
    # store start times for EndExp
    EndExp.tStartRefresh = win.getFutureFlipTime(clock=globalClock)
    EndExp.tStart = globalClock.getTime(format='float')
    EndExp.status = STARTED
    thisExp.addData('EndExp.started', EndExp.tStart)
    EndExp.maxDuration = None
    # keep track of which components have finished
    EndExpComponents = EndExp.components
    for thisComponent in EndExp.components:
        thisComponent.tStart = None
        thisComponent.tStop = None
        thisComponent.tStartRefresh = None
        thisComponent.tStopRefresh = None
        if hasattr(thisComponent, 'status'):
            thisComponent.status = NOT_STARTED
    # reset timers
    t = 0
    _timeToFirstFrame = win.getFutureFlipTime(clock="now")
    frameN = -1
    
    # --- Run Routine "EndExp" ---
    EndExp.forceEnded = routineForceEnded = not continueRoutine
    while continueRoutine:
        # get current time
        t = routineTimer.getTime()
        tThisFlip = win.getFutureFlipTime(clock=routineTimer)
        tThisFlipGlobal = win.getFutureFlipTime(clock=None)
        frameN = frameN + 1  # number of completed frames (so 0 is the first frame)
        # update/draw components on each frame
        
        # *end_exp* updates
        
        # if end_exp is starting this frame...
        if end_exp.status == NOT_STARTED and tThisFlip >= 0.0-frameTolerance:
            # keep track of start time/frame for later
            end_exp.frameNStart = frameN  # exact frame index
            end_exp.tStart = t  # local t and not account for scr refresh
            end_exp.tStartRefresh = tThisFlipGlobal  # on global time
            win.timeOnFlip(end_exp, 'tStartRefresh')  # time at next scr refresh
            # add timestamp to datafile
            thisExp.timestampOnFlip(win, 'end_exp.started')
            # update status
            end_exp.status = STARTED
            end_exp.setAutoDraw(True)
        
        # if end_exp is active this frame...
        if end_exp.status == STARTED:
            # update params
            pass
        
        # *end_experiment* updates
        waitOnFlip = False
        
        # if end_experiment is starting this frame...
        if end_experiment.status == NOT_STARTED and tThisFlip >= 0.0-frameTolerance:
            # keep track of start time/frame for later
            end_experiment.frameNStart = frameN  # exact frame index
            end_experiment.tStart = t  # local t and not account for scr refresh
            end_experiment.tStartRefresh = tThisFlipGlobal  # on global time
            win.timeOnFlip(end_experiment, 'tStartRefresh')  # time at next scr refresh
            # add timestamp to datafile
            thisExp.timestampOnFlip(win, 'end_experiment.started')
            # update status
            end_experiment.status = STARTED
            # keyboard checking is just starting
            waitOnFlip = True
            win.callOnFlip(end_experiment.clock.reset)  # t=0 on next screen flip
            win.callOnFlip(end_experiment.clearEvents, eventType='keyboard')  # clear events on next screen flip
        if end_experiment.status == STARTED and not waitOnFlip:
            theseKeys = end_experiment.getKeys(keyList=['space'], ignoreKeys=["escape"], waitRelease=False)
            _end_experiment_allKeys.extend(theseKeys)
            if len(_end_experiment_allKeys):
                end_experiment.keys = _end_experiment_allKeys[-1].name  # just the last key pressed
                end_experiment.rt = _end_experiment_allKeys[-1].rt
                end_experiment.duration = _end_experiment_allKeys[-1].duration
                # a response ends the routine
                continueRoutine = False
        
        # check for quit (typically the Esc key)
        if defaultKeyboard.getKeys(keyList=["escape"]):
            thisExp.status = FINISHED
        if thisExp.status == FINISHED or endExpNow:
            endExperiment(thisExp, win=win)
            return
        # pause experiment here if requested
        if thisExp.status == PAUSED:
            pauseExperiment(
                thisExp=thisExp, 
                win=win, 
                timers=[routineTimer], 
                playbackComponents=[]
            )
            # skip the frame we paused on
            continue
        
        # check if all components have finished
        if not continueRoutine:  # a component has requested a forced-end of Routine
            EndExp.forceEnded = routineForceEnded = True
            break
        continueRoutine = False  # will revert to True if at least one component still running
        for thisComponent in EndExp.components:
            if hasattr(thisComponent, "status") and thisComponent.status != FINISHED:
                continueRoutine = True
                break  # at least one component has not yet finished
        
        # refresh the screen
        if continueRoutine:  # don't flip if this routine is over or we'll get a blank screen
            win.flip()
    
    # --- Ending Routine "EndExp" ---
    for thisComponent in EndExp.components:
        if hasattr(thisComponent, "setAutoDraw"):
            thisComponent.setAutoDraw(False)
    # store stop times for EndExp
    EndExp.tStop = globalClock.getTime(format='float')
    EndExp.tStopRefresh = tThisFlipGlobal
    thisExp.addData('EndExp.stopped', EndExp.tStop)
    # check responses
    if end_experiment.keys in ['', [], None]:  # No response was made
        end_experiment.keys = None
    thisExp.addData('end_experiment.keys',end_experiment.keys)
    if end_experiment.keys != None:  # we had a response
        thisExp.addData('end_experiment.rt', end_experiment.rt)
        thisExp.addData('end_experiment.duration', end_experiment.duration)
    thisExp.nextEntry()
    # the Routine "EndExp" was not non-slip safe, so reset the non-slip timer
    routineTimer.reset()
    # Run 'End Experiment' code from close_vpixx
    if USE_VPIXX:
    
        #Code block best positioned "After Experiment"
        #Assumes library has been imported and device is connected
        dp.DPxStopAllScheds()
        dp.DPxWriteRegCache()
        dp.DPxClose()
    
    # mark experiment as finished
    endExperiment(thisExp, win=win)


def saveData(thisExp):
    """
    Save data from this experiment
    
    Parameters
    ==========
    thisExp : psychopy.data.ExperimentHandler
        Handler object for this experiment, contains the data to save and information about 
        where to save it to.
    """
    filename = thisExp.dataFileName
    # these shouldn't be strictly necessary (should auto-save)
    thisExp.saveAsWideText(filename + '.csv', delim='auto')
    thisExp.saveAsPickle(filename)


def endExperiment(thisExp, win=None):
    """
    End this experiment, performing final shut down operations.
    
    This function does NOT close the window or end the Python process - use `quit` for this.
    
    Parameters
    ==========
    thisExp : psychopy.data.ExperimentHandler
        Handler object for this experiment, contains the data to save and information about 
        where to save it to.
    win : psychopy.visual.Window
        Window for this experiment.
    """
    if win is not None:
        # remove autodraw from all current components
        win.clearAutoDraw()
        # Flip one final time so any remaining win.callOnFlip() 
        # and win.timeOnFlip() tasks get executed
        win.flip()
    # return console logger level to WARNING
    logging.console.setLevel(logging.WARNING)
    # mark experiment handler as finished
    thisExp.status = FINISHED
    logging.flush()


def quit(thisExp, win=None, thisSession=None):
    """
    Fully quit, closing the window and ending the Python process.
    
    Parameters
    ==========
    win : psychopy.visual.Window
        Window to close.
    thisSession : psychopy.session.Session or None
        Handle of the Session object this experiment is being run from, if any.
    """
    thisExp.abort()  # or data files will save again on exit
    # make sure everything is closed down
    if win is not None:
        # Flip one final time so any remaining win.callOnFlip() 
        # and win.timeOnFlip() tasks get executed before quitting
        win.flip()
        win.close()
    logging.flush()
    if thisSession is not None:
        thisSession.stop()
    # terminate Python process
    core.quit()


# if running this experiment as a script...
if __name__ == '__main__':
    # call all functions in order
    expInfo = showExpInfoDlg(expInfo=expInfo)
    thisExp = setupData(expInfo=expInfo)
    logFile = setupLogging(filename=thisExp.dataFileName)
    win = setupWindow(expInfo=expInfo)
    setupDevices(expInfo=expInfo, thisExp=thisExp, win=win)
    run(
        expInfo=expInfo, 
        thisExp=thisExp, 
        win=win,
        globalClock='float'
    )
    saveData(thisExp=thisExp)
    quit(thisExp=thisExp, win=win)
