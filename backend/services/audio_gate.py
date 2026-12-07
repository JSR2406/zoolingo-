"""Bounded PCM WAV input gate. Does not infer species or emotion."""
import io, wave
import numpy as np
class InvalidAudio(ValueError): pass

def validate_wav(blob: bytes, *, max_bytes=12_000_000, min_seconds=.25, max_seconds=30., min_rms=.001):
    if not isinstance(blob,bytes) or not 0<len(blob)<=max_bytes: raise InvalidAudio('Empty or oversized upload')
    try:
        with wave.open(io.BytesIO(blob),'rb') as w:
            rate,channels,width,frames=w.getframerate(),w.getnchannels(),w.getsampwidth(),w.getnframes()
            if not 8000<=rate<=48000 or channels not in (1,2) or width!=2 or w.getcomptype()!='NONE':
                raise InvalidAudio('Require PCM16 WAV, 8–48kHz, mono/stereo')
            duration=frames/rate
            if not min_seconds<=duration<=max_seconds: raise InvalidAudio('Unsupported duration')
            raw=w.readframes(frames)
            if len(raw)!=frames*channels*width: raise InvalidAudio('Truncated audio')
    except (wave.Error,EOFError,OverflowError) as e: raise InvalidAudio('Malformed WAV') from e
    samples=np.frombuffer(raw,dtype='<i2').astype(np.float32)/32768.
    rms=float(np.sqrt(np.mean(samples**2)))
    if rms<min_rms: raise InvalidAudio('Audio is silent or too quiet')
    return {'duration_seconds':duration,'sample_rate':rate,'channels':channels,'rms':rms}

def guarded_classify(blob, classifier, *, minimum_confidence=.7):
    if not 0<=minimum_confidence<=1: raise ValueError('Invalid confidence threshold')
    metadata=validate_wav(blob)
    if classifier is None: return {'status':'unavailable','reason':'model_not_loaded','audio':metadata}
    result=classifier(blob)
    confidence=float(result['confidence'])
    if not np.isfinite(confidence) or not 0<=confidence<=1: raise ValueError('Invalid model confidence')
    if confidence<minimum_confidence: return {'status':'abstained','confidence':confidence,'audio':metadata}
    return {'status':'predicted','prediction':result,'audio':metadata}
