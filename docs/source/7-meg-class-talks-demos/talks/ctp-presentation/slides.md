---
theme: default
title: "From Data to Insight: Building Reproducible Neuroscience with NeuroWaves"
info: |
  ## NeuroWaves MEG/EEG Laboratory
  Core Technology Platforms - Knowledge Exchange Series
  NYUAD Research Institute
fonts:
  sans: "Inter"
  serif: "Roboto Slab"
  mono: "Fira Code"
drawings:
  persist: false
transition: slide-left
---
<style>
:root {
  --slidev-theme-primary: #57068c;
}
h1, h2, h3, h4, h5, h6 {
  color: #57068c !important;
}
a {
  color: #8900e1;
}
.purple-bg {
  background: #57068c;
  color: white;
}
.purple-bg h1, .purple-bg h2, .purple-bg h3 {
  color: white !important;
}
.gold {
  color: #E88D00;
}
.purple {
  color: #57068c;
}
.light-purple-bg {
  background: #F5F0FA;
  border-radius: 8px;
  padding: 16px;
}
/* h2 is treated as a slide subtitle: smaller, softer, tucked under the h1 */
.slidev-layout h2 {
  font-size: 1.15rem;
  font-weight: 500;
  color: #8C4FBB !important;
  margin-top: -0.5rem;
  margin-bottom: 1rem;
  letter-spacing: 0.01em;
  opacity: 0.9;
}
/* Cover slide keeps the bigger subtitle look */
.slidev-layout.cover h2,
.slidev-layout.intro h2,
.slidev-layout.center h2 {
  font-size: 1.6rem;
  margin-top: 0;
  margin-bottom: 1.5rem;
  opacity: 1;
}
table th {
  background: #57068c !important;
  color: white !important;
}
table td {
  font-size: 0.85em;
}
/* MegFigure sizing — override Slidev's default .slidev-layout svg { width: 100% }
   which would otherwise stretch these 460x200-viewBox figures to full slide width. */
.slidev-layout .meg-figure,
.meg-figure {
  width: 100% !important;
  max-width: 760px !important;
  margin: 0 auto !important;
}
.slidev-layout .meg-figure > svg,
.meg-figure > svg {
  width: 100% !important;
  max-width: 720px !important;
  height: auto !important;
  aspect-ratio: 460 / 200 !important;
  display: block !important;
  margin: 0 auto !important;
}
</style>

# From Data to Insight

## Building Reproducible Neuroscience with NeuroWaves

<div class="pt-4">

**Core Technology Platforms, Knowledge Exchange Series**

BioMedical Imaging Core · NYUAD Research Institute

</div>

<div class="pt-8 flex items-center gap-4">
  <img src="/images/nyuad-logo.png" class="h-12" />
</div>

<div class="abs-br m-6 text-sm text-gray-400">
  Hadi Zaatiti · April 2026
</div>

<!--
Good morning everyone, and thank you for joining this CTP exchange session. So I am Hadi, and I work at the NeuroWaves MEG/EEG Laboratory, part of the BioMedical Imaging Core here at NYUAD.

Today I want to take you on a journey, to discover the MEG and EEG technologies, what kind of research we do at the lab, the types of projects we have and how do we operate on a daily basis.
-->

---

# Today's Roadmap

<div class="grid grid-cols-1 gap-2 mt-3">

<div class="light-purple-bg flex items-center gap-4" style="padding: 8px 16px;">
  <span class="text-3xl font-bold purple">1</span>
  <div><strong>The NeuroWaves Lab</strong> <br> Who we are, our mission within NYUAD's research ecosystem</div>
</div>

<div class="light-purple-bg flex items-center gap-4" style="padding: 8px 16px;">
  <span class="text-3xl font-bold purple">2</span>
  <div><strong> Two MEG technologies at NYUAD </strong> <br> SQUID-based KIT system and OPM-based HEDscan system</div>
</div>

<div class="light-purple-bg flex items-center gap-4" style="padding: 8px 16px;">
  <span class="text-3xl font-bold purple">3</span>
  <div><strong>Projects and collaborations</strong> <br> From Electrical Engineering, to Neuroscience, Psychology and soon... Clinical Applications</div>
</div>

<div class="light-purple-bg flex items-center gap-4" style="padding: 8px 16px;">
  <span class="text-3xl font-bold purple">4</span>
  <div><strong>How We Work</strong>  <br> Collaborative platforms, Community-driven documentation, Reproducible pipelines</div>
</div>

<div class="light-purple-bg flex items-center gap-4" style="padding: 8px 16px;">
  <span class="text-3xl font-bold purple">5</span>
  <div><strong>Next steps </strong> </div>
</div>

</div>

<!--
Here's a quick overview of what we'll cover in the next 30 minutes.

First, I'll introduce the NeuroWaves lab — who we are and what we do. Then I'll walk you through our two MEG systems, because having two different technologies under one roof is actually quite rare and gives us a unique research advantage.

After that, I'll share some of our recent research results from two publications. Then I'll show you how we've built a fully reproducible, GitHub-driven workflow — from data collection through to publication. And finally, I'll talk about our collaborations and, most importantly, how we might work together across the CTP.
-->

---
layout: two-cols
---

# The NeuroWaves Lab

NeuroWaves is a core facility within NYUAD's BioMedical Imaging Core, part of the Core Technology Platforms.

We provide training, experiment code, processing pipelines, and comprehensive documentation for researchers using **Magnetoencephalography** (MEG) and **Electroencephalography** (EEG) at NYUAD.

<div class="mt-4">
  <strong class="purple text-sm">The Team</strong>
  <div class="grid grid-cols-3 gap-3 mt-2">
    <div class="text-center">
      <img src="/images/hadi.jpg" class="rounded-full w-20 h-20 object-cover mx-auto shadow-md" />
      <div class="mt-2 font-bold text-sm purple">Hadi Zaatiti</div>
      <div class="text-xs text-gray-500">MEG Research Scientist</div>
    </div>
    <div class="text-center">
      <img src="/images/haidee.jpg" class="rounded-full w-20 h-20 object-cover object-top mx-auto shadow-md" />
      <div class="mt-2 font-bold text-sm purple">Haidee Paterson</div>
      <div class="text-xs text-gray-500">MRI Instrumentation Specialist</div>
    </div>
    <div class="text-center">
      <img src="/images/osama.jpg" class="rounded-full w-20 h-20 object-cover mx-auto shadow-md" />
      <div class="mt-2 font-bold text-sm purple">Osama Abdullah</div>
      <div class="text-xs text-gray-500">MRI Physicist <br> CTP Director</div>
    </div>
  </div>
</div>

::right::

<div class="ml-4 mt-8">
  <img src="/images/opm-recording.jpg" class="rounded-lg shadow-lg" />
  <p class="text-xs text-gray-400 mt-2 text-center">OPM-MEG recording session at the NeuroWaves lab</p>
</div>

<!--
So what is NeuroWaves? We are the MEG and EEG core facility, sitting within the BioMedical Imaging Core of the CTP. Our mission is to provide researchers at NYUAD with everything they need to run brain imaging experiments using magnetoencephalography and electroencephalography.

What makes us special is a few things. First, we have two MEG systems — a conventional SQUID-based system and a next-generation OPM-based system — both housed in the same magnetically shielded room. That's an extremely rare setup worldwide and it lets us do direct head-to-head comparisons.

Second, we're deeply committed to open science. Everything we do — our protocols, our code, our documentation — lives on GitHub and is published through ReadTheDocs. And third, we have strong international partnerships, with Kanazawa Institute of Technology in Japan and Cleveland Clinic Abu Dhabi, which have already produced published results.

Below you can see our team. I'm Hadi, MEG Research Scientist — I handle the day-to-day MEG operations, data processing, and the OPM system. Haidee Paterson is our MRI Instrumentation Specialist with 25 years of imaging experience — she manages MRI data acquisition and supports our combined MRI-EEG and MEG workflows. And Osama Abdullah is our MRI Physicist who oversees the entire BioMedical Imaging Core, including the 3T Siemens MRI scanner, the MEG lab, and the Small Animal Imaging facility.

On the right you can see one of our OPM recording sessions — a participant wearing the flexible OPM helmet inside the shielded room.
-->

---

# The NeuroWaves Laboratory

## What is MEG/EEG?

<div class="grid grid-cols-2 gap-6 items-start">

<div>

**Magnetoencephalography** (MEG) and **Electroencephalography** (EEG) non-invasively measure:
- the `tiny` magnetic **femtoteslas** (fT, 10⁻¹⁵ T)/electric **microvolts** (μV, 10⁻⁶ V) fields produced by neuronal activity. Sensors with extreme sensitivity are required.

</div>

<div class="-mt-14">
  <div class="text-sm font-bold purple text-center mb-4">Spatio-Temporal Resolution</div>
  <div style="position: relative; width: 300px; height: 220px; border-left: 2px solid #57068c; border-bottom: 2px solid #57068c; margin: 0 auto;">
    <div style="position: absolute; bottom: -22px; left: 50%; transform: translateX(-50%); font-size: 9px; color: #666;">Low Temporal → High Temporal</div>
    <div style="position: absolute; left: -70px; top: 50%; transform: translateY(-50%) rotate(-90deg); font-size: 9px; color: #666; white-space: nowrap;">Low Spatial → High Spatial</div>
    <!-- fMRI -->
    <div style="position: absolute; left: 18%; bottom: 82%; transform: translate(-50%,-50%);">
      <div style="width: 40px; height: 40px; background: #57068c; border-radius: 50%; display: flex; align-items: center; justify-content: center; color: white; font-size: 8px; font-weight: bold;">fMRI</div>
    </div>
    <!-- PET -->
    <div style="position: absolute; left: 10%; bottom: 55%; transform: translate(-50%,-50%);">
      <div style="width: 36px; height: 36px; background: #8C4FBB; border-radius: 50%; display: flex; align-items: center; justify-content: center; color: white; font-size: 8px; font-weight: bold;">PET</div>
    </div>
    <!-- MEG -->
    <div style="position: absolute; left: 85%; bottom: 70%; transform: translate(-50%,-50%);">
      <div style="width: 42px; height: 42px; background: #E88D00; border-radius: 50%; display: flex; align-items: center; justify-content: center; color: white; font-size: 8px; font-weight: bold;">MEG</div>
    </div>
    <!-- EEG -->
    <div style="position: absolute; left: 85%; bottom: 22%; transform: translate(-50%,-50%);">
      <div style="width: 36px; height: 36px; background: #6E2A9E; border-radius: 50%; display: flex; align-items: center; justify-content: center; color: white; font-size: 8px; font-weight: bold;">EEG</div>
    </div>
    <!-- fNIRS -->
    <div style="position: absolute; left: 40%; bottom: 38%; transform: translate(-50%,-50%);">
      <div style="width: 36px; height: 36px; background: #8C4FBB; border-radius: 50%; display: flex; align-items: center; justify-content: center; color: white; font-size: 7px; font-weight: bold;">fNIRS</div>
    </div>
  </div>
</div>

</div>

<div class="mt-8 grid grid-cols-4 gap-3 text-center">
  <div class="light-purple-bg" style="padding: 10px 12px;">
    <div class="text-2xl font-bold purple">~ 1 ms</div>
    <div class="text-xs">MEG and EEG Temporal Resolution</div>
  </div>
  <div class="light-purple-bg" style="padding: 10px 12px;">
    <div class="text-2xl font-bold purple">~2-3 mm</div>
    <div class="text-xs">MEG Spatial Resolution</div>
  </div>
  <div class="light-purple-bg" style="padding: 10px 12px;">
    <div class="text-2xl font-bold purple">100%</div>
    <div class="text-xs">Non-Invasive</div>
  </div>
  <div class="light-purple-bg" style="padding: 10px 12px;">
    <div class="text-2xl font-bold purple">2</div>
    <div class="text-xs">MEG Systems at NYUAD</div>
  </div>
</div>

<!--
For those less familiar with MEG, let me give a quick primer. Magnetoencephalography measures the tiny magnetic fields that are generated when neurons in your brain fire. These fields are incredibly small — we're talking femtoteslas, which is about a billion times weaker than the Earth's magnetic field. To detect something that faint, you need extremely sensitive sensors and a magnetically shielded environment.

The key advantage of MEG, as you can see in the chart on the right, is that it sits in a sweet spot — it gives you both excellent temporal resolution, under one millisecond, and good spatial resolution of about 2 to 3 millimeters. That combination is unique. fMRI gives you great spatial resolution but poor timing. EEG gives you great timing but poor spatial accuracy. MEG gives you the best of both worlds.

It's also completely non-invasive and silent, which makes it ideal for studying populations like children or clinical patients.
-->

---

# Two MEG technologies at NYUAD

<MegSensorDemo />

<!--
We have two MEG technologies at NYUAD — a conventional SQUID system and a next-generation OPM system. They share the same underlying physics but differ fundamentally in how they sense the brain's field. Click a card to walk through each path step by step.
-->

---

# SQUID Path · Step 1
## The Brain — where the signal originates

<div style="width: 720px; max-width: 95%; margin: 1rem auto; display: block;"><MegFigure step="brain" /></div>

<div class="text-center mt-4 text-sm text-gray-600 max-w-3xl mx-auto">
A localized cortical region activates. MEG signals primarily originate from <strong>sulci</strong>, where current flows <strong>tangentially</strong> to the scalp — producing an external magnetic field detectable outside the head.
</div>

<!--
Let's start the SQUID journey. Neural activity is highly localized — a specific cortical region activates in response to a stimulus or task. MEG is particularly sensitive to activity in sulci because the pyramidal neurons there are oriented tangentially to the scalp, and it's that tangential current orientation that produces a magnetic field escaping the head.
-->

---

# SQUID Path · Step 2
## Neurons — how the field is generated

<div style="width: 720px; max-width: 95%; margin: 1rem auto; display: block;"><MegFigure step="neurons" /></div>

<div class="text-center mt-4 text-sm text-gray-600 max-w-3xl mx-auto">
Roughly <strong>50,000 pyramidal neurons</strong> fire synchronously. Postsynaptic currents along their apical dendrites produce a <strong>~100 fT</strong> magnetic field — wrapping around the current by the right-hand rule.
</div>

<!--
Zooming in further: each pyramidal neuron has a long apical dendrite, and when postsynaptic currents flow along that dendrite, they produce a tiny magnetic field — following the right-hand rule. Individually the signal is nothing, but tens of thousands of neurons firing synchronously sum to about 100 femtotesla at the scalp. That's the signal we're chasing.
-->

---

# SQUID Path · Step 3
## The Sensor — superconducting pickup at 4 K

<div style="width: 720px; max-width: 95%; margin: 1rem auto; display: block;"><MegFigure step="sensor" mode="squid" /></div>

<div class="text-center mt-4 text-sm text-gray-600 max-w-3xl mx-auto">
A <strong>pickup coil</strong> couples to the brain's field through a <strong>Josephson junction</strong> — a superconducting weak link that converts magnetic flux to voltage. Everything sits in a <strong>liquid-helium dewar at 4 K</strong>, about 20 mm from the scalp.
</div>

<!--
The SQUID sensor is built around a superconducting pickup coil. It couples the brain's magnetic field into a Josephson junction — a weak superconducting link where the phase of the electron wavefunction is extremely sensitive to flux. The junction converts flux to voltage, which we measure. A compensation coil paired with the pickup rejects uniform environmental noise. The whole assembly lives in a liquid-helium dewar at 4 Kelvin — which is why there's always about a 20-mm gap between the sensor and the scalp.
-->

---

# SQUID Path · Step 4
## The Signal — what we record

<div style="width: 720px; max-width: 95%; margin: 1rem auto; display: block;"><MegFigure step="signal" mode="squid" /></div>

<div class="text-center mt-4 text-sm text-gray-600 max-w-3xl mx-auto">
<strong>208 channels</strong>, digitized at <strong>2 kHz</strong>, noise floor <strong>4 fT/√Hz</strong>. The classic N100/P200 evoked response emerges after averaging. Ultra-low noise, fixed sensor position.
</div>

<!--
The output of every SQUID channel is digitized at 2 kHz, and we have 208 channels spread across the helmet. The noise floor is about 4 fT per root-Hz — the cleanest in the field. After averaging across trials, we see the classic evoked components: N100 around 100 ms post-stimulus, P200 around 200 ms. The trade-off: the sensor sits 20 mm from the scalp, which reduces the signal amplitude reaching it.

That's the SQUID story. Now let's see how OPM solves the same problem differently.
-->

---

# OPM Path · Step 1
## The Brain — same neural source

<div style="width: 720px; max-width: 95%; margin: 1rem auto; display: block;"><MegFigure step="brain" /></div>

<div class="text-center mt-4 text-sm text-gray-600 max-w-3xl mx-auto">
Same physics, same source. Cortex activates, fields emerge from sulci. <strong>What changes is how we sense them.</strong>
</div>

<!--
The brain doesn't care what sensor we're using. Same cortical activation, same physics, same signal source. The difference is entirely in the sensing technology.
-->

---

# OPM Path · Step 2
## Neurons — same pyramidal source

<div style="width: 720px; max-width: 95%; margin: 1rem auto; display: block;"><MegFigure step="neurons" /></div>

<div class="text-center mt-4 text-sm text-gray-600 max-w-3xl mx-auto">
Synchronous postsynaptic currents, ~100 fT magnetic field, right-hand rule. The signal is identical — <strong>OPM sensors just sit closer to it.</strong>
</div>

<!--
Same story at the neural level — tens of thousands of pyramidal neurons, postsynaptic currents along apical dendrites, 100 fT field. The key OPM advantage appears at the sensor: because OPMs work at room temperature, they can sit directly on the scalp, 3-4× closer to the source than SQUIDs.
-->

---

# OPM Path · Step 3
## The Sensor — atomic magnetometer at room temp

<div style="width: 720px; max-width: 95%; margin: 1rem auto; display: block;"><MegFigure step="sensor" mode="opm" /></div>

<div class="text-center mt-4 text-sm text-gray-600 max-w-3xl mx-auto">
A <strong>795 nm laser</strong> aligns <strong>Rb-87</strong> electron spins inside a vapor cell. The brain's field causes the spins to <strong>precess</strong>, which changes light absorption. A <strong>photodetector</strong> reads the change — all at <strong>room temperature, directly on the scalp</strong>.
</div>

<!--
Here's the OPM trick. Inside a small vapor cell we have rubidium-87 atoms. A 795-nanometer laser optically pumps them, aligning all their electron spins in one direction. When the brain's magnetic field arrives, it causes the spins to precess around it — and the degree of precession changes how much of the laser light gets absorbed. A photodetector on the other side measures that change in transmitted light intensity. Because this all works at room temperature, there's no cryogenic dewar — the sensor sits directly on the scalp in a soft helmet.
-->

---

# OPM Path · Step 4
## The Signal — stronger but noisier

<div style="width: 720px; max-width: 95%; margin: 1rem auto; display: block;"><MegFigure step="signal" mode="opm" /></div>

<div class="text-center mt-4 text-sm text-gray-600 max-w-3xl mx-auto">
<strong>96 channels</strong>, digitized at <strong>5 kHz</strong>, noise floor <strong>12 fT/√Hz</strong>. On-scalp placement gives <strong>3-4× stronger signal</strong>, but higher intrinsic sensor noise. Wearable, room-temperature, head-motion-tolerant.
</div>

<!--
The OPM output is digitized at 5 kHz across 96 channels. The intrinsic noise is higher — 12 fT per root-Hz versus the SQUID's 4 — but because OPMs sit directly on the scalp, the signal amplitude they see is 3 to 4 times larger. In SNR terms that roughly cancels out. What you really get with OPM is wearability — participants can move their head, we can scan children, we can scan in naturalistic tasks. That's the game-changer.
-->

---

<div class="h-full flex flex-col items-center justify-center">
  <a href="#/5" class="text-sm purple no-underline hover:underline">← Back to sensor picker</a>
</div>

<!--
So that's both paths. Two sensors, one brain, two complementary windows. Now let me show you the lab where this happens.
-->

---

# Two MEG technologies at NYUAD
## Lab space and Magnetically Shielded Room (MSR)


<div class="grid grid-cols-3 gap-4 mt-4">

<div>
  <img src="/images/msr1.png" class="rounded-lg shadow-md h-48 object-cover w-full" />
  <p class="text-xs text-gray-400 mt-1 text-center">Magnetically Shielded Room</p>
</div>

<div>
  <img src="/images/lab-plan.png" class="rounded-lg shadow-md h-48 object-cover w-full" />
  <p class="text-xs text-gray-400 mt-1 text-center">Lab Floor Plan</p>
</div>

<div>
  <img src="/images/kit-racks.png" class="rounded-lg shadow-md h-48 object-cover w-full" />
  <p class="text-xs text-gray-400 mt-1 text-center">KIT Electronics Racks</p>
</div>

</div>

<div class="mt-4 grid grid-cols-2 gap-3 text-sm">
  <div class="light-purple-bg">
    <strong class="purple">Magnetically Shielded Room (MSR)</strong> — Heavily shielded environment canceling environmental magnetic noise. Houses both MEG systems.
  </div>
  <div class="light-purple-bg">
    <strong class="purple">Multimodal Capabilities</strong> — Simultaneous high-density EEG, high-precision visual/auditory/somatosensory stimulus delivery systems.
  </div>
</div>

<!--
Here's a look at our physical facilities. On the left is our Magnetically Shielded Room — the MSR. This is essentially a room within a room, built with multiple layers of mu-metal and aluminum to block out environmental magnetic noise. Without this shielding, the brain's tiny magnetic fields would be completely drowned out by everything from the building's electrical wiring to passing cars.

In the center you can see our lab floor plan — the MSR houses both MEG systems side by side. And on the right are the KIT electronics racks that power the SQUID system.

We also have multimodal capabilities — we can run high-density EEG simultaneously with MEG, and we have stimulus delivery systems for visual, auditory, and somatosensory experiments. This means researchers can design rich, complex experimental paradigms all within our facility.
-->

---
layout: two-cols
---

# Two MEG technologies at NYUAD
## SQUID-MEG: The KIT System

`<span class="text-sm text-gray-500">`Eagle Technology / Kanazawa Institute of Technology

<div class="mt-4 space-y-2 text-sm">

<div class="light-purple-bg">
  <strong class="purple">208 SQUID Sensors</strong><br/>
  First-order axial gradiometers for measuring brain magnetic fields
</div>

<div class="light-purple-bg">
  <strong class="purple">16 Reference Channels</strong><br/>
  SQUID magnetometers for environmental noise suppression
</div>

<div class="light-purple-bg">
  <strong class="purple">Cryogenic Cooling</strong><br/>
  Liquid helium dewar at ~4 K maintaining superconductivity
</div>

<div class="light-purple-bg">
  <strong class="purple">2 kHz Sampling</strong><br/>
  High-fidelity continuous data acquisition
</div>

<div class="light-purple-bg">
  <strong class="purple">4 fT/√Hz Noise Floor</strong><br/>
  Ultra-low noise at 180 Hz for precise measurements
</div>

</div>

::right::

<div class="ml-4 mt-8">
  <img src="/images/lab-setup.jpg" class="rounded-lg shadow-lg" />
  <p class="text-xs text-gray-400 mt-2 text-center">MSR layout: OPM (left) and SQUID (right) systems</p>
</div>

<!--
Let me introduce our first system — the SQUID-MEG, built by KIT through Eagle Technology. SQUID stands for Superconducting Quantum Interference Device. This is the gold standard technology that's been used in MEG for decades.

Our system has 208 SQUID sensors arranged as first-order axial gradiometers — that's important because the gradiometer design inherently rejects environmental noise. We also have 16 reference channels for additional noise cancellation.

The sensors must be cooled to about 4 Kelvin using liquid helium to maintain superconductivity — that's one of the operational challenges, but it gives us an incredibly low noise floor of just 4 femtotesla per root-Hertz. The system samples at 2 kHz, giving us excellent temporal resolution.

On the right you can see both systems installed inside our MSR — the OPM on the left side and the SQUID dewar on the right.
-->

---
layout: two-cols
---

# Two MEG technologies at NYUAD
## OPM-MEG: The HEDscan System

`<span class="text-sm text-gray-500">`FieldLine Medical Inc., Boulder, CO, USA

<div class="mt-4 space-y-2 text-sm">

<div class="light-purple-bg border-l-4 border-amber-500">
  <strong class="gold">96 OPM Sensors</strong><br/>
  Optically pumped magnetometers — no cryogenic cooling required
</div>

<div class="light-purple-bg border-l-4 border-amber-500">
  <strong class="gold">Flexible Helmet</strong><br/>
  Wearable sensor holder adaptable to individual head shapes
</div>

<div class="light-purple-bg border-l-4 border-amber-500">
  <strong class="gold">On-Scalp Recording</strong><br/>
  Sensors positioned directly on scalp for higher signal amplitude
</div>

<div class="light-purple-bg border-l-4 border-amber-500">
  <strong class="gold">5 kHz Sampling</strong><br/>
  High-frequency acquisition for detailed signal capture
</div>

<div class="light-purple-bg border-l-4 border-amber-500">
  <strong class="gold">Room Temperature</strong><br/>
  No liquid helium — lower operational costs and complexity
</div>

</div>

::right::

<div class="ml-4 mt-8">
  <img src="/images/sph-coil.jpg" class="rounded-lg shadow-lg" />
  <p class="text-xs text-gray-400 mt-2 text-center">Spherical coil array for OPM sensor calibration</p>
</div>

<!--
Our second system is the HEDscan by FieldLine Medical — this uses Optically Pumped Magnetometers, or OPMs. This is genuinely next-generation technology, and we're one of a handful of labs worldwide that has this system.

The key differences from SQUID: OPMs work at room temperature — no liquid helium needed. The sensors sit in a flexible, wearable helmet that adapts to each participant's head shape. And critically, because there's no dewar, the sensors sit directly on the scalp. That zero-distance proximity means we detect signals 3 to 4 times stronger than SQUID.

We have 96 OPM channels sampling at 5 kHz. The noise floor is higher than SQUID — about 12 femtotesla per root-Hertz — but the proximity advantage more than compensates for many applications.

On the right you can see the spherical coil array we use for calibrating the OPM sensors — I'll talk about that calibration work in detail shortly, as it became one of our publications.
-->

---

# Two MEG technologies at NYUAD

## SQUID vs OPM: Side by Side

| Feature                         | SQUID-MEG (KIT)      | OPM-MEG (HEDscan)            |
| ------------------------------- | -------------------- | ---------------------------- |
| **Sensor Count**          | 208 channels         | 96 channels                  |
| **Sensor Type**           | Axial gradiometers   | Magnetometers                |
| **Cooling**               | Liquid helium (~4 K) | Room temperature             |
| **Sensor-Scalp Distance** | ~20 mm (dewar gap)   | On-scalp (0 mm)              |
| **Noise Floor**           | 4 fT/√Hz @ 180 Hz   | 12 fT/√Hz @ 70 Hz           |
| **Signal Amplitude**      | Baseline             | 3-4x higher (closer sensors) |
| **Head Movement**         | Fixed helmet         | Flexible, allows motion      |
| **Source Loc. Error**     | 1.07 ± 0.17 mm      | 3.48 ± 0.58 mm              |

<div class="mt-4 light-purple-bg border-l-4 border-amber-500 text-sm">
  <strong>Both systems installed in the same MSR at NYUAD</strong> — enabling direct, controlled comparisons under identical conditions.
</div>

<!--
Here's a head-to-head comparison of the two systems. I want to draw your attention to a few key trade-offs.

SQUID has more sensors — 208 versus 96 — and uses gradiometers, which inherently reject noise better. Its noise floor is three times lower. But it requires liquid helium and has a fixed helmet with a 20-millimeter gap between sensor and scalp.

OPM needs no cryogenics, sits directly on the scalp giving 3 to 4 times higher signal amplitude, and allows head movement. But it has fewer channels and higher intrinsic noise.

The bottom line in the last row is telling: SQUID achieves source localization accuracy of about 1 millimeter, while OPM is at about 3.5 millimeters. More signal doesn't automatically mean better localization — sensor count, spatial coverage, and calibration all matter enormously.

And the critical point at the bottom: having both systems in the same MSR lets us make these comparisons under identical conditions. That's what led to our publications.
-->

---
layout: two-cols
---

# Two MEG technologies at NYUAD
## Data processing time vs frequency analysis

<div class="light-purple-bg text-sm mb-3">
  <strong class="purple">Oyama, D. & Zaatiti, H. (2025)</strong><br/>
  <em>Phantom-Based Approach for Comparing Conventional and Optically Pumped Magnetometer MEG Systems</em> — Sensors, 25(7), 2063
</div>

<div class="mt-2">
  <img src="/images/field-topo.jpg" class="rounded shadow-md mb-2" />
  <p class="text-xs text-gray-400 text-center">Magnetic field distribution: (a) SQUID, (b) OPM</p>
</div>

<div class="mt-2">
  <img src="/images/source-loc.jpg" class="rounded shadow-md" />
  <p class="text-xs text-gray-400 text-center">Source localization error across configurations</p>
</div>

::right::

<div class="ml-6 mt-16 space-y-3 text-sm">

<div class="light-purple-bg">
  <strong class="purple">SQUID Accuracy</strong><br/>
  1.07 ± 0.17 mm displacement with 202 sensors
</div>

<div class="light-purple-bg">
  <strong class="purple">OPM Accuracy</strong><br/>
  3.48 ± 0.58 mm displacement with 90 sensors (closest position)
</div>

<div class="light-purple-bg">
  <strong class="purple">Signal Strength</strong><br/>
  OPM detected 3-4x higher amplitude due to on-scalp proximity
</div>

<div class="light-purple-bg">
  <strong class="purple">40 vs 90 Sensors</strong><br/>
  40-channel SQUID achieved comparable accuracy to 90-channel OPM
</div>

</div>

<!--
Now let me share the results from our first publication — this appeared in Sensors in 2025. This was a direct comparison of source localization accuracy between our SQUID and OPM systems.

We used a dry-type phantom — essentially an artificial head with precisely positioned current dipoles that simulate brain activity. This gave us known ground truth positions to compare against.

The top figure shows the magnetic field distribution maps for the same dipole source, measured by SQUID on the left and OPM on the right. You can immediately see that OPM shows higher field amplitudes — that's the proximity effect.

But look at the source localization results in the bar chart below. SQUID achieved an average displacement error of just 1.07 millimeters with 202 sensors. OPM, even in its closest on-scalp position with 90 sensors, had an error of 3.48 millimeters.

Here's the striking finding: a subset of just 40 SQUID channels achieved comparable accuracy to 90 OPM channels. This tells us that sensor count, spatial coverage, and the gradiometer design all contribute significantly to localization accuracy — raw signal amplitude alone is not enough.
-->

---
layout: two-cols
---

# Experimental Setup

<div class="mt-4">
  <img src="/images/experimental-setup.jpg" class="rounded-lg shadow-lg" />
  <p class="text-xs text-gray-400 mt-2 text-center">(a) SQUID-MEG, (b) OPM closest, (c) OPM lift-off</p>
</div>

::right::

<div class="ml-6 mt-4 text-sm">

<div class="light-purple-bg mb-3">
  <strong class="purple">Dry-Type Phantom</strong><br/>
  50 triangular coils generating equivalent current dipoles (ECDs), simulating brain activity for controlled MEG validation.
</div>

<div class="light-purple-bg mb-3">
  <strong class="purple">Three Configurations Tested</strong><br/>
  SQUID fixed position, OPM on-scalp (closest), and OPM with 20 mm lift-off matching SQUID dewar gap.
</div>

<div class="light-purple-bg mb-3 border-l-4 border-amber-500">
  <strong class="gold">Key Insight</strong><br/>
  OPM sensor proximity advantage is real but must be balanced against sensor count, spatial coverage, and calibration accuracy for source localization.
</div>

</div>

<!--
Here's how we set up the experiment. The photos show the phantom placed inside each system. Configuration A is the SQUID, where the phantom sits inside the fixed dewar with that inherent 20-millimeter gap. Configuration B is the OPM in its closest position — sensors right on the phantom surface. And C is OPM with a 20-millimeter lift-off to match the SQUID's distance, which lets us isolate the effect of sensor technology from the effect of proximity.

The phantom itself has 50 triangular coils that generate equivalent current dipoles at known positions. It was developed by our collaborators at KIT specifically for this kind of validation work.

The key takeaway, highlighted in gold, is that the OPM proximity advantage is real — you do get stronger signals. But for source localization, you need the full package: enough sensors, good spatial coverage, proper calibration, and low noise. This insight is actually what motivated our second paper on OPM calibration.
-->

---
layout: two-cols
---

# OPM Sensor Calibration

<div class="light-purple-bg text-sm mb-3">
  <strong class="purple">Adachi, Y., Oyama, D., Uehara, G. & Zaatiti, H. (2025)</strong><br/>
  <em>Sensor Array Geometry Acquisition by Spherical Coil Array for OPM-Based MEG System</em> — IEEE Sensors Journal, 25(22)
</div>

<div class="mt-2">
  <img src="/images/3d-geometry.jpg" class="rounded-lg shadow-md h-64 object-contain" />
  <p class="text-xs text-gray-400 mt-1 text-center">3D sensor geometry: original (blue) vs calibrated (orange)</p>
</div>

::right::

<div class="ml-6 mt-16 space-y-3 text-sm">

<div class="light-purple-bg">
  <strong class="purple">Spherical Coil Array</strong><br/>
  16 concentric circular coils (150 mm diameter), previously used for SQUID, now validated for OPM
</div>

<div class="light-purple-bg">
  <strong class="purple">50% Variability Reduction</strong><br/>
  ECD localization variability reduced by ~50% in close (on-scalp) recordings
</div>

<div class="light-purple-bg">
  <strong class="purple">Orientation Accuracy</strong><br/>
  Sensor orientation deviations of 7.2° from CAD-based values were detected and corrected
</div>

<div class="light-purple-bg">
  <strong class="purple">Goodness of Fit</strong><br/>
  Improved from 99.22% (original) to 99.90% (spherical coil calibration) in close mode
</div>

</div>

<!--
Our second publication, in IEEE Sensors Journal, tackled one of the key challenges with OPM systems — knowing exactly where and how each sensor is oriented.

Unlike SQUID systems where the sensors are rigidly fixed in a dewar with precisely machined positions, OPM sensors sit in a flexible helmet. Every time you place it on a different head, the sensor positions and orientations shift slightly. If your source localization algorithm thinks a sensor is pointing one direction when it's actually tilted by 7 degrees, your results will suffer.

Our collaborators at KIT had already developed a spherical coil array for calibrating SQUID systems. We validated that the same device works for OPM. The 3D plot on the left shows the difference — blue dots are the original CAD-based positions, orange are the calibrated positions after spherical coil measurement.

The results were dramatic: ECD localization variability dropped by about 50%, and the goodness of fit improved from 99.22% to 99.90%. This calibration step is now a standard part of our OPM workflow.
-->

---

# Projects and Collaborations: Research Applications

<div class="grid grid-cols-3 gap-4 mt-4 text-sm">

<div class="light-purple-bg">
  <strong class="purple">Cognitive Neuroscience</strong><br/>
  Attention, memory, decision-making, language processing with millisecond timing
</div>

<div class="light-purple-bg">
  <strong class="purple">Sensory Processing</strong><br/>
  Auditory, visual, and somatosensory evoked fields and oscillatory responses
</div>

<div class="light-purple-bg">
  <strong class="purple">Clinical Research</strong><br/>
  Epilepsy focus localization, pre-surgical mapping, and neurological disorders
</div>

<div class="light-purple-bg">
  <strong class="purple">Brain-Computer Interface</strong><br/>
  Real-time decoding of neural signals for BCI development
</div>

<div class="light-purple-bg">
  <strong class="purple">Language & Speech</strong><br/>
  Neural dynamics of speech perception, bilingual processing, and reading
</div>

<div class="light-purple-bg">
  <strong class="purple">Developmental Studies</strong><br/>
  Tracking brain maturation and cognitive development across the lifespan
</div>

</div>

<!--
Beyond our methodological work, our facility supports a wide range of research applications. Cognitive neuroscience studies benefit from MEG's millisecond timing — you can track how attention shifts, how decisions form, and how language is processed in real time.

Sensory processing research uses evoked fields to study how the brain responds to sounds, images, and touch. Clinical research is a growing area — particularly epilepsy, which I'll discuss in more detail when we get to the Cleveland Clinic collaboration.

We're also seeing interest in brain-computer interfaces, where MEG's real-time capabilities are valuable for decoding neural signals. Language research is particularly relevant at NYUAD given our multilingual community. And OPM's flexible helmet opens up developmental studies with children, which was difficult with the rigid SQUID dewar.

If any of these areas intersect with your work, we'd love to explore how MEG could complement your research.
-->

---
layout: two-cols
---

# Projects and Collaborations: MEG Demo Classes

`<span class="text-sm text-gray-500">`Hands-on lab sessions for NYUAD courses

<div class="mt-4 space-y-3 text-sm">

<div class="light-purple-bg">
  <strong class="purple">Cognitive Neuroscience</strong><br/>
  Oct 2024 · 105 min · Resting state + attention paradigm with live source localization demo
</div>

<div class="light-purple-bg">
  <strong class="purple">Biopsychology</strong><br/>
  Nov 2024 · 85 min · Resting state + auditory vs visual vs motor experiment with real-time analysis
</div>

<div class="light-purple-bg">
  <strong class="purple">Bioengineering</strong><br/>
  Oct 2025 · 85 min · Full KIT + OPM system tour, resting state + multi-sensory experiment
</div>

<div class="light-purple-bg border-l-4 border-amber-500">
  <strong class="gold">What Students Experience</strong><br/>
  Lab tour · Participant preparation & laser scan · Live SQUID sensitivity demo · Real experiments · On-the-spot data analysis & discussion
</div>

</div>

::right::

<div class="ml-4 mt-6">
  <img src="/images/demo_class.jpg" class="rounded-lg shadow-lg" />
  <p class="text-xs text-gray-400 mt-2 text-center">Students observe EEG electrode placement during a hands-on MEG demo class</p>
</div>

<div class="ml-4 mt-4 light-purple-bg text-sm">
  <strong class="purple">Open to All Faculties</strong><br/>
  We welcome professors from any department to bring their students for a tailored demo. Sessions can be adapted from 60 to 120 minutes depending on course needs. Contact us to schedule.
</div>

<!--
Something I want to highlight that often surprises people — we regularly run hands-on demo classes for NYUAD courses. Several professors bring their students to the lab for an immersive experience.

We've done sessions for Cognitive Neuroscience, Biopsychology, and Bioengineering classes. Each demo is carefully structured: students get a lab tour, watch a real participant being prepared for MEG, see live demonstrations of sensor sensitivity — things like eye blinks and jaw clenches showing up in real time on the sensors — and then we run actual experiments.

The photo on the right shows one of these sessions — students gathered around watching electrode placement inside the shielded room. After the recording, we analyze the data right there with the students. In the resting state demo, they can see the alpha power increase when the participant closes their eyes. In the auditory-visual experiment, they see auditory cortex light up for sounds and visual cortex for flashes. It's one thing to read about it in a textbook, but seeing your classmate's brain activity appear on screen in real time — that's a different level of understanding.

These demos are open to any faculty. If you know professors who might be interested, we'd love to set up a session tailored to their course.
-->

---

# Data Acquisition Workflow

<div class="grid grid-cols-4 gap-3 mt-6 text-sm">

<div class="light-purple-bg text-center">
  <div class="text-white bg-[#57068c] rounded-t-lg py-2 -mx-4 -mt-4 mb-3 font-bold">Preparation</div>
  Participant screening<br/>
  HPI coil placement<br/>
  Digitization of landmarks<br/>
  MSR demagnetization
</div>

<div class="light-purple-bg text-center">
  <div class="text-white bg-[#6E2A9E] rounded-t-lg py-2 -mx-4 -mt-4 mb-3 font-bold">Recording</div>
  Resting state or task<br/>
  208/96-ch acquisition<br/>
  Continuous HPI tracking<br/>
  Simultaneous EEG option
</div>

<div class="light-purple-bg text-center">
  <div class="text-white bg-[#8C4FBB] rounded-t-lg py-2 -mx-4 -mt-4 mb-3 font-bold">Quality Check</div>
  Signal-to-noise review<br/>
  Bad channel identification<br/>
  Head movement check<br/>
  Artifact screening
</div>

<div class="light-purple-bg text-center">
  <div class="text-white bg-[#57068c] rounded-t-lg py-2 -mx-4 -mt-4 mb-3 font-bold">Archival</div>
  BIDS-format conversion<br/>
  Metadata documentation<br/>
  Secure data storage<br/>
  Quality metrics logged
</div>

</div>

<div class="mt-4 text-sm text-gray-500">
  Full operational protocol documented at <a href="https://neurowaves.readthedocs.io">neurowaves.readthedocs.io</a>
</div>

<!--
Now let me shift to how we actually work day-to-day. This is our data acquisition workflow, broken into four stages.

Preparation involves screening participants, placing head position indicator coils, digitizing anatomical landmarks, and demagnetizing the MSR. Recording is the actual measurement — whether it's resting state or a task paradigm, we're acquiring 208 or 96 channels with continuous head position tracking.

After recording, we immediately do quality checks — reviewing signal-to-noise, identifying bad channels, checking head movement, and screening for artifacts. Only data that passes QC moves to the archival stage, where we convert everything to BIDS format, document all metadata, and store it securely.

Every single step of this workflow is documented on our ReadTheDocs site. A new team member can follow the protocol from start to finish without needing someone looking over their shoulder.
-->

---

# Two MEG technologies at NYUAD
## Analysis Pipelines

`<span class="text-sm text-gray-500">`Modular, reproducible pipelines for both SQUID and OPM data

<div class="grid grid-cols-2 gap-3 mt-4 text-sm">

<div class="light-purple-bg">
  <strong class="purple">Preprocessing</strong><br/>
  Filtering, ICA artifact rejection, bad channel interpolation, head movement compensation
</div>

<div class="light-purple-bg">
  <strong class="purple">Source Localization</strong><br/>
  Beamforming (LCMV/DICS), MNE estimates, dipole fitting for brain region mapping
</div>

<div class="light-purple-bg">
  <strong class="purple">Time-Frequency</strong><br/>
  Wavelet analysis, multitaper spectral estimation, ERSP for oscillatory dynamics
</div>

<div class="light-purple-bg">
  <strong class="purple">Connectivity</strong><br/>
  PLV, coherence, Granger causality, graph-theoretic functional network measures
</div>

<div class="light-purple-bg">
  <strong class="purple">Statistics</strong><br/>
  Cluster-based permutation testing, Bayesian inference, mixed-effects modeling
</div>

<div class="light-purple-bg">
  <strong class="purple">Visualization</strong><br/>
  Topographic maps, source projections, time-frequency plots, 3D brain renderings
</div>

</div>

<!--
On the analysis side, we've built modular pipelines that work for both SQUID and OPM data. The pipeline starts with preprocessing — filtering, ICA-based artifact rejection, bad channel interpolation, and head movement compensation.

From there, researchers can branch into different analysis streams depending on their question. Source localization uses techniques like beamforming and minimum-norm estimation to map sensor-level signals back onto the brain. Time-frequency analysis reveals oscillatory dynamics. Connectivity analysis maps functional networks.

All of these modules are parametrized and version-controlled. When a researcher runs an analysis, the exact parameters are logged. When they publish, anyone can re-run the same pipeline and get the same results. That's what reproducible neuroscience looks like in practice.
-->

---

# Software Ecosystem

<div class="grid grid-cols-2 gap-3 mt-4 text-sm">

<div class="light-purple-bg flex gap-3 items-start">
  <span class="text-2xl font-bold purple font-serif bg-white rounded-full w-10 h-10 flex items-center justify-center shrink-0">M</span>
  <div>
    <strong class="purple">MNE-Python</strong><br/>
    Primary analysis framework for MEG/EEG preprocessing, source estimation, visualization
  </div>
</div>

<div class="light-purple-bg flex gap-3 items-start">
  <span class="text-2xl font-bold purple font-serif bg-white rounded-full w-10 h-10 flex items-center justify-center shrink-0">F</span>
  <div>
    <strong class="purple">FieldTrip</strong><br/>
    MATLAB toolbox for beamforming, connectivity analysis, and advanced methods
  </div>
</div>

<div class="light-purple-bg flex gap-3 items-start">
  <span class="text-2xl font-bold purple font-serif bg-white rounded-full w-10 h-10 flex items-center justify-center shrink-0">F</span>
  <div>
    <strong class="purple">FreeSurfer</strong><br/>
    Cortical surface reconstruction and anatomical parcellation for source space
  </div>
</div>

<div class="light-purple-bg flex gap-3 items-start">
  <span class="text-2xl font-bold purple font-serif bg-white rounded-full w-10 h-10 flex items-center justify-center shrink-0">B</span>
  <div>
    <strong class="purple">BIDS Tools</strong><br/>
    Brain Imaging Data Structure for standardized data organization
  </div>
</div>

<div class="light-purple-bg flex gap-3 items-start">
  <span class="text-2xl font-bold purple font-serif bg-white rounded-full w-10 h-10 flex items-center justify-center shrink-0">J</span>
  <div>
    <strong class="purple">Jupyter / Python</strong><br/>
    Interactive notebooks for exploratory analysis and pipeline prototyping
  </div>
</div>

<div class="light-purple-bg flex gap-3 items-start">
  <span class="text-2xl font-bold purple font-serif bg-white rounded-full w-10 h-10 flex items-center justify-center shrink-0">G</span>
  <div>
    <strong class="purple">Git / GitHub</strong><br/>
    Version control for all experiment code, scripts, and documentation
  </div>
</div>

</div>

<!--
Here's the software stack that powers everything. MNE-Python is our primary framework — it's a comprehensive open-source package for MEG and EEG analysis. We also use FieldTrip for certain MATLAB-based analyses, particularly beamforming and connectivity.

FreeSurfer handles the MRI side — reconstructing cortical surfaces from structural scans so we can project MEG sources onto individual brain anatomy. BIDS Tools ensure all our data is organized according to the Brain Imaging Data Structure standard, which is increasingly required by journals and funding agencies.

Everything runs in Jupyter notebooks for transparency, and it's all version-controlled with Git and GitHub. If you're from a core that uses similar tools — Python, MATLAB, or BIDS — there's likely common ground for sharing methods and best practices.
-->

---
layout: two-cols
---

# GitHub-Driven Documentation

`<span class="text-sm text-gray-500">`Every protocol, script, and pipeline is version-controlled and publicly documented

<div class="mt-4 space-y-1 text-sm">

**neurowaves.readthedocs.io**

- Lab Overview & General Policies
- MEG KIT System Technical Documentation
- Training Materials & Certification
- Operational Protocols & SOPs
- Analysis Pipeline Gallery
- MEG Operations & Maintenance
- Troubleshooting Guides

</div>

::right::

<div class="ml-6 mt-8 space-y-3 text-sm">

<div class="light-purple-bg">
  <strong class="purple">Reproducibility</strong><br/>
  Every analysis step tracked and replicable
</div>

<div class="light-purple-bg">
  <strong class="purple">Onboarding</strong><br/>
  New members get up to speed with comprehensive guides
</div>

<div class="light-purple-bg">
  <strong class="purple">Transparency</strong><br/>
  Methods open for review and improvement
</div>

<div class="light-purple-bg">
  <strong class="purple">Continuity</strong><br/>
  Knowledge persists beyond individual researchers
</div>

</div>

<!--
This is something I'm particularly proud of. We've built a comprehensive documentation site at neurowaves.readthedocs.io that covers everything — from high-level lab policies down to step-by-step troubleshooting guides.

Why does this matter? Four reasons. Reproducibility: when everything is documented and version-controlled, anyone can replicate our work. Onboarding: a new student or postdoc can get up to speed by reading the docs instead of relying on tribal knowledge. Transparency: our methods are open for anyone to review, critique, and improve. And continuity: when someone leaves the lab, the knowledge doesn't leave with them.

This is actually something I think could benefit every CTP core. Imagine if each core had a ReadTheDocs-style knowledge base. New staff could onboard faster, methods would be preserved, and we could cross-reference each other's documentation. I'd be happy to help any core set this up — the infrastructure is straightforward once you have the workflow in place.
-->

---

# From Data to Publication

<div class="grid grid-cols-5 gap-2 mt-6 text-center text-sm">

<div class="light-purple-bg">
  <div class="text-white bg-[#57068c] rounded-full w-8 h-8 flex items-center justify-center mx-auto mb-2 font-bold">1</div>
  <strong class="purple">Experiment Design</strong><br/>
  <span class="text-xs">Paradigm coding in Python/PsychoPy, version-controlled</span>
</div>

<div class="light-purple-bg">
  <div class="text-white bg-[#6E2A9E] rounded-full w-8 h-8 flex items-center justify-center mx-auto mb-2 font-bold">2</div>
  <strong class="purple">Data Collection</strong><br/>
  <span class="text-xs">KIT/OPM recording, BIDS conversion, automated QC</span>
</div>

<div class="light-purple-bg">
  <div class="text-white bg-[#8C4FBB] rounded-full w-8 h-8 flex items-center justify-center mx-auto mb-2 font-bold">3</div>
  <strong class="purple">Analysis</strong><br/>
  <span class="text-xs">Documented pipelines, Jupyter notebooks, parametrized scripts</span>
</div>

<div class="light-purple-bg">
  <div class="text-white bg-[#57068c] rounded-full w-8 h-8 flex items-center justify-center mx-auto mb-2 font-bold">4</div>
  <strong class="purple">Results</strong><br/>
  <span class="text-xs">Automated figures, statistical reports, reproducible outputs</span>
</div>

<div class="light-purple-bg">
  <div class="text-white bg-[#E88D00] rounded-full w-8 h-8 flex items-center justify-center mx-auto mb-2 font-bold">5</div>
  <strong class="gold">Publication</strong><br/>
  <span class="text-xs">Preprints, papers, shared code & data, open datasets</span>
</div>

</div>

<div class="mt-6 light-purple-bg border-l-4 border-amber-500 text-sm">
  <strong>Our goal:</strong> every finding should be traceable from raw data to published figure, with every processing step documented and reproducible.
</div>

<!--
This slide summarizes our philosophy in one picture. The entire pipeline from experiment design to publication is traceable and reproducible.

It starts with experiment design in Python using PsychoPy, all version-controlled. Data collection follows our standardized protocols with automatic BIDS conversion and quality control. Analysis uses documented, parametrized pipelines in Jupyter notebooks. Results — figures, statistics — are generated programmatically, not by hand. And when we publish, the code and data go public too.

The gold standard we aim for: if you read one of our papers, you should be able to download our code, run it on our shared data, and reproduce every single figure. That level of transparency is increasingly demanded by top journals and funding agencies, and it's something that sets NYUAD's research apart.
-->

---

# Collaboration Opportunities

`<span class="text-sm text-gray-500">`How the MEG core can work with your research and facilities

<div class="grid grid-cols-2 gap-4 mt-4 text-sm">

<div class="light-purple-bg">
  <strong class="purple">Multi-Modal Integration</strong><br/>
  Combine MEG with MRI, fMRI, or other imaging modalities from fellow CTP cores for comprehensive brain mapping
</div>

<div class="light-purple-bg">
  <strong class="purple">Shared Methods Development</strong><br/>
  Cross-pollinate analysis techniques, signal processing, and data management best practices across cores
</div>

<div class="light-purple-bg">
  <strong class="purple">Joint Grant Applications</strong><br/>
  Leverage multi-core capabilities for competitive funding proposals demonstrating NYUAD's research infrastructure
</div>

<div class="light-purple-bg">
  <strong class="purple">Pilot Studies</strong><br/>
  Quick-turnaround pilot measurements for researchers exploring whether MEG could complement their work
</div>

</div>

<!--
Now let me talk about where I see opportunities for collaboration across the CTP.

Multi-modal integration is the big one. MEG combined with MRI or fMRI gives you the full picture — spatial precision from MRI and temporal precision from MEG. If your core handles MRI, there's a natural synergy there.

Methods development is another area. Many of the signal processing, data management, and statistical techniques we use aren't specific to MEG. If your core deals with time-series data, imaging data, or large datasets, we likely have overlapping challenges and could learn from each other.

Joint grants are increasingly powerful when you can show a multi-core, multi-modal approach. And for any researchers who are curious about MEG, we offer pilot studies — a quick, low-commitment way to see if MEG could add value to their research.
-->

---
layout: two-cols
---

# KIT Collaboration

`<span class="text-sm text-gray-500">`Joint research with Kanazawa Institute of Technology, Japan

<div class="mt-4 space-y-3 text-sm">

<div class="light-purple-bg">
  <strong class="purple">SQUID-MEG System</strong><br/>
  Eagle Technology / KIT provided and installed the 208-channel SQUID system at NYUAD
</div>

<div class="light-purple-bg">
  <strong class="purple">Phantom Development</strong><br/>
  KIT's dry-type phantom with 50 triangular coils for controlled MEG validation studies
</div>

<div class="light-purple-bg">
  <strong class="purple">Spherical Coil Array</strong><br/>
  16-coil calibration device originally designed for SQUID, now validated for OPM systems
</div>

<div class="light-purple-bg">
  <strong class="purple">Joint Publications</strong><br/>
  Two peer-reviewed papers (Sensors 2025, IEEE Sensors Journal 2025) from this collaboration
</div>

</div>

::right::

<div class="ml-6 mt-8">
  <img src="/images/kit-logo.png" class="h-12 mb-4" />

<div class="space-y-3 text-sm">
    <div class="light-purple-bg">
      <strong class="purple">Dr. Daisuke Oyama</strong><br/>
      KIT — SQUID-MEG system design, phantom development
    </div>
    <div class="light-purple-bg">
      <strong class="purple">Dr. Yoshiaki Adachi</strong><br/>
      KIT — Sensor array geometry, calibration methods
    </div>
    <div class="light-purple-bg">
      <strong class="purple">Dr. Gen Uehara</strong><br/>
      KIT — Sensor instrumentation and hardware
    </div>
    <div class="light-purple-bg">
      <strong class="purple">Dr. Hadi Zaatiti</strong><br/>
      NYUAD — OPM operation, comparative study design
    </div>
  </div>
</div>

<!--
Our collaboration with KIT in Japan has been foundational. They're the ones who built our SQUID system and provided the specialized phantom and calibration equipment that made our comparative studies possible.

The partnership has already produced two peer-reviewed publications — the SQUID versus OPM comparison in Sensors, and the OPM calibration paper in IEEE Sensors Journal. Both were truly collaborative efforts where KIT brought decades of sensor expertise and we brought the OPM system and the unique dual-system environment.

On the right you can see the team. Dr. Oyama led the SQUID side and phantom development. Dr. Adachi and Dr. Uehara contributed sensor geometry and calibration expertise. And from our side, I handled the OPM operations and designed the comparative study protocols.

This kind of international partnership is exactly what makes NYUAD research competitive on the world stage.
-->

---

# Epilepsy Research with Cleveland Clinic

`<span class="text-sm text-gray-500">`NYUAD + Cleveland Clinic Abu Dhabi — Multi-modal neuroimaging of refractory focal epilepsy

<div class="grid grid-cols-2 gap-4 mt-4 text-sm">

<div class="light-purple-bg border-l-4 border-amber-500">
  <strong class="gold">Study Overview</strong><br/>
  Observational study mapping abnormal brain dynamics in adults with medically refractory focal epilepsy referred from CCAD. Multi-modal imaging battery: MEG, EEG, structural MRI, fMRI, diffusion tractography, and simultaneous EEG-fMRI.
</div>

<div class="light-purple-bg border-l-4 border-amber-500">
  <strong class="gold">Study Details</strong><br/>
  <strong>PI:</strong> Prof. David Melcher (NYUAD)<br/>
  <strong>Duration:</strong> 3 years (Oct 2025 – Oct 2028)<br/>
  <strong>Sites:</strong> NYUAD + Cleveland Clinic Abu Dhabi<br/>
  <strong>IRB:</strong> Abu Dhabi Department of Health approved
</div>

</div>

<div class="grid grid-cols-2 gap-4 mt-4 text-sm">

<div class="light-purple-bg">
  <strong class="purple">Research Team</strong><br/>
  <strong>NYUAD:</strong> Prof. Melcher, Dr. Abdullah, Prof. Sreenivasan, Prof. Rokers, Dr. Zaatiti, Dr. Zhang, H. Paterson<br/>
  <strong>CCAD:</strong> Dr. Roser, Dr. Achi, Dr. Haykal, Dr. Fahoum
</div>

<div class="light-purple-bg">
  <strong class="purple">Key Objectives</strong><br/>
  Identify spatiotemporal biomarkers of seizure onset · Compare sensitivity of MEG vs EEG vs fMRI · Map epileptic network organization and propagation · Inform future surgical strategies
</div>

</div>

<!--
This is our newest and most ambitious collaboration — a three-year clinical study with Cleveland Clinic Abu Dhabi on refractory focal epilepsy.

The study focuses on patients whose epilepsy doesn't respond to medication and who are being evaluated for surgical intervention. These patients are referred from CCAD to our facility for a comprehensive multi-modal imaging battery — MEG, EEG, structural MRI, fMRI, diffusion tractography, and simultaneous EEG-fMRI. That combination gives us multiple windows into the epileptic brain.

The PI is Professor David Melcher from NYUAD, and the team spans both institutions — neuroscientists and engineers on our side, neurologists and epileptologists from Cleveland Clinic. The study is IRB-approved through the Abu Dhabi Department of Health and runs from October 2025 through 2028.

Our key objectives are to identify spatiotemporal biomarkers of seizure onset, directly compare the sensitivity of MEG versus EEG versus fMRI for localizing epileptic foci, map how seizure activity propagates through brain networks, and ultimately inform surgical planning. This is a direct clinical application of our MEG capabilities.
-->

---
layout: two-cols
---

# CTP Knowledge Exchange Series

`<span class="text-sm text-gray-500">`A proposal for learning from each other

<div class="mt-4 space-y-2 text-sm">

**Talk Format**

<div class="light-purple-bg flex gap-2 items-start">
  <span class="text-white bg-[#57068c] rounded-full w-6 h-6 flex items-center justify-center shrink-0 text-xs font-bold">1</span>
  <div><strong>30-Minute Presentation</strong> — Each CTP member presents their core's capabilities</div>
</div>

<div class="light-purple-bg flex gap-2 items-start">
  <span class="text-white bg-[#57068c] rounded-full w-6 h-6 flex items-center justify-center shrink-0 text-xs font-bold">2</span>
  <div><strong>Research Deep-Dive</strong> — Machines, methods, data, and most interesting findings</div>
</div>

<div class="light-purple-bg flex gap-2 items-start">
  <span class="text-white bg-[#57068c] rounded-full w-6 h-6 flex items-center justify-center shrink-0 text-xs font-bold">3</span>
  <div><strong>Q&A Session</strong> — Open discussion to explore synergies and collaboration</div>
</div>

</div>

::right::

<div class="ml-6 mt-12 space-y-2 text-sm">

**Beyond the Talks**

<div class="light-purple-bg">
  <strong class="purple">AI-Powered Workflows</strong><br/>
  Explore tools that automate documentation, data processing, and reporting
</div>

<div class="light-purple-bg">
  <strong class="purple">Shared Documentation</strong><br/>
  Each core builds a ReadTheDocs-style knowledge base
</div>

<div class="light-purple-bg">
  <strong class="purple">Publication Support</strong><br/>
  Collaborative pathways from collected data to published research
</div>

<div class="light-purple-bg">
  <strong class="purple">Skill Building</strong><br/>
  Cross-training opportunities across CTP specialties
</div>

</div>

<!--
Before I close, I want to put forward a proposal. What we're doing today — this knowledge exchange — I think it should become a regular thing across the CTP.

The format is simple: a 30-minute presentation where each core showcases their capabilities, followed by a research deep-dive into the most interesting work, and then open Q&A focused on finding synergies.

But I think we can go beyond talks. On the right side, I've outlined four initiatives I'd love to explore with you. AI-powered workflows — tools that can automate documentation, data processing, and reporting across our cores. Shared documentation — each core building a ReadTheDocs-style knowledge base, so the collective expertise of the CTP is preserved and accessible. Publication support — creating collaborative pathways from data to publication that span multiple cores. And cross-training — opportunities for CTP staff to learn skills from other specialties.

These aren't just ideas. Our lab has implemented most of these already, and I'm offering to help any core that wants to adopt similar practices.
-->

---
layout: center
class: purple-bg
---

# Thank You

### Let's Build the Future of Brain Research Together

<div class="mt-8 text-left max-w-xl mx-auto">

**NeuroWaves MEG/EEG Laboratory**

BioMedical Imaging Core · Core Technology Platforms · NYUAD Research Institute

<