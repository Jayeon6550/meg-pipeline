import sys, numpy as np, traceback
WS = r"C:\Users\hz3752\Documents\Claude\Projects\Abstract + Poster salzburg conference\reproduction_OPM"
LOG = open(WS + r"\_out.txt", "w")
def log(*a): print(*a, file=LOG, flush=True);
try:
    import mne; mne.set_log_level("ERROR")
    RAW = r"C:\Users\hz3752\Desktop\phantom_data\phantom-calibration-data\phantom-calibration-data\sub-phantom\20241015_120636_sub-Phantom_file-phantom100microAmperes_raw.fif"
    raw = mne.io.read_raw_fif(RAW, preload=False, verbose="ERROR").pick("mag")
    info = raw.info; log("mne", mne.__version__, "nchan", info["nchan"])
    d = np.load(WS + r"\supersweep_100uA.npz", allow_pickle=True); sup = d["sup"]; fsd = float(d["fsd"])
    env = np.sqrt((sup**2).mean(0)); k = np.ones(int(0.03*fsd))/int(0.03*fsd); es = np.convolve(env, k, "same")
    mind = int(0.28*fsd); pk = []; last = -10**9; thr = es.mean()*0.5
    for i in range(1, len(es)-1):
        if es[i] > es[i-1] and es[i] >= es[i+1] and es[i] > thr and (i-last) > mind: pk.append(i); last = i
    pk = np.array(pk)[:50]; log("bursts", len(pk))
    def fpk(o):
        w = sup[:, o:o+int(0.16*fsd)]; g = w.std(0); return w[:, int(np.argmax(g))]
    M = np.array([fpk(o) for o in pk])
    u = M.mean(0); u = u/np.linalg.norm(u)               # common-mode direction
    Mc = M - (M @ u)[:, None] * u[None, :]                # remove rank-1 common (manual SSP)
    poss = np.array([c["loc"][:3] for c in info["chs"]])
    A = np.c_[2*poss, np.ones(len(poss))]; sol, *_ = np.linalg.lstsq(A, (poss**2).sum(1), rcond=None)
    sphere = mne.make_sphere_model(r0=sol[:3], head_radius=None, verbose="ERROR")
    cov = mne.make_ad_hoc_cov(info, std=dict(mag=5e-13))
    loc = []; gofs = []
    for m in Mc:
        ev = mne.EvokedArray(m[:, None], info, tmin=0.0)
        dip = mne.fit_dipole(ev, cov, sphere, verbose="ERROR")[0]
        loc.append(dip.pos[0]); gofs.append(float(dip.gof[0]))
    loc = np.array(loc)*1000; gofs = np.array(gofs)
    log("fit_dipole done. GOF median %.1f%%  radius(mm) median %.1f" %
        (np.median(gofs), np.median(np.linalg.norm(loc-loc.mean(0), axis=1))))
    gt = np.load(WS + r"\ground_truth.npz"); Q = gt["ECDs"][:, :3]
    def rigid(Aa, Bb):
        Ac, Bc = Aa-Aa.mean(0), Bb-Bb.mean(0); U, S, Vt = np.linalg.svd(Ac.T@Bc); Rm = U@Vt
        if np.linalg.det(Rm) < 0: Vt[-1] *= -1; Rm = U@Vt
        return Aa@Rm + (Bb.mean(0)-Aa.mean(0)@Rm)
    X = loc.copy()
    for _ in range(60):
        j = np.array([np.argmin(np.linalg.norm(Q-x, axis=1)) for x in X]); X = rigid(loc, Q[j])
    err = np.linalg.norm(X-Q[j], axis=1)
    log("ICP nearest-GT error (mm): mean %.2f median %.2f   (paper OPM 3.48)" % (err.mean(), np.median(err)))
    log("distinct GT targets hit: %d / %d" % (len(set(j.tolist())), len(Q)))
    log("per-ECD GOF: >80%%: %d, >50%%: %d of %d" % ((gofs>80).sum(), (gofs>50).sum(), len(gofs)))
    np.savez(WS + r"\mne_localized_100uA.npz", loc=loc, aligned=X, assigned=j, err=err, gt=Q, gof=gofs)
    log("SAVED mne_localized_100uA.npz")
except Exception:
    log("ERROR:\n" + traceback.format_exc())
LOG.close()
