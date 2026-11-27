.. gallery-section: psychopy

Experiments example 3 (PsychoPy): Triggering all channels on KIT
----------------------------------------------------------------

The following PsychoPy scripts trigger each event channel of the KIT system, from 224 to 231, one by one:

- :github-file:`experiments/psychopy/general/trigger_test_psychopy_digital_out.py`
- :github-file:`experiments/psychopy/general/trigger_test_psychopy_pixel_mode.py`

.. note::

   For the moment, full-screen mode in PsychoPy does not work on Windows.
   The second script, which needs to change the color of the top left pixel of the screen, therefore does not work.

.. literalinclude:: /../../experiments/psychopy/general/trigger_test_psychopy_digital_out.py
  :language: python


.. literalinclude:: /../../experiments/psychopy/general/trigger_test_psychopy_pixel_mode.py
  :language: python
