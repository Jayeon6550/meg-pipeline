"""Faithful localization with bad-channel removal + dead-coil-50 handling.
Paper: 90/96 OPM channels; coil 50 damaged -> 49 active ECDs."""
import sys, numpy as np
sys.path.insert(0,'.'); import fiflib, sarvasfit as sf
ROOT="/sessions/zealous-pensive-galileo/mnt/phantom_data/phantom-calibration-data/phantom-calibration-data"
FN=ROOT+"/sub-phantom/20241015_120636_sub-Phantom_file-phantom100microAmperes_raw.fif"
P=float(sys.argv[1]) if len(sys.argv)>1 else 14.5
NSEC=int(sys.argv[2]) if len(sys.argv)>2 else 200
qc=np.load("chan_qc.npz",allow_pickle=True); badidx=set(int(x) for x in qc["bad_z"])
H=fiflib.read_header(FN); fs=H['sfreq']; meg=fiflib.meg_picks(H); DS=5; fsd=fs/DS
names=np.array([H['names'][i] for i in meg])
good=np.array([j for j in range(len(meg)) if j not in badidx])
print("dropping %d bad channels -> %d good (paper: 90)"%(len(meg)-len(good),len(good)))
parts=[]
for b in range(0,min(NSEC,len(H['bufs'])),100):
    D=fiflib.read_block(H,b,min(100,min(NSEC,len(H['bufs']))-b)); n=(D.shape[1]//DS)*DS
    parts.append(D[meg][:, :n].reshape(len(meg),-1,DS).mean(2).astype(np.float32))
X=np.concatenate(parts,1).astype(np.float32); del parts
X=X[good]; R=H['r0'][meg][good]; N=H['ez'][meg][good]
Fx=np.fft.rfft(X,axis=1); fr=np.fft.rfftfreq(X.shape[1],1/fsd); Fx[:,fr<0.5]=0
X=np.fft.irfft(Fx,n=X.shape[1],axis=1).astype(np.float32); del Fx
# fold + per-sweep alignment (good channels only)
SW=int(round(P*fsd)); nsw=X.shape[1]//SW; sweeps=X[:,:nsw*SW].reshape(X.shape[0],nsw,SW)
ref=sweeps[:,0,:].copy(); acc=ref.astype(np.float64).copy(); used=1; msh=int(0.04*fsd)
for s in range(1,nsw):
    sw=sweeps[:,s,:]; best=(0,-1e30)
    for sh in range(-msh,msh+1,2):
        v=float((np.roll(sw,-sh,axis=1)*ref).sum())
        if v>best[1]: best=(sh,v)
    acc+=np.roll(sw,-best[0],axis=1); used+=1
sup=(acc/used).astype(np.float32)
# detect bursts
se=np.sqrt((sup**2).mean(0)); k=np.ones(int(0.03*fsd))/int(0.03*fsd); es=np.convolve(se,k,'same')
mind=int(P/60*fsd); pk=[]; last=-10**9; thr=es.mean()*0.5
for i in range(1,len(es)-1):
    if es[i]>es[i-1] and es[i]>=es[i+1] and es[i]>thr and (i-last)>mind: pk.append(i); last=i
pk=np.array(pk)
# dead coil 50 = largest circular gap between consecutive bursts -> rotate so seq starts after it
gaps=np.diff(np.r_[pk,pk[0]+SW]); dead=np.argmax(gaps)
order=np.r_[pk[dead+1:],pk[:dead+1]]     # coil1 first ... coil49 last (coil50 absent)
print("bursts %d ; dead-coil gap at burst %d (gap %.2fs vs med %.2fs)"%(len(pk),dead,gaps[dead]/fsd,np.median(gaps)/fsd))
def peakmap(o):
    w=int(0.09*fsd); s0=max(0,o-w); s1=min(sup.shape[1],o+w); seg=sup[:,s0:s1]
    return seg[:,np.argmax((seg**2).mean(0))]
M=np.array([peakmap(p) for p in order]); center,_=sf.sphere_fit(R)
Mc=M-M.mean(1,keepdims=True); sv=np.linalg.svd(Mc,compute_uv=False); sv/=sv[0]
er=(sv.sum()**2)/(sv**2).sum()
gt=np.load('ground_truth.npz'); GT=gt['ECDs'][:49,:3]-gt['vSph0'].mean(0)  # 49 active coils
pos=[]; gof=[]
for m in M:
    o=sf.fit_dipole(m,R,N,center,n_starts=5); pos.append(o['pos']*1000); gof.append(o['gof'])
pos=np.array(pos); gof=np.array(gof)
def proc(A,B):
    Ac,Bc=A-A.mean(0),B-B.mean(0); U,S,Vt=np.linalg.svd(Ac.T@Bc); Rm=U@Vt
    if np.linalg.det(Rm)<0: Vt[-1]*=-1; Rm=U@Vt
    return A@Rm+(B.mean(0)-A.mean(0)@Rm)
n=min(len(pos),49); best=None
for dr in (1,-1):
    for sh in range(49):
        idx=[((sh+i) if dr>0 else (sh-i))%49 for i in range(n)]; Q=GT[idx]
        Pa=proc(pos[:n],Q); e=np.linalg.norm(Pa-Q,axis=1)
        if best is None or np.median(e)<best[0]: best=(np.median(e),e.mean(),Pa,Q)
print("effrank %.1f | median GOF %.3f | one-to-one abs err median %.1f mean %.1f mm (paper 3.48)"%(
    er,np.median(gof),best[0],best[1]))
