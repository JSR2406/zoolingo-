"""Cloud-only ESC-10 sound-event experiment with pinned public dataset and attribution."""
import argparse,csv,hashlib,io,json,re,time,urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from sound_event_model import train

REV="33c8ce9eb2cf0b1c2f8bcf322eb349b6be34dbb6"
SOURCE="https://github.com/karolpiczak/ESC-50"
RAW=f"https://raw.githubusercontent.com/karolpiczak/ESC-50/{REV}/"
def get(path):
    for attempt in range(4):
        try:
            with urllib.request.urlopen(RAW+path,timeout=30) as r:
                data=r.read(3_000_001)
                if len(data)>3_000_000:raise ValueError("Unexpected file size")
                return data
        except (OSError,TimeoutError):
            if attempt==3:raise
            time.sleep(2**attempt)
def main():
    a=argparse.ArgumentParser();a.add_argument("--workspace",required=True);args=a.parse_args()
    root=Path(args.workspace);root.mkdir(parents=True,exist_ok=False)
    audio=root/"audio";audio.mkdir();reports=root/"reports";reports.mkdir()
    meta=get("meta/esc50.csv");lic=get("LICENSE")
    text=lic.decode("utf-8")
    assert "ESC-10 subset" in text and "Attribution 3.0" in text,"Upstream licence text changed"
    rows=[r for r in csv.DictReader(io.StringIO(meta.decode("utf-8-sig"))) if r["esc10"].lower()=="true"]
    assert len(rows)==400 and len({r["category"] for r in rows})==10
    assert all(re.fullmatch(r"[0-9A-Za-z_-]+[.]wav",r["filename"]) for r in rows)
    assert len({r["filename"] for r in rows})==400
    assert Counter(r["fold"] for r in rows)=={str(i):80 for i in range(1,6)}
    def download(r):
        name=r["filename"];data=get("audio/"+name)
        (audio/name).write_bytes(data)
        return {"filename":name,"sha256":hashlib.sha256(data).hexdigest(),"fold":r["fold"]}
    with ThreadPoolExecutor(max_workers=6) as pool:records=list(pool.map(download,rows))
    hashes={}
    for r in records:
        s="train" if int(r["fold"])<=3 else "validation" if r["fold"]=="4" else "test"
        assert hashes.setdefault(r["sha256"],s)==s,"Exact audio leakage"
    with (root/"metadata.csv").open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    receipt={"reviewer":"Automated selection of the upstream explicitly CC BY ESC-10 subset; not individual human review","source_url":SOURCE+"/tree/"+REV,"license_url":SOURCE+"/blob/"+REV+"/LICENSE","approved_filenames":[r["filename"] for r in rows]}
    (root/"rights.json").write_text(json.dumps(receipt,indent=2),encoding="utf-8")
    result=train(audio,root/"metadata.csv",root/"rights.json",root/"model-report")
    result.update({"dataset":"ESC-10 (Karol J. Piczak, 2015)","source_revision":REV,"source":SOURCE,"license":"CC BY 3.0; ESC-10 only","metadata_sha256":hashlib.sha256(meta).hexdigest(),"audio_manifest_sha256":hashlib.sha256(json.dumps(records,sort_keys=True).encode()).hexdigest(),"synthetic":False,"scope":"Real environmental audio, dog and rooster among ten classes. Official folds 1-3 train, 4 validation, 5 test; not animal emotion or language translation; not a blind independent test.","production_approved":False})
    (reports/"esc10-cloud-metrics.json").write_text(json.dumps(result,indent=2,allow_nan=False),encoding="utf-8")
    (reports/"esc10-source-attribution.txt").write_bytes(lic)
    (reports/"esc10-file-hashes.json").write_text(json.dumps(records,indent=2),encoding="utf-8")
    print(json.dumps(result,indent=2,allow_nan=False))
if __name__=="__main__":main()
