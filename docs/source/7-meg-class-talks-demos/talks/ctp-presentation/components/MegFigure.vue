<template>
  <div class="meg-figure" style="width: 900px !important; max-width: 90% !important; height: 320px !important; margin: 0.5rem auto !important; display: block !important; overflow: hidden !important; contain: strict !important;">
    <div class="meg-figure-clip" style="width: 100% !important; height: 100% !important; display: block !important; position: relative !important; overflow: hidden !important;">
      <!-- BRAIN -->
      <svg v-if="step === 'brain'" viewBox="0 0 460 200" preserveAspectRatio="xMidYMid meet" width="500" height="217" style="width: 100% !important; height: 100% !important; max-width: 100% !important; max-height: 100% !important; display: block !important;">
        <!-- Real lateral brain image -->
        <image href="/images/brain.svg" x="50" y="10" width="220" height="180" preserveAspectRatio="xMidYMid meet"/>
        <!-- Active-region highlight (roughly over motor/somatosensory cortex) -->
        <ellipse cx="148" cy="62" rx="22" ry="14" fill="#E88D00" opacity=".35">
          <animate attributeName="opacity" values=".2;.55;.2" dur="2s" repeatCount="indefinite"/>
        </ellipse>
        <circle cx="148" cy="62" r="26" fill="none" stroke="#E88D00" stroke-width="1.8" stroke-dasharray="4 3"/>
        <!-- Callout line to zoom box -->
        <line x1="172" y1="50" x2="295" y2="30" stroke="#E88D00" stroke-width="1.2" stroke-dasharray="4 3"/>
        <!-- Zoom box showing pyramidal neurons -->
        <rect x="290" y="10" width="130" height="90" rx="6" fill="white" stroke="#E88D00" stroke-width="1.2"/>
        <text x="355" y="7" text-anchor="middle" fill="#E88D00" font-size="2" font-weight="700">Cortical Layer</text>
        <g transform="translate(310,22)">
          <line x1="18" y1="5" x2="18" y2="24" stroke="#57068c" stroke-width="1.8"/>
          <polygon points="18,24 11,38 25,38" fill="#F5F0FA" stroke="#57068c" stroke-width="1.8"/>
          <line x1="18" y1="38" x2="18" y2="60" stroke="#57068c" stroke-width="1.4"/>
          <line x1="18" y1="5" x2="11" y2="0" stroke="#57068c" stroke-width="1"/>
          <line x1="18" y1="5" x2="25" y2="0" stroke="#57068c" stroke-width="1"/>
        </g>
        <g transform="translate(355,28)" opacity=".5">
          <line x1="14" y1="4" x2="14" y2="20" stroke="#57068c" stroke-width="1.4"/>
          <polygon points="14,20 8,32 20,32" fill="#F5F0FA" stroke="#57068c" stroke-width="1.4"/>
          <line x1="14" y1="32" x2="14" y2="50" stroke="#57068c" stroke-width="1"/>
          <line x1="14" y1="4" x2="8" y2="0" stroke="#57068c" stroke-width=".8"/>
          <line x1="14" y1="4" x2="20" y2="0" stroke="#57068c" stroke-width=".8"/>
        </g>
        <g transform="translate(390,35)" opacity=".3">
          <line x1="10" y1="3" x2="10" y2="15" stroke="#57068c" stroke-width="1"/>
          <polygon points="10,15 5,24 15,24" fill="#F5F0FA" stroke="#57068c" stroke-width="1"/>
          <line x1="10" y1="24" x2="10" y2="38" stroke="#57068c" stroke-width=".8"/>
        </g>
        <text x="355" y="95" text-anchor="middle" fill="#57068c" font-size="2">Pyramidal neurons</text>
        <text x="230" y="185" text-anchor="middle" fill="#57068c" font-size="2" font-weight="bold">Active cortical region generates magnetic fields</text>
      </svg>

      <!-- NEURONS -->
      <svg v-else-if="step === 'neurons'" viewBox="0 0 460 200" preserveAspectRatio="xMidYMid meet" width="500" height="217" style="width: 100% !important; height: 100% !important; max-width: 100% !important; max-height: 100% !important; display: block !important;">
        <g transform="translate(135,2)">
          <line x1="65" y1="12" x2="65" y2="42" stroke="#57068c" stroke-width="2.5"/>
          <line x1="65" y1="12" x2="46" y2="0" stroke="#57068c" stroke-width="1.8"/>
          <line x1="65" y1="12" x2="84" y2="0" stroke="#57068c" stroke-width="1.8"/>
          <line x1="65" y1="22" x2="46" y2="16" stroke="#57068c" stroke-width="1"/>
          <line x1="65" y1="22" x2="84" y2="16" stroke="#57068c" stroke-width="1"/>
          <line x1="50" y1="70" x2="34" y2="80" stroke="#57068c" stroke-width="1"/>
          <line x1="80" y1="70" x2="96" y2="80" stroke="#57068c" stroke-width="1"/>
          <polygon points="65,42 48,70 82,70" fill="#F5F0FA" stroke="#57068c" stroke-width="2.5"/>
          <text x="65" y="61" text-anchor="middle" fill="#57068c" font-size="2" font-weight="600">soma</text>
          <line x1="65" y1="70" x2="65" y2="115" stroke="#57068c" stroke-width="1.8"/>
          <circle cx="57" cy="119" r="3" fill="#57068c"/>
          <circle cx="73" cy="119" r="3" fill="#57068c"/>
          <line x1="98" y1="68" x2="98" y2="18" stroke="#E88D00" stroke-width="3" marker-end="url(#aG)">
            <animate attributeName="opacity" values=".4;1;.4" dur="1.5s" repeatCount="indefinite"/>
          </line>
          <text x="110" y="45" fill="#E88D00" font-size="3" font-weight="bold">I</text>
        </g>
        <g transform="translate(55,18)" opacity=".35">
          <line x1="22" y1="8" x2="22" y2="30" stroke="#57068c" stroke-width="1.5"/>
          <polygon points="22,30 14,48 30,48" fill="#F5F0FA" stroke="#57068c" stroke-width="1.3"/>
          <line x1="22" y1="48" x2="22" y2="78" stroke="#57068c" stroke-width="1"/>
        </g>
        <g transform="translate(295,14)" opacity=".3">
          <line x1="18" y1="6" x2="18" y2="26" stroke="#57068c" stroke-width="1.3"/>
          <polygon points="18,26 11,42 25,42" fill="#F5F0FA" stroke="#57068c" stroke-width="1.2"/>
          <line x1="18" y1="42" x2="18" y2="68" stroke="#57068c" stroke-width=".9"/>
        </g>
        <ellipse cx="200" cy="60" rx="58" ry="18" fill="none" stroke="#8C4FBB" stroke-width="1.2" stroke-dasharray="5 3" opacity=".5">
          <animate attributeName="stroke-dashoffset" from="0" to="16" dur="2s" repeatCount="indefinite"/>
        </ellipse>
        <text x="272" y="56" fill="#8C4FBB" font-size="3" font-weight="600">B field</text>
        <text x="380" y="95" text-anchor="middle" fill="#57068c" font-size="2" font-weight="600">Right-hand rule:</text>
        <text x="380" y="108" text-anchor="middle" fill="#666" font-size="2">Current along dendrite</text>
        <text x="380" y="119" text-anchor="middle" fill="#666" font-size="2">= B wraps around</text>
        <defs>
          <marker id="aG" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto">
            <polygon points="0,0 8,3 0,6" fill="#E88D00"/>
          </marker>
        </defs>
        <text x="230" y="155" text-anchor="middle" fill="#57068c" font-size="3" font-weight="bold">~50,000 pyramidal neurons fire synchronously</text>
        <text x="230" y="170" text-anchor="middle" fill="#666" font-size="2">Postsynaptic currents produce ~100 fT magnetic field</text>
      </svg>

      <!-- SQUID SENSOR -->
      <svg v-else-if="step === 'sensor' && mode === 'squid'" viewBox="0 0 460 200" preserveAspectRatio="xMidYMid meet" width="500" height="217" style="width: 100% !important; height: 100% !important; max-width: 100% !important; max-height: 100% !important; display: block !important;">
        <rect x="15" y="5" width="430" height="115" rx="8" fill="#EEF4FF" stroke="#6cb4ee" stroke-width="1.2" stroke-dasharray="5 3"/>
        <text x="435" y="18" text-anchor="end" fill="#6cb4ee" font-size="2" font-weight="600">4 K liquid He dewar</text>
        <line x1="20" y1="120" x2="20" y2="142" stroke="#999" stroke-width=".8" stroke-dasharray="2 2"/>
        <text x="30" y="134" fill="#999" font-size="2">~20mm gap</text>
        <path d="M5 148 Q230 136 455 148" fill="none" stroke="#cba68c" stroke-width="2.5"/>
        <text x="230" y="162" text-anchor="middle" fill="#cba68c" font-size="2">scalp</text>
        <ellipse cx="130" cy="35" rx="50" ry="14" fill="none" stroke="#57068c" stroke-width="2.5"/>
        <text x="130" y="22" text-anchor="middle" fill="#57068c" font-size="2" font-weight="700">Pickup Coil</text>
        <ellipse cx="130" cy="88" rx="50" ry="14" fill="none" stroke="#8C4FBB" stroke-width="1.8" stroke-dasharray="4 3"/>
        <text x="130" y="108" text-anchor="middle" fill="#8C4FBB" font-size="2" font-weight="600">Compensation Coil</text>
        <line x1="80" y1="35" x2="80" y2="88" stroke="#57068c" stroke-width="1.5"/>
        <line x1="180" y1="35" x2="180" y2="88" stroke="#57068c" stroke-width="1.5"/>
        <line x1="110" y1="138" x2="110" y2="50" stroke="#E88D00" stroke-width="1.2" stroke-dasharray="3 2" opacity=".7">
          <animate attributeName="opacity" values=".3;1;.3" dur="1.8s" repeatCount="indefinite"/>
        </line>
        <line x1="150" y1="138" x2="150" y2="50" stroke="#E88D00" stroke-width="1.2" stroke-dasharray="3 2" opacity=".7">
          <animate attributeName="opacity" values=".3;1;.3" dur="1.8s" repeatCount="indefinite" begin=".4s"/>
        </line>
        <path d="M180 60 L270 60" fill="none" stroke="#57068c" stroke-width="1.5"/>
        <rect x="270" y="28" width="160" height="68" rx="8" fill="white" stroke="#57068c" stroke-width="1.8"/>
        <text x="350" y="48" text-anchor="middle" fill="#57068c" font-size="3" font-weight="700">Josephson Junction</text>
        <line x1="300" y1="65" x2="400" y2="65" stroke="#57068c" stroke-width="1.2"/>
        <line x1="350" y1="55" x2="350" y2="75" stroke="#E88D00" stroke-width="2.5"/>
        <circle cx="350" cy="65" r="6" fill="#E88D00" opacity=".25">
          <animate attributeName="opacity" values=".1;.5;.1" dur="1.2s" repeatCount="indefinite"/>
        </circle>
        <text x="350" y="90" text-anchor="middle" fill="#666" font-size="2">flux → voltage</text>
        <text x="230" y="182" text-anchor="middle" fill="#57068c" font-size="3" font-weight="bold">Axial gradiometer — rejects uniform noise, detects field gradient</text>
      </svg>

      <!-- OPM SENSOR -->
      <svg v-else-if="step === 'sensor' && mode === 'opm'" viewBox="0 0 460 200" preserveAspectRatio="xMidYMid meet" width="500" height="217" style="width: 100% !important; height: 100% !important; max-width: 100% !important; max-height: 100% !important; display: block !important;">
        <rect x="15" y="8" width="430" height="118" rx="8" fill="#FFF8EE" stroke="#E88D00" stroke-width="1.5"/>
        <text x="435" y="22" text-anchor="end" fill="#E88D00" font-size="2" font-weight="600">Room temperature</text>
        <path d="M5 130 Q230 120 455 130" fill="none" stroke="#cba68c" stroke-width="2.5"/>
        <text x="230" y="145" text-anchor="middle" fill="#cba68c" font-size="2">scalp (0mm — direct contact)</text>
        <rect x="30" y="48" width="55" height="30" rx="5" fill="#ffdddd" stroke="#ff3333" stroke-width="1.2"/>
        <text x="58" y="67" text-anchor="middle" fill="#ff3333" font-size="2" font-weight="700">Laser</text>
        <text x="58" y="42" text-anchor="middle" fill="#ff3333" font-size="2">795 nm</text>
        <line x1="85" y1="63" x2="150" y2="63" stroke="#ff3333" stroke-width="4" opacity=".6"/>
        <polygon points="144,58 156,63 144,68" fill="#ff3333" opacity=".6"/>
        <rect x="158" y="30" width="100" height="68" rx="6" fill="#fff5e6" stroke="#E88D00" stroke-width="2"/>
        <text x="208" y="25" text-anchor="middle" fill="#E88D00" font-size="3" font-weight="700">Rb-87 Vapor Cell</text>
        <circle cx="182" cy="50" r="5" fill="#E88D00" opacity=".7"/>
        <line x1="182" y1="44" x2="182" y2="39" stroke="#E88D00" stroke-width="1.5"/>
        <circle cx="208" cy="50" r="5" fill="#E88D00" opacity=".7"/>
        <line x1="208" y1="44" x2="208" y2="39" stroke="#E88D00" stroke-width="1.5"/>
        <circle cx="234" cy="50" r="5" fill="#E88D00" opacity=".7"/>
        <line x1="234" y1="44" x2="234" y2="39" stroke="#E88D00" stroke-width="1.5"/>
        <circle cx="182" cy="80" r="5" fill="#E88D00" opacity=".45"/>
        <line x1="182" y1="74" x2="179" y2="68" stroke="#E88D00" stroke-width="1.5">
          <animate attributeName="x2" values="179;185;179" dur="1.5s" repeatCount="indefinite"/>
        </line>
        <circle cx="208" cy="80" r="5" fill="#E88D00" opacity=".45"/>
        <line x1="208" y1="74" x2="212" y2="68" stroke="#E88D00" stroke-width="1.5">
          <animate attributeName="x2" values="212;204;212" dur="1.5s" repeatCount="indefinite"/>
        </line>
        <circle cx="234" cy="80" r="5" fill="#E88D00" opacity=".45"/>
        <line x1="234" y1="74" x2="231" y2="68" stroke="#E88D00" stroke-width="1.5">
          <animate attributeName="x2" values="231;237;231" dur="1.5s" repeatCount="indefinite"/>
        </line>
        <text x="268" y="46" fill="#666" font-size="2">↑ aligned</text>
        <text x="268" y="82" fill="#666" font-size="2">↕ precessing</text>
        <line x1="208" y1="122" x2="208" y2="95" stroke="#57068c" stroke-width="1.5" stroke-dasharray="3 2" opacity=".7">
          <animate attributeName="opacity" values=".3;.9;.3" dur="1.8s" repeatCount="indefinite"/>
        </line>
        <text x="225" y="118" fill="#57068c" font-size="2">B field ↑</text>
        <line x1="258" y1="63" x2="320" y2="63" stroke="#ff3333" stroke-width="2.5" opacity=".35" stroke-dasharray="4 3">
          <animate attributeName="opacity" values=".15;.5;.15" dur="1.5s" repeatCount="indefinite"/>
        </line>
        <rect x="322" y="44" width="75" height="38" rx="6" fill="white" stroke="#57068c" stroke-width="1.5"/>
        <text x="360" y="62" text-anchor="middle" fill="#57068c" font-size="2" font-weight="600">Photo-</text>
        <text x="360" y="74" text-anchor="middle" fill="#57068c" font-size="2" font-weight="600">detector</text>
        <text x="230" y="170" text-anchor="middle" fill="#E88D00" font-size="3" font-weight="bold">Laser aligns Rb spins → brain field tilts spins → light changes</text>
      </svg>

      <!-- SIGNAL (mode-dependent) -->
      <svg v-else-if="step === 'signal'" viewBox="0 0 460 200" preserveAspectRatio="xMidYMid meet" width="500" height="217" style="width: 100% !important; height: 100% !important; max-width: 100% !important; max-height: 100% !important; display: block !important;">
        <rect x="10" y="3" width="105" height="28" rx="5" :fill="mode==='squid'?'#F5F0FA':'#FFF8EE'" :stroke="mode==='squid'?'#57068c':'#E88D00'" stroke-width="1.2"/>
        <text x="62" y="21" text-anchor="middle" :fill="mode==='squid'?'#57068c':'#E88D00'" font-size="2" font-weight="700">{{ mode==='squid'?'SQUID Electronics':'Photodetector' }}</text>
        <line x1="115" y1="17" x2="140" y2="17" stroke="#999" stroke-width="1.5" marker-end="url(#aS)"/>
        <rect x="140" y="3" width="60" height="28" rx="5" fill="white" stroke="#999" stroke-width="1.2"/>
        <text x="170" y="21" text-anchor="middle" fill="#666" font-size="2" font-weight="700">ADC</text>
        <line x1="200" y1="17" x2="225" y2="17" stroke="#999" stroke-width="1.5" marker-end="url(#aS)"/>
        <rect x="225" y="3" width="155" height="28" rx="5" fill="white" :stroke="mode==='squid'?'#57068c':'#E88D00'" stroke-width="1.2"/>
        <text x="302" y="21" text-anchor="middle" :fill="mode==='squid'?'#57068c':'#E88D00'" font-size="2" font-weight="700">Digital MEG ({{ mode==='squid'?'2':'5' }} kHz)</text>
        <defs>
          <marker id="aS" markerWidth="7" markerHeight="5" refX="6" refY="2.5" orient="auto">
            <polygon points="0,0 7,2.5 0,5" fill="#999"/>
          </marker>
        </defs>
        <rect x="20" y="40" width="420" height="105" rx="5" fill="white" stroke="#ddd" stroke-width="1"/>
        <line x1="20" y1="92" x2="440" y2="92" stroke="#f0f0f0" stroke-width=".7"/>
        <line x1="125" y1="40" x2="125" y2="145" stroke="#f0f0f0" stroke-width=".7"/>
        <line x1="230" y1="40" x2="230" y2="145" stroke="#f0f0f0" stroke-width=".7"/>
        <line x1="335" y1="40" x2="335" y2="145" stroke="#f0f0f0" stroke-width=".7"/>
        <polyline :points="waveformPoints" fill="none" :stroke="mode==='squid'?'#57068c':'#E88D00'" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
        <text x="155" y="55" fill="#666" font-size="2">N100</text>
        <text x="268" y="135" fill="#666" font-size="2">P200</text>
        <text x="230" y="156" text-anchor="middle" fill="#999" font-size="2">Time (ms)</text>
        <text x="14" y="95" fill="#999" font-size="2" transform="rotate(-90,14,95)">fT</text>
        <text x="230" y="175" text-anchor="middle" :fill="mode==='squid'?'#57068c':'#E88D00'" font-size="3" font-weight="bold">{{ mode==='squid'?'208 ch · noise 4 fT/√Hz · sensor 20mm from scalp':'96 ch · noise 12 fT/√Hz · on-scalp (3-4× signal)' }}</text>
        <text x="230" y="190" text-anchor="middle" fill="#666" font-size="2">{{ mode==='squid'?'Ultra-low noise, fixed sensor position':'Stronger signal, wearable, room temperature' }}</text>
      </svg>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  step: { type: String, required: true, validator: v => ['brain','neurons','sensor','signal'].includes(v) },
  mode: { type: String, default: 'squid', validator: v => ['squid','opm'].includes(v) }
})

const waveformPoints = computed(() => {
  const amp = props.mode === 'opm' ? 38 : 24
  const noise = props.mode === 'opm' ? 3 : 1.2
  const pts = []
  for (let x = 25; x <= 435; x += 2) {
    const t = (x - 25) / 410
    const n100 = -Math.exp(-((t - .25) ** 2) / .003) * amp
    const p200 = Math.exp(-((t - .45) ** 2) / .005) * amp * .6
    const n = Math.sin(t * 120) * noise + Math.sin(t * 67) * noise * .5
    pts.push(`${x},${(92 - n100 - p200 - n).toFixed(1)}`)
  }
  return pts.join(' ')
})
</script>

<style scoped>
/* Outer wrapper — hard pixel ceiling, centered on slide */
.meg-figure {
  width: 500px;
  max-width: 90%;
  margin: 0.5rem auto;
  display: block;
  /* CSS containment: child layout cannot influence this box's size */
  contain: size layout style;
  height: 217px;
}

/* Clip box — fills the wrapper. Anything larger than this gets clipped. */
.meg-figure-clip {
  width: 100%;
  height: 100%;
  overflow: hidden;
  display: block;
  position: relative;
}
</style>

<!-- Unscoped: SVG fills the clip box exactly. viewBox + preserveAspectRatio
     handles the actual drawing scale. No position: absolute — just a block
     element sized to its container. -->
<style>
.meg-figure-clip > svg,
.slidev-layout .meg-figure-clip > svg {
  width: 100% !important;
  height: 100% !important;
  max-width: 100% !important;
  max-height: 100% !important;
  display: block !important;
  margin: 0 !important;
  position: static !important;
}
</style>
  