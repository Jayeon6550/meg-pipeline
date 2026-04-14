<template>
  <div class="meg-demo">
    <!-- Mode selector buttons -->
    <div class="mode-buttons">
      <button
        :class="['mode-btn', { active: mode === 'squid' }]"
        @click="mode = 'squid'; step = 0"
      >SQUID-MEG</button>
      <button
        :class="['mode-btn opm', { active: mode === 'opm' }]"
        @click="mode = 'opm'; step = 0"
      >OPM-MEG</button>
    </div>

    <!-- Main visualization -->
    <div class="viz-container">

      <!-- Brain section -->
      <div class="stage" :class="{ lit: step >= 1 }">
        <div class="stage-icon">
          <svg viewBox="0 0 64 64" width="48" height="48">
            <ellipse cx="32" cy="30" rx="22" ry="20" fill="none" :stroke="step >= 1 ? '#E88D00' : '#ccc'" stroke-width="2.5"/>
            <path d="M32 10 Q24 20 32 30 Q40 20 32 10" fill="none" :stroke="step >= 1 ? '#E88D00' : '#ccc'" stroke-width="1.5"/>
            <path d="M16 24 Q24 30 32 30 Q24 30 16 36" fill="none" :stroke="step >= 1 ? '#E88D00' : '#ccc'" stroke-width="1.5"/>
            <path d="M48 24 Q40 30 32 30 Q40 30 48 36" fill="none" :stroke="step >= 1 ? '#E88D00' : '#ccc'" stroke-width="1.5"/>
            <!-- Neural activity pulse -->
            <circle v-if="step >= 1" cx="28" cy="26" r="3" fill="#E88D00" opacity="0.8">
              <animate attributeName="r" values="2;5;2" dur="1.2s" repeatCount="indefinite"/>
              <animate attributeName="opacity" values="0.9;0.3;0.9" dur="1.2s" repeatCount="indefinite"/>
            </circle>
          </svg>
        </div>
        <div class="stage-label">Neural Activity</div>
        <div class="stage-detail" v-if="step >= 1">Postsynaptic currents<br/>in cortical pyramidal cells</div>
      </div>

      <!-- Arrow -->
      <div class="arrow" :class="{ lit: step >= 2 }">
        <svg width="40" height="24"><path d="M4 12 L30 12 M24 6 L30 12 L24 18" fill="none" :stroke="step >= 2 ? '#57068c' : '#ddd'" stroke-width="2"/></svg>
        <div class="arrow-label" v-if="step >= 2">~100 fT</div>
      </div>

      <!-- Magnetic field section -->
      <div class="stage" :class="{ lit: step >= 2 }">
        <div class="stage-icon">
          <svg viewBox="0 0 64 64" width="48" height="48">
            <!-- Field lines -->
            <ellipse cx="32" cy="32" rx="20" ry="14" fill="none" :stroke="step >= 2 ? '#57068c' : '#ccc'" stroke-width="1.5" stroke-dasharray="4 3">
              <animate v-if="step >= 2" attributeName="stroke-dashoffset" from="0" to="14" dur="2s" repeatCount="indefinite"/>
            </ellipse>
            <ellipse cx="32" cy="32" rx="12" ry="8" fill="none" :stroke="step >= 2 ? '#8C4FBB' : '#ccc'" stroke-width="1.5" stroke-dasharray="3 3">
              <animate v-if="step >= 2" attributeName="stroke-dashoffset" from="0" to="12" dur="1.5s" repeatCount="indefinite"/>
            </ellipse>
            <circle cx="32" cy="32" r="3" :fill="step >= 2 ? '#57068c' : '#ccc'"/>
            <!-- Arrow heads on field lines -->
            <path d="M52 30 L52 34 L54 32Z" :fill="step >= 2 ? '#57068c' : '#ccc'"/>
            <path d="M12 34 L12 30 L10 32Z" :fill="step >= 2 ? '#57068c' : '#ccc'"/>
          </svg>
        </div>
        <div class="stage-label">Magnetic Field</div>
        <div class="stage-detail" v-if="step >= 2">Right-hand rule:<br/>field perpendicular to current</div>
      </div>

      <!-- Arrow -->
      <div class="arrow" :class="{ lit: step >= 3 }">
        <svg width="40" height="24"><path d="M4 12 L30 12 M24 6 L30 12 L24 18" fill="none" :stroke="step >= 3 ? '#57068c' : '#ddd'" stroke-width="2"/></svg>
        <div class="arrow-label" v-if="step >= 3">{{ mode === 'squid' ? '~20 mm' : '~0 mm' }}</div>
      </div>

      <!-- Sensor section -->
      <div class="stage sensor-stage" :class="{ lit: step >= 3 }">
        <div class="stage-icon">
          <!-- SQUID sensor -->
          <svg v-if="mode === 'squid'" viewBox="0 0 64 64" width="48" height="48">
            <rect x="14" y="8" width="36" height="48" rx="4" fill="none" :stroke="step >= 3 ? '#57068c' : '#ccc'" stroke-width="2"/>
            <circle cx="32" cy="28" r="8" fill="none" :stroke="step >= 3 ? '#57068c' : '#ccc'" stroke-width="2"/>
            <line x1="32" y1="20" x2="32" y2="36" :stroke="step >= 3 ? '#E88D00' : '#ccc'" stroke-width="1.5"/>
            <line x1="24" y1="28" x2="40" y2="28" :stroke="step >= 3 ? '#E88D00' : '#ccc'" stroke-width="1.5"/>
            <text x="32" y="50" text-anchor="middle" :fill="step >= 3 ? '#57068c' : '#ccc'" font-size="7" font-weight="bold">4K</text>
            <!-- Cooling lines -->
            <line v-if="step >= 3" x1="10" y1="16" x2="14" y2="20" stroke="#6cb4ee" stroke-width="1.5" opacity="0.6"/>
            <line v-if="step >= 3" x1="10" y1="24" x2="14" y2="28" stroke="#6cb4ee" stroke-width="1.5" opacity="0.6"/>
            <line v-if="step >= 3" x1="10" y1="32" x2="14" y2="36" stroke="#6cb4ee" stroke-width="1.5" opacity="0.6"/>
          </svg>
          <!-- OPM sensor -->
          <svg v-else viewBox="0 0 64 64" width="48" height="48">
            <rect x="16" y="10" width="32" height="44" rx="6" fill="none" :stroke="step >= 3 ? '#E88D00' : '#ccc'" stroke-width="2"/>
            <circle cx="32" cy="28" r="6" fill="none" :stroke="step >= 3 ? '#E88D00' : '#ccc'" stroke-width="2">
              <animate v-if="step >= 3" attributeName="r" values="5;7;5" dur="2s" repeatCount="indefinite"/>
            </circle>
            <!-- Laser beam -->
            <line x1="22" y1="28" x2="42" y2="28" :stroke="step >= 3 ? '#ff4444' : '#ccc'" stroke-width="1.5"/>
            <circle v-if="step >= 3" cx="32" cy="28" r="3" fill="#E88D00" opacity="0.4">
              <animate attributeName="opacity" values="0.2;0.6;0.2" dur="1.5s" repeatCount="indefinite"/>
            </circle>
            <text x="32" y="48" text-anchor="middle" :fill="step >= 3 ? '#E88D00' : '#ccc'" font-size="6" font-weight="bold">Rb vapor</text>
          </svg>
        </div>
        <div class="stage-label">{{ mode === 'squid' ? 'SQUID Sensor' : 'OPM Sensor' }}</div>
        <div class="stage-detail" v-if="step >= 3">
          <template v-if="mode === 'squid'">Superconducting loop<br/>Josephson junction at 4 K</template>
          <template v-else>Optically pumped Rb atoms<br/>Room temperature operation</template>
        </div>
      </div>

      <!-- Arrow -->
      <div class="arrow" :class="{ lit: step >= 4 }">
        <svg width="40" height="24"><path d="M4 12 L30 12 M24 6 L30 12 L24 18" fill="none" :stroke="step >= 4 ? '#57068c' : '#ddd'" stroke-width="2"/></svg>
      </div>

      <!-- Signal output section -->
      <div class="stage" :class="{ lit: step >= 4 }">
        <div class="stage-icon">
          <svg viewBox="0 0 64 48" width="56" height="40">
            <!-- Waveform -->
            <polyline
              :points="waveformPoints"
              fill="none"
              :stroke="step >= 4 ? (mode === 'squid' ? '#57068c' : '#E88D00') : '#ccc'"
              stroke-width="2"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
          </svg>
        </div>
        <div class="stage-label">MEG Signal</div>
        <div class="stage-detail" v-if="step >= 4">
          <template v-if="mode === 'squid'">4 fT/√Hz noise floor<br/>208 channels · 2 kHz</template>
          <template v-else>12 fT/√Hz noise floor<br/>96 channels · 5 kHz</template>
        </div>
      </div>
    </div>

    <!-- Specs comparison bar -->
    <div class="specs-bar" v-if="step >= 3">
      <div class="spec-item">
        <div class="spec-label">Sensor-Scalp</div>
        <div class="spec-value" :style="{ color: mode === 'squid' ? '#57068c' : '#E88D00' }">
          {{ mode === 'squid' ? '~20 mm' : '0 mm (on-scalp)' }}
        </div>
      </div>
      <div class="spec-item">
        <div class="spec-label">Cooling</div>
        <div class="spec-value" :style="{ color: mode === 'squid' ? '#57068c' : '#E88D00' }">
          {{ mode === 'squid' ? 'Liquid He (4 K)' : 'None needed' }}
        </div>
      </div>
      <div class="spec-item">
        <div class="spec-label">Signal Amplitude</div>
        <div class="spec-value" :style="{ color: mode === 'squid' ? '#57068c' : '#E88D00' }">
          {{ mode === 'squid' ? 'Baseline' : '3-4× higher' }}
        </div>
      </div>
      <div class="spec-item">
        <div class="spec-label">Source Loc.</div>
        <div class="spec-value" :style="{ color: mode === 'squid' ? '#57068c' : '#E88D00' }">
          {{ mode === 'squid' ? '1.07 ± 0.17 mm' : '3.48 ± 0.58 mm' }}
        </div>
      </div>
    </div>

    <!-- Step controls -->
    <div class="step-controls">
      <button class="step-btn" @click="step = Math.max(0, step - 1)" :disabled="step === 0">← Back</button>
      <div class="step-indicators">
        <span v-for="i in 5" :key="i" class="dot" :class="{ active: step >= i - 1 }" @click="step = i - 1"></span>
      </div>
      <button class="step-btn" @click="step = Math.min(4, step + 1)" :disabled="step === 4">Next →</button>
    </div>

    <div class="step-hint">{{ stepHints[step] }}</div>
  </div>
</template>

<script setup>
import { ref, computed } from 'vue'

const mode = ref('squid')
const step = ref(0)

const stepHints = [
  'Click "Next" to begin the signal chain →',
  '① Neurons fire — postsynaptic currents flow in cortical columns',
  '② Current produces a tiny magnetic field (~100 femtotesla)',
  '③ Sensor detects the field — toggle SQUID / OPM to compare',
  '④ Digitized signal ready for analysis'
]

const waveformPoints = computed(() => {
  const amp = mode.value === 'opm' ? 16 : 10
  const noise = mode.value === 'opm' ? 1.5 : 0.5
  const points = []
  for (let x = 2; x <= 62; x += 2) {
    const t = (x - 2) / 60
    const signal = Math.sin(t * Math.PI * 4) * amp * Math.exp(-((t - 0.4) ** 2) / 0.04)
    const n = Math.sin(t * 47) * noise
    const y = 24 - signal - n
    points.push(`${x},${y.toFixed(1)}`)
  }
  return points.join(' ')
})
</script>

<style scoped>
.meg-demo {
  font-family: 'Inter', sans-serif;
  padding: 8px;
}

.mode-buttons {
  display: flex;
  gap: 8px;
  justify-content: center;
  margin-bottom: 12px;
}

.mode-btn {
  padding: 6px 20px;
  border: 2px solid #57068c;
  background: white;
  color: #57068c;
  border-radius: 20px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.3s;
}

.mode-btn:hover {
  background: #F5F0FA;
}

.mode-btn.active {
  background: #57068c;
  color: white;
}

.mode-btn.opm {
  border-color: #E88D00;
  color: #E88D00;
}

.mode-btn.opm:hover {
  background: #FFF8EE;
}

.mode-btn.opm.active {
  background: #E88D00;
  color: white;
}

.viz-container {
  display: flex;
  align-items: flex-start;
  justify-content: center;
  gap: 4px;
  margin: 8px 0;
}

.stage {
  display: flex;
  flex-direction: column;
  align-items: center;
  min-width: 90px;
  padding: 8px 4px;
  border-radius: 10px;
  transition: all 0.4s;
  opacity: 0.4;
}

.stage.lit {
  opacity: 1;
  background: #F5F0FA;
}

.stage-icon {
  margin-bottom: 4px;
}

.stage-label {
  font-size: 11px;
  font-weight: 700;
  color: #57068c;
  text-align: center;
}

.stage-detail {
  font-size: 9px;
  color: #666;
  text-align: center;
  margin-top: 2px;
  line-height: 1.3;
  animation: fadeIn 0.4s ease;
}

.arrow {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding-top: 16px;
  opacity: 0.3;
  transition: opacity 0.4s;
}

.arrow.lit {
  opacity: 1;
}

.arrow-label {
  font-size: 9px;
  color: #57068c;
  font-weight: 600;
  margin-top: -2px;
}

.specs-bar {
  display: flex;
  justify-content: center;
  gap: 16px;
  margin: 8px 0;
  padding: 6px 12px;
  background: #F5F0FA;
  border-radius: 8px;
  animation: fadeIn 0.4s ease;
}

.spec-item {
  text-align: center;
}

.spec-label {
  font-size: 9px;
  color: #888;
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

.spec-value {
  font-size: 12px;
  font-weight: 700;
  transition: color 0.3s;
}

.step-controls {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  margin-top: 8px;
}

.step-btn {
  padding: 4px 14px;
  border: 1.5px solid #57068c;
  background: white;
  color: #57068c;
  border-radius: 6px;
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s;
}

.step-btn:hover:not(:disabled) {
  background: #57068c;
  color: white;
}

.step-btn:disabled {
  opacity: 0.3;
  cursor: default;
}

.step-indicators {
  display: flex;
  gap: 6px;
}

.dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #ddd;
  cursor: pointer;
  transition: all 0.3s;
}

.dot.active {
  background: #57068c;
}

.step-hint {
  text-align: center;
  font-size: 11px;
  color: #888;
  margin-top: 4px;
  min-height: 16px;
}

@keyframes fadeIn {
  from { opacity: 0; transform: translateY(4px); }
  to { opacity: 1; transform: translateY(0); }
}
</style>
