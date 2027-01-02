import React, { useEffect, useRef, useState } from 'react';
import { Mic, Square, Upload, Loader2, FileAudio } from 'lucide-react';

// Encode one mixed-mono 16-bit PCM WAV for the existing backend decoder.
function audioBufferToWav(buffer) {
  const frames=buffer.length, sampleRate=buffer.sampleRate, bytes=frames*2;
  const array=new ArrayBuffer(44+bytes), view=new DataView(array);
  const str=(offset,value)=>{for(let i=0;i<value.length;i++) view.setUint8(offset+i,value.charCodeAt(i));};
  str(0,'RIFF');view.setUint32(4,36+bytes,true);str(8,'WAVE');str(12,'fmt ');view.setUint32(16,16,true);
  view.setUint16(20,1,true);view.setUint16(22,1,true);view.setUint32(24,sampleRate,true);view.setUint32(28,sampleRate*2,true);view.setUint16(32,2,true);view.setUint16(34,16,true);str(36,'data');view.setUint32(40,bytes,true);
  const channels=Array.from({length:buffer.numberOfChannels},(_,i)=>buffer.getChannelData(i));
  for(let i=0;i<frames;i++){const s=Math.max(-1,Math.min(1,channels.reduce((a,c)=>a+c[i],0)/channels.length));view.setInt16(44+i*2,s<0?s*0x8000:s*0x7fff,true);}
  return new File([array],'recording.wav',{type:'audio/wav'});
}
export default function AudioRecorder({ onRecordingComplete, isProcessing, onRecordingChange=()=>{} }) {
  const [recording,setRecording]=useState(false),[pending,setPending]=useState(false),[seconds,setSeconds]=useState(0),[error,setError]=useState(''),[drag,setDrag]=useState(false);
  const recorder=useRef(null), stream=useRef(null), timer=useRef(null), input=useRef(null), mounted=useRef(true);
  useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;clearInterval(timer.current);if(recorder.current?.state==='recording'){recorder.current.onstop=null;recorder.current.stop();}stream.current?.getTracks().forEach(t=>t.stop());};},[]);
  const state=(v)=>{setRecording(v);onRecordingChange(v);};
  async function start(){
    if(pending || recording || isProcessing)return;
    setError('');setPending(true);onRecordingChange(true);
    try {
      if(!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder)throw new Error('Microphone recording is not available in this browser. Upload a clip instead.');
      const selected=await navigator.mediaDevices.getUserMedia({audio:true});
      if(!mounted.current){selected.getTracks().forEach(t=>t.stop());return;}
      stream.current=selected;
      const mime=['audio/webm;codecs=opus','audio/mp4','audio/webm'].find(t=>MediaRecorder.isTypeSupported(t));
      const rec=new MediaRecorder(selected,mime?{mimeType:mime}:undefined);recorder.current=rec;const chunks=[];
      rec.ondataavailable=e=>{if(e.data.size)chunks.push(e.data);};
      rec.onstop=async()=>{
        clearInterval(timer.current);selected.getTracks().forEach(t=>t.stop());
        if(!mounted.current)return;
        setPending(true);setRecording(false);
        let ctx;
        try{
          const blob=new Blob(chunks,{type:rec.mimeType});const Ctx=window.AudioContext||window.webkitAudioContext;ctx=new Ctx();
          const decoded=await ctx.decodeAudioData(await blob.arrayBuffer());
          if(mounted.current)handleFile(audioBufferToWav(decoded));
        }catch{if(mounted.current)setError('Could not decode this recording. Please try again or upload WAV/MP3 audio.');}
        finally{ctx?.close().catch(()=>{});if(mounted.current){setPending(false);onRecordingChange(false);}}
      };
      rec.start(100);setSeconds(0);state(true);setPending(false);
      let elapsed=0;timer.current=setInterval(()=>{elapsed++;setSeconds(elapsed);if(elapsed>=30 && rec.state==='recording')rec.stop();},1000);
    }catch(e){stream.current?.getTracks().forEach(t=>t.stop());setError(e.name==='NotAllowedError'?'Microphone permission was denied. Allow it in browser settings or upload a clip.':e.message||'Microphone not available.');setPending(false);state(false);}
  }
  function stop(){if(recorder.current?.state==='recording')recorder.current.stop();}
  function handleFile(file){
    if(!file)return;setError('');
    if(!/\.(wav|mp3|ogg|flac|m4a|webm)$/i.test(file.name) && !/^audio\/(wav|x-wav|mp3|mpeg|ogg|flac|x-flac|m4a|mp4|webm)$/.test(file.type)){setError('Choose a supported audio file: WAV, MP3, OGG, FLAC, M4A or WebM.');return;}
    if(file.size>10*1024*1024){setError('This file exceeds the 10 MB upload limit. Try a shorter clip.');return;}
    onRecordingComplete(file);
  }
  const disabled=isProcessing||pending||recording;
  return <div className="z-recorder">
    <div className={`z-record-well ${recording?'is-recording':''}`}>
      <button type="button" aria-label={recording?'Stop recording':'Start recording'} disabled={pending||isProcessing} onClick={recording?stop:start} className="z-record-button">{pending||isProcessing?<Loader2 className="animate-spin" size={26}/>:recording?<Square size={25}/>:<Mic size={28}/>}</button>
      <div><strong>{isProcessing?'Submitting audio':pending?'Preparing microphone…':recording?`Recording · 0:${String(seconds).padStart(2,'0')}`:'Record a short clip'}</strong><small>{recording?'Tap stop to analyze. Auto-stops at 30 seconds.':'Use the microphone in a quiet environment.'}</small></div>
    </div>
    <div className="z-or"><span/> OR <span/></div>
    <div onDragOver={e=>{e.preventDefault();if(!disabled)setDrag(true);}} onDragLeave={()=>setDrag(false)} onDrop={e=>{e.preventDefault();setDrag(false);if(!disabled)handleFile(e.dataTransfer.files[0]);}} className={`z-upload ${drag?'is-dragging':''}`}>
      <input type="file" accept="audio/*,.wav,.mp3,.ogg,.flac,.m4a,.webm" ref={input} className="sr-only" tabIndex={-1} aria-label="Audio file" disabled={disabled} onChange={e=>{handleFile(e.target.files?.[0]);e.target.value='';}}/>
      <FileAudio size={28}/><button className="z-outline" type="button" disabled={disabled} onClick={()=>input.current?.click()}><Upload size={16}/> Browse audio</button><small>Drop a clip here · 10 MB maximum</small><small>WAV, MP3, OGG, FLAC, M4A, WebM</small>
    </div>
    {error && <p role="alert" className="z-recorder-error">{error}</p>}
  </div>;
}
