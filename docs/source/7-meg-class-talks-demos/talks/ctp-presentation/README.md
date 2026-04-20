# CTP Presentation

NeuroWaves MEG/EEG Core — CTP Knowledge Exchange Presentation, built with [Slidev](https://sli.dev).

## Setup

Requires Node.js 18+.

```bash
npm install
```

## Run

Start the dev server (slides hot-reload as you edit `slides.md`):

```bash
npm run dev
```

Open http://localhost:3030 in your browser.

## Build & Export

```bash
npm run build    # static SPA in ./dist
npm run export   # export to PDF (requires: npm i -D playwright-chromium)
```

## Files

- `slides.md` — the presentation source
- `components/` — custom Vue components
- `public/` — static assets
