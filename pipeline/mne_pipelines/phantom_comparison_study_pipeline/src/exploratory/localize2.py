"""Test effect of dropping bad OPM channels + dead-coil handling on dipole GOF & error.
Reuses aligned averaged sweep (fold_100uA.npz, P=12, no 1s-removal). No re-read."""
import sys, numpy as np
sys.path.insert(0,'.'); import sarvasfit as sf
d=np.load('/sessions/zealous-pensive-galileo/mnt/outputs/cache/fold_100uA.npz')
sup=d['sup']; fsd=float(d['fsd']); P=float(d['P']); R=d['R']; N=d['N']
gt=np.load('ground_truth.npz'); GT=gt['ECDs'][:,:3]-gt['vSph0'].mean(0)
GT=GT[:49]   # coil 50 damaged -> 49 active ECDs
# bad channel indices (0-based MEG order): s27_bz(defected)=52; worst phantom-response failures
MASKS={'all96':[], 'drop_s27':[52], 'drop6':[52,60,51,61,12,11]}
# burst detection on FULL array (channel-independent reference)
def bursts(sig):
    se=np.sqrt((sig**2).mean(0)); k=np.ones(int(0.03*fsd))/int(0.03*fsd); es=np.convolve(se,k,'same')
    mind=int(P/55*fsd); pk=[]; last=-10**9; thr=es.mean()*0.5
    for i in range(1,len(es)-1):
        if es[i]>es[i-1] and es[i]>=es[i+1] and es[i]>thr and (i-last)>mind: pk.append(i); last=i
    return np.array(pk)
def proc(A,B):
    Ac,Bc=A-A.mean(0),B-B.mean(0); U,S,Vt=np.linalg.svd(Ac.T@Bc); Rm=U@Vt
    if np.linalg.det(Rm)<0: Vt[-1]*=-1; Rm=U@Vt
    return A@Rm+(B.mean(0)-A.mean(0)@Rm)
def besterr(pos):
    n=min(len(pos),49); best=None
    for dr in (1,-1):
        for sh in range(49):
            idx=[((sh+i) if dr>0 else (sh-i))%49 for i in range(n)]; Q=GT[idx]
            Pa=proc(pos[:n],Q); e=np.linalg.norm(Pa-Q,axis=1)
            if best is None or np.median(e)<best[0]: best=(np.median(e),e.mean())
    return best
pk=bursts(sup)
for name,bad in MASKS.items():
    keep=np.array([i for i in range(sup.shape[0]) if i not in bad])
    s=sup[keep]; Rk=R[keep]; Nk=N[keep]; center,_=sf.sphere_fit(Rk)
    def peakmap(o):
        w=int(0.09*fsd); a=max(0,o-w); b=min(s.shape[1],o+w); seg=s[:,a:b]; return seg[:,np.argmax((seg**2).mean(0))]
    M=np.array([peakmap(p) for p in pk])
    for homog in (False,True):
        pos=[]; gof=[]
        for m in M:
            o=sf.fit_dipole_h(m,Rk,Nk,center,homog=homog,n_starts=3); pos.append(o['pos']*1000); gof.append(o['gof'])
        pos=np.array(pos); me,mn=besterr(pos)
        print("%-10s nch=%2d homog=%-5s | medGOF %.3f | one-to-one err median %.1f mean %.1f mm"%(
            name,len(keep),homog,np.median(gof),me,mn))
