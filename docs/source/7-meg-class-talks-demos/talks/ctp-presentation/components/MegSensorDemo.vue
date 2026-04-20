<template>
  <div class="meg-demo">
    <h2 class="intro-title">How MEG Sensors Work</h2>
    <p class="intro-sub">Two technologies exist for measuring the brain's magnetic fields — click a card to explore</p>
    <div class="intro-cards">
      <Link to="6" class="icard squid" title="Explore SQUID-MEG path">
        <img src="/images/squid-system.png" class="icard-img" alt="SQUID-MEG system" />
        <div class="icard-head purple">SQUID-MEG</div>
        <div class="icard-body">Superconducting sensors at 4 K.<br/>Gold-standard conventional system.</div>
        <div class="icard-specs">208 ch · 4 fT/√Hz · Fixed helmet</div>
        <div class="icard-go purple">Explore SQUID path →</div>
      </Link>
      <Link to="10" class="icard opm" title="Explore OPM-MEG path">
        <img src="/images/opm-system.jpg" class="icard-img" alt="OPM-MEG system" />
        <div class="icard-head gold">OPM-MEG</div>
        <div class="icard-body">Rubidium vapor at room temp.<br/>Next-generation wearable system.</div>
        <div class="icard-specs">96 ch · 12 fT/√Hz · On-scalp</div>
        <div class="icard-go gold">Explore OPM path →</div>
      </Link>
    </div>
  </div>
</template>

<script setup>
// Picker is slide 5. Each card uses Slidev's built-in <Link> component
// to navigate — more reliable than hash URLs across Slidev versions.
//   SQUID path starts at slide 6 (SQUID · Step 1)
//   OPM   path starts at slide 10 (OPM   · Step 1)
// If slides are reordered, update the `to` values above.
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
