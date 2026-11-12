import sys, numpy as np
sys.path.insert(0, '.'); import sarvasfit as sf
TAG = sys.argv[1] if len(sys.argv) > 1 else '100uA'
d = np.load(f'supersweep_{TAG}.npz', allow_pickle=True)
sup = d['sup']; fsd = float(d['fsd']); R = d['R']; N = d['N']
gt = np.load('ground_truth.npz'); ECD = gt['ECDs']; vSph = gt['vSph0'].mean(0)/1000.0  # m, phantom
# --- detect exactly ~50 ordered ECD bursts in the 15 s super-sweep ---
env = np.sqrt((sup**2).mean(0)); k = np.ones(int(0.03*fsd))/int(0.03*fsd); es = np.convolve(env, k, 'same')
for md in [0.32, 0.30, 0.28, 0.26, 0.34, 0.36]:
    mind = int(md*fsd); pk = []; last = -10**9; thr = es.mean()*0.5
    for i in range(1, len(es)-1):
        if es[i] > es[i-1] and es[i] >= es[i+1] and es[i] > thr and (i-last) > mind: pk.append(i); last = i
    if abs(len(pk)-50) <= 2: break
pk = np.array(pk)
print(f"[{TAG}] detected {len(pk)} ordered bursts (min-dist {md}s)")
# --- complex 11 Hz map per burst ---
def cmap(o):
    w = int(0.16*fsd); t = np.arange(o, o+w)/fsd
    B = np.c_[np.cos(2*np.pi*11*t), np.sin(2*np.pi*11*t)]; c = np.linalg.pinv(B) @ sup[:, o:o+w].T
    return c[0] + 1j*c[1]
Z = np.array([cmap(p) for p in pk]); proj = lambda z: np.real(z*np.exp(-1j*np.angle((z*np.abs(z)).sum())))
M = np.array([proj(z) for z in Z])
# --- localize: shell-constrained Sarvas + common-mode (rank-1) nuisance ---
center, _ = sf.sphere_fit(R)
common = M.mean(0)  # dominant shared (drive) field
pos = []
for g in range(len(M)):
    o = sf.fit_shell(M[g], R, N, center, radius=0.065, H_extra=common[:, None], n_starts=10)
    pos.append(o['pos'])
pos = np.array(pos)
# --- Procrustes align localized (device) to GT positions (phantom, same driver order) ---
n = min(len(pos), 50); P = pos[:n]*1000.0; Q = ECD[:n, :3]  # mm
def procrustes(A, B):  # rigid: find R,t mapping A->B
    Ac, Bc = A-A.mean(0), B-B.mean(0)
    U, S, Vt = np.linalg.svd(Ac.T @ Bc); Rm = U @ Vt
    if np.linalg.det(Rm) < 0: Vt[-1] *= -1; Rm = U @ Vt
    t = B.mean(0) - A.mean(0) @ Rm; return A @ Rm + t
Pa = procrustes(P, Q)
err = np.linalg.norm(Pa - Q, axis=1)  # mm per-ECD after rigid co-registration
print(f"  localized {n} ECDs; ABSOLUTE error vs GT (post-rigid-align):")
print(f"    mean {err.mean():.2f}  median {np.median(err):.2f}  mm   (paper OPM: 3.48 mm)")
# --- relative (inter-dipole) error: distance-matrix comparison (frame-invariant) ---
DP = np.linalg.norm(P[:, None]-P[None], axis=2); DQ = np.linalg.norm(Q[:, None]-Q[None], axis=2)
iu = np.triu_indices(n, 1)
print(f"  RELATIVE (inter-ECD distance) error: median|Δd| {np.median(np.abs(DP[iu]-DQ[iu])):.2f} mm, "
      f"corr {np.corrcoef(DP[iu], DQ[iu])[0,1]:.3f}")
np.savez(f'localized_{TAG}.npz', pos_device=pos, pos_aligned=Pa, gt=Q, err=err, center=center)
print("  saved localized_%s.npz" % TAG)
