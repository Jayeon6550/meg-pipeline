import sys, numpy as np
sys.path.insert(0, '.'); import sarvasfit as sf
d = np.load('trigaligned_100uA.npz'); Z = d['Z']; kk = d['kk']; R = d['R']; N = d['N']; P = 50
gt = np.load('ground_truth.npz'); Q = gt['ECDs'][:, :3]
# fold by 50 -> complex map per ECD
M = []
for g in range(P):
    idx = np.where(kk % P == g)[0]
    M.append(Z[idx].mean(0))
M = np.array(M)                      # (50,96) complex
proj = lambda z: np.real(z*np.exp(-1j*np.angle((z*np.abs(z)).sum())))
Mr = np.array([proj(z) for z in M])  # real maps
# distinctness
mn = Mr - Mr.mean(1, keepdims=True); mn /= np.linalg.norm(mn, axis=1, keepdims=True)+1e-30
C = np.abs(mn@mn.T); print("inter-ECD map |corr| median %.3f (low=distinct)" % np.median(C[np.triu_indices(P,1)]))
# common-mode (shared) direction
common = Mr.mean(0)
center, _ = sf.sphere_fit(R)
# localize each: shell-constrained + common nuisance
loc = []
for g in range(P):
    o = sf.fit_shell(Mr[g], R, N, center, radius=0.065, H_extra=common[:,None], n_starts=12)
    loc.append(o['pos'])
loc = np.array(loc)*1000  # mm
# ICP: align localized (device) to GT (phantom), correspondence-free
def rigid(A,B):
    Ac,Bc=A-A.mean(0),B-B.mean(0); U,S,Vt=np.linalg.svd(Ac.T@Bc); Rm=U@Vt
    if np.linalg.det(Rm)<0: Vt[-1]*=-1; Rm=U@Vt
    return A@Rm+(B.mean(0)-A.mean(0)@Rm)
X=loc.copy(); prev=1e9
for it in range(100):
    j=np.array([np.argmin(np.linalg.norm(Q-x,axis=1)) for x in X]); X=rigid(loc,Q[j])
    e=np.linalg.norm(X-Q[j],axis=1).mean()
    if abs(prev-e)<1e-4: break
    prev=e
err=np.linalg.norm(X-Q[j],axis=1)
print("ICP localization error vs GT (mm): mean %.2f median %.2f  (paper OPM 3.48)"%(err.mean(),np.median(err)))
print("distinct GT targets hit: %d/%d"%(len(set(j.tolist())),P))
print("per-ECD error distribution (mm): p25 %.1f p50 %.1f p75 %.1f max %.1f"%(np.percentile(err,25),np.median(err),np.percentile(err,75),err.max()))
np.savez('fold50_result.npz',loc=loc,aligned=X,assigned=j,err=err,gt=Q,Mr=Mr,center=center)
print("saved fold50_result.npz")
