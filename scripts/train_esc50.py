"""ESC-50 research-only animal sound baseline. Not emotion or language inference."""
import json,csv
from pathlib import Path
import numpy as np
from scipy.io import wavfile
from scipy.signal import spectrogram
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score,f1_score,classification_report
import joblib
ANIMALS={"dog","rooster","pig","cow","frog","cat","hen","insects","sheep","crow"}
def extract(path):
    sr,x=wavfile.read(path)
    if x.ndim>1:x=x.mean(axis=1)
    x=x.astype(np.float32)
    x/=max(float(np.max(np.abs(x))),1)
    f,t,s=spectrogram(x,fs=sr,nperseg=1024,noverlap=512,mode="psd")
    edges=np.geomspace(80,min(sr/2,18000),33)
    bands=[]
    for lo,hi in zip(edges[:-1],edges[1:]):
        mask=(f>=lo)&(f<hi)
        v=np.log1p(s[mask].mean(axis=0)*1e6) if mask.any() else np.zeros(s.shape[1])
        bands.extend([v.mean(),v.std(),np.percentile(v,90)])
    return np.array(bands,dtype=np.float32)
def main():
    root=Path("data/esc50/ESC-50-master")
    with (root/"meta/esc50.csv").open() as f:rows=list(csv.DictReader(f))
    # Published folds preserve recording groups; no tuning on fold 5.
    X=[];y=[];fold=[]
    for row in rows:
        X.append(extract(root/"audio"/row["filename"]))
        y.append(row["category"] if row["category"] in ANIMALS else "other")
        fold.append(int(row["fold"]))
    X=np.stack(X);y=np.array(y);fold=np.array(fold)
    model=RandomForestClassifier(n_estimators=180,max_depth=14,class_weight="balanced_subsample",random_state=42,n_jobs=2)
    model.fit(X[fold<=3],y[fold<=3])
    out={}
    for name,mask in (("validation",fold==4),("test",fold==5)):
        pred=model.predict(X[mask])
        out[name]={"n":int(mask.sum()),"accuracy":accuracy_score(y[mask],pred),"macro_f1":f1_score(y[mask],pred,average="macro"),"per_class":classification_report(y[mask],pred,output_dict=True,zero_division=0)}
    out["scope"]="ESC-50 acoustic category classifier, not emotion inference; non-commercial research dataset"
    out["train_count"]=int((fold<=3).sum())
    dest=Path("data/esc50/research_artifacts");dest.mkdir(parents=True,exist_ok=True)
    joblib.dump({"model":model,"feature":"log-band PSD statistics v1"},dest/"classifier.joblib")
    (dest/"metrics.json").write_text(json.dumps(out,indent=2))
    print(json.dumps({"train":out["train_count"],"validation":{k:v for k,v in out["validation"].items() if k!="per_class"},"test":{k:v for k,v in out["test"].items() if k!="per_class"},"scope":out["scope"]},indent=2))
if __name__=="__main__":main()
