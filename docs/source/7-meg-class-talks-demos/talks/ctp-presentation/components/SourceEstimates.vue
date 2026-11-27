<template>
  <div class="source-estimates">
    <div class="grid grid-cols-2 gap-4">
      <!-- VISUAL (left) -->
      <div class="panel">
        <div class="panel-header">
          <span class="tag">Source</span>
          <strong>Visual</strong>
          <span class="sub">checkerboard stimulus</span>
        </div>
        <div class="frame">
          <img :src="`${base}source-estimates/visual-${pad(visualIdx)}.webp`"
               alt="Visual source estimate" />
        </div>
        <div class="caption">
          <span class="time-pill" :class="{ 'post': visualTime >= 0 }">
            t = {{ formatTime(visualTime) }} s
          </span>
          <span class="phase">{{ phaseLabel(visualTime) }}</span>
        </div>
        <div class="slider-row">
          <button class="btn" @click="visualIdx = Math.max(0, visualIdx - 1)" aria-label="previous">◀</button>
          <input type="range"
                 :min="0"
                 :max="maxIdx"
                 step="1"
                 v-model.number="visualIdx" />
          <button class="btn" @click="visualIdx = Math.min(maxIdx, visualIdx + 1)" aria-label="next">▶</button>
        </div>
        <div class="axis">
          <span>200 ms pre</span>
          <span>stim</span>
          <span>500 ms post</span>
        </div>
      </div>

      <!-- AUDITORY (right) -->
      <div class="panel">
        <div class="panel-header">
          <span class="tag">Source</span>
          <strong>Auditory</strong>
          <span class="sub">tone stimulus</span>
        </div>
        <div class="frame">
          <img :src="`${base}source-estimates/auditory-${pad(auditoryIdx)}.webp`"
               alt="Auditory source estimate" />
        </div>
        <div class="caption">
          <span class="time-pill" :class="{ 'post': auditoryTime >= 0 }">
            t = {{ formatTime(auditoryTime) }} s
          </span>
          <span class="phase">{{ phaseLabel(auditoryTime) }}</span>
        </div>
        <div class="slider-row">
          <button class="btn" @click="auditoryIdx = Math.max(0, auditoryIdx - 1)" aria-label="previous">◀</button>
          <input type="range"
                 :min="0"
                 :max="maxIdx"
                 step="1"
                 v-model.number="auditoryIdx" />
          <button class="btn" @click="auditoryIdx = Math.min(maxIdx, auditoryIdx + 1)" aria-label="next">▶</button>
        </div>
        <div class="axis">
          <span>200 ms pre</span>
          <span>stim</span>
          <span>500 ms post</span>
        </div>
      </div>
    </div>

  </div>
</template>

<script setup>
import { ref, computed } from 'vue'

// Base URL injected by Vite at build time. It resolves to "/" locally and to
// "/ctp-presentation/" in the NeuroWaves documentation deployment. Using it
// here keeps the runtime template-literal src paths correct in the Slidev deck
// and in the generated Sphinx document view.
const base = import.meta.env.BASE_URL

// Time points (in seconds) for each carousel frame, extracted from the MNE
// BIDS pipeline report for ds000248, sub-01. Both series share the same 51
// time points spanning 200 ms pre-stimulus to 500 ms post-stimulus.
const timeIndex = {
  visual: [-0.2, -0.186, -0.172, -0.158, -0.144, -0.13, -0.116, -0.102, -0.088, -0.074, -0.06, -0.046, -0.032, -0.018, -0.004, 0.01, 0.024, 0.038, 0.052, 0.066, 0.08, 0.094, 0.108, 0.122, 0.136, 0.15, 0.164, 0.178, 0.192, 0.206, 0.22, 0.234, 0.248, 0.262, 0.276, 0.29, 0.304, 0.318, 0.332, 0.346, 0.36, 0.374, 0.388, 0.402, 0.416, 0.43, 0.444, 0.458, 0.472, 0.486, 0.499],
  auditory: [-0.2, -0.186, -0.172, -0.158, -0.144, -0.13, -0.116, -0.102, -0.088, -0.074, -0.06, -0.046, -0.032, -0.018, -0.004, 0.01, 0.024, 0.038, 0.052, 0.066, 0.08, 0.094, 0.108, 0.122, 0.136, 0.15, 0.164, 0.178, 0.192, 0.206, 0.22, 0.234, 0.248, 0.262, 0.276, 0.29, 0.304, 0.318, 0.332, 0.346, 0.36, 0.374, 0.388, 0.402, 0.416, 0.43, 0.444, 0.458, 0.472, 0.486, 0.499],
}

const visualIdx = ref(14)
const auditoryIdx = ref(14)

const maxIdx = computed(() => timeIndex.visual.length - 1)

const visualTime = computed(() => timeIndex.visual[visualIdx.value])
const auditoryTime = computed(() => timeIndex.auditory[auditoryIdx.value])

function pad(n) {
  return String(n).padStart(2, '0')
}

function formatTime(t) {
  const sign = t < 0 ? '-' : '+'
  return sign + Math.abs(t).toFixed(3)
}

function phaseLabel(t) {
  if (t < 0) return 'baseline, before stimulus'
  if (t < 0.08) return 'early sensory response'
  if (t < 0.2) return 'primary cortical response'
  if (t < 0.35) return 'later cortical processing'
  return 'late component, decay'
}
</script>

<style scoped>
.source-estimates {
  width: 100%;
  color: #333;
}
.panel {
  background: #ffffff;
  border: 1px solid #e5e7eb;
  border-radius: 10px;
  padding: 8px 10px 6px 10px;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.04);
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.panel-header {
  display: flex;
  align-items: baseline;
  gap: 8px;
  border-bottom: 1px solid #f1f1f4;
  padding-bottom: 4px;
}
.panel-header strong {
  color: #57068c;
  font-size: 1.05rem;
  letter-spacing: 0.01em;
}
.panel-header .tag {
  font-size: 0.65rem;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: #8C4FBB;
  background: #F5F0FA;
  padding: 2px 6px;
  border-radius: 3px;
  font-weight: 600;
}
.panel-header .sub {
  font-size: 0.75rem;
  color: #6b7280;
  margin-left: auto;
  font-style: italic;
}
.frame {
  background: #ffffff;
  border-radius: 6px;
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
  height: 24vh;
  flex: 0 0 24vh;
}
.frame img {
  max-width: 100%;
  max-height: 100%;
  width: auto;
  height: auto;
  display: block;
  object-fit: contain;
}
.caption {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 0.8rem;
}
.time-pill {
  background: #F5F0FA;
  color: #57068c;
  font-family: 'Fira Code', ui-monospace, monospace;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 0.78rem;
  border: 1px solid #E1D5F0;
}
.time-pill.post {
  background: #FFF4E5;
  color: #B45309;
  border-color: #FDE4B7;
}
.phase {
  color: #6b7280;
  font-size: 0.76rem;
}
.slider-row {
  display: flex;
  align-items: center;
  gap: 8px;
}
.slider-row input[type="range"] {
  flex: 1;
  accent-color: #57068c;
}
.btn {
  background: #F5F0FA;
  color: #57068c;
  border: 1px solid #E1D5F0;
  border-radius: 6px;
  width: 26px;
  height: 26px;
  font-size: 0.7rem;
  cursor: pointer;
  line-height: 1;
}
.btn:hover {
  background: #EADBF4;
}
.axis {
  display: flex;
  justify-content: space-between;
  font-size: 0.65rem;
  color: #9ca3af;
  padding: 0 4px;
}
.footnote {
  margin-top: 8px;
  font-size: 0.7rem;
  color: #6b7280;
  text-align: center;
}
</style>
