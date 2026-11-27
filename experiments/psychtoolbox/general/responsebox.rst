.. gallery-section: general

Experiments example 5: Response buttons experiment
--------------------------------------------------

The MEG Lab has two response boxes, which allow the participant to provide input during an experiment.

On the right box, the colors of the buttons from left to right are:

- white
- red
- yellow
- green
- blue

On the left box, the order is the same, but from right to left.

The scripts can be found under :github-file:`experiments/psychtoolbox/general/`;
the main function is :github-file:`experiments/psychtoolbox/general/getButtonColor.m`.

.. warning::

   Both response boxes (left and right) need to be connected for the function to work correctly.

To test the response boxes, you can run the following script:

.. literalinclude:: /../../experiments/psychtoolbox/general/test_getButtonColor.m
  :language: matlab

The ``getButtonColor()`` function:

- takes as input a struct selecting the buttons to listen to
- returns the response box that was pressed and the color of the pressed button
- works either in blocking mode (it waits until a press is obtained) or in non-blocking mode (it listens for a button press for a single frame)
