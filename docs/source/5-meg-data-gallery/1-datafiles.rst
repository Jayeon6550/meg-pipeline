--------
Datasets
--------

.. raw:: html
    :file: ../graphic/data_preparation.html



The head surface scan generates:

- a ``.txt`` file with the laser-scanned head points
- a ``.txt`` file with the sequence of fiducial points, recorded in the order described in the :doc:`Operational Protocol </2-meg-kit-system/5-operational-protocol>`
- a ``.fsn`` file with the complete laser scan project (the two files above are generated from this one)

The MEG acquisition generates, through the ``MEG160`` software provided by Yokogawa:

- a ``.con`` file with the raw data
- a ``.con`` file edited after applying the noise reduction algorithms
- ``.mrk`` files: an experiment produces at least 2 ``.mrk`` files, which contain the marker data

All data generated from the KIT or OPM systems is saved on NYU Box (invitation only; contact nyuad.meg@nyu.edu for access).

.. only:: internal

   Data access: `NYU Box data folder <https://nyu.box.com/s/wefkhu5yn7tzzhw2gcr45zvnsqqnbyuf>`_

   .. note::

      The link is invitation-based only and is not publicly available.
