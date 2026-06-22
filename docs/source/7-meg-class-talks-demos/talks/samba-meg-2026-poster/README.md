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

Install [Typst](https://github.com/typst/typst) (`winget install Typst.Typst`),
then run the commands below **from the repository root**. `--root .` lets Typst
reach the shared template at `docs/source/_templates/...` that the poster imports
with `../../../_templates/...`.

Set short path variables first so the PDF is written **into this poster folder**
(next to `poster.typ`), not at the repo root (PowerShell):

```powershell
$dir = "docs/source/7-meg-class-talks-demos/talks/samba-meg-2026-poster"
$poster = "$dir/poster.typ"
```

**Live rendering (recommended).** `typst watch` recompiles on every save, so you
edit `poster.typ` and the output updates instantly. Open the output file in a
viewer that auto-reloads (VS Code's PDF preview, or a browser tab for PNG):

```powershell
# Live PDF, written next to poster.typ; it refreshes on every save
typst watch --root . $poster "$dir/SAMBA_MEG_2026_Poster.pdf"

# Live PNG preview, also in the poster folder (--ppi controls resolution)
typst watch --root . --format png --ppi 120 $poster "$dir/poster_view.png"
```

Stop watching with `Ctrl+C`.

**One-off build (PDF in the poster folder):**

```powershell
typst compile --root . $poster "$dir/SAMBA_MEG_2026_Poster.pdf"
```

On macOS/Linux the commands are identical; just use `dir=...`, `poster=...` and
`$dir`/`$poster` shell-variable syntax for your shell.

> Note: the locally built `SAMBA_MEG_2026_Poster.pdf` / `poster_view.png` are
> generated artifacts — leave them out of commits (the GitHub Action produces the
> official PDF). They are ignored by this folder's `.gitignore`.
