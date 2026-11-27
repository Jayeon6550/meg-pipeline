---------
Processes
---------


MEG Project Proposal
^^^^^^^^^^^^^^^^^^^^


Every new project must be proposed through the MEG project proposal form (the link is in the internal version of this page).

.. only:: internal

   Proposal form: `MEG project proposal form <https://docs.google.com/forms/d/e/1FAIpQLSeZb8tCBbH5FVo9E0uZn7FMjXzXNtYjC6s5Ln1gh_sofFSEBQ/viewform?usp=sharing>`_.

Add as many known details as possible regarding:

- the topic of your project
- the research question you are addressing
- additional systems that you will need to run your experiment successfully

.. .. mermaid::

..     graph TD;
..         A[🎓 <b>User arrives<br/>at MEG lab</b>] -->|🚀 Start| B[🧪 <b>Design<br/>Experiment</b>];
..         B -->|📢 Present| C[📝 <b>Present<br/>Research</b>];

..         %% Contribution Guide
..         C --> X[📖 <b><a href='https://neurowaves.science/1-lab-overview/6-neurowaves-contribution.html'>
..         Contribution Guide</a></b>];

..         X -->|📂 Submit| D[💻 <b>Submit Draft Code<br/>via Pull Request</b>];
..         D -->|🔍 Review| E[✅ <b>Code<br/>Reviewed</b>];
..         E -->|🤔 Decision| F{⚖️ <b>Does Code<br/>Work?</b>};

..         F --❌ No --> G[🔄 <b>Iterate & Revise<br/>Code</b>];
..         G -->|📂 Resubmit| D;

..         F --✅ Yes --> H[🔬 <b>Keep Testing<br/>Code</b>];
..         H -->|🏆 Success| I[🎉 <b>Experiment<br/>Finalized</b>];

..         %% Clickable Node for GitHub PR
..         click D "https://github.com/BioMedicalImaging-Core-NYUAD/neurowaves-lab-documentation/pulls" "Visit GitHub Repository"

..         %% Style Definitions
..         classDef success fill:#4CAF50,stroke:#2E7D32,color:#fff;
..         classDef decision fill:#FFEB3B,stroke:#FBC02D,color:#000;
..         classDef process fill:#2196F3,stroke:#1976D2,color:#fff;
..         classDef warning fill:#FF5722,stroke:#E64A19,color:#fff;

..         class A,B,C,D,E,H,X process;
..         class F decision;
..         class G warning;
..         class I success;





.. TODO: add an "Identifying your usage" section here once the usage form is available.

Booking a session for testing/debugging your stimulus code
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^


**If you do NOT need MEG Scientist assistance:**

- You can book the lab anytime (24/7)
- Go to the `MEG Booking Portal <https://corelabs.abudhabi.nyu.edu/dashboard.php>`_
- Select **MEG System - KIT**

**If you DO need MEG Scientist assistance:**

- Sessions are restricted to **9:00 AM - 5:00 PM**
- Check the MEG Scientist's availability on his `calendar <https://calendar.google.com/calendar/u/0/r?cid=aHozNzUyQG55dS5lZHU>`_ or `email him <mailto:hadi.zaatiti@nyu.edu>`_
- Once availability is confirmed, book your lab slot via the `MEG Booking Portal <https://corelabs.abudhabi.nyu.edu/dashboard.php>`_
- Select **MEG System - KIT**

Alternatively, you can book via `Corelabs Reservations <https://corelabs.abudhabi.nyu.edu/>`_.


Booking an MEG data acquisition session
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^


.. warning::

   When scheduling your experiment, avoid the rush hours (around 8:30 am and 5:30 pm) and Friday prayer time,
   because movement outside the lab introduces more noise into the data.
   Do not book on Monday mornings: the helium refill is scheduled then (8:00 am to 10:30 am)
   and no data can be acquired during that period.
   Send your ``netID`` to the MEG scientists at ``nyuad.meg@nyu.edu`` to get access to the lab booking calendar.


Subscribing to the Google MEG Lab Calendar mirroring CTPSS Calendar
-------------------------------------------------------------------

To see the lab's availability directly in your Google Calendar:

1. Open `Google Calendar <https://calendar.google.com/>`_.
2. On the left side, next to **Other calendars**, click the **+** (plus) icon and select **Subscribe to calendar**.
3. In the **Add calendar** box, click below:

   `Click here to add [MEG LAB] Corelabs CTPSS Data Acquisition Bookings to your Google Calendar <https://calendar.google.com/calendar/u/0?cid=Y19kMWI5NjY3OGNlNDIzYmZjODEyMjU4NzYyZDNjODVhOTJmZTk5MDdiM2ViODk4Y2RlYjQwMjg3OTI3NjI5MjRiQGdyb3VwLmNhbGVuZGFyLmdvb2dsZS5jb20>`_


4. The calendar now appears in your list under **Other calendars**.

.. note::

   This calendar only mirrors the official CTPSS calendar; it cannot be used to book the lab.
   Use it only to schedule your participants, as detailed below.


Scheduling Participants with Appointment Schedules on Google Calendar
---------------------------------------------------------------------

When recruiting participants, you can provide them with a link to book their own slots based on your availability **and** the lab's availability.

**1. Create an Appointment Schedule:**
    - In Google Calendar, click the **Create** button and select **Appointment schedule**.
    - Set your preferred hours and duration for the MEG sessions.

**2. Check Multiple Calendars for Availability:**
    - In the appointment schedule configuration, look for the **Calendars checked for availability** section.
    - Ensure **your primary calendar** is selected so slots aren't offered when you are busy.
    - Click **Calendars** and select the **[MEG LAB] Corelabs CTPSS Data Acquisition Bookings** (subscribed to in the previous step). This ensures participants can only book when the lab is also free.

**3. Share the Booking Link:**
    - Once the schedule is created, click **Share** to get a booking link.
    - Send this link to your participants. They will see the available slots that work for both you and the lab.

.. important::

    **After a participant books a slot via the link:**
    You must still ensure the lab is officially reserved in the Corelabs system.

    Scan the QR code below to book the lab, and log in with Google using your ``@nyu.edu`` account:

    .. image:: ../graphic/meg-calendar-qr.png
        :alt: MEG Calendar QR code
        :align: center

    or simply go to `https://corelabs.abudhabi.nyu.edu/ <https://corelabs.abudhabi.nyu.edu/>`_.

    If you do not have access to the booking system, please email ``nyuad.meg@nyu.edu`` to be added.

    Under **Reservations > Schedule**, pick **Brain Imaging** from the upper drop-down menu, then book **MagnetoEncephaloGraphy MEG-KIT**.

    If you need the MEG scientist (Hadi Zaatiti) to be present during the booking (e.g., for training):

    - Ensure the slot is available on his calendar (``hz3752@nyu.edu``).
    - Send a meeting invite to ``hz3752@nyu.edu`` with the subject ``MEG Training (or Debug or other) of [name and netID of trainee]``.
    - Confirm the lab booking via Corelabs.

