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
Good morning everyone, and thank you for joining this CTP exchange session. So I am Hadi, and I work at the NeuroWaves MEG/EEG Lab, part of the BioMedical Imaging Core here at NYUAD.

Today w're gona discover the MEG and EEG technologies that we have at NYUAD, what kind of research we do at the lab, the types of projects we have and how do we operate on a daily basis.

0.5 min

-->

---

# Today's Roadmap

<div class="grid grid-cols-1 gap-2 mt-3">

<div class="light-purple-bg flex items-center gap-4" style="padding: 8px 16px;">
  <span class="text-3xl font-bold purple">1</span>
  <div><strong>The NeuroWaves Lab</strong> <br> Who we are, What do we do ? </div>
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

First, I'll introduce the NeuroWaves lab, who we are and what we do. Then I'll walk you through our two MEG systems,  having two different technologies under one roof is actually quite rare and gives us a unique research advantage.

After that, we will summarise the different projects we support, and some results from my own research on the hardware itself. 
Then I'll show you how we work at the lab, w've built a collaborative platform to exchange documentation, code, expertise from the users, reproducible pipelines and automated workflows.
And finally, I'll talk about what's coming next for the lab!

1min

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
So NeuroWaves is the MEG and EEG core facility, within the BioMedical Imaging Core of the CTP. Our mission is to provide researchers at NYUAD with everything they need to run brain imaging experiments using those two technologies.



First, it is special that we have two MEG systems: a conventional SQUID-based system and a next-generation OPM-based system, both housed in the same magnetically shielded room. That's an extremely rare setup worldwide.

Second, we've fostered an open science approach in the lab, so everything we do, including our protocols, our code, and our documentation are publicly available. 

Below you can see our team. I'm Hadi, MEG Research Scientist, with a background in electrical engineering, computer science, embedded systems design and AI,

Haidee is our MRI Instrumentation Specialist, with 25 years of experience in imaging, she pioneers the MEG and EEG training materials and demos and everytime im stuck I shout at her for help.

 Osama Abdullah is my supervisor, gave me trust to lead the lab and had already procured the second MEG system before my hiring, which was a great opportunity for me.


1.5min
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
So what is MEG and EEG, MEG Magnetoencephalography measures the tiny magnetic fields that are generated when neurons in your brain fire. These fields are incredibly small. We're talking femtoteslas, which is about hundreds of million times weaker than the Earth's magnetic field. To detect something that faint, you need extremely sensitive sensors and a magnetically shielded environment.
EEG measures the tiny electric fields in the order of microVolts and requires equally highly sensitive electrodes and proper shielding.

As you can see in the chart on the right, where we plot the temporal resolution on the x axis, and spatial resolution on the y axis, both MEG and EEG has a great temporal resolution in the order of milliseconds.

While MEG has a better spatial resolution, because the magnetic field is more focal than the electric field as it propagates from the brain tissue into the sensors.

Now nothing beats fMRI in terms of spatial localization, but it is worth mentioning that w're not measuring the same thing, while fMRI measures the blood oxygenation level, MEG and EEG are measuring fields

MEG and EEG completely non-invasive and silent, which makes it ideal for studying populations like children or clinical patients.

2min
-->

---

# Two MEG technologies at NYUAD

<MegSensorDemo />

<!--
So as we mentioned, we have two MEG technologies here at NYUAD: a conventional SQUID system pictured here on the left and a next-generation OPM system on the right. While they measure the same underlying they differ fundamentally in how they sense the brain's field. 

Let's start by exploring the SQUID technology first

0.5min

total = 5.5min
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
  <strong class="purple">Preprocessing</strong>: band pass filter 0.1 to 200 Hz with a 50 Hz notch, bad channel interpolation from spatial neighbours, ICA removes ECG, EOG and eyeblinks, HPI tracking corrects head motion, then epoching around stimulus events.
</div>

<div class="grid grid-cols-2 gap-3">

<div>
  <div class="light-purple-bg" style="padding: 4px 8px; margin-bottom: 4px;">
    <strong class="purple text-[11px]"> Evoked Response Field (ERF)</strong>
  </div>

  <svg viewBox="0 0 900 320" preserveAspectRatio="xMidYMid meet" style="width:100%;height:auto;display:block;">
    <rect x="90" y="40" width="770" height="218" rx="4" fill="white" stroke="#ccc" stroke-width="1.2"/>
    <line x1="90" y1="145" x2="860" y2="145" stroke="#e8e8e8" stroke-width="1"/>
    <line x1="220" y1="40" x2="220" y2="258" stroke="#ff3333" stroke-width="1.6" stroke-dasharray="5 3" opacity="0.9"/>
    <polygon points="214,40 226,40 220,48" fill="#ff3333"/>
    <text x="220" y="30" text-anchor="middle" style="font-size: 11px; font-weight: 700; fill: #ff3333;">stimulus</text>
    <polyline points="90,146.9 120,145.4 150,143.9 180,146.9 210,143.9 220,145.4 246,149.8 276,161.4 306,175.9 336,186.1 352,189.0 368,186.1 398,171.6 428,152.7 458,130.9 488,116.3 512,120.7 538,129.4 568,138.1 598,143.9 628,146.9 658,145.4 688,145.4 732,145.4 772,145.4 812,145.4 852,145.4 860,145.4" fill="none" stroke="#57068c" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>
    <circle cx="352" cy="189" r="3.5" fill="#57068c"/>
    <text x="352" y="208" text-anchor="middle" style="font-size: 11px; font-weight: 700; fill: #57068c;">M100</text>
    <circle cx="488" cy="116" r="3.5" fill="#57068c"/>
    <text x="488" y="106" text-anchor="middle" style="font-size: 11px; font-weight: 700; fill: #57068c;">M200</text>
    <text x="220" y="275" text-anchor="middle" style="font-size: 10px; font-weight: 600; fill: #333;">0</text>
    <text x="348" y="275" text-anchor="middle" style="font-size: 10px; font-weight: 600; fill: #333;">100</text>
    <text x="476" y="275" text-anchor="middle" style="font-size: 10px; font-weight: 600; fill: #333;">200</text>
    <text x="604" y="275" text-anchor="middle" style="font-size: 10px; font-weight: 600; fill: #333;">300</text>
    <text x="732" y="275" text-anchor="middle" style="font-size: 10px; font-weight: 600; fill: #333;">400</text>
    <text x="860" y="275" text-anchor="middle" style="font-size: 10px; font-weight: 600; fill: #333;">500</text>
    <text x="475" y="298" text-anchor="middle" style="font-size: 11px; font-weight: 600; fill: #666;">Time (ms)</text>
    <text x="28" y="149" text-anchor="middle" style="font-size: 11px; font-weight: 600; fill: #666;" transform="rotate(-90,28,149)">Amplitude (fT)</text>
  </svg>

  <div class="text-[9px] text-gray-600 mt-1 px-1 leading-snug">
    Averaging trials time locked to a stimulus reveals <strong>M100</strong>, <strong>M200</strong>, and later components. Captures phase locked activity only.
  </div>
</div>

<div class="flex flex-col gap-1">
  <div class="light-purple-bg" style="padding: 3px 8px;">
    <strong class="purple text-[11px]">Frequency domain: α example (time then spectrum)</strong>
  </div>

  <svg viewBox="0 0 920 180" preserveAspectRatio="xMidYMid meet" style="width:100%;height:auto;display:block;">
    <rect x="100" y="30" width="780" height="114" rx="4" fill="white" stroke="#ccc" stroke-width="1"/>
    <line x1="100" y1="87" x2="880" y2="87" stroke="#e8e8e8" stroke-width="1"/>
    <polyline points="100.0,84.0 107.8,72.1 115.6,61.4 123.4,52.9 131.2,47.5 139.0,45.6 146.8,47.5 154.6,52.9 162.4,61.4 170.2,72.1 178.0,84.0 185.8,95.9 193.6,106.6 201.4,115.1 209.2,120.5 217.0,122.4 224.8,120.5 232.6,115.1 240.4,106.6 248.2,95.9 256.0,84.0 263.8,72.1 271.6,61.4 279.4,52.9 287.2,47.5 295.0,45.6 302.8,47.5 310.6,52.9 318.4,61.4 326.2,72.1 334.0,84.0 341.8,95.9 349.6,106.6 357.4,115.1 365.2,120.5 373.0,122.4 380.8,120.5 388.6,115.1 396.4,106.6 404.2,95.9 412.0,84.0 419.8,72.1 427.6,61.4 435.4,52.9 443.2,47.5 451.0,45.6 458.8,47.5 466.6,52.9 474.4,61.4 482.2,72.1 490.0,84.0 497.8,95.9 505.6,106.6 513.4,115.1 521.2,120.5 529.0,122.4 536.8,120.5 544.6,115.1 552.4,106.6 560.2,95.9 568.0,84.0 575.8,72.1 583.6,61.4 591.4,52.9 599.2,47.5 607.0,45.6 614.8,47.5 622.6,52.9 630.4,61.4 638.2,72.1 646.0,84.0 653.8,95.9 661.6,106.6 669.4,115.1 677.2,120.5 685.0,122.4 692.8,120.5 700.6,115.1 708.4,106.6 716.2,95.9 724.0,84.0 731.8,72.1 739.6,61.4 747.4,52.9 755.2,47.5 763.0,45.6 770.8,47.5 778.6,52.9 786.4,61.4 794.2,72.1 802.0,84.0 809.8,95.9 817.6,106.6 825.4,115.1 833.2,120.5 841.0,122.4 848.8,120.5 856.6,115.1 864.4,106.6 872.2,95.9 880.0,84.0" fill="none" stroke="#22863a" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
    <line x1="256" y1="51" x2="256" y2="123" stroke="#22863a" stroke-width="0.8" stroke-dasharray="3 2" opacity="0.55"/>
    <line x1="412" y1="51" x2="412" y2="123" stroke="#22863a" stroke-width="0.8" stroke-dasharray="3 2" opacity="0.55"/>
    <path d="M 256,40 L 412,40" stroke="#22863a" stroke-width="1" fill="none"/>
    <path d="M 256,36 L 256,44" stroke="#22863a" stroke-width="1"/>
    <path d="M 412,36 L 412,44" stroke="#22863a" stroke-width="1"/>
    <text x="334" y="22" text-anchor="middle" style="font-size: 10px; font-weight: 700; fill: #22863a;">T = 100 ms (10 Hz α)</text>
    <text x="100" y="156" text-anchor="middle" style="font-size: 9px; font-weight: 600; fill: #333;">0</text>
    <text x="256" y="156" text-anchor="middle" style="font-size: 9px; font-weight: 600; fill: #333;">100</text>
    <text x="412" y="156" text-anchor="middle" style="font-size: 9px; font-weight: 600; fill: #333;">200</text>
    <text x="568" y="156" text-anchor="middle" style="font-size: 9px; font-weight: 600; fill: #333;">300</text>
    <text x="724" y="156" text-anchor="middle" style="font-size: 9px; font-weight: 600; fill: #333;">400</text>
    <text x="880" y="156" text-anchor="middle" style="font-size: 9px; font-weight: 600; fill: #333;">500</text>
    <text x="490" y="172" text-anchor="middle" style="font-size: 10px; font-weight: 600; fill: #666;">Time (ms)</text>
    <text x="32" y="87" text-anchor="middle" style="font-size: 10px; font-weight: 600; fill: #666;" transform="rotate(-90,32,87)">Amplitude</text>
  </svg>

  <svg viewBox="0 0 920 180" preserveAspectRatio="xMidYMid meet" style="width:100%;height:auto;display:block;">
    <rect x="100" y="30" width="780" height="114" rx="4" fill="white" stroke="#ccc" stroke-width="1"/>
    <rect x="100" y="30" width="246.8" height="114" fill="#fce4ec" opacity="0.55"/>
    <rect x="346.8" y="30" width="123.4" height="114" fill="#fff3cd" opacity="0.55"/>
    <rect x="470.2" y="30" width="86.4" height="114" fill="#d4edda" opacity="0.7"/>
    <rect x="556.6" y="30" width="148.8" height="114" fill="#cce5ff" opacity="0.55"/>
    <rect x="705.4" y="30" width="174.6" height="114" fill="#e1d5e7" opacity="0.55"/>
    <line x1="346.8" y1="30" x2="346.8" y2="144" stroke="#bbb" stroke-width="0.5" stroke-dasharray="3 2"/>
    <line x1="470.2" y1="30" x2="470.2" y2="144" stroke="#bbb" stroke-width="0.5" stroke-dasharray="3 2"/>
    <line x1="556.6" y1="30" x2="556.6" y2="144" stroke="#bbb" stroke-width="0.5" stroke-dasharray="3 2"/>
    <line x1="705.4" y1="30" x2="705.4" y2="144" stroke="#bbb" stroke-width="0.5" stroke-dasharray="3 2"/>
    <text x="223.4" y="22" text-anchor="middle" style="font-size: 11px; font-weight: 700; fill: #c62828;">δ</text>
    <text x="408.4" y="22" text-anchor="middle" style="font-size: 11px; font-weight: 700; fill: #b7791f;">θ</text>
    <text x="513.4" y="22" text-anchor="middle" style="font-size: 11px; font-weight: 700; fill: #22863a;">α</text>
    <text x="631.0" y="22" text-anchor="middle" style="font-size: 11px; font-weight: 700; fill: #0366d6;">β</text>
    <text x="792.8" y="22" text-anchor="middle" style="font-size: 11px; font-weight: 700; fill: #57068c;">γ</text>
    <polyline points="100.0,117.5 106.4,117.6 113.0,117.7 119.6,117.7 126.0,117.8 132.4,117.8 139.0,118.0 145.6,118.1 152.0,118.1 158.4,118.2 165.0,118.3 171.6,118.3 178.0,118.4 184.4,118.6 191.0,118.6 197.6,118.7 204.0,118.8 210.4,118.9 217.0,118.9 223.6,119.0 230.0,119.2 236.4,119.2 243.0,119.3 249.6,119.4 256.0,119.5 262.4,119.5 269.0,119.6 275.6,119.8 282.0,119.8 288.4,119.9 295.0,120.0 301.6,120.1 308.0,120.1 314.4,120.2 321.0,120.4 327.6,120.5 334.0,120.5 340.4,120.6 347.0,120.7 353.6,120.7 360.0,120.8 366.6,121.0 373.0,121.1 379.6,121.1 386.0,121.2 392.4,121.2 399.0,121.1 405.6,121.0 412.0,120.7 418.4,120.1 425.0,119.0 431.6,117.5 438.0,115.1 444.4,111.7 451.0,107.2 457.6,101.3 464.0,94.2 470.4,86.0 477.0,77.3 483.6,68.5 490.0,60.5 496.4,54.1 503.0,49.8 509.6,48.2 516.0,49.7 522.4,53.8 529.0,60.1 535.6,68.2 542.0,77.0 548.4,85.9 555.0,94.3 561.6,101.6 568.0,107.9 574.4,112.7 581.0,116.3 587.6,118.9 594.0,120.7 600.4,121.9 607.0,122.8 613.6,123.1 620.0,123.5 626.4,123.6 633.0,123.7 639.6,123.8 646.0,124.0 652.6,124.0 659.0,124.1 665.4,124.1 672.0,124.1 678.4,124.2 685.0,124.2 691.6,124.3 698.0,124.3 704.4,124.3 711.0,124.4 717.6,124.4 724.0,124.4 730.6,124.6 737.0,124.6 743.6,124.6 750.0,124.7 756.4,124.7 763.0,124.7 769.4,124.7 776.0,124.8 782.4,124.8 789.0,124.8 795.6,124.8 802.0,124.9 808.4,124.9 815.0,124.9 821.6,124.9 828.0,125.0 834.6,125.0 841.0,125.0 847.6,125.0 854.0,125.0 860.4,125.2 867.0,125.2 873.6,125.2 880.0,125.2" fill="none" stroke="#57068c" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
    <circle cx="509.6" cy="48.2" r="3.5" fill="#22863a"/>
    <text x="570" y="50" text-anchor="start" style="font-size: 10px; font-weight: 700; fill: #22863a;">10 Hz peak</text>
    <line x1="518" y1="48.2" x2="568" y2="48" stroke="#22863a" stroke-width="0.8" opacity="0.7"/>
    <text x="100" y="156" text-anchor="middle" style="font-size: 9px; font-weight: 600; fill: #333;">1</text>
    <text x="346.8" y="156" text-anchor="middle" style="font-size: 9px; font-weight: 600; fill: #333;">4</text>
    <text x="470.2" y="156" text-anchor="middle" style="font-size: 9px; font-weight: 600; fill: #333;">8</text>
    <text x="556.6" y="156" text-anchor="middle" style="font-size: 9px; font-weight: 600; fill: #333;">13</text>
    <text x="705.4" y="156" text-anchor="middle" style="font-size: 9px; font-weight: 600; fill: #333;">30</text>
    <text x="880" y="156" text-anchor="middle" style="font-size: 9px; font-weight: 600; fill: #333;">80</text>
    <text x="490" y="172" text-anchor="middle" style="font-size: 10px; font-weight: 600; fill: #666;">Frequency (Hz, log scale)</text>
    <text x="32" y="87" text-anchor="middle" style="font-size: 10px; font-weight: 600; fill: #666;" transform="rotate(-90,32,87)">Power</text>
  </svg>

  <div class="text-[8px] text-gray-600 px-1 leading-snug">
    A 10 Hz α sinusoid (top) becomes a sharp peak inside the α band (bottom).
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
We preprocess the raw signal first: filtering removes drifts and line noise, bad channels are interpolated, ICA removes cardiac, ocular and muscle components, HPI tracking compensates head motion, and we epoch around events.

There is typically two spaces to represent the pre-processed MEG signal, the time domain or frequency domain.

On the left side we have an ERF, this is the raw pre-processed signal measured after averaging the same event multiple times, averaging reduces the SNR, so that's why we make participants repeat the same event multiple times, then we average over the same participant and then across participants to get a nice results.

The frequency bands have been studied and have physiological meanings in the literature, 
So the same MEG signal i just apply a FFt to it, and i can see it in the frequency domain. 
The brain exhibits an oscillatory behavior, and depending on what the brain is doing those bands appear more or less.
The first oscillations ever measured by Berger were the alpha waves, you typically ask a person to close their eyes, and that's it, we can see alpha oscillations in the MEG/EEG signal, when translated into the frequency domain it is a peak at the center of the alpha band around 10 Hz. 

Other bands have been studied and linked to for example:
- dela to deep sleep
- theta to drowsiness and memory encoding
- alpha to relaxed wakefulness and idle visual cortex
- beta to active thinking and motor control
- gamma to perception, attention and neural binding

In the time domain we see how amplitude evolves moment to moment: a 10 Hz rhythm traces a clean sinusoid with a 100 ms period. In the frequency domain, the Welch decomposition converts that trace into a power spectrum, and the same 10 Hz rhythm shows up as a sharp peak inside the alpha band. Each canonical band carries a distinct physiological meaning: delta for deep sleep, theta for drowsiness and memory encoding, alpha for relaxed wakefulness and idle visual cortex, beta for active thinking and motor control, and gamma for perception, attention and neural binding. A complete MEG analysis reports both views.
-->

---

# Two MEG technologies at NYUAD
## Data processing: source localization

<div class="grid grid-cols-2 gap-6 mt-2">

<div class="text-gray-700">

<div class="text-[13px] text-gray-700 mb-3 leading-relaxed">
  We record magnetic fields at <strong class="purple">208 or 96 sensors</strong>. From those recordings, what brain activity produced them?
</div>

<div class="light-purple-bg mb-3" style="padding: 10px 14px;">
  <strong class="purple text-[13.5px]">An analogy</strong><br/>
  <span class="text-[12px] leading-relaxed">Imagine you only see the <strong>shadow</strong> of an object on the ground. Different objects can cast very similar shadows. From the shadow alone, many objects fit.</span>
</div>

<div class="mb-3" style="padding: 10px 14px; background: #FFF5E6; border-radius: 8px; border-left: 4px solid #E88D00;">
  <strong class="gold text-[13.5px]">Source localization</strong><br/>
  <span class="text-[12px] leading-relaxed">The sensor data is the shadow. The cortical activity is the object. We use a head model from the MRI and a few mild assumptions to pick the most plausible source pattern.</span>
</div>

<div class="grid grid-cols-3 gap-2 text-[10px] mt-2">
  <div class="light-purple-bg text-center" style="padding: 6px 6px;"><strong class="purple">Dipole fitting</strong><br/><span class="text-[9px] text-gray-600">focal sources</span></div>
  <div class="light-purple-bg text-center" style="padding: 6px 6px;"><strong class="purple">MNE, sLORETA</strong><br/><span class="text-[9px] text-gray-600">distributed cortex</span></div>
  <div class="light-purple-bg text-center" style="padding: 6px 6px;"><strong class="purple">Beamforming</strong><br/><span class="text-[9px] text-gray-600">LCMV, DICS</span></div>
</div>

</div>

<div class="flex items-center">
<svg viewBox="0 0 520 450" style="width:100%;height:auto;display:block;">
  <defs>
    <linearGradient id="cylGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#E5D6F2"/>
      <stop offset="100%" stop-color="#9A6FC8"/>
    </linearGradient>
    <linearGradient id="cubeFront" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#F2CF7A"/>
      <stop offset="100%" stop-color="#C08A15"/>
    </linearGradient>
  </defs>

  <g>
    <path d="M 50 100 L 50 220 C 50 237, 170 237, 170 220 L 170 100"
          fill="url(#cylGrad)" stroke="#57068c" stroke-width="1.5"/>
    <ellipse cx="110" cy="100" rx="60" ry="18"
             fill="#EEE3F9" stroke="#57068c" stroke-width="1.5"/>
  </g>

  <g>
    <path d="M 340 85 L 400 60 L 485 60 L 425 85 Z"
          fill="#F7E3B0" stroke="#8B5E00" stroke-width="1.5"/>
    <path d="M 340 85 L 425 85 L 425 220 L 340 220 Z"
          fill="url(#cubeFront)" stroke="#8B5E00" stroke-width="1.5"/>
    <path d="M 425 85 L 485 60 L 485 195 L 425 220 Z"
          fill="#B08220" stroke="#8B5E00" stroke-width="1.5"/>
  </g>

  <g stroke="#aaa" stroke-width="0.9" stroke-dasharray="3 3" fill="none" opacity="0.65">
    <line x1="52" y1="228" x2="82" y2="298"/>
    <line x1="168" y1="228" x2="198" y2="298"/>
    <line x1="342" y1="222" x2="362" y2="298"/>
    <line x1="425" y1="222" x2="458" y2="298"/>
  </g>

  <path d="M 80 300 L 200 300 L 220 340 L 100 340 Z"
        fill="#F8F8F8" stroke="#555" stroke-width="1.3"/>
  <path d="M 360 300 L 480 300 L 500 340 L 380 340 Z"
        fill="#F8F8F8" stroke="#555" stroke-width="1.3"/>

  <text x="260" y="150" text-anchor="middle"
        style="font-size: 24px; font-weight: 700; fill: #57068c;">Object</text>
  <text x="260" y="172" text-anchor="middle"
        style="font-size: 11.5px; fill: #666;">cortical source</text>
  <text x="260" y="186" text-anchor="middle"
        style="font-size: 10.5px; font-style: italic; fill: #999;">what we want</text>

  <text x="260" y="320" text-anchor="middle"
        style="font-size: 24px; font-weight: 700; fill: #c62828;">Shadow</text>
  <text x="260" y="337" text-anchor="middle"
        style="font-size: 11.5px; fill: #666;">sensor data</text>

  <g transform="translate(30, 380)">
    <rect x="0" y="0" width="460" height="56" rx="8"
          fill="#FFF5E6" stroke="#E88D00" stroke-width="1.2"/>
    <text x="230" y="22" text-anchor="middle"
          style="font-size: 13px; font-weight: 700; fill: #E88D00;">Same shadow, different objects</text>
    <text x="230" y="42" text-anchor="middle"
          style="font-size: 11px; fill: #444;">From the shadow alone we cannot uniquely recover the object.</text>
  </g>
</svg>
</div>

</div>

<!--
Source localization is the step that takes sensor recordings and tries to recover the brain activity that produced them. The easiest way to understand why this is hard is the shadow analogy on the right. Two very different objects, a cylinder and a cube, can cast essentially the same shadow on the ground. If you only see the shadow, you cannot uniquely recover the object. Our sensor data is the shadow, the cortical activity is the object, and many source patterns can explain any given recording. To break the ambiguity we use the individual MRI head model and mild assumptions about where and how brain activity lives on the cortex. Depending on the question we pick one of three families: dipole fitting for focal sources like epileptic spikes, distributed estimates like MNE or sLORETA for broader cortical dynamics, or beamforming when we want to focus on a specific location or frequency.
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

# Projects and Collaborations
## Current research portfolio on the MEG platform

<div class="text-[10px] text-gray-600 mb-2 leading-snug">
  <strong class="purple">19</strong> active or planned projects &nbsp;·&nbsp; <strong class="purple">10</strong> principal investigators &nbsp;·&nbsp; <strong class="purple">11</strong> current user researchers &nbsp;·&nbsp; spanning Arabic (Emirati and Egyptian), English, Mandarin, Korean, Italian, bilingual populations, pediatric and clinical cohorts.
</div>

<div class="grid grid-cols-12 gap-2">

  <div class="col-span-4 light-purple-bg" style="padding: 8px 10px;">
    <div class="flex items-baseline justify-between mb-1">
      <strong class="purple text-[12.5px]">Cognitive Neuroscience</strong>
      <span class="text-[9px] text-gray-500">6 projects</span>
    </div>
    <div class="text-[9.5px] text-gray-700">
      <div class="py-1 border-b border-purple-200"><strong>Visual Working Memory</strong><br/><span class="text-[8.5px] text-gray-500">Hamkari &nbsp;·&nbsp; PI Melcher &nbsp;·&nbsp; N=20 &nbsp;·&nbsp; planned</span></div>
      <div class="py-1 border-b border-purple-200"><strong>Visual Imagery</strong><br/><span class="text-[8.5px] text-gray-500">Zhang &nbsp;·&nbsp; PI Melcher &nbsp;·&nbsp; N=20 &nbsp;·&nbsp; in progress</span></div>
      <div class="py-1 border-b border-purple-200"><strong>Object Categorization</strong><br/><span class="text-[8.5px] text-gray-500">PI Melcher &nbsp;·&nbsp; N=20 &nbsp;·&nbsp; planned</span></div>
      <div class="py-1 border-b border-purple-200"><strong>HEAL Project</strong><br/><span class="text-[8.5px] text-gray-500">Al Shaali, Enriquez &nbsp;·&nbsp; PI Melcher &nbsp;·&nbsp; N=35 &nbsp;·&nbsp; in progress</span></div>
      <div class="py-1 border-b border-purple-200"><strong>Visual Crowd Perception</strong><br/><span class="text-[8.5px] text-gray-500">Al Shaali, Ezzedine &nbsp;·&nbsp; PI Melcher &nbsp;·&nbsp; N=20 &nbsp;·&nbsp; completed</span></div>
      <div class="py-1"><strong>Working Memory</strong><br/><span class="text-[8.5px] text-gray-500">Satheesh &nbsp;·&nbsp; PI Sreenivasan &nbsp;·&nbsp; N=20 &nbsp;·&nbsp; in progress</span></div>
    </div>
  </div>

  <div class="col-span-5 light-purple-bg" style="padding: 8px 10px;">
    <div class="flex items-baseline justify-between mb-1">
      <strong class="purple text-[12.5px]">Psycholinguistics</strong>
      <span class="text-[9px] text-gray-500">10 projects &nbsp;·&nbsp; 5 languages</span>
    </div>
    <div class="grid grid-cols-2 gap-x-3 text-[9.5px] text-gray-700">
      <div>
        <div class="text-[8.5px] purple font-semibold mb-0.5 tracking-wide">SPROUSE LAB</div>
        <div class="py-0.5 border-b border-purple-200"><strong>Arabic (Emirati)</strong><br/><span class="text-[8.5px] text-gray-500">Elmallah &nbsp;·&nbsp; N=30 &nbsp;·&nbsp; in progress</span></div>
        <div class="py-0.5 border-b border-purple-200"><strong>Arabic (Egyptian)</strong><br/><span class="text-[8.5px] text-gray-500">Elmallah &nbsp;·&nbsp; N=30 &nbsp;·&nbsp; in progress</span></div>
        <div class="py-0.5 border-b border-purple-200"><strong>Mandarin</strong><br/><span class="text-[8.5px] text-gray-500">Elmallah &nbsp;·&nbsp; N=30 &nbsp;·&nbsp; in progress</span></div>
        <div class="py-0.5 border-b border-purple-200"><strong>Korean</strong><br/><span class="text-[8.5px] text-gray-500">Park &nbsp;·&nbsp; N=30 &nbsp;·&nbsp; planned</span></div>
        <div class="py-0.5"><strong>Italian</strong><br/><span class="text-[8.5px] text-gray-500">Cerrone &nbsp;·&nbsp; N=30 &nbsp;·&nbsp; planned</span></div>
      </div>
      <div>
        <div class="text-[8.5px] purple font-semibold mb-0.5 tracking-wide">ALMEIDA LAB</div>
        <div class="py-0.5 border-b border-purple-200"><strong>Arabic and English bilingual</strong><br/><span class="text-[8.5px] text-gray-500">N=36 to 48 &nbsp;·&nbsp; planned</span></div>
        <div class="py-0.5 border-b border-purple-200"><strong>Arabic language</strong><br/><span class="text-[8.5px] text-gray-500">N=36 to 48 &nbsp;·&nbsp; planned</span></div>
        <div class="py-0.5 border-b border-purple-200"><strong>English language</strong><br/><span class="text-[8.5px] text-gray-500">N=TBD &nbsp;·&nbsp; planned</span></div>
        <div class="py-0.5 border-b border-purple-200"><strong>Masked Priming (English)</strong><br/><span class="text-[8.5px] text-gray-500">Alobaidalla &nbsp;·&nbsp; planned</span></div>
        <div class="py-0.5"><strong>Masked Priming (English)</strong><br/><span class="text-[8.5px] text-gray-500">Jemi &nbsp;·&nbsp; planned</span></div>
      </div>
    </div>
  </div>

  <div class="col-span-3 flex flex-col gap-2">
    <div class="light-purple-bg" style="padding: 8px 10px;">
      <div class="flex items-baseline justify-between mb-1">
        <strong class="purple text-[12.5px]">Capstone and Training</strong>
        <span class="text-[9px] text-gray-500">2</span>
      </div>
      <div class="text-[9.5px] text-gray-700">
        <div class="py-0.5 border-b border-purple-200"><strong>Arabic (Emirati) Capstone</strong><br/><span class="text-[8.5px] text-gray-500">Park &nbsp;·&nbsp; PI Sprouse &nbsp;·&nbsp; N=15 &nbsp;·&nbsp; completed</span></div>
        <div class="py-0.5"><strong>Mandarin Capstone</strong><br/><span class="text-[8.5px] text-gray-500">Park &nbsp;·&nbsp; PI Sprouse &nbsp;·&nbsp; N=15 &nbsp;·&nbsp; completed</span></div>
      </div>
    </div>
    <div style="padding: 8px 10px; background: #FFF5E6; border-radius: 8px; border-left: 4px solid #E88D00;">
      <div class="flex items-baseline justify-between mb-1">
        <strong class="gold text-[12.5px]">Clinical Epilepsy</strong>
        <span class="text-[9px] text-gray-500">1 &nbsp;·&nbsp; translational</span>
      </div>
      <div class="text-[9.5px] text-gray-700">
        <div class="py-0.5"><strong>NYUAD and CCAD collaboration</strong><br/><span class="text-[8.5px] text-gray-500">Melcher, Abdullah &nbsp;·&nbsp; PI Melcher &nbsp;·&nbsp; N=7 per year &nbsp;·&nbsp; DOH IRB approved</span></div>
      </div>
    </div>
  </div>

</div>

<!--
This is the current research portfolio on our MEG platform. Nineteen active or planned projects, ten principal investigators, eleven current user researchers. The work cuts across four distinct areas.

On the left, cognitive neuroscience is driven primarily by David Melcher's lab, with Kartik Sreenivasan also contributing. Visual working memory, visual imagery, object categorization, the HEAL project, visual crowd perception, and working memory studies. These projects tap MEG's millisecond timing to study attention, memory, and perception.

In the middle, psycholinguistics is our densest cluster with ten projects across two labs. Jon Sprouse's group runs language studies across Arabic (both Emirati and Egyptian varieties), Mandarin, Korean, and Italian. Diogo Almeida's group focuses on Arabic and English, bilingual populations, and masked priming paradigms. Together they exploit NYUAD's multilingual community for neural studies of speech and reading.

On the right, two Capstone projects provide training opportunities for undergraduates, and the Clinical Epilepsy collaboration with Cleveland Clinic Abu Dhabi is our first translational project. It is DOH IRB approved and will bring seven participants per year once active. This is a preview of where we want the new MEGIN TRIUX neo system to take us: simultaneous EEG and MEG, pediatric capability, and a robust clinical pipeline.
-->

---

# Projects and Collaborations
## SQUID vs OPM comparison project

<div class="grid grid-cols-5 gap-3 mt-1">

<div class="col-span-3 flex flex-col gap-1">

<div>
  <img src="/images/dry_phantom.png" class="rounded shadow-md mx-auto block" style="max-height: 130px; width: auto;" />
  <p class="text-[8.5px] text-gray-500 text-center mt-0.5 leading-tight px-2">Photograph and configuration of the dry type MEG phantom: (a) closeup view of the triangular coil; (b) photograph of the dry type MEG phantom; (c) schematic and dimensions of the phantom.</p>
</div>

<div>
  <img src="/images/source_error.png" class="rounded shadow-md mx-auto block" style="max-height: 140px; width: auto;" />
  <p class="text-[8.5px] text-gray-500 text-center mt-0.5 leading-tight px-2">Source localization error defined as the displacement between the effectual and estimated ECD positions: (a) SQUID MEG system; (b) OPM MEG system (closest position); (c) OPM MEG system (lift off position).</p>
</div>

</div>

<div class="col-span-2 flex flex-col gap-1.5">

<div class="light-purple-bg" style="padding: 6px 9px;">
  <strong class="purple text-[10.5px]">Oyama, D. and Zaatiti, H. (2025)</strong><br/>
  <em class="text-[9.5px] text-gray-700 leading-snug">Phantom Based Approach for Comparing Conventional and Optically Pumped Magnetometer MEG Systems</em><br/>
  <span class="text-[9.5px] text-gray-600">Sensors, 25(7), 2063</span>
</div>

<div class="light-purple-bg" style="padding: 5px 9px;">
  <strong class="purple text-[10.5px]">SQUID vs OPM accuracy</strong><br/>
  <span class="text-[9.5px] text-gray-700 leading-snug">1.07 ± 0.17 mm with 202 SQUID sensors vs 3.48 ± 0.58 mm with 90 OPM sensors at closest position</span>
</div>

<div class="light-purple-bg" style="padding: 5px 9px;">
  <strong class="purple text-[10.5px]">Signal strength</strong><br/>
  <span class="text-[9.5px] text-gray-700 leading-snug">OPM detected 3 to 4 times higher amplitude thanks to on scalp proximity</span>
</div>

<div class="light-purple-bg" style="padding: 5px 9px;">
  <strong class="purple text-[10.5px]">40 vs 90 sensors</strong><br/>
  <span class="text-[9.5px] text-gray-700 leading-snug">A 40 channel SQUID subset reached accuracy comparable to 90 channel OPM</span>
</div>

</div>

</div>

<!--
This slide summarises our first publication in Sensors, 2025: a direct head to head comparison of source localization accuracy between the SQUID and OPM systems at NYUAD.

The top figure shows the dry type MEG phantom we used. An artificial head with precisely positioned current dipoles that simulate brain activity, giving us known ground truth for evaluation. Panel (a) zooms into the triangular coil, (b) is the actual phantom, and (c) shows the schematic with dimensions.

The bottom figure shows the localization error, defined as the displacement between the true dipole position and the estimated equivalent current dipole (ECD) position. Panel (a) is the SQUID system, (b) is OPM at its closest on scalp position, and (c) is OPM with a small lift off from the scalp.

The numbers on the right tell the story. SQUID achieved about 1 millimetre accuracy with 202 sensors. OPM at closest position landed at 3.5 millimetres with 90 sensors. OPM did detect 3 to 4 times higher amplitude thanks to its on scalp proximity, but that advantage did not translate to better localization. A 40 channel subset of SQUID matched 90 channel OPM, showing that sensor count, spatial coverage, and gradiometer design matter more than raw signal strength.
-->

---
layout: two-cols
---


# Projects and Collaborations
## OPM calibration project

<div class="mt-4">

<table class="w-full text-[12px] border-collapse" style="background: white; box-shadow: 0 2px 6px rgba(0,0,0,0.08); border-radius: 6px; overflow: hidden;">
  <thead>
    <tr>
      <th rowspan="2" style="background: #57068c; color: white; padding: 8px 12px; text-align: left; vertical-align: middle; border-bottom: 1px solid #7B2BA8;">Condition</th>
      <th colspan="2" style="background: #57068c; color: white; padding: 8px 12px; text-align: center; border-bottom: 1px solid #7B2BA8;">GOF (mean ± SD)</th>
    </tr>
    <tr>
      <th style="background: #7B2BA8; color: white; padding: 6px 12px; text-align: center; font-weight: 600;">ORG</th>
      <th style="background: #7B2BA8; color: white; padding: 6px 12px; text-align: center; font-weight: 600;">SPH</th>
    </tr>
  </thead>
  <tbody>
    <tr style="background: #F5F0FA;">
      <td style="padding: 7px 12px; color: #333;">Close / 0.01 mA</td>
      <td style="padding: 7px 12px; text-align: center; color: #555;">99.22 ± 0.40%</td>
      <td style="padding: 7px 12px; text-align: center; color: #57068c; font-weight: 600;">99.90 ± 0.05%</td>
    </tr>
    <tr style="background: white;">
      <td style="padding: 7px 12px; color: #333;">Close / 0.1 mA</td>
      <td style="padding: 7px 12px; text-align: center; color: #555;">99.23 ± 0.40%</td>
      <td style="padding: 7px 12px; text-align: center; color: #57068c; font-weight: 600;">99.92 ± 0.04%</td>
    </tr>
    <tr style="background: #F5F0FA;">
      <td style="padding: 7px 12px; color: #333;">Far / 0.01 mA</td>
      <td style="padding: 7px 12px; text-align: center; color: #555;">99.21 ± 0.25%</td>
      <td style="padding: 7px 12px; text-align: center; color: #57068c; font-weight: 600;">99.75 ± 0.12%</td>
    </tr>
    <tr style="background: white;">
      <td style="padding: 7px 12px; color: #333;">Far / 0.1 mA</td>
      <td style="padding: 7px 12px; text-align: center; color: #555;">99.32 ± 0.24%</td>
      <td style="padding: 7px 12px; text-align: center; color: #57068c; font-weight: 600;">99.88 ± 0.08%</td>
    </tr>
  </tbody>
</table>

<p class="text-[10px] text-gray-500 text-center mt-2 leading-snug">Goodness of fit of equivalent current dipole estimates. ORG is the sensor localization function originally implemented in the OPM smart helmet; SPH is the spherical coil array calibration. Close and Far refer to sensor placement on the phantom dome; 0.01 and 0.1 mA are the dipole currents. SPH improves GOF across all four conditions.</p>

</div>

::right::

<div class="ml-6 mt-3 text-sm">

<div class="light-purple-bg mb-2" style="padding: 8px 10px;">
  <strong class="purple text-[11px]">Adachi, Y., Oyama, D., Uehara, G., and Zaatiti, H. (2025)</strong><br/>
  <em class="text-[10px] text-gray-700 leading-snug">Sensor Array Geometry Acquisition by Spherical Coil Array for OPM Based MEG System</em><br/>
  <span class="text-[10px] text-gray-600">IEEE Sensors Journal, 25(22), 41200 to 41208</span>
</div>

<div class="light-purple-bg mb-2" style="padding: 7px 10px;">
  <strong class="purple text-[11px]">Calibration method</strong><br/>
  <span class="text-[10.5px]">A 150 mm spherical array of 16 circular coils replaces the built in smart helmet localization and recovers each OPM position, orientation, and sensitivity from a single calibration recording.</span>
</div>

<div class="light-purple-bg mb-2" style="padding: 7px 10px;">
  <strong class="purple text-[11px]">Two modes, two currents</strong><br/>
  <span class="text-[10.5px]">Close (sensor tips in contact with the phantom dome) and Far (shifted by about 20 mm). Dipole currents of 0.01 and 0.1 mA. 96 OPM sensors in close, 95 in far. 49 ECDs on a dry type phantom.</span>
</div>

<div class="light-purple-bg mb-2 border-l-4 border-amber-500" style="padding: 7px 10px;">
  <strong class="gold text-[11px]">Main result</strong><br/>
  <span class="text-[10.5px]">SPH matches ORG positions within 1 mm but recovers sensor orientations on average 7.2° away from factory values. ECD localization variability drops by about 50% in close mode, confirmed by 95% Bayesian credible intervals.</span>
</div>

</div>

<!--
This is our second publication with KIT, published in IEEE Sensors Journal in November 2025. Yoshiaki Adachi and Daisuke Oyama are the lead authors; I am the last author. The paper asks a very specific question: how accurately does the OPM smart helmet actually know where its own sensors are pointing?

The method is a spherical coil array. A 150 mm dome with 16 precisely positioned circular coils. We place this sphere inside the OPM helmet, drive each coil one by one, and invert the field measurements to recover each sensor's position, orientation, and sensitivity. It was originally validated for SQUID MEG and this paper extends it, for the first time, to OPM.

We tested two sensor placement modes. Close, with the sensor tips touching the phantom, which is the on scalp configuration OPM was designed for. And Far, with a 20 mm gap, which is a useful comparison point. Two dipole currents at 0.01 and 0.1 mA. 96 OPM sensors in close mode, 95 in far (one sensor malfunctioned). 49 equivalent current dipoles on the KIT dry type phantom.

The table shows the goodness of fit of the ECD estimates. Both methods are above 99%, which is expected for a phantom with a known dipolar source, but SPH is consistently higher and tighter. The more interesting result is hidden underneath this table: sensor positions agree within 1 mm between SPH and ORG, but sensor orientations differ by 7.2° on average. That orientation error is what the spherical coil array fixes. In close mode the variability in ECD localization drops by about 50%, which we confirmed with 95% Bayesian credible intervals using Hamiltonian Monte Carlo.

The takeaway: once you put OPM sensors on the scalp, knowing where each sensor points matters as much as knowing where it is. Factory calibration of the smart helmet is good to the millimetre for position but leaves a 7° orientation gap that our spherical coil method closes.
-->

---
layout: two-cols
---

# Projects and Collaborations
## MEG Demo Classes

<span class="text-[11px] text-gray-500">Hands on lab sessions for NYUAD classes</span>

<div class="mt-2 flex flex-col gap-1.5 text-[11px]">

<div class="light-purple-bg" style="padding: 6px 10px;">
  <strong class="purple text-[11.5px]">Cognitive Neuroscience</strong><br/>
  <span class="text-[10.5px]">Oct 2024 &nbsp;·&nbsp; 105 min &nbsp;·&nbsp; Resting state and attention paradigm with live source localization demo</span>
</div>

<div class="light-purple-bg" style="padding: 6px 10px;">
  <strong class="purple text-[11.5px]">Biopsychology</strong><br/>
  <span class="text-[10.5px]">Nov 2024 &nbsp;·&nbsp; 85 min &nbsp;·&nbsp; Resting state and auditory vs visual vs motor experiment with real time analysis</span>
</div>

<div class="light-purple-bg" style="padding: 6px 10px;">
  <strong class="purple text-[11.5px]">Bioengineering</strong><br/>
  <span class="text-[10.5px]">Oct 2025 &nbsp;·&nbsp; 85 min &nbsp;·&nbsp; Full KIT and OPM system tour, resting state and multi sensory experiment</span>
</div>

<div class="light-purple-bg border-l-4 border-amber-500" style="padding: 6px 10px;">
  <strong class="gold text-[11.5px]">What Students Experience</strong><br/>
  <span class="text-[10.5px]">Lab tour &nbsp;·&nbsp; participant preparation and laser scan &nbsp;·&nbsp; live SQUID sensitivity demo &nbsp;·&nbsp; real experiments &nbsp;·&nbsp; on the spot data analysis and discussion</span>
</div>

</div>

::right::

<div class="ml-4 mt-2">
  <img src="/images/demo_class.jpg" class="rounded-lg shadow-lg mx-auto block" style="max-height: 240px; width: auto;" />
  <p class="text-[10px] text-gray-400 mt-1 text-center">Students observe HPI coil placement during a hands on MEG demo class</p>
</div>



<!--
Something I want to highlight that often surprises people: we regularly run hands-on demo classes for NYUAD courses. Several professors bring their students to the lab for an immersive experience.

We've done sessions for Cognitive Neuroscience, Biopsychology, and Bioengineering classes. Each demo is carefully structured: students get a lab tour, watch a real participant being prepared for MEG, see live demonstrations of sensor sensitivity (things like eye blinks and jaw clenches showing up in real time on the sensors), and then we run actual experiments.

The photo on the right shows one of these sessions, with students gathered around watching electrode placement inside the shielded room. After the recording, we analyze the data right there with the students. In the resting state demo, they can see the alpha power increase when the participant closes their eyes. In the auditory-visual experiment, they see auditory cortex light up for sounds and visual cortex for flashes. It's one thing to read about it in a textbook, but seeing your classmate's brain activity appear on screen in real time is a different level of understanding.

These demos are open to any faculty. If you know professors who might be interested, we'd love to set up a session tailored to their course.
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

# Next steps
## Epilepsy Research with Cleveland Clinic

<div class="text-[11px] text-gray-500 mb-1">NYUAD and Cleveland Clinic Abu Dhabi: multi modal neuroimaging of medically refractory focal epilepsy</div>

<div class="grid grid-cols-5 gap-2 text-[10.5px] mt-0.5">

<div class="col-span-3">
  <div class="flex items-center justify-center gap-3">
    <img src="/images/epileptic-spike.svg" class="rounded shadow-md" style="max-height: 125px; width: auto;" alt="Interictal spike on EEG" />
    <img src="/images/CCAD_Logo.png" style="max-height: 95px; width: auto;" alt="Cleveland Clinic Abu Dhabi" />
  </div>
  <p class="text-[9px] text-gray-500 text-center mt-1">Illustrative interictal spike and slow wave complex, right temporal focus. Patients referred from CCAD for multimodal imaging at NYUAD.</p>
</div>

<div class="col-span-2 space-y-1.5">

<div class="light-purple-bg border-l-4 border-amber-500" style="padding: 5px 8px;">
  <strong class="gold">Study Overview</strong><br/>
  Observational study mapping abnormal brain dynamics in adults with medically refractory focal epilepsy referred from CCAD. Imaging battery: MEG, EEG, structural MRI, fMRI, and simultaneous EEG plus fMRI.
</div>

<div class="light-purple-bg border-l-4 border-amber-500" style="padding: 5px 8px;">
  <strong class="gold">Study Details</strong><br/>
  <strong>PI:</strong> Prof. David Melcher (NYUAD)<br/>
  <strong>Duration:</strong> 3 years (Oct 2025 to Oct 2028)<br/>
  <strong>IRB:</strong> Abu Dhabi Department of Health approved
</div>

</div>

</div>

<div class="grid grid-cols-2 gap-2 mt-2 text-[10.5px]">

<div class="light-purple-bg" style="padding: 5px 8px;">
  <strong class="purple">Research Team</strong><br/>
  <strong>NYUAD:</strong> Prof. Melcher, Dr. Abdullah, Prof. Sreenivasan, Prof. Rokers, Dr. Zaatiti, Dr. Zhang, H. Paterson<br/>
  <strong>CCAD:</strong> Dr. Roser, Dr. Achi, Dr. Haykal, Dr. Fahoum
</div>

<div class="light-purple-bg" style="padding: 5px 8px;">
  <strong class="purple">Key Objectives (per IRB protocol)</strong>
  <ol class="mt-0.5 ml-4 list-decimal leading-tight">
    <li>Identify spatiotemporal signatures of ictal and interictal activity</li>
    <li>Compare sensitivity and complementarity of MEG, EEG, fMRI and simultaneous EEG plus fMRI for spontaneous and task evoked signals</li>
    <li>Elucidate large scale network alterations underlying seizure initiation and propagation</li>
  </ol>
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
-->                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          
                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               