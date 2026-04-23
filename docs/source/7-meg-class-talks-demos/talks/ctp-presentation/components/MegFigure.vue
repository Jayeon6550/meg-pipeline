<template>
  <div class="meg-figure" style="width: 900px !important; max-width: 90% !important; height: 320px !important; margin: 0.5rem auto !important; display: block !important; overflow: hidden !important; contain: strict !important;">
    <div class="meg-figure-clip" style="width: 100% !important; height: 100% !important; display: block !important; position: relative !important; overflow: hidden !important;">
      <!-- BRAIN -->
      <svg v-if="step === 'brain'" viewBox="0 0 460 200" preserveAspectRatio="xMidYMid meet" width="500" height="217" style="width: 100% !important; height: 100% !important; max-width: 100% !important; max-height: 100% !important; display: block !important;">
        <!-- Real lateral brain image -->
        <image href="/images/brain.svg" x="0" y="5" width="160" height="180" preserveAspectRatio="xMidYMid meet"/>
        <!-- Active-region highlight (roughly over motor/somatosensory cortex) -->
        <ellipse cx="72" cy="58" rx="16" ry="10" fill="#E88D00" opacity=".35">
          <animate attributeName="opacity" values=".2;.55;.2" dur="2s" repeatCount="indefinite"/>
        </ellipse>
        <circle cx="72" cy="58" r="19" fill="none" stroke="#E88D00" stroke-width="1.5" stroke-dasharray="4 3"/>
        <!-- Callout line from brain to gyrus/sulcus zoom -->
        <line x1="90" y1="50" x2="170" y2="35" stroke="#E88D00" stroke-width="1.2" stroke-dasharray="4 3"/>
        <!-- First zoom box: gyrus / sulcus cross-section -->
        <rect x="168" y="20" width="115" height="95" rx="6" fill="white" stroke="#E88D00" stroke-width="1.2"/>
        <text x="225" y="15" text-anchor="middle" fill="#E88D00" font-size="3.2" font-weight="700">Cortex: gyri &amp; sulci</text>
        <image href="/images/gyrus_sulcus.svg" x="170" y="22" width="111" height="91" preserveAspectRatio="xMidYMid meet"/>
        <!-- Callout line from gyrus/sulcus zoom to pyramidal neurons zoom -->
        <line x1="283" y1="60" x2="298" y2="35" stroke="#E88D00" stroke-width="1.2" stroke-dasharray="4 3"/>
        <!-- Second zoom box: pyramidal neurons in the cortical layer -->
        <rect x="295" y="20" width="160" height="108" rx="6" fill="white" stroke="#E88D00" stroke-width="1.2"/>
        <text x="375" y="15" text-anchor="middle" fill="#E88D00" font-size="3.2" font-weight="700">Cortical Layer</text>
        <image href="/images/pyramidal_cell.svg" x="298" y="26" width="52" height="82" preserveAspectRatio="xMidYMid meet"/>
        <image href="/images/pyramidal_cell.svg" x="352" y="32" width="48" height="76" preserveAspectRatio="xMidYMid meet" opacity=".65"/>
        <image href="/images/pyramidal_cell.svg" x="402" y="38" width="44" height="70" preserveAspectRatio="xMidYMid meet" opacity=".4"/>
        <text x="375" y="122" text-anchor="middle" fill="#57068c" font-size="3.2" font-weight="600">Pyramidal neurons</text>
        <text x="230" y="187" text-anchor="middle" fill="#57068c" font-size="3.2" font-weight="bold">Sulci host pyramidal neurons oriented tangentially to the scalp.</text>
        <text x="230" y="198" text-anchor="middle" fill="#666" font-size="2.8">Tangential currents produce magnetic fields that escape the head.</text>
      </svg>

      <!-- NEURONS -->
      <svg v-else-if="step === 'neurons'" viewBox="0 0 460 200" preserveAspectRatio="xMidYMid meet" width="500" height="217" style="width: 100% !important; height: 100% !important; max-width: 100% !important; max-height: 100% !important; display: block !important;">
        <image href="/images/pyramidal_cell.svg" x="30" y="0" width="85" height="140" preserveAspectRatio="xMidYMid meet" opacity=".35"/>
        <image href="/images/pyramidal_cell.svg" x="150" y="-10" width="120" height="155" preserveAspectRatio="xMidYMid meet"/>
        <image href="/images/pyramidal_cell.svg" x="290" y="5" width="75" height="125" preserveAspectRatio="xMidYMid meet" opacity=".3"/>
        <g transform="translate(135,2)">
          <line x1="98" y1="88" x2="98" y2="2" stroke="#E88D00" stroke-width="3" marker-end="url(#aG)">
            <animate attributeName="opacity" values=".4;1;.4" dur="1.5s" repeatCount="indefinite"/>
          </line>
          <text x="110" y="45" fill="#E88D00" font-size="3" font-weight="bold">I</text>
        </g>
        <!-- soma label, placed next to the actual cell body of the pyramidal neuron -->
        <text x="148" y="118" text-anchor="end" fill="#57068c" font-size="3" font-weight="600">soma</text>
        <line x1="150" y1="116" x2="190" y2="108" stroke="#57068c" stroke-width="0.6" opacity=".7"/>
        <ellipse cx="200" cy="60" rx="58" ry="18" fill="none" stroke="#8C4FBB" stroke-width="1.2" stroke-dasharray="5 3" opacity=".5">
          <animate attributeName="stroke-dashoffset" from="0" to="16" dur="2s" repeatCount="indefinite"/>
        </ellipse>
        <!-- B field direction arrow along the top of the loop (right-hand rule: current up → B circulates so top of loop points left) -->
        <polyline points="225,43.5 215,42.3 205,42 195,42.3 185,43.5" fill="none" stroke="#8C4FBB" stroke-width="1.8" opacity=".95"/>
        <polygon points="185,43.5 192,40 192,47" fill="#8C4FBB" opacity=".95"/>
        <text x="175" y="37" text-anchor="middle" fill="#8C4FBB" font-size="3" font-weight="600">B field</text>
        <text x="380" y="95" text-anchor="middle" fill="#57068c" font-size="2" font-weight="600">Right-hand rule:</text>
        <text x="380" y="108" text-anchor="middle" fill="#666" font-size="2">Current along dendrite</text>
        <text x="380" y="119" text-anchor="middle" fill="#666" font-size="2">= B wraps around</text>
        <defs>
          <marker id="aG" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto">
            <polygon points="0,0 8,3 0,6" fill="#E88D00"/>
          </marker>
          <marker id="bArrow" markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto">
            <polygon points="0,0 6,3 0,6" fill="#8C4FBB"/>
          </marker>
        </defs>
        <text x="230" y="155" text-anchor="middle" fill="#57068c" font-size="3" font-weight="bold">~50,000 pyramidal neurons fire synchronously</text>
        <text x="230" y="170" text-anchor="middle" fill="#666" font-size="2">Postsynaptic currents produce ~100 fT magnetic field</text>
      </svg>

      <!-- SQUID SENSOR -->
      <svg v-else-if="step === 'sensor' && mode === 'squid'" viewBox="0 0 460 200" preserveAspectRatio="xMidYMid meet" width="500" height="217" style="width: 100% !important; height: 100% !important; max-width: 100% !important; max-height: 100% !important; display: block !important;">
        <!-- Dewar outline -->
        <rect x="6" y="2" width="450" height="124" rx="8" fill="#EEF4FF" stroke="#6cb4ee" stroke-width="1.2" stroke-dasharray="5 3"/>
        <text x="451" y="10" text-anchor="end" fill="#6cb4ee" font-size="2" font-weight="600">4 K liquid He dewar</text>
        <!-- Gap marker and scalp (positioned on the left, under the coils and current source) -->
        <line x1="20" y1="120" x2="20" y2="146" stroke="#999" stroke-width=".8" stroke-dasharray="2 2"/>
        <text x="24" y="135" fill="#999" font-size="2">~20 mm gap</text>
        <path d="M 5 148 Q 115 141 230 148" fill="none" stroke="#cba68c" stroke-width="2.5"/>
        <text x="40" y="160" fill="#cba68c" font-size="2">scalp</text>
        <!-- Brain current source (dipole): point source shifted to the right of the coils, just below the scalp.
             Current flows perpendicular to the page at this location. -->
        <circle cx="185" cy="162" r="2.5" fill="#E88D00"/>
        <circle cx="185" cy="162" r="0.9" fill="#ffffff"/>
        <text x="185" y="178" text-anchor="middle" fill="#E88D00" font-size="2" font-weight="700">current source (brain)</text>
        <!-- B field: concentric circular loops circling the source (right-hand rule).
             Tight inner loops wrap the source; larger loops extend upward to thread through the coils. -->
        <circle cx="185" cy="162" r="8" fill="none" stroke="#8C4FBB" stroke-width=".9" stroke-dasharray="3 2" opacity=".85"/>
        <circle cx="185" cy="162" r="20" fill="none" stroke="#8C4FBB" stroke-width=".8" stroke-dasharray="3 2" opacity=".65"/>
        <circle cx="185" cy="162" r="42" fill="none" stroke="#8C4FBB" stroke-width=".75" stroke-dasharray="3 2" opacity=".5"/>
        <circle cx="185" cy="162" r="72" fill="none" stroke="#8C4FBB" stroke-width=".65" stroke-dasharray="3 2" opacity=".4"/>
        <circle cx="185" cy="162" r="132" fill="none" stroke="#8C4FBB" stroke-width=".55" stroke-dasharray="3 2" opacity=".28"/>
        <!-- Direction indicators (tangent arrows) showing CCW circulation on a mid loop -->
        <polygon points="205,156 201,162 209,162" fill="#8C4FBB" opacity=".9"/>
        <polygon points="165,168 161,162 169,162" fill="#8C4FBB" opacity=".9"/>
        <text x="262" y="144" fill="#8C4FBB" font-size="2.8" font-weight="700">B field</text>
        <!-- Compensation coil (top, left side). Single loop only. -->
        <ellipse cx="115" cy="32" rx="40" ry="8" fill="none" stroke="#57068c" stroke-width="2"/>
        <text x="70" y="30" text-anchor="end" fill="#57068c" font-size="2.2" font-weight="700">Compensation</text>
        <text x="70" y="38" text-anchor="end" fill="#57068c" font-size="2.2" font-weight="700">coil</text>
        <!-- Current direction on compensation coil (one sense) -->
        <path d="M 100 28 L 130 28" stroke="#E88D00" stroke-width="2" marker-end="url(#sqI)"/>
        <text x="135" y="30" fill="#E88D00" font-size="2.3" font-weight="700">I</text>
        <!-- Pickup coil (bottom, left side, wound opposite). Single loop only. -->
        <ellipse cx="115" cy="92" rx="40" ry="8" fill="none" stroke="#57068c" stroke-width="2"/>
        <text x="70" y="90" text-anchor="end" fill="#57068c" font-size="2.2" font-weight="700">Pickup</text>
        <text x="70" y="98" text-anchor="end" fill="#57068c" font-size="2.2" font-weight="700">coil</text>
        <!-- Opposite current direction on pickup coil -->
        <path d="M 130 88 L 100 88" stroke="#E88D00" stroke-width="2" marker-end="url(#sqI)"/>
        <text x="93" y="90" fill="#E88D00" font-size="2.3" font-weight="700">I</text>
        <!-- Series wire (left side) connecting the two coils in one superconducting loop -->
        <line x1="75" y1="32" x2="75" y2="92" stroke="#57068c" stroke-width="1.3"/>
        <!-- Leads from coils to SQUID ring on the right -->
        <path d="M 155 32 L 313 32 L 313 52" fill="none" stroke="#57068c" stroke-width="1.3"/>
        <path d="M 155 92 L 313 92 L 313 82" fill="none" stroke="#57068c" stroke-width="1.3"/>
        <!-- SQUID ring with two Josephson junctions (right side of dewar).
             Labels are placed below the ring to stay clear of the lead wires and the dewar top. -->
        <circle cx="335" cy="67" r="22" fill="white" stroke="#57068c" stroke-width="2"/>
        <g transform="translate(313, 67)">
          <line x1="-4" y1="-4" x2="4" y2="4" stroke="#E88D00" stroke-width="2"/>
          <line x1="-4" y1="4" x2="4" y2="-4" stroke="#E88D00" stroke-width="2"/>
        </g>
        <g transform="translate(357, 67)">
          <line x1="-4" y1="-4" x2="4" y2="4" stroke="#E88D00" stroke-width="2"/>
          <line x1="-4" y1="4" x2="4" y2="-4" stroke="#E88D00" stroke-width="2"/>
        </g>
        <circle cx="335" cy="67" r="4" fill="#E88D00" opacity=".3">
          <animate attributeName="opacity" values=".1;.6;.1" dur="1.5s" repeatCount="indefinite"/>
        </circle>
        <text x="335" y="105" text-anchor="middle" fill="#57068c" font-size="3" font-weight="700">SQUID ring</text>
        <text x="335" y="115" text-anchor="middle" fill="#E88D00" font-size="2" font-weight="600">Josephson junctions</text>
        <!-- Output to voltmeter on the far right, clearly separated from the SQUID ring -->
        <line x1="357" y1="67" x2="411" y2="67" stroke="#666" stroke-width="1.2"/>
        <text x="402" y="54" text-anchor="middle" fill="#666" font-size="2">flux → voltage</text>
        <circle cx="419" cy="67" r="8" fill="none" stroke="#666" stroke-width="1.2"/>
        <text x="419" y="70" text-anchor="middle" fill="#666" font-size="3" font-weight="700">V</text>
        <!-- Defs -->
        <defs>
          <marker id="sqSrc" markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto">
            <polygon points="0,0 6,3 0,6" fill="#E88D00"/>
          </marker>
          <marker id="sqI" markerWidth="4" markerHeight="4" refX="3" refY="2" orient="auto">
            <polygon points="0,0 4,2 0,4" fill="#E88D00"/>
          </marker>
        </defs>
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
        <!-- Rb atoms. Spin arrow tilt scales with the bField slider. At B=0 all atoms point up. -->
        <g v-for="atom in rbAtoms" :key="atom.id">
          <circle :cx="atom.x" :cy="atom.y" r="5" fill="#E88D00" :opacity="atom.opacity"/>
          <line :x1="atom.x" :y1="atom.y" :x2="atom.tipX" :y2="atom.tipY" stroke="#E88D00" stroke-width="1.5"/>
        </g>
        <text x="268" y="52" fill="#666" font-size="2" font-weight="600">{{ bField === 0 ? '↑ all aligned' : '↕ spins tilting' }}</text>
        <text x="268" y="62" fill="#666" font-size="1.8" opacity="0.75">B = {{ bField }}</text>
        <!-- B field indicator arrow. Length and opacity scale with bField so B=0 shows no field. -->
        <line x1="208" y1="122" :x2="208" :y2="(122 - (bField / 100) * 27).toFixed(1)" stroke="#57068c" stroke-width="1.5" stroke-dasharray="3 2" :opacity="(0.15 + (bField / 100) * 0.75).toFixed(2)"/>
        <text x="225" y="118" fill="#57068c" font-size="2" :opacity="(0.35 + (bField / 100) * 0.65).toFixed(2)">B field ↑</text>
        <line x1="258" y1="63" x2="320" y2="63" stroke="#ff3333" stroke-width="2.5" opacity=".35" stroke-dasharray="4 3">
          <animate attributeName="opacity" values=".15;.5;.15" dur="1.5s" repeatCount="indefinite"/>
        </line>
        <rect x="322" y="44" width="75" height="38" rx="6" fill="white" stroke="#57068c" stroke-width="1.5"/>
        <text x="360" y="62" text-anchor="middle" fill="#57068c" font-size="2" font-weight="600">Photo-</text>
        <text x="360" y="74" text-anchor="middle" fill="#57068c" font-size="2" font-weight="600">detector</text>
        <text x="230" y="170" text-anchor="middle" fill="#E88D00" font-size="3" font-weight="bold">Laser aligns Rb spins → brain field tilts spins → light changes</text>
        <!-- B field slider anchored in the bottom-right of the orange sensor box.
             Orange box spans x=15..445 and y=8..126, so the slider sits safely inside. -->
        <foreignObject x="300" y="104" width="140" height="18">
          <div xmlns="http://www.w3.org/1999/xhtml"
               style="width:100%;height:100%;box-sizing:border-box;display:flex;align-items:center;gap:4px;font-size:7px;line-height:1;background:rgba(255,255,255,0.95);border:0.4px solid #ddd;border-radius:3px;padding:1px 4px;box-shadow:0 0.5px 1px rgba(0,0,0,0.08);font-family:Inter,system-ui,sans-serif;">
            <span style="color:#57068c;font-weight:700;white-space:nowrap;">B field</span>
            <input type="range" v-model.number="bField" min="0" max="100" step="1"
                   style="flex:1;min-width:0;accent-color:#57068c;cursor:pointer;height:6px;"
                   aria-label="Magnetic field strength" />
            <span style="color:#666;font-variant-numeric:tabular-nums;min-width:12px;text-align:right;">{{ bField }}</span>
          </div>
        </foreignObject>
      </svg>

      <!-- SIGNAL (mode dependent). Averaged ERP style -->
      <svg v-else-if="step === 'signal'" viewBox="0 0 460 200" preserveAspectRatio="xMidYMid meet" width="500" height="217" style="width: 100% !important; height: 100% !important; max-width: 100% !important; max-height: 100% !important; display: block !important;">
        <!-- Electronics chain -->
        <rect x="10" y="3" width="105" height="26" rx="5" :fill="mode==='squid'?'#F5F0FA':'#FFF8EE'" :stroke="mode==='squid'?'#57068c':'#E88D00'" stroke-width="1.2"/>
        <text x="62" y="20" text-anchor="middle" :fill="mode==='squid'?'#57068c':'#E88D00'" font-size="2" font-weight="700">{{ mode==='squid'?'SQUID Electronics':'Photodetector' }}</text>
        <line x1="115" y1="16" x2="140" y2="16" stroke="#999" stroke-width="1.5" marker-end="url(#aS)"/>
        <rect x="140" y="3" width="60" height="26" rx="5" fill="white" stroke="#999" stroke-width="1.2"/>
        <text x="170" y="20" text-anchor="middle" fill="#666" font-size="2" font-weight="700">ADC</text>
        <line x1="200" y1="16" x2="225" y2="16" stroke="#999" stroke-width="1.5" marker-end="url(#aS)"/>
        <rect x="225" y="3" width="155" height="26" rx="5" fill="white" :stroke="mode==='squid'?'#57068c':'#E88D00'" stroke-width="1.2"/>
        <text x="302" y="20" text-anchor="middle" :fill="mode==='squid'?'#57068c':'#E88D00'" font-size="2" font-weight="700">Digital MEG ({{ mode==='squid'?'2':'5' }} kHz)</text>
        <defs>
          <marker id="aS" markerWidth="7" markerHeight="5" refX="6" refY="2.5" orient="auto">
            <polygon points="0,0 7,2.5 0,5" fill="#999"/>
          </marker>
        </defs>

        <!-- Plot area: t mapped from 100 ms pre to 500 ms post on x = 40 to 440, baseline at y = 95 -->
        <rect x="40" y="48" width="400" height="92" rx="3" fill="white" stroke="#ccc" stroke-width="0.8"/>

        <!-- Zero baseline (0 fT) -->
        <line x1="40" y1="95" x2="440" y2="95" stroke="#e8e8e8" stroke-width="0.6"/>

        <!-- Stimulus onset at t = 0 (x = 107) -->
        <line x1="107" y1="48" x2="107" y2="140" stroke="#ff3333" stroke-width="1.2" stroke-dasharray="3 2" opacity="0.9"/>
        <polygon points="104,48 110,48 107,53" fill="#ff3333"/>
        <text x="107" y="45" text-anchor="middle" fill="#ff3333" font-size="2.4" font-weight="700">stimulus onset</text>

        <!-- X axis ticks. Majors at 0, 100, 200. Minors at 50, 150, 250, 300, 400 -->
        <line x1="40" y1="140" x2="40" y2="142" stroke="#bbb" stroke-width="0.5"/>
        <line x1="73" y1="140" x2="73" y2="142" stroke="#ddd" stroke-width="0.5"/>
        <line x1="107" y1="140" x2="107" y2="144" stroke="#333" stroke-width="0.9"/>
        <text x="107" y="155" text-anchor="middle" fill="#333" font-size="2.4" font-weight="700">0</text>
        <line x1="140" y1="140" x2="140" y2="142" stroke="#ddd" stroke-width="0.5"/>
        <line x1="173" y1="140" x2="173" y2="144" stroke="#333" stroke-width="0.9"/>
        <text x="173" y="155" text-anchor="middle" fill="#333" font-size="2.4" font-weight="700">100</text>
        <line x1="207" y1="140" x2="207" y2="142" stroke="#ddd" stroke-width="0.5"/>
        <line x1="240" y1="140" x2="240" y2="144" stroke="#333" stroke-width="0.9"/>
        <text x="240" y="155" text-anchor="middle" fill="#333" font-size="2.4" font-weight="700">200</text>
        <line x1="273" y1="140" x2="273" y2="142" stroke="#ddd" stroke-width="0.5"/>
        <line x1="307" y1="140" x2="307" y2="142" stroke="#bbb" stroke-width="0.5"/>
        <line x1="340" y1="140" x2="340" y2="142" stroke="#ddd" stroke-width="0.5"/>
        <line x1="373" y1="140" x2="373" y2="142" stroke="#bbb" stroke-width="0.5"/>
        <line x1="406" y1="140" x2="406" y2="142" stroke="#ddd" stroke-width="0.5"/>

        <!-- Axis titles -->
        <text x="240" y="165" text-anchor="middle" fill="#666" font-size="2.6" font-weight="600">Time (ms)</text>
        <text x="38" y="96" text-anchor="end" fill="#999" font-size="2.2">0</text>
        <text x="14" y="95" text-anchor="middle" fill="#666" font-size="2.6" font-weight="600" transform="rotate(-90,14,95)">Amplitude (fT)</text>

        <!-- Averaged evoked response -->
        <polyline :points="waveformPoints" fill="none" :stroke="mode==='squid'?'#57068c':'#E88D00'" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>

        <!-- M100 peak marker and label (deflection near 100 ms). MEG components are labelled M since field polarity depends on source orientation, not on inherent polarity. The cy coordinate is derived from the mode's amplitude so the dot lands on the averaged trace. -->
        <circle cx="173" :cy="m100Y" r="1.6" fill="#57068c"/>
        <text x="173" :y="m100Y + 12" text-anchor="middle" fill="#57068c" font-size="2.8" font-weight="700">M100</text>

        <!-- M200 peak marker and label (deflection near 200 ms) -->
        <circle cx="240" :cy="m200Y" r="1.6" fill="#57068c"/>
        <text x="240" :y="m200Y - 5" text-anchor="middle" fill="#57068c" font-size="2.8" font-weight="700">M200</text>
      </svg>

      <!-- Noise level slider (only on the signal step). Positioned below the plot, right aligned. Controls the magnitude of noise added on top of the averaged ERP. -->
      <div v-if="step === 'signal'" class="noise-control"
           style="position: absolute !important; bottom: 16px !important; right: 24px !important; top: auto !important; left: auto !important; background: rgba(255,255,255,0.95); border: 1px solid #ddd; border-radius: 4px; padding: 3px 8px; display: flex; align-items: center; gap: 6px; font-size: 11px; box-shadow: 0 1px 2px rgba(0,0,0,0.08); z-index: 5;">
        <span style="color: #57068c; font-weight: 700;">Noise</span>
        <input type="range" v-model.number="noiseLevel" min="0" max="100" step="1"
               style="width: 90px; accent-color: #57068c; cursor: pointer;" aria-label="Noise level" />
        <span style="color: #666; font-variant-numeric: tabular-nums; min-width: 24px; text-align: right;">{{ noiseLevel }}</span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed } from 'vue'

const props = defineProps({
  step: { type: String, required: true, validator: v => ['brain','neurons','sensor','signal'].includes(v) },
  mode: { type: String, default: 'squid', validator: v => ['squid','opm'].includes(v) }
})

// User-controlled noise level (0 = clean averaged trace, 100 = heavy noise)
const noiseLevel = ref(0)

// Peak y coordinates, derived from the mode's signal amplitude, so the dot markers
// land on the averaged trace regardless of SQUID or OPM scaling.
// Baseline y = 95. M100 is a negative deflection (y > 95), M200 a positive one (y < 95).
const signalAmp = computed(() => (props.mode === 'opm' ? 30 : 22))
const m100Y = computed(() => 95 + signalAmp.value)
const m200Y = computed(() => 95 - signalAmp.value * 0.7)

// User-controlled magnetic field strength for the OPM Rb atoms animation.
// 0 = no field, every atom's spin points straight up (fully aligned by the laser).
// 100 = strong field, spins are tilted away from the pumped axis.
const bField = ref(0)

// Deterministic per-atom tilt seeds. Each atom gets a stable pseudo-random tilt direction
// so that sliding the B field produces a smooth, reproducible layout change.
const atomSeeds = [
  { id: 0,  x: 172, y: 50, seed:  0.35, opacity: 0.70 },
  { id: 1,  x: 192, y: 50, seed: -0.75, opacity: 0.70 },
  { id: 2,  x: 212, y: 50, seed:  0.90, opacity: 0.70 },
  { id: 3,  x: 232, y: 50, seed: -0.25, opacity: 0.70 },
  { id: 4,  x: 172, y: 70, seed: -0.60, opacity: 0.55 },
  { id: 5,  x: 192, y: 70, seed:  0.15, opacity: 0.55 },
  { id: 6,  x: 212, y: 70, seed: -0.95, opacity: 0.55 },
  { id: 7,  x: 232, y: 70, seed:  0.50, opacity: 0.55 },
  { id: 8,  x: 172, y: 88, seed:  0.80, opacity: 0.45 },
  { id: 9,  x: 192, y: 88, seed: -0.40, opacity: 0.45 },
  { id: 10, x: 212, y: 88, seed:  0.25, opacity: 0.45 },
  { id: 11, x: 232, y: 88, seed: -0.85, opacity: 0.45 },
]

// Each atom's spin is drawn as a short line from the atom centre to a tip.
// Tilt angle from the vertical scales with bField, so at B=0 every arrow points straight up
// and at B=100 the set shows a spread of directions.
const rbAtoms = computed(() => {
  const maxTiltDeg = 85
  const factor = bField.value / 100
  const L = 7
  return atomSeeds.map(a => {
    const angleDeg = a.seed * maxTiltDeg * factor
    const rad = angleDeg * Math.PI / 180
    return {
      id: a.id,
      x: a.x,
      y: a.y,
      opacity: a.opacity,
      tipX: (a.x + Math.sin(rad) * L).toFixed(2),
      tipY: (a.y - Math.cos(rad) * L).toFixed(2),
    }
  })
})

const waveformPoints = computed(() => {
  // Signal amplitude per sensor modality (OPM is closer to the scalp, so larger signal)
  const amp = props.mode === 'opm' ? 30 : 22
  // Noise ceiling at slider max. OPM has a higher intrinsic noise floor than SQUID.
  const noiseCeiling = props.mode === 'opm' ? 7 : 5
  const noiseAmp = (noiseLevel.value / 100) * noiseCeiling

  const pts = []
  // x = 40 maps to t = 100 ms pre-stim, x = 440 maps to t = 500 ms post-stim
  for (let x = 40; x <= 440; x += 2) {
    const t_ms = ((x - 40) / 400) * 600 - 100
    // M100: deflection centered at 100 ms
    const m100 = -Math.exp(-((t_ms - 100) ** 2) / 700) * amp
    // M200: smaller opposite deflection centered at 200 ms
    const m200 = Math.exp(-((t_ms - 200) ** 2) / 1300) * amp * 0.7
    const signal = m100 + m200
    // Multi-frequency pseudo-noise. Zero when noiseAmp is zero, so the ERP stays clean at the slider minimum.
    const n = noiseAmp * (
      Math.sin(t_ms * 0.37 + 1.2) * 0.35 +
      Math.sin(t_ms * 1.13 + 3.1) * 0.30 +
      Math.sin(t_ms * 3.20 + 0.7) * 0.20 +
      Math.sin(t_ms * 7.50 + 2.4) * 0.15
    )
    // Positive signal points up (smaller y in SVG). Baseline at y = 95.
    const y = 95 - signal - n
    pts.push(`${x},${y.toFixed(1)}`)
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