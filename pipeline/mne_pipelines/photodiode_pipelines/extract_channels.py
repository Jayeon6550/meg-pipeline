"""
Extract trigger + photodiode channels from the two KIT .con files into small
.npz files, so the multi-GB originals never have to be read again.

Channel map (from the experiment notes, MEG/lab channel numbers = 0-indexed
KIT channels = MNE picks):
    224  trigger  (PTB pixel-mode via VPixx DataPixx)
    232  photodiode box HIGH sensitivity channel
    233  photodiode box LOW  sensitivity channel

The two recordings swap which screen sits on which sensitivity channel:
    _01 : 232=stimulus monitor (high),  233=projector (low)
    _02 : 232=projector (high),         233=stimulus monitor (low)
"""
import mne, numpy as np, os

HERE = r"C:\Users\hz3752\Desktop\photodiode_tests"
FILES = {"01": "sub-photodiode_01.con", "02": "sub-photodiode_02.con"}
KEEP = [224, 232, 233]

for tag, fname in FILES.items():
    path = os.path.join(HERE, fname)
    print(f"\n===== {fname} =====", flush=True)
    raw = mne.io.read_raw_kit(path, preload=False, verbose="error")
    sf = raw.info["sfreq"]; n = raw.n_times
    types = raw.get_channel_types()
    misc = [i for i, t in enumerate(types) if t in ("misc", "stim")]
    print(f"sfreq {sf} Hz   n_times {n}   dur {n/sf:.1f} s   n_misc {len(misc)}", flush=True)

    mn = np.full(len(misc), np.inf); mx = np.full(len(misc), -np.inf)
    buf = {k: np.empty(n, np.float32) for k in KEEP}
    step = 500000
    for s in range(0, n, step):
        e = min(s + step, n)
        d = raw.get_data(picks=misc, start=s, stop=e)
        mn = np.minimum(mn, d.min(1)); mx = np.maximum(mx, d.max(1))
        for k in KEEP:
            buf[k][s:e] = d[misc.index(k)].astype(np.float32)
    print("  channels carrying signal (p2p > 0.5 V):", flush=True)
    for j, i in enumerate(misc):
        if mx[j] - mn[j] > 0.5:
            print(f"    idx {i:3d} {raw.ch_names[i]:<10s} p2p {mx[j]-mn[j]:8.4f}  "
                  f"min {mn[j]:8.4f} max {mx[j]:8.4f}", flush=True)

    out = os.path.join(HERE, f"aux_{tag}.npz")
    np.savez_compressed(out, sfreq=sf, n=n,
                        ch224=buf[224], ch232=buf[232], ch233=buf[233])
    print(f"  wrote {out}  ({os.path.getsize(out)/1e6:.1f} MB)", flush=True)

print("\nDONE", flush=True)
