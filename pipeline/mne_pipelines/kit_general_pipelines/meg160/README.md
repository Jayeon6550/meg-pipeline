# MEG160 (KIT / Yokogawa / Ricoh MEG Laboratory software)

`Meg160_20260723/` is the MEG160 software of the NYUAD KIT system (the copy
taken on 2026-07-23), kept here so that stage 0 of the KIT general pipeline
(`../0-kit_meg160_calm_noise_reduction.py`) runs the same program on every
computer. It is the vendor's software, kept in this private repository for
lab use only; do not redistribute it.

```
Meg160_20260723/
  Bin/        executables: offlineMeg160E.exe (offline analysis, English UI),
              offlineMeg160.exe, Meg160(USB).exe / Meg160E(USB).exe (acquisition),
              acquisition helpers and DLLs
  AppInfo/    analysis settings (DenoiseConfig.txt holds the noise-reduction
              defaults, DenoiseEntry.dat the last dialog entries, MacroLib.dat macros)
  SysFiles/   system description of the NYUAD KIT (channels, calibration, model PQ1128R)
```

## The C:\Meg160 folder

The programs read and write their settings in **`C:\Meg160`**, whatever folder
they are started from (the paths `C:\Meg160\AppInfo`, `C:\Meg160\SysFiles` and
`C:\Meg160\TempFiles` are fixed inside the executables). The copy here supplies
the executable; the settings MEG160 uses, including the noise-reduction values
pre-filled in its dialog, are the ones in `C:\Meg160\AppInfo` of the computer
that runs it.

On a computer without `C:\Meg160`, stage 0 can create it from this copy:

```bash
python 0-kit_meg160_calm_noise_reduction.py -c <config> --install-meg160-home
```

It copies `AppInfo/` and `SysFiles/` and creates an empty `TempFiles/`. It never
writes into an existing `C:\Meg160`. The stage records the SHA-256 of
`C:\Meg160\AppInfo\DenoiseConfig.txt` and of the executable in the provenance
of every file it writes.

## How stage 0 drives the program

MEG160 has no command or macro that runs the noise reduction:

- `offlineMeg160E.exe <file> -b<Macro> -o<output>` (or `-no`) runs a macro in
  batch mode (log in `C:\Meg160\TempFiles\BatchLog.txt`), but the macro commands
  are limited to channel selection, averaging, extraction, arithmetic,
  baseline correction, moving average, digital filters (HPF, LPF, BPF, BEF,
  FIR, IIR) and the Hz-template hum removal. CALM, TSPCA and SNS are not
  macro commands.
- The OLE Automation interface (`AutoOpenFile`, `AutoGetRawData`,
  `AutoSetRawData`, `AutoSaveFileAs`, ...) has no noise-reduction call.

Stage 0 therefore operates the program's own dialog, exactly as a person does,
by sending Windows messages to its windows (no mouse or keyboard input, so
the computer stays usable while it runs):

| Step | What is sent | MEG160 identifiers |
|---|---|---|
| Open the recording | command line `offlineMeg160E.exe <input.con>` | main window title `MegLaboratory  - [<file>]` |
| Edit > Noise Reduction | `WM_COMMAND` 34263 to the main window | dialog `Noise Reduction` |
| Read (and optionally set) the parameters | edit boxes of the dialog | reference channels 2184, start time 2206, end time 2186, fixed/moving range 2192/2198, CALM/TSPCA 3662/3663, environmental noise 3660, MEG channels 2182 |
| Execute | button 1 | confirmation `It will take N[second]: OK ?` (Yes = 6) |
| Completion | `C:\Meg160\TempFiles\NoiseReduct.txt` rewritten with the CALM weights, main window idle again | |
| File > Save As | `WM_COMMAND` 57604 | file name 1152, **with Data Part** 3638 (must be ticked), Save 1 |
| Close | `WM_CLOSE` | |

Any other message box MEG160 shows (an error, a warning) stops the recording:
its text goes into the stage summary, MEG160 is closed and no output is kept.
The start-up splash (a picture without text) and the progress window of a
long noise reduction are not message boxes and are waited for.

## Known MEG160 behaviour: 16-bit overflow

MEG160 saves 16-bit samples and does not saturate them. Where the
noise-reduced value of a sample exceeds the range (about plus or minus 33 pT
on the NYUAD KIT, reached in recordings whose raw signal is already close to
the A/D limit), the saved value is shifted by 65536 counts, i.e. it has the
opposite sign. This happens in the program itself, with or without stage 0.
Stage 0 detects and counts these samples (see the stage documentation).
