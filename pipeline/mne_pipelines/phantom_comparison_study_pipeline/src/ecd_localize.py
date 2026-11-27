"""Per-ECD OPM localization (paper method, corrected reader).
Segment via ai110 + per-sequence 11 Hz burst peaks; read the field at the FIRST PEAK of each
burst (paper timing), DC-removed and sign-aligned to ai109; AVERAGE all sequences (streamed,
so all ~60 reps are used at low memory); Sarvas single-sphere current-dipole fit each of 49 ECDs.
NO common-field removal and NO phase-referencing - the first-peak maps are clean dipoles (GOF ~0.99).
"""
import os,sys,numpy as np
sys.path.insert(0,'.'); import fiflib, config, sarvasfit as sf
def build_maps(tag='100uA', nsec=None, f0=11.03, exclude=('s27_bz',), method='peak'):
    H=fiflib.read_header(FN:=config.run_path(tag)); fs=H['sfreq']; meg=fiflib.meg_picks(H)
    names=[H['names'][i] for i in meg]; keep=np.array([i for i,n in enumerate(names) if n not in exclude])
    R=H['r0'][meg][keep]; N=H['ez'][meg][keep]; c0,_=sf.sphere_fit(R)
    i109=H['names'].index('ai109'); i110=H['names'].index('ai110')
    NB=len(H['bufs']); spb=fiflib.nsamp_per_buf(H); nb_total=NB if nsec is None else min(int(nsec),NB)
    # Pass 1: analog channels only (small) -> triggers, 11 Hz envelope, per-sequence burst onsets
    a9=[];a10=[]
    for b in range(0,nb_total,60):
        D=fiflib.read_block(H,b,min(60,nb_total-b)); a9.append(D[i109]); a10.append(D[i110])
    a109=np.concatenate(a9); a110=np.concatenate(a10); T=len(a109); t=np.arange(T)/fs
    thr=0.4*a110.max(); mind=int(8*fs); P=[]; last=-9e9
    for i in range(1,len(a110)-1):
        if a110[i]>thr and a110[i]>=a110[i-1] and a110[i]>a110[i+1] and (i-last)>mind: P.append(i/fs); last=i
    P=np.array(P)
    W=int(0.09*fs);hop=int(0.005*fs);cs=np.cos(2*np.pi*f0*np.arange(W)/fs);sn=np.sin(2*np.pi*f0*np.arange(W)/fs)
    env=np.array([np.hypot((a109[j*hop:j*hop+W]*cs).mean(),(a109[j*hop:j*hop+W]*sn).mean()) for j in range((len(a109)-W)//hop)]); te=(np.arange(len(env))*hop+W/2)/fs
    def peaks(a,b):
        seg=(te>a)&(te<b); tt=te[seg]; ee=env[seg]; pk=[]; last=-9
        for i in range(1,len(ee)-1):
            if ee[i]>ee[i-1] and ee[i]>=ee[i+1] and ee[i]>0.30*ee.max() and (tt[i]-last)>0.22: pk.append(tt[i]); last=tt[i]
        return np.array(pk)
    NE=49; bursts=[]
    for s in range(len(P)-1):
        pks=peaks(P[s]+0.3,P[s]+13.6)
        for j in range(min(NE,len(pks))): bursts.append((j,pks[j]))
    # Pass 2: stream MEG chunks, accumulate first-peak maps
    acc=[np.zeros(len(keep)) for _ in range(NE)]; cnt=[0]*NE; fc=int(0.09*fs); wlen=int(0.18*fs)
    for b in range(0,nb_total,60):
        nb=min(60,nb_total-b); D=fiflib.read_block(H,b,nb); MEGc=D[meg][keep]; base=b*spb; L=MEGc.shape[1]
        for j,onset in bursts:
            ia=int(onset*fs)-base; ib=ia+wlen
            if ia<0 or ib>L: continue
            ig=int(onset*fs); a9w=a109[ig:ig+wlen]-a109[ig:ig+wlen].mean(); kpk=int(np.argmax(np.abs(a9w[:fc])))
            acc[j]+=(MEGc[:,ia+kpk]-MEGc[:,ia:ib].mean(1))*np.sign(a9w[kpk]); cnt[j]+=1
    maps=np.array([acc[j]/max(cnt[j],1) for j in range(NE)])
    return maps,R,N,c0,int(min(cnt))
def localize(tag='100uA'):
    maps,R,N,c0,nseq=build_maps(tag)
    pos=[];gof=[]
    for m in maps:
        o=sf.fit_dipole(m/np.linalg.norm(m),R,N,c0,n_starts=6); pos.append(o['pos']); gof.append(o['gof'])
    pos=np.array(pos); gof=np.array(gof)
    gt=np.load(config.DATA_DIR+'/ground_truth.npz'); ECDgt=gt['ECDs'][:49,:3]/1000
    def kab(A,B):
        Ac=A-A.mean(0);Bc=B-B.mean(0);U,S,Vt=np.linalg.svd(Ac.T@Bc);Dm=np.diag([1,1,np.sign(np.linalg.det(U@Vt))]);Rm=U@Dm@Vt;return Rm,B.mean(0)-A.mean(0)@Rm
    Rm,tt=kab(pos,ECDgt); err=np.linalg.norm(pos@Rm+tt-ECDgt,axis=1)*1000
    np.savez(config.CACHE_DIR+f'/ecd_result_{tag}.npz',pos=pos,gof=gof,err=err,ECDgt=ECDgt,nseq=nseq)
    print("%s: %d seq | medGOF %.3f | Procrustes err median %.2f mean %.2f mm (paper 3.48)"%(tag,nseq,np.median(gof),np.median(err),err.mean()))
    return err,gof
if __name__=='__main__': localize('100uA')
