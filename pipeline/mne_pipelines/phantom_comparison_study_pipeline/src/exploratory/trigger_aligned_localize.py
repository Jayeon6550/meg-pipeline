import sys, numpy as np
sys.path.insert(0, '.'); import fiflib, sarvasfit as sf
FN = sys.argv[1] if len(sys.argv) > 1 else r"/sessions/happy-sweet-babbage/mnt/phantom_data/phantom-calibration-data/phantom-calibration-data/sub-phantom/20241015_120636_sub-Phantom_file-phantom100microAmperes_raw.fif"
CUR = 102.58
H = fiflib.read_header(FN); fs = H['sfreq']; meg = fiflib.meg_picks(H); adc=[i for i,k in enumerate(H['kinds']) if k!=1]; nbuf=len(H['bufs']); DS=5; fsd=fs/DS
# ---- pass 1: trigger onsets from ai110 (11 Hz amplitude peaks) ----
hop=int(0.02*fs); win=int(0.06*fs); amp=[]
megparts=[]
for b in range(0,nbuf,120):
    D=fiflib.read_block(H,b,min(120,nbuf-b))
    trg=D[adc[1]].astype(float); n=(len(trg)-win)//hop
    for i in range(n):
        s=i*hop; seg=trg[s:s+win]; tl=np.arange(win)/fs
        B=np.c_[np.cos(2*np.pi*11*tl),np.sin(2*np.pi*11*tl),np.ones(win)]
        c=np.linalg.lstsq(B,seg,rcond=None)[0]; amp.append(np.hypot(c[0],c[1]))
    m=(D[meg]).astype(np.float32); nn=(m.shape[1]//DS)*DS; megparts.append(m[:,:nn].reshape(len(meg),-1,DS).mean(2))
amp=np.array(amp); fsa=fs/hop
data=np.concatenate(megparts,1); del megparts
X=np.fft.rfft(data,axis=1); fr=np.fft.rfftfreq(data.shape[1],1/fsd); X[:,~((fr>=9)&(fr<=13))]=0
data=np.fft.irfft(X,n=data.shape[1],axis=1).astype(np.float32); del X
thr=amp.mean()+amp.std(); pk=[];last=-10**9;mind=int(0.4*fsa)
for i in range(1,len(amp)-1):
    if amp[i]>amp[i-1] and amp[i]>=amp[i+1] and amp[i]>thr and (i-last)>mind: pk.append(i);last=i
onsets=np.array(pk)/fsa           # seconds
T=1.0; t0=np.median(onsets % T)
K=np.round((onsets-t0)/T).astype(int); nEv=len(onsets)
print("trigger events %d, grid t0=%.3f, span %d s"%(nEv,t0,K.max()))
# ---- epoch MEG at trigger grid; per-event complex 11Hz map ----
PRE=int(0.05*fsd); W=int(0.18*fsd); tl=np.arange(W)/fsd
Bm=np.c_[np.cos(2*np.pi*11*tl),np.sin(2*np.pi*11*tl)]; Bi=np.linalg.pinv(Bm)
Z=[]; kk=[]
for k in K:
    a=int(round((t0+k*T)*fsd))-PRE; b=a+W
    if a>=0 and b<=data.shape[1]:
        c=Bi@data[:,a:b].T; Z.append(c[0]+1j*c[1]); kk.append(k)
Z=np.array(Z); kk=np.array(kk)
# ---- find fold period P: coherent averaging of common-removed maps ----
Zc=Z-Z.mean(0)
def coh(P):
    lab=kk%P; tot=0;cnt=0
    for g in range(P):
        idx=np.where(lab==g)[0]
        if len(idx)>=3: tot+=np.abs(Zc[idx].mean(0)).sum(); cnt+=1
    return tot/cnt
scores={P:coh(P) for P in [25,28,40,48,49,50,51,52,56]}
bestP=max(scores,key=scores.get)
print("fold-period coherence (common-removed):", {k:round(v*1e12,2) for k,v in scores.items()})
print("best P =",bestP)
np.savez('trigaligned_100uA.npz', Z=Z, kk=kk, R=H['r0'][meg], N=H['ez'][meg], bestP=bestP)
print("saved trigaligned_100uA.npz")
