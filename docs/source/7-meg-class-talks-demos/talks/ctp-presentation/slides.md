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
/* MegFigure sizing is owned by the component (MegFigure.vue).
   No deck-level overrides here to avoid CSS fights. */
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

First, I'll introduce the NeuroWaves lab, who we are and what we do. Then I'll walk you through our two MEG systems, because having two different technologies under one roof is actually quite rare and gives us a unique research advantage.

After that, I'll share some of our recent research results from two publications. Then I'll show you how we've built a fully reproducible, GitHub-driven workflow, from data collection through to publication. And finally, I'll talk about our collaborations and, most importantly, how we might work together across the CTP.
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

What makes us special is a few things. First, we have two MEG systems: a conventional SQUID-based system and a next-generation OPM-based system, both housed in the same magnetically shielded room. That's an extremely rare setup worldwide and it lets us do direct head-to-head comparisons.

Second, we're deeply committed to open science. Everything we do, including our protocols, our code, and our documentation, lives on GitHub and is published through ReadTheDocs. And third, we have strong international partnerships, with Kanazawa Institute of Technology in Japan and Cleveland Clinic Abu Dhabi, which have already produced published results.

Below you can see our team. I'm Hadi, MEG Research Scientist. I handle the day-to-day MEG operations, data processing, and the OPM system. Haidee Paterson is our MRI Instrumentation Specialist with 25 years of imaging experience. She manages MRI data acquisition and supports our combined MRI-EEG and MEG workflows. And Osama Abdullah is our MRI Physicist who oversees the entire BioMedical Imaging Core, including the 3T Siemens MRI scanner, the MEG lab, and the Small Animal Imaging facility.

On the right you can see one of our OPM recording sessions, showing a participant wearing the flexible OPM helmet inside the shielded room.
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
  <div class="text-sm font-bold purple text-center mb-8">Spatio-Temporal Resolution</div>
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
For those less familiar with MEG, let me give a quick primer. Magnetoencephalography measures the tiny magnetic fields that are generated when neurons in your brain fire. These fields are incredibly small. We're talking femtoteslas, which is about a billion times weaker than the Earth's magnetic field. To detect something that faint, you need extremely sensitive sensors and a magnetically shielded environment.

The key advantage of MEG, as you can see in the chart on the right, is that it sits in a sweet spot: it gives you both excellent temporal resolution, under one millisecond, and good spatial resolution of about 2 to 3 millimeters. That combination is unique. fMRI gives you great spatial resolution but poor timing. EEG gives you great timing but poor spatial accuracy. MEG gives you the best of both worlds.

It's also completely non-invasive and silent, which makes it ideal for studying populations like children or clinical patients.
-->

---

# Two MEG technologies at NYUAD

<MegSensorDemo />

<!--
We have two MEG technologies at NYUAD: a conventional SQUID system and a next-generation OPM system. They share the same underlying physics but differ fundamentally in how they sense the brain's field. Click a card to walk through each path step by step.
-->

---

# Two MEG technologies at NYUAD

## SQUID Operation · 1: The Brain, where the signal originates

<MegFigure step="brain" />

<div class="text-center mt-4 text-sm text-gray-600 max-w-3xl mx-auto">
A localized cortical region activates. MEG signals primarily originate from <strong>sulci</strong>, where current flows <strong>tangentially</strong> to the scalp, producing an external magnetic field detectable outside the head.
</div>

<!--
Let's start the SQUID journey. Neural activity is highly localized. A specific cortical region activates in response to a stimulus or task. MEG is particularly sensitive to activity in sulci because the pyramidal neurons there are oriented tangentially to the scalp, and it's that tangential current orientation that produces a magnetic field escaping the head.
-->

---

# Two MEG technologies at NYUAD

## SQUID Operation · 2: Neurons, how the field is generated

<MegFigure step="neurons" />

<div class="text-center mt-4 text-sm text-gray-600 max-w-3xl mx-auto">
A single neuron produces only a fraction of a femtotesla, far below detector noise. The resulting <strong>~100 fT</strong> field is roughly <strong>500 million times weaker</strong> than Earth's magnetic field, which is why MEG requires heavy magnetic shielding.
</div>

<!--
Zooming in further: each pyramidal neuron has a long apical dendrite, and when postsynaptic currents flow along that dendrite, they produce a tiny magnetic field, following the right-hand rule. Individually the signal is nothing, but tens of thousands of neurons firing synchronously sum to about 100 femtotesla at the scalp. That's the signal we're chasing.
-->

---


# Two MEG technologies at NYUAD

## SQUID Operation · 3: The Sensor, superconducting pickup at 4 K

<MegFigure step="sensor" mode="squid" />

<div class="text-center mt-4 text-sm text-gray-600 max-w-3xl mx-auto">
Two coils wound in opposition, connected in series, form an <strong>axial gradiometer</strong>. The closed superconducting loop threads a <strong>SQUID ring</strong>, whose two <strong>Josephson junctions</strong> convert the flux difference between the coils into voltage. The assembly sits in a liquid helium dewar at 4 K, about 20 mm from the scalp.
</div>

<!--
The SQUID sensor is built around a superconducting pickup coil. It couples the brain's magnetic field into a Josephson junction, a weak superconducting link where the phase of the electron wavefunction is extremely sensitive to flux. The junction converts flux to voltage, which we measure. A compensation coil paired with the pickup rejects uniform environmental noise. The whole assembly lives in a liquid-helium dewar at 4 Kelvin, which is why there's always about a 20-mm gap between the sensor and the scalp.
-->

---

# Two MEG technologies at NYUAD

## SQUID Operation · 4: The Signal, what we record

<MegFigure step="signal" mode="squid" />

<div class="text-center mt-4 text-sm text-gray-600 max-w-3xl mx-auto">
<strong>208 channels</strong>, digitized at <strong>2 kHz</strong>, noise floor <strong>4 fT/√Hz</strong>. The classic M100/M200 evoked response emerges after averaging. Ultra-low noise, fixed sensor position.
</div>

<!--
The output of every SQUID channel is digitized at 2 kHz, and we have 208 channels spread across the helmet. The noise floor is about 4 fT per root-Hz, the cleanest in the field. After averaging across trials, we see the classic evoked components: M100 around 100 ms post-stimulus, M200 around 200 ms. In MEG we label the components M rather than N or P, because field polarity depends on source orientation, not on any inherent sign of the response. The trade-off: the sensor sits 20 mm from the scalp, which reduces the signal amplitude reaching it.

That's the SQUID story. Now let's see how OPM solves the same problem differently.
-->

---

# Two MEG technologies at NYUAD

## OPM Operation · 1: The Brain, same neural source

<MegFigure step="brain" />

<div class="text-center mt-4 text-sm text-gray-600 max-w-3xl mx-auto">
Same physics, same source. Cortex activates, fields emerge from sulci. <strong>What changes is how we sense them.</strong>
</div>

<!--
The brain doesn't care what sensor we're using. Same cortical activation, same physics, same signal source. The difference is entirely in the sensing technology.
-->

---

# Two MEG technologies at NYUAD

## OPM Operation · 2: Neurons, same pyramidal source

<MegFigure step="neurons" />

<div class="text-center mt-4 text-sm text-gray-600 max-w-3xl mx-auto">
Synchronous postsynaptic currents, ~100 fT magnetic field, right-hand rule. The signal is identical. <strong>OPM sensors just sit closer to it.</strong>
</div>

<!--
Same story at the neural level: tens of thousands of pyramidal neurons, postsynaptic currents along apical dendrites, 100 fT field. The key OPM advantage appears at the sensor: because OPMs work at room temperature, they can sit directly on the scalp, 3-4× closer to the source than SQUIDs.
-->

---


# Two MEG technologies at NYUAD

## OPM Operation · 3: The Sensor, atomic magnetometer at room temp

<MegFigure step="sensor" mode="opm" />

<div class="text-center mt-4 text-sm text-gray-600 max-w-3xl mx-auto">
A <strong>795 nm laser</strong> aligns <strong>Rb-87</strong> electron spins inside a vapor cell. The brain's field causes the spins to <strong>precess</strong>, which changes light absorption. A <strong>photodetector</strong> reads the change, all at <strong>room temperature, directly on the scalp</strong>.
</div>

<!--
Here's the OPM trick. Inside a small vapor cell we have rubidium-87 atoms. A 795-nanometer laser optically pumps them, aligning all their electron spins in one direction. When the brain's magnetic field arrives, it causes the spins to precess around it, and the degree of precession changes how much of the laser light gets absorbed. A photodetector on the other side measures that change in transmitted light intensity. Because this all works at room temperature, there's no cryogenic dewar. The sensor sits directly on the scalp in a soft helmet.
-->

---

# Two MEG technologies at NYUAD

## OPM Operation · 4: The Signal, stronger but noisier

<MegFigure step="signal" mode="opm" />

<div class="text-center mt-4 text-sm text-gray-600 max-w-3xl mx-auto">
<strong>96 channels</strong>, digitized at <strong>5 kHz</strong>, noise floor <strong>12 fT/√Hz</strong>. On-scalp placement gives <strong>3-4× stronger signal</strong>, but higher intrinsic sensor noise. Wearable, room-temperature, head-motion-tolerant.
</div>

<!--
The OPM output is digitized at 5 kHz across 96 channels. The intrinsic noise is higher, at 12 fT per root-Hz versus the SQUID's 4, but because OPMs sit directly on the scalp, the signal amplitude they see is 3 to 4 times larger. In SNR terms that roughly cancels out. What you really get with OPM is wearability. Participants can move their head, we can scan children, we can scan in naturalistic tasks. That's the game-changer.
-->

---

# Two MEG technologies at NYUAD

## Lab space and Magnetically Shielded Room (MSR)

<div class="grid grid-cols-2 gap-4 mt-1">

<div>
  <img src="/images/MSR_outside.jpg" class="rounded-lg shadow-md w-full h-48 object-cover" />
  <p class="text-xs text-gray-400 mt-0.5 text-center">MSR, a view from outside</p>
</div>

<div>
  <img src="/images/renovation_MEG.jpg" class="rounded-lg shadow-md w-full h-48 object-cover" />
  <p class="text-xs text-gray-400 mt-0.5 text-center">MEG lab during renovation</p>
</div>

</div>

<div class="mt-2 text-xs text-gray-700 text-center px-6 leading-snug">
The <strong class="purple">Magnetically Shielded Room (MSR)</strong> built from multiple layers of <strong>mu-metal</strong> (high-permeability Ni-Fe alloy) and <strong>aluminum</strong>. Together these attenuate external magnetic noise by roughly <strong>six orders of magnitude</strong>, essential because the brain's fields (~100 fT) are a <em>100 million times weaker</em> than Earth's field. Today, both SQUID-MEG and OPM-MEG systems operate inside.
</div>

<div class="mt-2 grid grid-cols-3 gap-2 text-xs">
  <div class="light-purple-bg text-center" style="padding: 6px 8px;">
    <strong class="purple">Location</strong><br/>
    NYUAD · A2-008<br/>
    <span class="text-gray-500">BioMedical Imaging Core</span>
  </div>
  <div class="light-purple-bg text-center" style="padding: 6px 8px;">
    <strong class="purple">Shielding</strong><br/>
    Mu-metal + aluminum<br/>
    <span class="text-gray-500">multi-layer construction</span>
  </div>
  <div class="light-purple-bg text-center" style="padding: 6px 8px;">
    <strong class="purple">Noise reduction</strong><br/>
    ~10⁶× attenuation<br/>
    <span class="text-gray-500">DC to kHz range</span>
  </div>
</div>

<!--
Here's our facility. On the left you see the MSR from outside, a steel-clad room-within-a-room. On the right, the lab during its MEG installation phase, giving you a sense of the scale and the sensor arrays going in.

The MSR is absolutely central to what we do. It's built from multiple layers of mu-metal (a nickel-iron alloy with extremely high magnetic permeability that redirects low-frequency static fields around the room), combined with aluminum layers that cancel higher-frequency AC fields via induced eddy currents. Together these give us about six orders of magnitude of attenuation across the relevant frequency range.

That matters because brain magnetic fields are around 100 femtotesla, a billion times weaker than Earth's static field. Without the MSR, every passing elevator, every AC power line, every vehicle in the parking lot would drown out the signal. Inside, we're quiet enough to actually listen to the brain.

You'll find us in A2-008, part of the BioMedical Imaging Core, and inside that room both our SQUID and our OPM systems live side by side, which is the setup that makes direct comparisons between the two technologies possible.
-->

---
layout: two-cols
---

# Two MEG technologies at NYUAD
## SQUID-MEG: The KIT System

<span class="text-sm text-gray-500">Eagle Technology / Kanazawa Institute of Technology</span>

<div class="-mt-1 space-y-1 text-xs pb-6">

<div class="light-purple-bg" style="padding: 6px 10px;">
  <strong class="purple">208 SQUID Sensors</strong><br/>
  First-order axial gradiometers for measuring brain magnetic fields
</div>

<div class="light-purple-bg" style="padding: 6px 10px;">
  <strong class="purple">16 Magnetometers </strong><br/>
  SQUID magnetometers for environmental noise suppression
</div>

<div class="light-purple-bg" style="padding: 6px 10px;">
  <strong class="purple">Cryogenic Cooling</strong><br/>
  Liquid helium dewar at ~4 K maintaining superconductivity
</div>

<div class="light-purple-bg" style="padding: 6px 10px;">
  <strong class="purple">2 kHz Sampling</strong><br/>
  High-fidelity continuous data acquisition
</div>

<div class="light-purple-bg" style="padding: 6px 10px;">
  <strong class="purple">4 fT/√Hz Noise Floor</strong><br/>
  Ultra-low noise at 180 Hz
</div>

<div class="light-purple-bg" style="padding: 6px 10px;">
  <strong class="purple">12 years old system</strong><br/>
</div>

</div>

::right::

<div class="ml-4 mt-4 mb-6 flex flex-col items-center">
  <img src="/images/kit-helmet.jpg" class="rounded-lg shadow-lg" style="max-height: 340px; width: auto; object-fit: contain;" />
  <p class="text-xs text-gray-400 mt-2 text-center">KIT 208-channel SQUID-MEG system</p>
</div>

<!--
Let me introduce our first system, the SQUID-MEG, built by KIT through Eagle Technology. SQUID stands for Superconducting Quantum Interference Device. This is the gold standard technology that's been used in MEG for decades.

Our system has 208 SQUID sensors arranged as first-order axial gradiometers. That's important because the gradiometer design inherently rejects environmental noise. We also have 16 reference channels for additional noise cancellation.

The sensors must be cooled to about 4 Kelvin using liquid helium to maintain superconductivity. That's one of the operational challenges, but it gives us an incredibly low noise floor of just 4 femtotesla per root-Hertz. The system samples at 2 kHz, giving us excellent temporal resolution.

On the right you can see both systems installed inside our MSR, the OPM on the left side and the SQUID dewar on the right.
-->

---
layout: two-cols
---

# Two MEG technologies at NYUAD
## OPM-MEG: The HEDscan System

<span class="text-sm text-gray-500">FieldLine Medical Inc., Boulder, CO, USA</span>

<div class="-mt-1 space-y-1 text-xs pb-6">

<div class="light-purple-bg border-l-4 border-amber-500" style="padding: 6px 10px;">
  <strong class="gold">96 OPM Sensors</strong><br/>
  Optically pumped magnetometers, no cryogenic cooling required
</div>

<div class="light-purple-bg border-l-4 border-amber-500" style="padding: 6px 10px;">
  <strong class="gold">Flexible Helmet</strong><br/>
  Wearable sensor holder adaptable to individual head shapes
</div>

<div class="light-purple-bg border-l-4 border-amber-500" style="padding: 6px 10px;">
  <strong class="gold">On-Scalp Recording</strong><br/>
  Sensors positioned directly on scalp for higher signal amplitude
</div>

<div class="light-purple-bg border-l-4 border-amber-500" style="padding: 6px 10px;">
  <strong class="gold">5 kHz Sampling</strong><br/>
  High-frequency acquisition for detailed signal capture
</div>

<div class="light-purple-bg border-l-4 border-amber-500" style="padding: 6px 10px;">
  <strong class="gold">Room Temperature</strong><br/>
  No liquid helium, lower operational costs and complexity
</div>

<div class="light-purple-bg border-l-4 border-amber-500" style="padding: 6px 10px;">
  <strong class="gold">2 years old</strong><br/>
</div>

</div>

::right::

<div class="ml-4 mt-4 mb-6 flex flex-col items-center">
  <img src="/images/opm_system_helmet.png" class="rounded-lg shadow-lg" style="max-height: 340px; width: auto; object-fit: contain;" />
  <p class="text-xs text-gray-400 mt-2 text-center">FieldLine HEDscan OPM-MEG helmet</p>
</div>

<!--
Our second system is the HEDscan by FieldLine Medical, which uses Optically Pumped Magnetometers, or OPMs. This is genuinely next-generation technology, and we're one of a handful of labs worldwide that has this system.

The key differences from SQUID: OPMs work at room temperature, with no liquid helium needed. The sensors sit in a flexible, wearable helmet that adapts to each participant's head shape. And critically, because there's no dewar, the sensors sit directly on the scalp. That zero-distance proximity means we detect signals 3 to 4 times stronger than SQUID.

We have 96 OPM channels sampling at 5 kHz. The noise floor is higher than SQUID, at about 12 femtotesla per root-Hertz, but the proximity advantage more than compensates for many applications.

On the right you can see the spherical coil array we use for calibrating the OPM sensors. I'll talk about that calibration work in detail shortly, as it became one of our publications.
-->



---

# Two MEG technologies at NYUAD
## Data processing: preprocessing, time and frequency analysis

<div class="text-[10px] text-gray-700 mb-2 light-purple-bg" style="padding: 5px 10px;">
  <strong class="purple">Preprocessing</strong>: band pass filter 0.1 to 200 Hz with a 50 Hz notch, bad channel interpolation from spatial neighbours, ICA removes ECG, EOG and muscle components, HPI tracking corrects head motion, then epoching around stimulus events.
</div>

<div class="grid grid-cols-2 gap-3">

<div>
  <div class="light-purple-bg" style="padding: 4px 8px; margin-bottom: 4px;">
    <strong class="purple text-[11px]">Time domain, Evoked Response (ERF)</strong>
  </div>

  <svg viewBox="0 0 460 200" preserveAspectRatio="xMidYMid meet" style="width:100%;height:auto;display:block;">
    <rect x="50" y="20" width="390" height="140" rx="3" fill="white" stroke="#ccc" stroke-width="0.8"/>
    <line x1="50" y1="90" x2="440" y2="90" stroke="#e8e8e8" stroke-width="0.6"/>
    <line x1="115" y1="20" x2="115" y2="160" stroke="#ff3333" stroke-width="1.2" stroke-dasharray="3 2" opacity="0.9"/>
    <polygon points="112,20 118,20 115,25" fill="#ff3333"/>
    <text x="115" y="15" text-anchor="middle" fill="#ff3333" font-size="7" font-weight="700">stimulus</text>
    <polyline points="50,91 65,90 80,89 95,91 110,89 115,90 128,93 143,101 158,111 173,118 181,120 188,118 203,108 218,95 233,80 248,70 260,73 273,79 288,85 303,89 318,91 333,90 348,90 370,90 390,90 410,90 430,90 440,90" fill="none" stroke="#57068c" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>
    <circle cx="181" cy="120" r="2" fill="#57068c"/>
    <text x="181" y="134" text-anchor="middle" fill="#57068c" font-size="8" font-weight="700">M100</text>
    <circle cx="248" cy="70" r="2" fill="#57068c"/>
    <text x="248" y="64" text-anchor="middle" fill="#57068c" font-size="8" font-weight="700">M200</text>
    <text x="115" y="173" text-anchor="middle" fill="#333" font-size="7" font-weight="600">0</text>
    <text x="180" y="173" text-anchor="middle" fill="#333" font-size="7" font-weight="600">100</text>
    <text x="245" y="173" text-anchor="middle" fill="#333" font-size="7" font-weight="600">200</text>
    <text x="310" y="173" text-anchor="middle" fill="#333" font-size="7" font-weight="600">300</text>
    <text x="375" y="173" text-anchor="middle" fill="#333" font-size="7" font-weight="600">400</text>
    <text x="440" y="173" text-anchor="middle" fill="#333" font-size="7" font-weight="600">500</text>
    <text x="245" y="190" text-anchor="middle" fill="#666" font-size="8" font-weight="600">Time (ms)</text>
    <text x="18" y="90" text-anchor="middle" fill="#666" font-size="8" font-weight="600" transform="rotate(-90,18,90)">Amplitude (fT)</text>
  </svg>

  <div class="text-[9px] text-gray-600 mt-1 px-1 leading-snug">
    Averaging trials time locked to a stimulus reveals <strong>M100</strong>, <strong>M200</strong>, and later components. Captures phase locked activity only.
  </div>
</div>

<div class="flex flex-col gap-1">
  <div class="light-purple-bg" style="padding: 3px 8px;">
    <strong class="purple text-[11px]">Frequency domain: α example (time then spectrum)</strong>
  </div>

  <svg viewBox="0 0 460 140" preserveAspectRatio="xMidYMid meet" style="width:100%;height:auto;display:block;">
    <rect x="50" y="20" width="390" height="90" rx="3" fill="white" stroke="#ccc" stroke-width="0.8"/>
    <line x1="50" y1="70" x2="440" y2="70" stroke="#e8e8e8" stroke-width="0.6"/>
    <polyline points="50.0,70.0 53.9,60.1 57.8,51.2 61.7,44.1 65.6,39.6 69.5,38.0 73.4,39.6 77.3,44.1 81.2,51.2 85.1,60.1 89.0,70.0 92.9,79.9 96.8,88.8 100.7,95.9 104.6,100.4 108.5,102.0 112.4,100.4 116.3,95.9 120.2,88.8 124.1,79.9 128.0,70.0 131.9,60.1 135.8,51.2 139.7,44.1 143.6,39.6 147.5,38.0 151.4,39.6 155.3,44.1 159.2,51.2 163.1,60.1 167.0,70.0 170.9,79.9 174.8,88.8 178.7,95.9 182.6,100.4 186.5,102.0 190.4,100.4 194.3,95.9 198.2,88.8 202.1,79.9 206.0,70.0 209.9,60.1 213.8,51.2 217.7,44.1 221.6,39.6 225.5,38.0 229.4,39.6 233.3,44.1 237.2,51.2 241.1,60.1 245.0,70.0 248.9,79.9 252.8,88.8 256.7,95.9 260.6,100.4 264.5,102.0 268.4,100.4 272.3,95.9 276.2,88.8 280.1,79.9 284.0,70.0 287.9,60.1 291.8,51.2 295.7,44.1 299.6,39.6 303.5,38.0 307.4,39.6 311.3,44.1 315.2,51.2 319.1,60.1 323.0,70.0 326.9,79.9 330.8,88.8 334.7,95.9 338.6,100.4 342.5,102.0 346.4,100.4 350.3,95.9 354.2,88.8 358.1,79.9 362.0,70.0 365.9,60.1 369.8,51.2 373.7,44.1 377.6,39.6 381.5,38.0 385.4,39.6 389.3,44.1 393.2,51.2 397.1,60.1 401.0,70.0 404.9,79.9 408.8,88.8 412.7,95.9 416.6,100.4 420.5,102.0 424.4,100.4 428.3,95.9 432.2,88.8 436.1,79.9 440.0,70.0" fill="none" stroke="#22863a" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>
    <line x1="128" y1="40" x2="128" y2="102" stroke="#22863a" stroke-width="0.5" stroke-dasharray="2 2" opacity="0.6"/>
    <line x1="206" y1="40" x2="206" y2="102" stroke="#22863a" stroke-width="0.5" stroke-dasharray="2 2" opacity="0.6"/>
    <path d="M 128,30 L 206,30" stroke="#22863a" stroke-width="0.8" fill="none"/>
    <path d="M 128,27 L 128,33" stroke="#22863a" stroke-width="0.8"/>
    <path d="M 206,27 L 206,33" stroke="#22863a" stroke-width="0.8"/>
    <text x="167" y="26" text-anchor="middle" fill="#22863a" font-size="7" font-weight="700">T = 100 ms (10 Hz α)</text>
    <text x="50" y="122" text-anchor="middle" fill="#333" font-size="6" font-weight="600">0</text>
    <text x="128" y="122" text-anchor="middle" fill="#333" font-size="6" font-weight="600">100</text>
    <text x="206" y="122" text-anchor="middle" fill="#333" font-size="6" font-weight="600">200</text>
    <text x="284" y="122" text-anchor="middle" fill="#333" font-size="6" font-weight="600">300</text>
    <text x="362" y="122" text-anchor="middle" fill="#333" font-size="6" font-weight="600">400</text>
    <text x="440" y="122" text-anchor="middle" fill="#333" font-size="6" font-weight="600">500</text>
    <text x="245" y="135" text-anchor="middle" fill="#666" font-size="7" font-weight="600">Time (ms)</text>
    <text x="18" y="65" text-anchor="middle" fill="#666" font-size="7" font-weight="600" transform="rotate(-90,18,65)">Amplitude</text>
  </svg>

  <svg viewBox="0 0 460 140" preserveAspectRatio="xMidYMid meet" style="width:100%;height:auto;display:block;">
    <rect x="50" y="20" width="390" height="90" rx="3" fill="white" stroke="#ccc" stroke-width="0.8"/>
    <rect x="50" y="20" width="123.4" height="90" fill="#fce4ec" opacity="0.55"/>
    <rect x="173.4" y="20" width="61.7" height="90" fill="#fff3cd" opacity="0.55"/>
    <rect x="235.1" y="20" width="43.2" height="90" fill="#d4edda" opacity="0.7"/>
    <rect x="278.3" y="20" width="74.4" height="90" fill="#cce5ff" opacity="0.55"/>
    <rect x="352.7" y="20" width="87.3" height="90" fill="#e1d5e7" opacity="0.55"/>
    <line x1="173.4" y1="20" x2="173.4" y2="110" stroke="#bbb" stroke-width="0.4" stroke-dasharray="2 2"/>
    <line x1="235.1" y1="20" x2="235.1" y2="110" stroke="#bbb" stroke-width="0.4" stroke-dasharray="2 2"/>
    <line x1="278.3" y1="20" x2="278.3" y2="110" stroke="#bbb" stroke-width="0.4" stroke-dasharray="2 2"/>
    <line x1="352.7" y1="20" x2="352.7" y2="110" stroke="#bbb" stroke-width="0.4" stroke-dasharray="2 2"/>
    <text x="111.7" y="17" text-anchor="middle" fill="#c62828" font-size="8" font-weight="700">δ</text>
    <text x="204.2" y="17" text-anchor="middle" fill="#b7791f" font-size="8" font-weight="700">θ</text>
    <text x="256.7" y="17" text-anchor="middle" fill="#22863a" font-size="8" font-weight="700">α</text>
    <text x="315.5" y="17" text-anchor="middle" fill="#0366d6" font-size="8" font-weight="700">β</text>
    <text x="396.4" y="17" text-anchor="middle" fill="#57068c" font-size="8" font-weight="700">γ</text>
    <polyline points="50.0,92.9 53.2,93.0 56.5,93.1 59.8,93.1 63.0,93.2 66.2,93.2 69.5,93.3 72.8,93.4 76.0,93.4 79.2,93.5 82.5,93.6 85.8,93.6 89.0,93.7 92.2,93.8 95.5,93.8 98.8,93.9 102.0,94.0 105.2,94.1 108.5,94.1 111.8,94.2 115.0,94.3 118.2,94.3 121.5,94.4 124.8,94.5 128.0,94.6 131.2,94.6 134.5,94.7 137.8,94.8 141.0,94.8 144.2,94.9 147.5,95.0 150.8,95.1 154.0,95.1 157.2,95.2 160.5,95.3 163.8,95.4 167.0,95.4 170.2,95.5 173.5,95.6 176.8,95.6 180.0,95.7 183.3,95.8 186.5,95.9 189.8,95.9 193.0,96.0 196.2,96.0 199.5,95.9 202.8,95.8 206.0,95.6 209.2,95.1 212.5,94.2 215.8,92.9 219.0,90.9 222.2,88.1 225.5,84.3 228.8,79.4 232.0,73.5 235.2,66.7 238.5,59.4 241.8,52.1 245.0,45.4 248.2,40.1 251.5,36.5 254.8,35.2 258.0,36.4 261.2,39.8 264.5,45.1 267.8,51.8 271.0,59.2 274.2,66.6 277.5,73.6 280.8,79.7 284.0,84.9 287.2,88.9 290.5,91.9 293.8,94.1 297.0,95.6 300.2,96.6 303.5,97.3 306.8,97.6 310.0,97.9 313.2,98.0 316.5,98.1 319.8,98.2 323.0,98.3 326.3,98.3 329.5,98.4 332.7,98.4 336.0,98.4 339.2,98.5 342.5,98.5 345.8,98.6 349.0,98.6 352.2,98.6 355.5,98.7 358.8,98.7 362.0,98.7 365.3,98.8 368.5,98.8 371.8,98.8 375.0,98.9 378.2,98.9 381.5,98.9 384.7,98.9 388.0,99.0 391.2,99.0 394.5,99.0 397.8,99.0 401.0,99.1 404.2,99.1 407.5,99.1 410.8,99.1 414.0,99.2 417.3,99.2 420.5,99.2 423.8,99.2 427.0,99.2 430.2,99.3 433.5,99.3 436.8,99.3 440.0,99.3" fill="none" stroke="#57068c" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>
    <circle cx="254.8" cy="35.2" r="2.5" fill="#22863a"/>
    <text x="256.7" y="30" text-anchor="middle" fill="#22863a" font-size="7" font-weight="700">10 Hz peak</text>
    <text x="50" y="122" text-anchor="middle" fill="#333" font-size="6" font-weight="600">1</text>
    <text x="173.4" y="122" text-anchor="middle" fill="#333" font-size="6" font-weight="600">4</text>
    <text x="235.1" y="122" text-anchor="middle" fill="#333" font-size="6" font-weight="600">8</text>
    <text x="278.3" y="122" text-anchor="middle" fill="#333" font-size="6" font-weight="600">13</text>
    <text x="352.7" y="122" text-anchor="middle" fill="#333" font-size="6" font-weight="600">30</text>
    <text x="440" y="122" text-anchor="middle" fill="#333" font-size="6" font-weight="600">80</text>
    <text x="245" y="135" text-anchor="middle" fill="#666" font-size="7" font-weight="600">Frequency (Hz, log scale)</text>
    <text x="18" y="65" text-anchor="middle" fill="#666" font-size="7" font-weight="600" transform="rotate(-90,18,65)">Power</text>
  </svg>

  <div class="text-[8px] text-gray-600 px-1 leading-snug">
    A 10 Hz α sinusoid (top) becomes a sharp peak inside the α band (bottom). Welch decomposition splits activity across canonical bands.
  </div>
</div>

</div>

<div class="grid grid-cols-5 gap-1 mt-2 text-[9px] text-center">
  <div style="background:#fce4ec; border-radius: 4px; padding: 4px 3px;">
    <strong style="color:#c62828; font-size: 11px;">δ Delta</strong><br/>
    <span style="color:#555; font-weight:600;">1 to 4 Hz</span><br/>
    <span style="color:#777;">deep sleep, unconscious processes</span>
  </div>
  <div style="background:#fff3cd; border-radius: 4px; padding: 4px 3px;">
    <strong style="color:#b7791f; font-size: 11px;">θ Theta</strong><br/>
    <span style="color:#555; font-weight:600;">4 to 8 Hz</span><br/>
    <span style="color:#777;">drowsiness, memory encoding, meditation</span>
  </div>
  <div style="background:#d4edda; border-radius: 4px; padding: 4px 3px;">
    <strong style="color:#22863a; font-size: 11px;">α Alpha</strong><br/>
    <span style="color:#555; font-weight:600;">8 to 13 Hz</span><br/>
    <span style="color:#777;">relaxed wakefulness, idle visual cortex</span>
  </div>
  <div style="background:#cce5ff; border-radius: 4px; padding: 4px 3px;">
    <strong style="color:#0366d6; font-size: 11px;">β Beta</strong><br/>
    <span style="color:#555; font-weight:600;">13 to 30 Hz</span><br/>
    <span style="color:#777;">active thinking, motor control, focus</span>
  </div>
  <div style="background:#e1d5e7; border-radius: 4px; padding: 4px 3px;">
    <strong style="color:#57068c; font-size: 11px;">γ Gamma</strong><br/>
    <span style="color:#555; font-weight:600;">30 to 80 Hz</span><br/>
    <span style="color:#777;">perception, attention, neural binding</span>
  </div>
</div>

<!--
We preprocess the raw signal first: filtering removes drifts and line noise, bad channels are interpolated, ICA removes cardiac, ocular and muscle components, HPI tracking compensates head motion, and we epoch around events. To read a MEG recording we look at it in two complementary views. In the time domain we see how amplitude evolves moment to moment: a 10 Hz rhythm traces a clean sinusoid with a 100 ms period. In the frequency domain, the Welch decomposition converts that trace into a power spectrum, and the same 10 Hz rhythm shows up as a sharp peak inside the alpha band. Each canonical band carries a distinct physiological meaning: delta for deep sleep, theta for drowsiness and memory encoding, alpha for relaxed wakefulness and idle visual cortex, beta for active thinking and motor control, and gamma for perception, attention and neural binding. A complete MEG analysis reports both views.
-->

---

# Two MEG technologies at NYUAD
## Data processing: source localization

<div class="text-xs text-gray-600 mb-2">From sensors outside the head to estimated activity on the cortical surface.</div>

<div class="grid grid-cols-4 gap-2 text-xs">

<div class="light-purple-bg text-center" style="padding: 8px 10px;">
  <div class="text-white bg-[#57068c] rounded-full w-7 h-7 flex items-center justify-center mx-auto mb-1 font-bold text-xs">1</div>
  <strong class="purple">MRI and head model</strong><br/>
  Individual T1 MRI segmented with FreeSurfer. Boundary Element Model (BEM) surfaces: brain, skull, scalp.
</div>

<div class="light-purple-bg text-center" style="padding: 8px 10px;">
  <div class="text-white bg-[#6E2A9E] rounded-full w-7 h-7 flex items-center justify-center mx-auto mb-1 font-bold text-xs">2</div>
  <strong class="purple">Coregistration</strong><br/>
  Align MEG sensor space to MRI using digitised fiducials (nasion, LPA, RPA) and HPI coils.
</div>

<div class="light-purple-bg text-center" style="padding: 8px 10px;">
  <div class="text-white bg-[#8C4FBB] rounded-full w-7 h-7 flex items-center justify-center mx-auto mb-1 font-bold text-xs">3</div>
  <strong class="purple">Forward model</strong><br/>
  Computes how a dipole anywhere on the cortex would project onto each sensor (the <em>lead field</em>).
</div>

<div class="light-purple-bg text-center border-l-4 border-amber-500" style="padding: 8px 10px;">
  <div class="text-white bg-[#E88D00] rounded-full w-7 h-7 flex items-center justify-center mx-auto mb-1 font-bold text-xs">4</div>
  <strong class="gold">Inverse solution</strong><br/>
  Given sensor data, estimate the most likely cortical activity.
</div>

</div>

<div class="grid grid-cols-3 gap-3 mt-3 text-xs">

<div class="light-purple-bg" style="padding: 8px 12px;">
  <strong class="purple">Dipole fitting</strong><br/>
  Fits one or a few equivalent current dipoles. Best for focal, well modelled sources (e.g. evoked auditory response, epileptic spike).
</div>

<div class="light-purple-bg" style="padding: 8px 12px;">
  <strong class="purple">Distributed: MNE, dSPM, sLORETA</strong><br/>
  Estimates activity at thousands of cortical vertices under an L2 minimum norm prior. Good for distributed cortical dynamics.
</div>

<div class="light-purple-bg" style="padding: 8px 12px;">
  <strong class="purple">Beamforming: LCMV, DICS</strong><br/>
  Adaptive spatial filter passing activity from one point, suppressing everything else. LCMV for time domain, DICS for frequency domain.
</div>

</div>

<div class="mt-2 text-xs text-gray-500">Output: source time courses on the individual or fsaverage cortical surface, used for group level statistics with cluster based permutation testing.</div>

<!--
Source localization answers the question: given the magnetic field recorded at 208 or 96 sensors, what cortical activity most likely produced it? It starts with an individual MRI that FreeSurfer segments into brain, skull, and scalp surfaces. We coregister MEG sensor space to the MRI using fiducial digitisation and HPI coil positions. The forward model computes how a unit dipole anywhere on the cortex would project onto each sensor. Then we solve the inverse problem with one of three approaches: dipole fitting for focal sources like epileptic spikes, distributed estimates like MNE and sLORETA for broader cortical dynamics, or beamforming for adaptive spatial filtering. The output is a source time course on each participant's cortex, which we then map to a common atlas for group statistics.
-->

---

# Two MEG technologies at NYUAD

<div class="text-base text-[#57068c] font-medium -mt-2 mb-1">Source estimates: Visual and Auditory</div>

<div class="text-[10px] text-gray-600 mb-1">
  Drag each slider to scrub through time. Left: visual (checkerboard). Right: auditory (tone). Dataset: ds000248, MNE BIDS pipeline, sub-01.
</div>

<SourceEstimates />

<!--
Each panel shows estimated cortical activity on the inflated brain surface at a given time point. The sliders scrub the epoch from 200 ms before to 500 ms after stimulus onset. On the left, a checkerboard visual stimulus drives occipital activity that later extends into higher visual areas. On the right, a tone produces bilateral activity around auditory cortex. The same analysis pipeline is used on our SQUID and OPM recordings at NYUAD.
-->

---

# Two MEG technologies at NYUAD

## Analysis Pipelines

<span class="text-sm text-gray-500">Modular, reproducible pipelines for both SQUID and OPM data</span>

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
On the analysis side, we've built modular pipelines that work for both SQUID and OPM data. The pipeline starts with preprocessing: filtering, ICA-based artifact rejection, bad channel interpolation, and head movement compensation.

From there, researchers can branch into different analysis streams depending on their question. Source localization uses techniques like beamforming and minimum-norm estimation to map sensor-level signals back onto the brain. Time-frequency analysis reveals oscillatory dynamics. Connectivity analysis maps functional networks.

All of these modules are parametrized and version-controlled. When a researcher runs an analysis, the exact parameters are logged. When they publish, anyone can re-run the same pipeline and get the same results. That's what reproducible neuroscience looks like in practice.
-->

---

# Two MEG technologies at NYUAD
## Data Acquisition Workflow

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

Preparation involves screening participants, placing head position indicator coils, digitizing anatomical landmarks, and demagnetizing the MSR. Recording is the actual measurement. Whether it's resting state or a task paradigm, we're acquiring 208 or 96 channels with continuous head position tracking.

After recording, we immediately do quality checks: reviewing signal-to-noise, identifying bad channels, checking head movement, and screening for artifacts. Only data that passes QC moves to the archival stage, where we convert everything to BIDS format, document all metadata, and store it securely.

Every single step of this workflow is documented on our ReadTheDocs site. A new team member can follow the protocol from start to finish without needing someone looking over their shoulder.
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
Beyond our methodological work, our facility supports a wide range of research applications. Cognitive neuroscience studies benefit from MEG's millisecond timing. You can track how attention shifts, how decisions form, and how language is processed in real time.

Sensory processing research uses evoked fields to study how the brain responds to sounds, images, and touch. Clinical research is a growing area, particularly epilepsy, which I'll discuss in more detail when we get to the Cleveland Clinic collaboration.

We're also seeing interest in brain-computer interfaces, where MEG's real-time capabilities are valuable for decoding neural signals. Language research is particularly relevant at NYUAD given our multilingual community. And OPM's flexible helmet opens up developmental studies with children, which was difficult with the rigid SQUID dewar.

If any of these areas intersect with your work, we'd love to explore how MEG could complement your research.
-->

---
layout: two-cols
---

# Projects and Collaborations
## SQUID vs OPM comparison project

<div class="light-purple-bg text-sm mb-3">
  <strong class="purple">Oyama, D. & Zaatiti, H. (2025)</strong><br/>
  <em>Phantom-Based Approach for Comparing Conventional and Optically Pumped Magnetometer MEG Systems</em>, Sensors, 25(7), 2063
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
Now let me share the results from our first publication. This appeared in Sensors in 2025. This was a direct comparison of source localization accuracy between our SQUID and OPM systems.

We used a dry-type phantom, essentially an artificial head with precisely positioned current dipoles that simulate brain activity. This gave us known ground truth positions to compare against.

The top figure shows the magnetic field distribution maps for the same dipole source, measured by SQUID on the left and OPM on the right. You can immediately see that OPM shows higher field amplitudes. That's the proximity effect.

But look at the source localization results in the bar chart below. SQUID achieved an average displacement error of just 1.07 millimeters with 202 sensors. OPM, even in its closest on-scalp position with 90 sensors, had an error of 3.48 millimeters.

Here's the striking finding: a subset of just 40 SQUID channels achieved comparable accuracy to 90 OPM channels. This tells us that sensor count, spatial coverage, and the gradiometer design all contribute significantly to localization accuracy. Raw signal amplitude alone is not enough.
-->

---
layout: two-cols
---

# Projects and Collaborations
## MEG Demo Classes

<span class="text-sm text-gray-500">Hands-on lab sessions for NYUAD courses</span>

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
Something I want to highlight that often surprises people: we regularly run hands-on demo classes for NYUAD courses. Several professors bring their students to the lab for an immersive experience.

We've done sessions for Cognitive Neuroscience, Biopsychology, and Bioengineering classes. Each demo is carefully structured: students get a lab tour, watch a real participant being prepared for MEG, see live demonstrations of sensor sensitivity (things like eye blinks and jaw clenches showing up in real time on the sensors), and then we run actual experiments.

The photo on the right shows one of these sessions, with students gathered around watching electrode placement inside the shielded room. After the recording, we analyze the data right there with the students. In the resting state demo, they can see the alpha power increase when the participant closes their eyes. In the auditory-visual experiment, they see auditory cortex light up for sounds and visual cortex for flashes. It's one thing to read about it in a textbook, but seeing your classmate's brain activity appear on screen in real time is a different level of understanding.

These demos are open to any faculty. If you know professors who might be interested, we'd love to set up a session tailored to their course.
-->

---
layout: two-cols
---


# Projects and Collaborations
## OPM calibration project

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
Here's how we set up the experiment. The photos show the phantom placed inside each system. Configuration A is the SQUID, where the phantom sits inside the fixed dewar with that inherent 20-millimeter gap. Configuration B is the OPM in its closest position, with sensors right on the phantom surface. And C is OPM with a 20-millimeter lift-off to match the SQUID's distance, which lets us isolate the effect of sensor technology from the effect of proximity.

The phantom itself has 50 triangular coils that generate equivalent current dipoles at known positions. It was developed by our collaborators at KIT specifically for this kind of validation work.

The key takeaway, highlighted in gold, is that the OPM proximity advantage is real. You do get stronger signals. But for source localization, you need the full package: enough sensors, good spatial coverage, proper calibration, and low noise. This insight is actually what motivated our second paper on OPM calibration.
-->

---
layout: two-cols
---

# Projects and Collaborations
## OPM calibration project

<div class="light-purple-bg text-sm mb-3">
  <strong class="purple">Adachi, Y., Oyama, D., Uehara, G. & Zaatiti, H. (2025)</strong><br/>
  <em>Sensor Array Geometry Acquisition by Spherical Coil Array for OPM-Based MEG System</em>, IEEE Sensors Journal, 25(22)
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
Our second publication, in IEEE Sensors Journal, tackled one of the key challenges with OPM systems: knowing exactly where and how each sensor is oriented.

Unlike SQUID systems where the sensors are rigidly fixed in a dewar with precisely machined positions, OPM sensors sit in a flexible helmet. Every time you place it on a different head, the sensor positions and orientations shift slightly. If your source localization algorithm thinks a sensor is pointing one direction when it's actually tilted by 7 degrees, your results will suffer.

Our collaborators at KIT had already developed a spherical coil array for calibrating SQUID systems. We validated that the same device works for OPM. The 3D plot on the left shows the difference: blue dots are the original CAD-based positions, orange are the calibrated positions after spherical coil measurement.

The results were dramatic: ECD localization variability dropped by about 50%, and the goodness of fit improved from 99.22% to 99.90%. This calibration step is now a standard part of our OPM workflow.
-->

---
layout: two-cols
---

# Projects and Collaborations
## KIT Collaboration

<span class="text-sm text-gray-500">Joint research with Kanazawa Institute of Technology, Japan</span>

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
      KIT: SQUID-MEG system design, phantom development
    </div>
    <div class="light-purple-bg">
      <strong class="purple">Dr. Yoshiaki Adachi</strong><br/>
      KIT: Sensor array geometry, calibration methods
    </div>
    <div class="light-purple-bg">
      <strong class="purple">Dr. Gen Uehara</strong><br/>
      KIT: Sensor instrumentation and hardware
    </div>
    <div class="light-purple-bg">
      <strong class="purple">Dr. Hadi Zaatiti</strong><br/>
      NYUAD: OPM operation, comparative study design
    </div>
  </div>
</div>

<!--
Our collaboration with KIT in Japan has been foundational. They're the ones who built our SQUID system and provided the specialized phantom and calibration equipment that made our comparative studies possible.

The partnership has already produced two peer-reviewed publications: the SQUID versus OPM comparison in Sensors, and the OPM calibration paper in IEEE Sensors Journal. Both were truly collaborative efforts where KIT brought decades of sensor expertise and we brought the OPM system and the unique dual-system environment.

On the right you can see the team. Dr. Oyama led the SQUID side and phantom development. Dr. Adachi and Dr. Uehara contributed sensor geometry and calibration expertise. And from our side, I handled the OPM operations and designed the comparative study protocols.

This kind of international partnership is exactly what makes NYUAD research competitive on the world stage.
-->



---

# How we work?
## Software Ecosystem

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
Here's the software stack that powers everything. MNE-Python is our primary framework. It's a comprehensive open-source package for MEG and EEG analysis. We also use FieldTrip for certain MATLAB-based analyses, particularly beamforming and connectivity.

FreeSurfer handles the MRI side, reconstructing cortical surfaces from structural scans so we can project MEG sources onto individual brain anatomy. BIDS Tools ensure all our data is organized according to the Brain Imaging Data Structure standard, which is increasingly required by journals and funding agencies.

Everything runs in Jupyter notebooks for transparency, and it's all version-controlled with Git and GitHub. If you're from a core that uses similar tools (Python, MATLAB, or BIDS), there's likely common ground for sharing methods and best practices.
-->

---
layout: two-cols
---

# How we work?
## GitHub-Driven Documentation

<span class="text-sm text-gray-500">Every protocol, script, and pipeline is version-controlled and publicly documented</span>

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
This is something I'm particularly proud of. We've built a comprehensive documentation site at neurowaves.readthedocs.io that covers everything, from high-level lab policies down to step-by-step troubleshooting guides.

Why does this matter? Four reasons. Reproducibility: when everything is documented and version-controlled, anyone can replicate our work. Onboarding: a new student or postdoc can get up to speed by reading the docs instead of relying on tribal knowledge. Transparency: our methods are open for anyone to review, critique, and improve. And continuity: when someone leaves the lab, the knowledge doesn't leave with them.

This is actually something I think could benefit every CTP core. Imagine if each core had a ReadTheDocs-style knowledge base. New staff could onboard faster, methods would be preserved, and we could cross-reference each other's documentation. I'd be happy to help any core set this up. The infrastructure is straightforward once you have the workflow in place.
-->

---

# How we work?
## From Data to Publication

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

It starts with experiment design in Python using PsychoPy, all version-controlled. Data collection follows our standardized protocols with automatic BIDS conversion and quality control. Analysis uses documented, parametrized pipelines in Jupyter notebooks. Results (figures, statistics) are generated programmatically, not by hand. And when we publish, the code and data go public too.

The gold standard we aim for: if you read one of our papers, you should be able to download our code, run it on our shared data, and reproduce every single figure. That level of transparency is increasingly demanded by top journals and funding agencies, and it's something that sets NYUAD's research apart.
-->

---


# How we work?
## Collaboration Opportunities

<span class="text-sm text-gray-500">How the MEG core can work with your research and facilities</span>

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

Multi-modal integration is the big one. MEG combined with MRI or fMRI gives you the full picture: spatial precision from MRI and temporal precision from MEG. If your core handles MRI, there's a natural synergy there.

Methods development is another area. Many of the signal processing, data management, and statistical techniques we use aren't specific to MEG. If your core deals with time-series data, imaging data, or large datasets, we likely have overlapping challenges and could learn from each other.

Joint grants are increasingly powerful when you can show a multi-core, multi-modal approach. And for any researchers who are curious about MEG, we offer pilot studies, a quick, low-commitment way to see if MEG could add value to their research.
-->

---

# Next steps
## Epilepsy Research with Cleveland Clinic

<div class="flex items-center justify-between mb-1">
  <span class="text-xs text-gray-500">NYUAD and Cleveland Clinic Abu Dhabi: multi modal neuroimaging of refractory focal epilepsy</span>
  <img src="/images/ccad-logo.svg" class="h-10" alt="Cleveland Clinic Abu Dhabi" />
</div>

<div class="grid grid-cols-5 gap-3 text-xs mt-1">

<div class="col-span-3">
  <img src="/images/epileptic-spike.svg" class="rounded shadow-md w-full" alt="Epileptic spike on EEG" />
  <p class="text-[10px] text-gray-500 text-center mt-1">Illustrative interictal spike and slow wave complex, right temporal focus. MEG combined with EEG improves source localization of such discharges.</p>
</div>

<div class="col-span-2 space-y-2">

<div class="light-purple-bg border-l-4 border-amber-500" style="padding: 6px 10px;">
  <strong class="gold">Study Overview</strong><br/>
  Observational study mapping abnormal brain dynamics in adults with medically refractory focal epilepsy referred from CCAD. Imaging battery: MEG, EEG, structural MRI, fMRI, diffusion tractography, simultaneous EEG and fMRI.
</div>

<div class="light-purple-bg border-l-4 border-amber-500" style="padding: 6px 10px;">
  <strong class="gold">Study Details</strong><br/>
  <strong>PI:</strong> Prof. David Melcher (NYUAD)<br/>
  <strong>Duration:</strong> 3 years (Oct 2025 to Oct 2028)<br/>
  <strong>Sites:</strong> NYUAD and Cleveland Clinic Abu Dhabi<br/>
  <strong>IRB:</strong> Abu Dhabi Department of Health approved
</div>

</div>

</div>

<div class="grid grid-cols-2 gap-3 mt-2 text-xs">

<div class="light-purple-bg" style="padding: 6px 10px;">
  <strong class="purple">Research Team</strong><br/>
  <strong>NYUAD:</strong> Prof. Melcher, Dr. Abdullah, Prof. Sreenivasan, Prof. Rokers, Dr. Zaatiti, Dr. Zhang, H. Paterson<br/>
  <strong>CCAD:</strong> Dr. Roser, Dr. Achi, Dr. Haykal, Dr. Fahoum
</div>

<div class="light-purple-bg" style="padding: 6px 10px;">
  <strong class="purple">Key Objectives</strong><br/>
  Identify spatiotemporal biomarkers of seizure onset · Compare sensitivity of MEG vs EEG vs fMRI · Map epileptic network organization and propagation · Inform future surgical strategies
</div>

</div>

<!--
This is our newest and most ambitious collaboration, a three-year clinical study with Cleveland Clinic Abu Dhabi on refractory focal epilepsy.

The study focuses on patients whose epilepsy doesn't respond to medication and who are being evaluated for surgical intervention. These patients are referred from CCAD to our facility for a comprehensive multi-modal imaging battery: MEG, EEG, structural MRI, fMRI, diffusion tractography, and simultaneous EEG-fMRI. That combination gives us multiple windows into the epileptic brain.

The PI is Professor David Melcher from NYUAD, and the team spans both institutions: neuroscientists and engineers on our side, neurologists and epileptologists from Cleveland Clinic. The study is IRB-approved through the Abu Dhabi Department of Health and runs from October 2025 through 2028.

Our key objectives are to identify spatiotemporal biomarkers of seizure onset, directly compare the sensitivity of MEG versus EEG versus fMRI for localizing epileptic foci, map how seizure activity propagates through brain networks, and ultimately inform surgical planning. This is a direct clinical application of our MEG capabilities.
-->


---

# Next steps
## Procurement of a new SQUID system

<div class="text-xs text-gray-500 mb-2">Adding a <strong class="purple">MEGIN TRIUX neo</strong> clinical grade SQUID MEG to complete our triple platform (KIT, OPM, MEGIN) at NYUAD.</div>

<div class="grid grid-cols-3 gap-3 text-xs">

<div class="space-y-2">

<div class="light-purple-bg" style="padding: 6px 10px;">
  <strong class="purple">Why MEGIN</strong><br/>
  Industry standard for clinical MEG in North America, Europe and Japan. FDA cleared and CE marked for pre surgical epilepsy mapping. Adds a clinical pathway that KIT and OPM cannot provide alone.
</div>

<div class="light-purple-bg" style="padding: 6px 10px;">
  <strong class="purple">Sensor configuration</strong><br/>
  <strong>306 channels</strong>: 102 magnetometers and 204 planar gradiometers co located at 102 sites. Combining both sensor types improves source localization and artifact rejection.
</div>

<div class="light-purple-bg" style="padding: 6px 10px;">
  <strong class="purple">Internal Active Shielding (IAS)</strong><br/>
  In helmet compensation coils cancel low frequency drifts and allow high quality recordings even in less ideal magnetic environments.
</div>

</div>

<div class="space-y-2">

<div class="light-purple-bg border-l-4 border-amber-500" style="padding: 6px 10px;">
  <strong class="gold">Key specifications</strong>
  <ul class="mt-1 ml-3 list-disc leading-tight">
    <li>Sampling up to 5 kHz</li>
    <li>Noise floor ≈ 3 fT/√Hz (magnetometers)</li>
    <li>Integrated helium recycler: near zero liquid helium loss</li>
    <li>Maxwell filter and tSSS supported natively</li>
    <li>Integrated 128 channel EEG option</li>
    <li>Clinical reporting software (Elekta Neuromag lineage)</li>
  </ul>
</div>

<div class="light-purple-bg" style="padding: 6px 10px;">
  <strong class="purple">Operational advantages</strong><br/>
  Helium recycling eliminates the recurring cost of liquid helium refills. Remote diagnostics and a global service network reduce downtime.
</div>

</div>

<div class="space-y-2">

<div class="light-purple-bg border-l-4 border-amber-500" style="padding: 6px 10px;">
  <strong class="gold">Research synergies</strong>
  <ul class="mt-1 ml-3 list-disc leading-tight">
    <li><strong>Three way comparison</strong>: KIT axial gradiometers vs MEGIN planar gradiometers plus magnetometers vs OPM on scalp</li>
    <li>Cross validation of source localization methods</li>
    <li>Access to the large MEGIN user community and shared datasets</li>
    <li>Pipeline compatibility with MNE Python out of the box</li>
  </ul>
</div>

<div class="light-purple-bg border-l-4 border-amber-500" style="padding: 6px 10px;">
  <strong class="gold">Clinical impact</strong><br/>
  Enables NYUAD to support Cleveland Clinic Abu Dhabi with <strong>clinically validated</strong> pre surgical MEG for refractory epilepsy, strengthening the NYUAD plus CCAD pipeline.
</div>

<div class="light-purple-bg" style="padding: 6px 10px;">
  <strong class="purple">Timeline</strong><br/>
  Procurement dossier under preparation. Target installation window: 2027. Site works leverage the existing MSR with MEGIN compatible upgrades.
</div>

</div>

</div>

<!--
Our next major capital step is the procurement of a MEGIN TRIUX neo SQUID MEG system. MEGIN is the dominant clinical MEG platform worldwide, FDA cleared and CE marked for pre surgical epilepsy mapping. Adding a MEGIN system complements our KIT and OPM platforms: KIT gives us 208 axial gradiometers, MEGIN gives us 306 channels with co located magnetometers and planar gradiometers, and OPM gives us on scalp wearability. Together they would make NYUAD one of the only sites in the world with all three sensor families under one roof.

The TRIUX neo has a closed cycle helium recycler that essentially eliminates the operational cost of liquid helium refills, which is one of the biggest long term expenses with traditional SQUID systems. It natively supports Maxwell filtering and the tSSS method for movement compensation, and it integrates seamlessly with MNE Python, which is our primary analysis stack.

Beyond the technology, the key strategic reason is the clinical pathway. Our Cleveland Clinic Abu Dhabi collaboration needs a clinically validated MEG for pre surgical epilepsy evaluation. MEGIN is the platform that most epilepsy centers in North America, Europe and Japan use. Acquiring it positions NYUAD to directly support CCAD's clinical workflow while continuing our methodological research on KIT and OPM.

Target installation window is 2027, using our existing magnetically shielded room with appropriate upgrades.
-->

---
layout: center
class: purple-bg
---

# Thank You

### Let's Build the Future of Brain Research Together

<div class="mt-8 text-left max-w-xl mx-auto">

**NeuroWaves MEG/EEG Laboratory**

BioMedical Imaging Core · NYUAD Research Institute

<div class="mt-4 text-sm opacity-90">

Hadi Zaatiti · <a href="mailto:hz3752@nyu.edu" class="text-white underline">hz3752@nyu.edu</a>

Documentation: <a href="https://neurowaves.readthedocs.io" class="text-white underline">neurowaves.readthedocs.io</a>

GitHub: <a href="https://github.com/BioMedicalImaging-Core-NYUAD/neurowaves-lab-documentation" class="text-white underline">BioMedicalImaging-Core-NYUAD/neurowaves-lab-documentation</a>

</div>

</div>

<!--
Thank you for your time. Please reach out if you would like to discuss collaborations, bring a class to the lab for a demo, or explore how MEG could contribute to your research programme.
-->