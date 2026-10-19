"""Localize the 5 marker (HPI) coils from a 43 Hz sub-markercoil run (Figure A2b OPM sequence:
coil k at (k-1)*50 t_osc for 24 t_osc, t_osc=1/43 s, period 625 t_osc). Phase of coil1 is found
by scanning for the offset that makes the 5 coil patterns most mutually distinct. Each coil is fit
as a magnetic dipole. tag: closest | liftoff."""
import os, sys, numpy as np
sys.path.insert(0,'.'); import fiflib, config, sarvasfit as sf
RUNS={'closest':'sub-markercoil/20241015_112341_sub-MarkerCoil_file-DefiniteMeasurement_raw.fif',
      'liftoff':'sub-markercoil/20241015_162207_sub-MarkerCoil_file-LargeShiftOutwardsMarkerCoilsMeasurement43Hz100microAmperes_raw.fif'}
tag=sys.argv[1] if len(sys.argv)>1 else 'closest'
H=fiflib.read_header(os.path.join(config.PHANTOM_DATA,RUNS[tag])); fs=H['sfreq']; meg=fiflib.meg_picks(H)
R=H['r0'][meg]; N=H['ez'][meg]; c0,_=sf.sphere_fit(R)
f0=43.0; tosc=1/f0; P=625*tosc; SW=int(round(P*fs))
nb=min(150,len(H['bufs'])); D=fiflib.read_block(H,0,nb)[meg]; T=D.shape[1]; t=np.arange(T)/fs
nseq=T//SW
bw=int(20*tosc*fs)   # 20 t_osc analysis window inside each 24 t_osc burst
def coilZ(phi_samp):
    """return 5 complex patterns (nch,5) at offset phi + k*50 t_osc, averaged over sequences"""
    out=[]
    for kk in range(5):
        off=int(phi_samp + kk*50*tosc*fs); Zs=[]
        for s in range(nseq):
            a=s*SW+off; b=a+bw
            if b>T: continue
            seg=D[:,a:b]; tl=t[a:b]
            Zs.append((seg*np.cos(2*np.pi*f0*tl)).mean(1)+1j*(seg*np.sin(2*np.pi*f0*tl)).mean(1))
        out.append(np.mean(Zs,0))
    return np.array(out)   # (5, nch)
# phase scan: maximize distinctness (1 - mean off-diagonal |corr|) of the 5 patterns
grid=np.linspace(0,P,40,endpoint=False)
best=None
for phi in grid:
    Z=coilZ(phi*fs); Zn=Z/ (np.linalg.norm(Z,axis=1,keepdims=True)+1e-30)
    Cm=np.abs(Zn.conj()@Zn.T.conj().conj()); 
    Cm=np.abs(Zn@Zn.conj().T)
    off=Cm[np.triu_indices(5,1)].mean(); dist=1-off
    if best is None or dist>best[0]: best=(dist,phi)
dist,phi=best
print("[%s] best coil1 phase = %.3f s (distinctness %.3f); nseq=%d"%(tag,phi,dist,nseq))
Z=coilZ(phi*fs)
mu=1e-7
def leadM(r0):
    dv=R-r0; d=np.linalg.norm(dv,axis=1); rh=dv/d[:,None]; ndotr=(N*rh).sum(1)
    return mu*(3*ndotr[:,None]*rh - N)/d[:,None]**3
def fitmag(b):
    best=None
    def resid(r0):
        L=leadM(r0); m,_,_,_=np.linalg.lstsq(L,b,rcond=None); res=b-L@m; return res@res,1-(res@res)/(b@b),m
    for s in range(24):
        r0=c0+0.04*np.random.RandomState(s).randn(3)
        xo,fo=sf._nm(lambda r:resid(r)[0],r0,[0.008,0.008,0.008],iters=300)
        if best is None or fo<best[1]: best=(xo,fo)
    r0=best[0]; _,g,m=resid(r0); return r0,g
pos=[]; gof=[]
for kk in range(5):
    z=Z[kk]; th=np.angle((z*np.abs(z)).sum()); b=np.real(z*np.exp(-1j*th))
    r0,g=fitmag(b); pos.append((r0-c0)*1000); gof.append(g)
    print("  COIL%d pos(mm)=%s |pos|=%.1f GOF=%.3f"%(kk+1,np.round((r0-c0)*1000,1),np.linalg.norm(r0-c0)*1000,g))
pos=np.array(pos)
DM=np.linalg.norm(pos[:,None]-pos[None],axis=2); iu=np.triu_indices(5,1)
print("marker pairwise distances (mm): min %.1f max %.1f"%(DM[iu].min(),DM[iu].max()))
np.savez(os.path.join(config.CACHE_DIR,'markers_%s.npz'%tag),pos=pos,gof=gof,center=c0)
print("saved markers_%s.npz"%tag)
