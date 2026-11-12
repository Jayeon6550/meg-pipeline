"""Localize each coil's first-peak map (plain Sarvas magnetometer fit, paper Sec 2.4)
from the cleaned averaged sweep, and compare to CT ground truth."""
import sys, numpy as np, matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
sys.path.insert(0,'.'); import sarvasfit as sf
tag=sys.argv[1] if len(sys.argv)>1 else '100uA'
mode=sys.argv[2] if len(sys.argv)>2 else 'shell'   # 'free' or 'shell'
C="/sessions/zealous-pensive-galileo/mnt/outputs/cache/"
d=np.load(C+f"sweep_{tag}.npz"); sup=d['sup']; fsd=float(d['fsd']); P=float(d['P']); R=d['R']; N=d['N']
gt=np.load('ground_truth.npz'); E=gt['ECDs']; GTpos=E[:,:3]-gt['vSph0'].mean(0)  # mm, sphere-centered
# --- detect ordered bursts ---
se=np.sqrt((sup**2).mean(0)); k=np.ones(int(0.03*fsd))/int(0.03*fsd); es=np.convolve(se,k,'same')
mind=int(P/55*fsd); pk=[]; last=-10**9; thr=es.mean()*0.5
for i in range(1,len(es)-1):
    if es[i]>es[i-1] and es[i]>=es[i+1] and es[i]>thr and (i-last)>mind: pk.append(i); last=i
pk=np.array(pk); print("[%s] %d bursts in averaged sweep (P=%.2fs)"%(tag,len(pk),P))
# first-peak instantaneous map per burst (sample of max across-sensor RMS in +-1 cycle)
def peakmap(o):
    w=int(0.09*fsd); s0=max(0,o-w); s1=min(sup.shape[1],o+w)
    seg=sup[:,s0:s1]; j=np.argmax((seg**2).mean(0)); return seg[:,j]
M=np.array([peakmap(p) for p in pk])
Mc=M-M.mean(1,keepdims=True); sv=np.linalg.svd(Mc,compute_uv=False); sv/=sv[0]
er=(sv.sum()**2)/(sv**2).sum(); print("  effrank of maps %.1f ; inter-map |corr| median %.2f"%(er,
     np.median(np.abs(np.corrcoef(Mc)[np.triu_indices(len(Mc),1)]))))
# --- Sarvas fit ---
center,rad=sf.sphere_fit(R); print("  sensor sphere center %s r=%.1fmm"%(np.round(center*1000,1),rad*1000))
pos=[]; gof=[]
for m in M:
    if mode=='shell':
        o=sf.fit_shell(m,R,N,center,radius=0.065,n_starts=8)
    else:
        o=sf.fit_dipole(m,R,N,center,n_starts=6)
    pos.append(o['pos']); gof.append(o['gof'])
pos=np.array(pos)*1000.0; gof=np.array(gof)   # mm, device frame
print("  median GOF %.3f ; fitted |pos| median %.1fmm"%(np.median(gof),np.median(np.linalg.norm(pos-center*1000,axis=1))))
# --- co-register to GT: rigid Procrustes, search cyclic shift + reflection (time order ~ driver order) ---
def procrustes(A,B):
    Ac,Bc=A-A.mean(0),B-B.mean(0); U,S,Vt=np.linalg.svd(Ac.T@Bc); Rm=U@Vt
    if np.linalg.det(Rm)<0: Vt[-1]*=-1; Rm=U@Vt
    return A@Rm+(B.mean(0)-A.mean(0)@Rm)
n=min(len(pos),49); Pp=pos[:n]
# GT active coils = 49 (coil50 damaged). Try aligning to GT[:n] over cyclic shifts & direction.
best=None
for direction in (1,-1):
    for shift in range(0,49):
        idx=[( (shift+i) if direction>0 else (shift-i) )%49 for i in range(n)]
        Q=GTpos[idx]
        Pa=procrustes(Pp,Q); e=np.linalg.norm(Pa-Q,axis=1)
        if best is None or np.median(e)<best[0]: best=(np.median(e),e.mean(),shift,direction,Pa,Q)
medE,meanE,shift,direction,Pa,Q=best
print("  ONE-TO-ONE abs error (best cyclic align shift=%d dir=%d): median %.2f  mean %.2f mm  (paper 3.48)"%(shift,direction,medE,meanE))
# order-free: nearest-GT after same rigid transform
Dall=np.linalg.norm(Pa[:,None]-GTpos[None,:49],axis=2); nn=Dall.min(1)
print("  NEAREST-GT error (order-free): median %.2f mean %.2f mm"%(np.median(nn),nn.mean()))
# relative inter-dipole geometry
DP=np.linalg.norm(Pp[:,None]-Pp[None],axis=2); DQ=np.linalg.norm(Q[:,None]-Q[None],axis=2); iu=np.triu_indices(n,1)
print("  RELATIVE inter-dipole: median|dd| %.2fmm corr %.3f"%(np.median(np.abs(DP[iu]-DQ[iu])),np.corrcoef(DP[iu],DQ[iu])[0,1]))
np.savez(C+f"loc_{tag}.npz",pos=pos,Pa=Pa,Q=Q,gof=gof,err=np.linalg.norm(Pa-Q,axis=1))
# plot
fig=plt.figure(figsize=(12,5))
ax=fig.add_subplot(121,projection='3d'); ax.scatter(*Q.T,c='g',s=30,label='GT'); ax.scatter(*Pa.T,c='r',s=15,label='fit');
for a,b in zip(Pa,Q): ax.plot(*np.c_[a,b],c='gray',lw=.5)
ax.set_title('fit vs GT (rigid aligned) %s'%tag); ax.legend()
ax2=fig.add_subplot(122); ax2.plot(np.arange(len(sv)),sv,'o-'); ax2.set_title('map singular values (effrank %.1f)'%er); ax2.grid(alpha=.3)
plt.tight_layout(); plt.savefig('localize_paper_%s.png'%tag,dpi=85); print("saved localize_paper_%s.png"%tag)
