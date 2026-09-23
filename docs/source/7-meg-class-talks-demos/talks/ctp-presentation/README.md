# CTP Presentation

NeuroWaves MEG/EEG Core - CTP Knowledge Exchange Presentation, built with [Slidev](https://sli.dev).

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
npm run build:site      # production deck for /ctp-presentation/
npm run build:document  # Sphinx document fragment + interactive component bundle
npm run export   # export to PDF (requires: npm i -D playwright-chromium)
```

## Deployment

The documentation workflow builds the deck with a `/ctp-presentation/` base
path and publishes it with the rest of the site at
<https://neurowaves.science/ctp-presentation/>. It also generates a normal
Sphinx document page from `slides.md`; the custom Vue figures are mounted
directly in that page, without an iframe.

The focused `build-ctp-slides.yml` workflow validates deck changes and uploads
the static site and PDF as workflow artifacts; it does not deploy a separate
Cloudflare Pages project.

## Files

- `slides.md` - the presentation source
- `components/` - custom Vue components
- `public/` - static assets
- `scripts/build-document.mjs` - generates the document HTML from `slides.md`
- `document-entry.js` - mounts interactive Vue figures in the document page
