# psychopy-eyelink Version 2.2.1.1.0, July 14, 2026

SR Research plugin package for supporting various EyeLink eye tracker devices from [SR Research Ltd.](https://www.sr-research.com/) in Psychopy.

Please visit the [SR Research Support Forums](https://www.sr-research.com/support) for more information, educational material and Q&A.

Getting Started with PsychoPy Information, including setup and usage information, is available at https://www.sr-research.com/support/thread-7525.html

psychopy-eyelink includes examples that illustrate how to add EyeLink integration to both Coder-based and Builder-based experiments

These examples are grouped into three sets, found in the following subfolders:  
1) Coder -- Shows how to use EyeLink code directly in Coder-built experiments.
2) Builder_CodeComponent -- Shows how to use EyeLink code in Code components in PsychoPy’s Builder (this is a legacy set that was developed before plugins were a feature of PsychoPy).
3) Builder_EyeLinkPlugin -- Shows how to use the EyeLink Plugin’s components to add EyeLink integration to Builder experiments, which simplifies things compared to the code-based methods.  
This manual will focus on the techniques illustrated by the third, plugin-based set of examples.

A description of the examples that are included in each of these sets is below.
Picture -- A simple example, which shows how to initialize a connection with the Host PC, control eye tracker recording, populate the Host PC backdrop, and mark critical experimental information in the EDF, including stimulus event marking and sending Data Viewer drawing, interest area, and variable logging.
Pursuit -- Shows how to record the target position in a smooth pursuit task. This script also shows how to record dynamic interest area and target position information to the EDF data file so Data Viewer can recreate the interest area and playback the target movement.
Saccade -- Shows how to retrieve eye events (saccades) during testing. A visual target appears on the left side, or right side of the screen and the participant is required to quickly shift gaze to look at the target (pro-saccade) or a mirror location on the opposite side of the central fixation (anti-saccade).
FixWindow -- Shows how to implement a gaze-based trigger. First a fixation cross is shown at the center of the screen. The trial moves on only when gaze has been directed to the fixation cross.
GCWindow -- Shows how to manipulate visual stimuli based on real-time gaze data. A mask is shown at the current gaze position in the "mask" condition; in the "window" condition, the image is masked, and a window at the current gaze position will reveal the image hidden behind the mask.
MRIdemo -- Shows how to do continuous eye tracker recording through a block of trials (e.g., in an MRI setup), and how to synchronize the presentation of trials with a sync signal from the MRI. With a long recording, we start and stop recording at the beginning and end of a testing session (run), rather than at the beginning and end of each experimental trial. The MarkEvents component is set to send trial onset/offset markers so that the long recording can be broken down into separate trials during analysis.
Video -- A simple video demo. In each trial eye movements are recorded while a video stimulus is presented on the screen.  Integration messages from the MarkEvents component allow the video to play back in Data Viewer

PsychoPy communication with the EyeLink system is handled via Pylink.  Documentation for Pylink is included with the EyeLink Developers Kit, which is available at https://www.sr-research.com/support/thread-13.html
