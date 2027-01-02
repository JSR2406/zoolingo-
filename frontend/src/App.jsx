import React, { useState, useRef, useCallback, useEffect } from 'react';
import { Activity, Mic, Volume2, History, AlertCircle, CheckCircle2, Headphones, Info, ArrowUpRight, FileAudio } from 'lucide-react';
import AudioRecorder from './components/AudioRecorder';
import HistoryPanel from './components/HistoryPanel';
import DemoSoundSelector from './components/DemoSoundSelector';
import LanguageSelector from './components/LanguageSelector';
import ElevenLabsDemo from './components/ElevenLabsDemo';
import VoiceSelector from './components/VoiceSelector';
import FieldArt from './components/FieldArt';
import { BrowserRouter, Routes, Route, useSearchParams } from 'react-router-dom';
import AppShell from './layout/AppShell';
import Dashboard from './pages/Dashboard';
import Pets from './pages/Pets';
import Health from './pages/Health';
import CareSchedules from './pages/CareSchedules';
import MedicationSchedules from './pages/MedicationSchedules';
import Reminders from './pages/Reminders';
import VetDirectory from './pages/VetDirectory';
import Expert from './pages/Expert';
import Pricing from './pages/Pricing';
import { useToast } from './components/Toast';

export const API_BASE = import.meta.env.VITE_API_URL || '';
const INTENSE_EMOTIONS = new Set(['Angry','Excited','Scared','Pain','Aggressive','Alert','Demanding','Bossy','Mischievous']);
const LANGUAGE_LABELS = { 'hi-IN': 'हिंदी (Hindi)', 'en-IN': 'English' };

function AppContent() {
  const [params] = useSearchParams();
  const [result,setResult] = useState(null);
  const [isProcessing,setIsProcessing] = useState(false);
  const [history,setHistory] = useState([]);
  const [isHistoryOpen,setIsHistoryOpen] = useState(false);
  const [activeTab,setActiveTab] = useState(params.get('mode') === 'demo' ? 'demo' : 'record');
  const [language,setLanguage] = useState('hi-IN');
  const [voice,setVoice] = useState('shubh');
  const [availableVoices,setAvailableVoices] = useState({});
  const [expectedSound,setExpectedSound] = useState(null);
  const [error,setError] = useState('');
  const [isRecording,setIsRecording] = useState(false);
  const audioRef = useRef(null), busy = useRef(false), currentRequest = useRef(null);
  const toast = useToast();

  useEffect(() => {
    let active = true;
    fetch(`${API_BASE}/api/languages`).then(res => {if(!res.ok) throw Error(); return res.json();}).then(data => {
      if (!active || !Array.isArray(data.languages)) return;
      const map = Object.fromEntries(data.languages.map(l => [l.code,l.voices || []]));
      setAvailableVoices(map);
      setVoice(prev => map[language]?.includes(prev) ? prev : (map[language]?.[0] || prev));
    }).catch(()=>{});
    return ()=> {active=false;};
  },[language]);
  useEffect(()=>()=>{currentRequest.current?.abort(); audioRef.current?.pause();},[]);

  const playSound=useCallback(url=>{
    if(!url) return;
    audioRef.current?.pause();
    const audio = new Audio(url.startsWith('http') ? url : `${API_BASE}${url}`);
    audioRef.current=audio;
    audio.play().catch(()=>{});
  },[]);
  const processFile = (file, signal) => {
    const body = new FormData(); body.append('file',file); body.append('language',language); body.append('voice',voice);
    return fetch(`${API_BASE}/api/process-audio`,{method:'POST',body,signal});
  };
  async function run(request,{demo=false,expected=null}={}) {
    if(busy.current) return;
    busy.current=true; setIsProcessing(true); setError(''); setResult(null); setExpectedSound(expected);
    const controller = new AbortController(); currentRequest.current=controller;
    try {
      const response=await request(controller.signal); const payload=await response.json().catch(()=>({}));
      if (!response.ok || payload.status !== 'success') {
        if (response.status === 401 || response.status === 403) throw new Error('The service requires authorization or conversion access. No interpretation was produced.');
        const detail=typeof payload.detail === 'string' ? payload.detail : typeof payload.message === 'string' ? payload.message : '';
        throw new Error(detail || (response.status===422 ? 'The audio is uncertain or the classifier is unavailable. No interpretation was produced.' : 'The audio service is unavailable. Please retry later.'));
      }
      const entry=payload.data;
      // Do not present legacy/heuristic provider responses as measured audio evidence.
      if (!entry || typeof entry.translation !== 'string' || (demo ? entry.demo_mode !== true || entry.classifier !== 'scripted_demo' : entry.demo_mode || entry.classifier !== 'yamnet' || entry.score_type !== 'uncalibrated_audio_event_score' || !Number.isFinite(entry.confidence) || entry.confidence < .5 || entry.confidence > 1)) {
        throw new Error('The response lacks the required evidence labels. No result is displayed.');
      }
      const current={...entry,id:Date.now(),timestamp:new Date().toISOString()};
      setResult(current);setHistory(prev=>[current,...prev].slice(0,20));
      toast.success(entry.demo_mode ? 'Scripted example ready' : 'Audio event candidate ready','This is not a validated emotion or health assessment.');
      // Keep playback explicit, avoiding overlapping animal sample and synthesized voice.
    } catch(err) {if(err.name !== 'AbortError') setError(err.message || 'Unable to connect to the audio service.');}
    finally { if(!controller.signal.aborted){busy.current=false;setIsProcessing(false);} }
  }
  function handleRecordingComplete(file){run(signal=>processFile(file,signal));}
  function handleDemoSelect(demo){
    run(signal=>{
      const variant=INTENSE_EMOTIONS.has(demo.emotion)?'intense':'calm';
      playSound(`/demo-audio/${demo.animal.toLowerCase()}_${variant}.wav`);
      return fetch(`${API_BASE}/api/demo/${demo.id}?language=${encodeURIComponent(language)}&voice=${encodeURIComponent(voice)}`,{method:'POST',signal});
    },{demo:true});
  }
  function handleElevenLabsPlay(sound){
    run(async signal=>{
      const res=await fetch(`${API_BASE}${sound.url}`,{signal});
      if(!res.ok) throw new Error('Sample audio is unavailable.');
      const blob=await res.blob();playSound(sound.url);
      return processFile(new File([blob],sound.filename,{type:'audio/wav'}),signal);
    },{expected:sound});
  }
  const blocked = isProcessing || isRecording;

  return <div className="z-sound-lab">
    <header className="z-lab-header"><div><div className="z-eyebrow z-eyebrow-dark"><span/> THE ACOUSTIC WORKBENCH</div><h1>Sound lab<span>.</span></h1><p>Record, upload, or explore a clearly labeled example. Observe what the model can and cannot tell you.</p></div><button type="button" className="z-outline" onClick={()=>setIsHistoryOpen(true)}><History size={18}/> Session history <span className="z-count">{history.length}</span></button></header>
    <div className="z-lab-notice"><Info size={19}/><p><b>Research prototype.</b> Audio-event scores are not calibrated probabilities. Animal language, emotion and health cannot be inferred reliably from these results. Only upload recordings you have permission to share; do not submit private conversations.</p></div>
    <div className="z-lab-grid">
      <section className="z-panel z-input-panel" aria-labelledby="input-heading">
        <div className="z-step-label"><span>01</span> CAPTURE</div><h2 id="input-heading">Choose your input</h2>
        <div className="z-tabset" role="group" aria-label="Audio input mode"><button aria-pressed={activeTab==='record'} disabled={blocked} onClick={()=>setActiveTab('record')}><Mic size={17}/> Record / upload</button><button aria-pressed={activeTab==='demo'} disabled={blocked} onClick={()=>setActiveTab('demo')}><Headphones size={17}/> Try a demo</button></div>
        <div className="z-controls"><span>OUTPUT LANGUAGE</span><LanguageSelector value={language} onChange={setLanguage} disabled={blocked}/><span>VOICE OPTION</span>{availableVoices[language]?.length ? <VoiceSelector value={voice} onChange={setVoice} voices={availableVoices[language]} disabled={blocked}/> : <p className="z-empty-note">Voice catalog unavailable; using the configured default if supported.</p>}</div>
        {activeTab === 'record' ? <AudioRecorder onRecordingComplete={handleRecordingComplete} isProcessing={isProcessing} onRecordingChange={setIsRecording}/> : <div className="z-demo-library"><p className="z-empty-note">These pre-labeled examples illustrate the flow. They are not model predictions.</p><DemoSoundSelector onSelectDemo={handleDemoSelect} isProcessing={isProcessing}/><ElevenLabsDemo onPlaySound={handleElevenLabsPlay} isProcessing={isProcessing}/></div>}
      </section>
      <section className="z-panel z-result-panel" aria-labelledby="result-heading" aria-busy={isProcessing}>
        <div className="z-step-label"><span>02</span> OBSERVE</div><h2 id="result-heading">Reading the signal</h2>
        {error ? <div className="z-result-state" role="alert"><AlertCircle size={36}/><h3>No result</h3><p>{error}</p><p>Try a short, clear clip, a scripted example, or retry when the service is available.</p></div> : isProcessing ? <div role="status" className="z-result-state"><Activity size={38} className="z-processing-icon"/><h3>Processing audio…</h3><p>Waiting for the service. No interpretation is shown until the request finishes.</p></div> : result ? <div className="z-result-content" role="status">
          <div className="z-result-kind"><CheckCircle2 size={17}/> {result.demo_mode ? 'Scripted example' : 'Audio event candidate'}</div>
          <div className="z-result-observation"><span>ANIMAL LABEL</span><strong>{result.animal || 'Unknown'}</strong><small>Illustrative label: {result.emotion || 'Unspecified'}</small></div>
          <p className="z-result-interpretation">{result.translation}</p>
          <p className="z-empty-note">{result.interpretation_notice || 'This is not a validated animal emotion, language or health assessment.'}</p>
          {result.demo_mode ? <div className="z-score">No measured score · scripted example</div> : <div className="z-score">Audio-event score: <b>{Math.round(result.confidence*100)} / 100</b> (uncalibrated)<div className="z-score-track"><span style={{width:`${result.confidence*100}%`}}/></div><small>Source: {result.model || 'Local YAMNet'}. {result.model_provenance || 'Artifact identity not independently verified.'}</small></div>}
          {expectedSound && <p className="z-empty-note">Sample metadata label: {expectedSound.label}. This is not independently validated ground truth.</p>}
          <p className="z-meta-line">{LANGUAGE_LABELS[result.language]||result.language||'Unknown language'} {result.voice && `· Voice: ${result.voice}`}</p>
          <div className="z-result-actions">{result.audio_url && <button className="z-primary" onClick={()=>playSound(result.audio_url)}><Volume2 size={18}/> Replay voice</button>}{result.demo_audio_url && <button className="z-outline" onClick={()=>playSound(result.demo_audio_url)}><FileAudio size={18}/> Play sample</button>}</div>
          {result.animal_scores && <details className="z-evidence"><summary>Additional model scores</summary>{Object.entries(result.animal_scores).map(([k,v])=><div key={k}>{k}: {Number.isFinite(v)?v.toFixed(2):'not measured'}</div>)}</details>}
        </div> : <div className="z-result-state z-result-idle"><FieldArt compact/><h3>Waiting for a sound</h3><p>Your result will appear here, with its source and limitations.</p></div>}
        <div className="z-result-foot"><span>03 · REVIEW</span><p>Observe the animal in context. For health or safety concerns, consult a qualified veterinary professional.</p></div>
      </section>
    </div>
    <HistoryPanel history={history} onPlayAudio={playSound} onClearHistory={()=>setHistory([])} isOpen={isHistoryOpen} onClose={()=>setIsHistoryOpen(false)}/>
  </div>;
}
function App(){return <BrowserRouter><Routes><Route element={<AppShell/>}><Route path="/" element={<Dashboard/>}/><Route path="/translate" element={<AppContent/>}/><Route path="/pets" element={<Pets/>}/><Route path="/health" element={<Health/>}/><Route path="/care-schedules" element={<CareSchedules/>}/><Route path="/medication-schedules" element={<MedicationSchedules/>}/><Route path="/reminders" element={<Reminders/>}/><Route path="/vet-directory" element={<VetDirectory/>}/><Route path="/expert" element={<Expert/>}/><Route path="/pricing" element={<Pricing/>}/></Route></Routes></BrowserRouter>;}
export default App;
