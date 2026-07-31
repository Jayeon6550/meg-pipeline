======================================
Privatisation Test: Internal Only Page
======================================

NEURO-INTERNAL-CANARY

This entire page exists **only** in the internal build. The public build
excludes it through ``exclude_patterns`` in ``conf.py`` because its file name
contains ``internal-only``. A folder named ``internal`` anywhere under
``docs/source`` is excluded from the public build in the same way.

Use pages like this one for content that is entirely private, for example
door codes, passwords, vendor contacts or unpublished procedures.

.. note::

   The toctree entry pointing to this page in ``index.rst`` is wrapped in
   ``.. only:: internal``. Every fully internal page needs both: an excluded
   file (naming convention) and a gated toctree entry.
