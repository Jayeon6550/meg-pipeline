# Diagnostics

One-off investigations run while building the pipeline. They are kept because
each one produced a decision that is now baked into the numbered stages, and
because re-running them is the fastest way to check that a decision still holds
after the acquisition protocol changes.

None of them is part of `run_all.py`. Run any of them directly with the project
environment.

| Script | Question it answered | Outcome |
|---|---|---|
| `t_digitization_check.py` | Do the FastSCAN files parse, and in what units? | Millimetres, 8 stylus points, 3398 surface points |
| `t_coil_search.py` | Which five stylus points are the head-position coils, and in what order do they map onto the `.mrk` rows? | File order (identity), not the order commented in the FieldTrip script |
| `t_coil_sensitivity.py` | How much does the ear-landmark ambiguity matter? | 8.4 mm mean displacement at the sensors; became a reported limitation |
| `t_mrk_array.py` | Does MNE average a list of marker files, and are arrays equivalent to paths? | Yes to both |
| `t_headshape.py` (inline) | How far does the digitized cloud extend? | To 148 mm above the fiducial plane, well above any scalp |
| `t_coreg_strategy.py` | Uniform or three-axis scaling, and which points to fit? | Uniform; three-axis inflates the head 59% vertically |
| `t_growhair.py`, `t_growhair2.py` | What scalp-to-hair allowance does the data support? | ~5 mm; the face offset is not a usable criterion because fsaverage's face differs |
| `t_geometry_check.py` | Are the responsive sensors where they should be? | Yes: visual posterior, motor left-lateralised |
| `t_alignment.py` | Does the head sit correctly inside the helmet? | Yes |
| `t_artifact_check.py`, `t_artifact2.py` | What is the large deflection at 180 to 200 ms? | A bilateral ocular artefact with an antisymmetric field |
| `t_dipole_check.py` | Does an independent single-dipole fit agree with the distributed solutions? | Yes for visual and motor |
| `t_roi_check.py` | Are the expected generators present, or genuinely absent? | Present, carrying 49 to 100 per cent of the maximum |
