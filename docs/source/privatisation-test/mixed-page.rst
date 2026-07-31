==============================
Privatisation Test: Mixed Page
==============================

This page is part of **both** the public and the internal documentation.

This paragraph is public: everyone can read it on the public site and on the
internal site.

.. only:: internal

   .. warning::

      NEURO-INTERNAL-CANARY

      This block is rendered **only** in the internal build. If you can read
      this on the public site, the public/internal split is broken: stop and
      investigate before adding any sensitive content anywhere.

This paragraph is public again. An internal block can therefore sit in the
middle of an otherwise public page, which is exactly how partially private
pages are written: wrap only the sensitive part in ``.. only:: internal``.
