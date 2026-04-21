<template>
  <div class="meg-demo">
    <h2 class="intro-title">How MEG Sensors Work</h2>
    <p class="intro-sub">Two technologies exist for measuring the brain's magnetic fields, click a card to explore</p>
    <div class="intro-cards">
      <a href="#/6" class="icard squid" aria-label="Explore SQUID-MEG" @click.prevent="go(6)">
        <img src="/images/squid-system.png" class="icard-img" alt="SQUID-MEG system" />
        <div class="icard-head purple">SQUID-MEG</div>
        <div class="icard-body">Superconducting Quantum Interference Device (SQUID) sensors at 4 K.<br/>Gold-standard conventional system.</div>
        <div class="icard-specs"> 4 fT/√Hz · Fixed helmet</div>
        <div class="icard-go purple">Explore the operation of SQUID sensors →</div>
      </a>
      <a href="#/10" class="icard opm" aria-label="Explore OPM-MEG" @click.prevent="go(10)">
        <img src="/images/opm-system.jpg" class="icard-img" alt="OPM-MEG system" />
        <div class="icard-head gold">OPM-MEG</div>
        <div class="icard-body"> Optically Pumped Magnetometers (OPM), Rubidium vapor at room temp.<br/>Next-generation on-scalp sensors.</div>
        <div class="icard-specs"> 12 fT/√Hz · Adjustable scalp-to-sensor distance</div>
        <div class="icard-go gold">Explore the operation of OPM sensors →</div>
      </a>
    </div>
  </div>
</template>

<script setup>
// Intro-only picker. Each card is a plain <a> — preserves the original
// image + heading + body + specs + go-link layout (Slidev's built-in
// <Link> component was distorting the card content's styling).
// We intercept the click and call Slidev's useNav().go(N) for reliable
// navigation across versions. The href="#/N" is kept for middle-click /
// open-in-new-tab and accessibility.
//   - SQUID path starts at slide 6
//   - OPM   path starts at slide 10
// If slides are reordered, update BOTH the href and the go() call.
import { useNav } from '@slidev/client'
const nav = useNav()
function go(n) {
  nav.go(n)
}
</script>

<style scoped>
.meg-demo {
  font-family: 'Inter', sans-serif;
  width: 100%;
  max-width: 820px;
  margin: 0 auto;
  text-align: center;
  padding: 6px 8px 0;
  box-sizing: border-box;
}

.intro-title {
  color: #57068c;
  font-size: 26px;
  font-weight: 800;
  margin: 0 0 4px;
}
.intro-sub {
  color: #666;
  font-size: 13px;
  margin: 0 0 16px;
}

.intro-cards {
  display: flex;
  gap: 20px;
  justify-content: center;
  align-items: stretch;
}

.icard {
  display: block;
  width: 340px;
  padding: 14px 16px;
  border-radius: 12px;
  text-align: left;
  text-decoration: none;
  color: inherit;
  transition: all .25s;
  border: 2px solid transparent;
  cursor: pointer;
}
.icard.squid { background: #F5F0FA; border-color: #d4c0ea; }
.icard.squid:hover { border-color: #57068c; transform: translateY(-3px); box-shadow: 0 6px 18px rgba(87,6,140,.18); }
.icard.opm { background: #FFF8EE; border-color: #f0d8a8; }
.icard.opm:hover { border-color: #E88D00; transform: translateY(-3px); box-shadow: 0 6px 18px rgba(232,141,0,.18); }

.icard-img { width: 100%; height: 180px; object-fit: cover; border-radius: 8px; margin-bottom: 10px; }
.icard-head { font-size: 19px; font-weight: 800; margin-bottom: 5px; }
.icard-head.purple { color: #57068c; }
.icard-head.gold { color: #E88D00; }
.icard-body { font-size: 12px; color: #555; line-height: 1.45; margin-bottom: 6px; }
.icard-specs { font-size: 10px; color: #999; font-weight: 600; margin-bottom: 8px; }
.icard-go { font-size: 13px; font-weight: 700; }
.icard-go.purple { color: #57068c; }
.icard-go.gold { color: #E88D00; }
</style>
