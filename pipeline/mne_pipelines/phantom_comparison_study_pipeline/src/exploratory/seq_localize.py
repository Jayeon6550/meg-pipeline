"""Fit the 49 sequential first-peak maps and compare one-to-one to phantomInfo rows 1..49.
Also scan the phase (which slot is ECD01) to see if any alignment yields low geometric error."""
import os, sys, numpy as np
sys.path.insert(0,'.'); import sarvasfit as sf, config
tag=sys.argv[1] if len(sys.argv)>1 else '100uA'
d=np.load(os.path.join(config.CACHE_DIR,'seqfold_%s.npz'%tag),allow_pickle=True)
M=d['M']; R=d['R']; N=d['N']
gt=np.load(os.path.join(config.DATA_DIR,'ground_truth.npz')); G=gt['ECDs'][:,:3]-gt['vSph0'].mean(0)  # mm
center,_=sf.sphere_fit(R)
# fit each map (dipole + uniform nuisance to absorb the common field)
pos=[]; gof=[]
for m in M:
    o=sf.fit_dipole_h(m,R,N,center,homog=True,n_starts=5); pos.append(o['pos']*1000); gof.append(o['gof'])
pos=np.array(pos); gof=np.array(gof)
print("[%s] median GOF %.3f ; effrank of maps ~ (see seq_fold)"%(tag,np.median(gof)))
def proc(A,B):
    Ac,Bc=A-A.mean(0),B-B.mean(0); U,S,Vt=np.linalg.svd(Ac.T@Bc); Rm=U@Vt
    if np.linalg.det(Rm)<0: Vt[-1]*=-1; Rm=U@Vt
    return A@Rm+(B.mean(0)-A.mean(0)@Rm)
# our maps are ECD01..49 order (index i -> ECD i+1 -> G[i]).
n=49; A=pos[:n]; B=G[:n]
Pa=proc(A,B); e=np.linalg.norm(Pa-B,axis=1)
print("one-to-one (ECD i -> row i): median %.1f mean %.1f mm (paper 3.48)"%(np.median(e),e.mean()))
# phase scan: rotate the ECD assignment by k (in case ECD01 slot is off) and also allow reversal
best=None
for rev in (1,-1):
    for k in range(49):
        idx=[((k+i) if rev>0 else (k-i))%49 for i in range(49)]
        Pa=proc(pos[idx],G[:49]); e=np.linalg.norm(Pa-G[:49],axis=1)
        if best is None or np.median(e)<best[0]: best=(np.median(e),e.mean(),k,rev)
print("best over phase/reversal: median %.1f mean %.1f mm (shift %d rev %d)"%best)
# nearest-GT (order-free) sanity
Pa0=proc(pos[:49],G[:49]); nn=np.linalg.norm(Pa0[:,None]-G[None,:49],axis=2).min(1)
print("nearest-GT (order-free): median %.1f mean %.1f mm"%(np.median(nn),nn.mean()))
