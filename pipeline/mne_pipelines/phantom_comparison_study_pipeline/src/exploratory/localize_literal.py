"""Definitive faithful test: literal paper method on the non-stripped aligned average.
first-peak map -> Sarvas fit, with at most a per-map UNIFORM (homogeneous 3-comp) nuisance
(the minimal physical model of common pickup a magnetometer sees). Reports GOF honestly."""
import sys, numpy as np
sys.path.insert(0,'.'); import sarvasfit as sf
d=np.load('/sessions/zealous-pensive-galileo/mnt/outputs/cache/fold_100uA.npz')  # blind-aligned fold, P=12, NO 1s removal
sup=d['sup']; fsd=float(d['fsd']); P=float(d['P']); R=d['R']; N=d['N']
gt=np.load('ground_truth.npz'); GTpos=gt['ECDs'][:,:3]-gt['vSph0'].mean(0)
se=np.sqrt((sup**2).mean(0)); k=np.ones(int(0.03*fsd))/int(0.03*fsd); es=np.convolve(se,k,'same')
mind=int(P/55*fsd); pk=[]; last=-10**9; thr=es.mean()*0.5
for i in range(1,len(es)-1):
    if es[i]>es[i-1] and es[i]>=es[i+1] and es[i]>thr and (i-last)>mind: pk.append(i); last=i
pk=np.array(pk); print("bursts %d (P=%.1fs, no 1s-removal)"%(len(pk),P))
def peakmap(o):
    w=int(0.09*fsd); s0=max(0,o-w); s1=min(sup.shape[1],o+w); seg=sup[:,s0:s1]
    return seg[:,np.argmax((seg**2).mean(0))]
M=np.array([peakmap(p) for p in pk]); center,_=sf.sphere_fit(R)
for label,homog in (('plain dipole',False),('dipole+uniform nuisance',True)):
    pos=[]; gof=[]
    for m in M:
        o=sf.fit_dipole_h(m,R,N,center,homog=homog,n_starts=6); pos.append(o['pos']*1000); gof.append(o['gof'])
    pos=np.array(pos); gof=np.array(gof)
    # cyclic Procrustes to GT
    def proc(A,B):
        Ac,Bc=A-A.mean(0),B-B.mean(0); U,S,Vt=np.linalg.svd(Ac.T@Bc); Rm=U@Vt
        if np.linalg.det(Rm)<0: Vt[-1]*=-1; Rm=U@Vt
        return A@Rm+(B.mean(0)-A.mean(0)@Rm)
    n=min(len(pos),49); best=None
    for dr in (1,-1):
        for sh in range(49):
            idx=[((sh+i) if dr>0 else (sh-i))%49 for i in range(n)]; Q=GTpos[idx]
            Pa=proc(pos[:n],Q); e=np.linalg.norm(Pa-Q,axis=1)
            if best is None or np.median(e)<best[0]: best=(np.median(e),e.mean(),Pa,Q)
    print("  [%s] median GOF %.3f | one-to-one abs err median %.1f mean %.1f mm (paper 3.48)"%(
        label,np.median(gof),best[0],best[1]))
