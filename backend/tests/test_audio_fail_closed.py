"""Actual waveform failure checks; no trained-model accuracy claim."""
import numpy as np
from services import audio_processor as audio

def test_no_fabricated_features(tmp_path,monkeypatch):
    p=tmp_path/"invalid.wav";p.write_bytes(b"invalid")
    monkeypatch.setattr(audio,"LIBROSA_AVAILABLE",False)
    for waveform in (None,np.array([],dtype=np.float32),np.zeros(22050,dtype=np.float32),np.array([float("nan")])):
        monkeypatch.setattr(audio,"load_audio_to_numpy",lambda *a,**k:(waveform,22050))
        assert audio.load_and_preprocess_audio(str(p)) is None

def test_decoder_failure(tmp_path,monkeypatch):
    p=tmp_path/"invalid.wav";p.write_bytes(b"invalid")
    monkeypatch.setattr(audio,"LIBROSA_AVAILABLE",False)
    def failure(*a,**k):raise RuntimeError("decoder failed")
    monkeypatch.setattr(audio,"load_audio_to_numpy",failure)
    assert audio.load_and_preprocess_audio(str(p)) is None
