CTP Shutdown SOP - KIT-MEG and QD Helium Recovery System
========================================================

`Download PDF Version <https://github.com/BioMedicalImaging-Core-NYUAD/neurowaves-lab-documentation/releases/download/v-report-docs/meg-ctp-shutdown-sop.pdf>`_

1. EMERGENCY CONTACTS
---------------------

In the event of an emergency during shutdown, contact the following immediately:

* **NYU Abu Dhabi Security (24 hrs):** 971-2-628-5555
* **Director of CTP:** Osama Abdullah oa22@nyu.edu (02 628 4110)
* **Director of Laboratory Operations and Maintenance:** Jake Edmondson je53@nyu.edu 
  
  Office Tel (UAE): +971 2 628 4756, Mobile (UAE): +971 56 194 5026

* **Lab Responsible Person:** Hadi Zaatiti (056 275 4921)
* **Vendor Emergency / Hotline:** 

  * KIT Corporation / Yokogawa Representative: Yoshiaki Adachi adachi@ael.kanazawa-it.ac.jp
  * QD Helium: heliumrecovery@qd-europe.com, voigt@qd-europe.com, adler@qd-europe.com

* **Facilities Management:** Jake Edmondson (02 628 4051)
* **Building Safety Officer:** 




2. SCOPE
--------

This Standard Operating Procedure documents the planned, controlled shutdown (discharge) of the KIT-MEG system in the event of a confirmed or anticipated prolonged liquid helium supply disruption.

It covers two execution Cases:

* **Case A – With Vendor Support:** Controlled shutdown carried out with the equipment vendor present on-site or providing direct remote guidance.
* **Case B – Without Vendor Support:** Controlled shutdown performed independently by trained CTP technical staff when vendor support is unavailable within the required timeframe.

This SOP does not cover emergency quench procedures. For unplanned or emergency quench events, refer to the system-specific emergency SOP.

3. EQUIPMENT DETAILS
--------------------

* **System / Instrument Name:** KIT-MEG System
* **Manufacturer:** KIT / Yokogawa
* **Model / Serial Number:** 160-Channel / 256-Channel System (verify plate)
* **Field Strength:** N/A (Liquid Helium Dewar for SQUIDs)
* **Nominal Helium Volume:** 100 L liquid He-4 (Approximate working volume)
* **Location (Building / Room):** C2, MEG Lab
* **Responsible CTP Platform:** NeuroWaves Lab (Hadi Zaatiti)
* **Vendor Emergency Contact:** Yokogawa Service Engineer
* **Internal Technical Contact:** Osama Abdullah (056 679 3378)

4. RESPONSIBILITIES
-------------------

* **Director, Core Technology Platforms:** Authorises the decision to initiate shutdown in writing. Notifies relevant stakeholders including users and institutional leadership as appropriate.
* **Core Platform Manager / Responsible Technical Staff:** Leads execution of the shutdown procedure. Coordinates with vendor. Records all steps and observations throughout.
* **Facilities Management:** Confirms ventilation systems are operational prior to and during the procedure. Responds to any building-level safety or infrastructure issues.
* **Security:** Restricts access to the affected area. Stands by during the procedure if required.
* **Vendor Representative (Case A):** Provides step-by-step guidance on-site or via phone/video call. Confirms safe completion of each stage and provides a written service record.

5. DECISION THRESHOLD: WHEN TO INITIATE CONTROLLED SHUTDOWN
-----------------------------------------------------------

The decision to initiate a controlled shutdown must be deliberate and formally authorised.

* **He supply disruption confirmed:** Begin controlled shutdown planning with vendor (He level <= 60% or vendor recommendation).
* **He level drops below operational minimum:** Initiate Case A or B shutdown (He level <= 30%).
* **Vendor unreachable within required lead time:** Initiate Case B (without vendor) based on boil-off rate.
* **Controlled shutdown not feasible — immediate safety risk:** See emergency SOP for this system.

**A controlled discharge from the SQUIDs prevents hardware damage. Recommissioning requires a complete He refill — which may not be feasible during a supply disruption. This decision requires Director-level written authorisation and must not be taken unilaterally.**

6. SAFETY SYSTEMS CHECKLIST
---------------------------

Complete this checklist before initiating shutdown. All applicable items must be verified and initialled by the responsible staff member. Do not proceed until all items are confirmed.

* [ ] O\ :sub:`2` deficiency monitor(s) confirmed operational and calibrated.
* [ ] Ventilation in equipment room confirmed active.
* [ ] Room access restricted — warning signage posted, adjacent labs notified.
* [ ] PPE available: cryogenic gloves, safety glasses, lab coat.
* [ ] Emergency contacts on standby (Section 1).
* [ ] Vendor confirmed available and scheduled (Case A only).
* [ ] Written authorisation obtained from Director, CTP.
* [ ] Lab record sheet prepared to log all steps, observations, and anomalies.

7. CASE A: CONTROLLED SHUTDOWN — WITH VENDOR SUPPORT
----------------------------------------------------

7.1 Pre-Shutdown Preparation
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

1. Notify Director, CTP, and obtain written authorisation to proceed.
2. Contact vendor in advance to schedule on-site visit or remote support session.
3. Confirm vendor holds current service records for this system.
4. Notify building Facilities Management and Safety Officer.
5. Complete the Safety Systems Checklist (Section 6) in full.
6. Secure the equipment room: post warning signage, restrict access, notify adjacent labs and all active users.
7. Confirm all active experiments have concluded and all data are saved and backed up.
8. Confirm helium recovery / exhaust pathway is unobstructed and free from blockage.

7.2 Shutdown Procedure — With Vendor
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The following steps must be completed in the presence of, or under direct guidance of, the vendor representative.

1. Confirm vendor representative is on-site or connected via video/phone. Log name, start time, current He level, and ambient O\ :sub:`2` reading.
2. Power down the DAQ systems and ensure MEG electronics are placed in standby following vendor instructions.
3. Begin controlled depressurisation according to Yokogawa Service Engineer guidance.
4. Secure the Dewar valve as directed.
5. Log completion time, final He level (if measurable), and final readings.
6. Vendor to confirm safe completion and provide written service record.

7.3 Post-Shutdown Verification (Both Cases)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

1. Confirm ambient O\ :sub:`2` level returns to normal (>= 20.9%) before re-entry by any personnel.
2. Secure all cryogenic ports, valves, and exhaust lines.
3. Log final system state in the equipment logbook and procedure record sheet.
4. Affix ‘OUT OF SERVICE — DO NOT OPERATE’ notice to the instrument.
5. Notify all users, stakeholders, and the Director of the completed shutdown and current status.
6. Retain all service records provided by the vendor.

8. CASE B: CONTROLLED SHUTDOWN — WITHOUT VENDOR SUPPORT
-------------------------------------------------------

Case B should only be initiated if vendor support is genuinely unavailable within the required timeframe. This Case carries higher procedural risk. Director-level written authorisation is mandatory. A two-person execution requirement applies throughout. Do not proceed with a single operator.

8.1 Pre-Conditions for Proceeding Without Vendor
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

1. Director, CTP has provided written authorisation to proceed without vendor.
2. At least two trained CTP technical staff members are present and will remain present throughout.
3. Vendor has been contacted and confirmed unreachable.
4. Responsible staff have reviewed all available vendor documentation (installation manual, service notes, technical specifications) for this system.

8.2 Shutdown Procedure — Without Vendor
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Two-person team confirmed present. Log both names, start time, current He level, and ambient O\ :sub:`2` reading.

1. Shut down data acquisition from the MEG software interface: ``Acquire → Shutdown DAQ → Shut Down Data Acquisition Equipment``.
2. Allow pressure to vent strictly per the service manual procedures. 
3. Log completion time and final system state.

If any step cannot be completed safely: STOP immediately. Do not continue. Escalate to Director, CTP, and contact emergency services if required. Follow the Post-Shutdown Verification steps.

9. PASSIVE QUENCH: DECISION CRITERIA AND RESPONSE
-------------------------------------------------

A passive quench may occur if helium is exhausted before a controlled shutdown can be completed, or due to a system failure. If a passive quench is detected, treat it as an emergency:

* Do NOT remain in the equipment room if a rapid quench is occurring.
* Do NOT re-enter until O\ :sub:`2` levels are confirmed safe (>= 20.9%).
* Do NOT touch cryogenic exhaust lines or cold surfaces.
* Activate all emergency contacts immediately.

10. WHAT TO EXPECT DURING CONTROLLED SHUTDOWN
---------------------------------------------

Normal observations during controlled discharge:

* Gradual decrease in system helium level readings.
* Possible gentle venting noise from the cryogenic exhaust port.
* No sudden pressure release, fog formation, or O\ :sub:`2` alarm should occur under normal conditions.

Warning signs requiring immediate stop:

* Sudden fog or white cloud formation inside or outside the equipment room.
* Audible hissing or rapid gas release inconsistent with controlled venting.
* O\ :sub:`2` monitor alarm activation.
* Any physical anomaly not described in vendor documentation.

11. POST-SHUTDOWN MANAGEMENT AND LONG-TERM STORAGE
--------------------------------------------------

* Restrict access to the equipment room until the system has fully stabilised.
* Verify and log O\ :sub:`2` levels before any personnel enter the room.
* Do not resume operation until: the system has been professionally inspected and recommissioned; and liquid helium supply has been restored and confirmed stable.
* Keep equipment room locked with notice: ‘OUT OF SERVICE — DO NOT ENTER WITHOUT AUTHORISATION’.
* Notify all current and prospective users of the system status and estimated downtime.

12. ESCALATION
--------------

If any part of the shutdown procedure cannot be completed safely or as planned, immediately notify:

* **Director, Core Technology Platforms:** Reza Rowshan
* **CTP Operations Lead:** Hadi Zaatiti (056 275 4921)
* **NYU Abu Dhabi Security:** 971-2-628-5555

13. FIRST AID CONSIDERATIONS
----------------------------

**Oxygen deficiency:**

* Remove affected person immediately from the area to fresh air.
* Initiate first aid and call emergency services (999) if person is unresponsive.
* Do not re-enter the area without confirmed safe O\ :sub:`2` levels.

**Cryogenic exposure (frostbite):**

* Do not rub the affected area.
* Rinse with lukewarm (not hot) water.
* Cover with a sterile dressing.
* Seek immediate medical attention.

14. TRAINING
------------

All staff executing or supervising this procedure must meet the following requirements:

* Completed NYU Abu Dhabi Cryogenic Safety training.
* Read and understood this SOP and the relevant emergency SOP for this system.
* A minimum of two qualified staff members must be present and remain present throughout the execution of this procedure.

15. SIGNATURES
--------------

Approved by: 

Signature: 

Email: 

Date: 

Reviewed by:

