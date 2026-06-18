# SAMBA × MEG 2026 — Conference Poster

A0 portrait poster for **SAMBA × MEG**, University of Salzburg, 2–3 July 2026.

**Benchmarking SQUID and OPM Magnetoencephalography with a Dry Phantom —
source localization accuracy and its dependence on sensor count.**
Hadi Zaatiti, Daisuke Oyama, Yoshiaki Adachi.

## Files

| File | Purpose |
|------|---------|
| `poster.typ` | Poster source. Imports the shared NYUAD template. |
| `assets/` | Figures (shielded room, phantom, results plots). |

The reusable template lives at `docs/source/_templates/typst/nyuad-poster.typ`
and can be used for future NYUAD posters.

## Building

You do **not** need a local Typst install. The poster is built automatically by
GitHub Actions (`.github/workflows/build-samba-poster.yml`) on every push/PR that
touches this folder or the template:

- the compiled PDF is uploaded as a **workflow artifact** (Actions tab → run →
  Artifacts → `samba-meg-2026-poster-pdf`);
- on push to `main`, the PDF is also attached to the **`samba-meg-2026-poster`
  GitHub Release** for a stable download link.

### Optional local preview

If you happen to have [Typst](https://github.com/typst/typst) installed:

```bash
typst compile --root ../../../.. poster.typ
```

(`--root` points at the repository root so the `../../../_templates/...` import
resolves.)
