"""Research sound-event classification only; no emotion or animal-language translation."""
import csv,json,hashlib,wave
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly
from scipy.fft import dct
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from sklearn.metrics import f1_score,classification_report
from math import gcd

def features(path):
    with wave.open(str(path),'rb') as w:
        sr=w.getframerate();ch=w.getnchannels();n=w.getnframes()
        if w.getsampwidth()!=2 or ch not in (1,2) or not 8000<=sr<=48000 or not .25<=n/sr<=15:raise ValueError('Unsupported PCM16 WAV')
        x=np.frombuffer(w.readframes(n),dtype='<i2').astype(float).reshape(-1,ch).mean(1)/32768
    if len(x)!=n or np.sqrt(np.mean(x*x))<1e-5:raise ValueError('Invalid or silent audio')
    g=gcd(sr,16000);x=resample_poly(x,16000//g,sr//g)
    frames=np.lib.stride_tricks.sliding_window_view(x,400)[::160]*np.hanning(400)
    spectrum=np.abs(np.fft.rfft(frames))**2
    edges=np.unique(np.round(np.geomspace(1,spectrum.shape[1],33)).astype(int));bands=np.stack([np.log1p(spectrum[:,a-1:b].mean(1)) for a,b in zip(edges,edges[1:])],axis=1)
    cep=dct(bands,axis=1,norm='ortho')[:,:13]
    return np.r_[cep.mean(0),cep.std(0),np.sqrt(np.mean(x*x)),np.mean(np.signbit(x[1:])!=np.signbit(x[:-1]))]

def abstain(probs,labels,threshold):
    p=np.asarray(probs,dtype=float)
    if p.shape!=(len(labels),) or not len(labels) or not np.isfinite(p).all() or (p<0).any() or not np.isclose(p.sum(),1):raise ValueError('Invalid probabilities')
    i=int(p.argmax());return {'sound_event':labels[i] if threshold is not None and p[i]>=threshold else 'unknown','score':float(p[i]),'emotion':'unknown','translation':None,'review_required':True}

def train(root,metadata,rights,out):
    root=Path(root).resolve();receipt=json.loads(Path(rights).read_text());allowed=set(receipt['approved_filenames'])
    if not receipt.get('reviewer') or not receipt.get('source_url') or not receipt.get('license_url') or not allowed:raise ValueError('Per-file rights review required')
    rows=[r for r in csv.DictReader(Path(metadata).open(encoding='utf-8')) if r['filename'] in allowed];groups={};seen=set();splits={k:[] for k in ('train','validation','test')}
    for r in rows:
        name=r['filename'];group=r['src_file'];fold=int(r['fold']);p=(root/name).resolve()
        if name in seen or not p.is_relative_to(root) or not group or fold not in range(1,6):raise ValueError('Invalid source row')
        seen.add(name);split='train' if fold<=3 else 'validation' if fold==4 else 'test'
        if group in groups and groups[group]!=split:raise ValueError('Source recording leakage')
        groups[group]=split;splits[split].append((features(p),r['category']))
    if seen!=allowed or any(not v for v in splits.values()):raise ValueError('Missing approved files or split')
    labels={y for _,y in splits['train']}
    if len(labels)<2 or any({y for _,y in v}!=labels for v in splits.values()):raise ValueError('Class coverage required in each split')
    X,y=zip(*splits['train']);model=make_pipeline(StandardScaler(),SVC(class_weight='balanced',probability=True,random_state=42));model.fit(X,y)
    X,y=zip(*splits['validation']);p=model.predict_proba(X);y=np.asarray(y);pred=model.classes_[p.argmax(1)];threshold=None
    for t in (.5,.6,.7,.8,.9,.95):
        keep=p.max(1)>=t
        if keep.sum()>=10 and (pred[keep]==y[keep]).mean()>=.8:threshold=t;break
    X,y=zip(*splits['test']);p=model.predict_proba(X);decisions=[abstain(q,list(model.classes_),threshold) for q in p];keep=[i for i,r in enumerate(decisions) if r['sound_event']!='unknown'];raw=model.predict(X)
    report={'scope':'Sound-event classification only; no animal emotion inference','macro_f1':f1_score(y,raw,average='macro'),'class_report':classification_report(y,raw,output_dict=True,zero_division=0),'coverage':len(keep)/len(y),'selective_accuracy':sum(decisions[i]['sound_event']==y[i] for i in keep)/len(keep) if keep else None,'threshold':threshold,'split_counts':{k:len(v) for k,v in splits.items()},'rights_receipt_sha256':hashlib.sha256(Path(rights).read_bytes()).hexdigest(),'production_approved':False}
    out=Path(out);out.mkdir(parents=True,exist_ok=False);(out/'metrics.json').write_text(json.dumps(report,indent=2));return report
if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--metadata',required=True);p.add_argument('--rights',required=True);p.add_argument('--out',required=True);a=p.parse_args();print(json.dumps(train(a.root,a.metadata,a.rights,a.out),indent=2))
