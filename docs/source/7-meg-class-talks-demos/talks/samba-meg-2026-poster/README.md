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

The poster is built locally with [Typst](https://github.com/typst/typst)
(`winget install Typst.Typst`), and the compiled `SAMBA_MEG_2026_Poster.pdf` is
committed to this folder alongside the source. Run the commands below **from the
repository root** — `--root .` lets Typst reach the shared template at
`docs/source/_templates/...` that the poster imports with `../../../_templates/...`.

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

> Note: commit the built `SAMBA_MEG_2026_Poster.pdf` together with any source
> changes. The `poster_view.png` / `pg_*.png` previews are scratch files and are
> ignored by this folder's `.gitignore`.
