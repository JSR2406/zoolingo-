import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Activity, ArrowUpRight, CalendarDays, PawPrint, Syringe, Stethoscope, RefreshCw, AlertCircle, Plus, ArrowRight } from 'lucide-react';
import FieldArt from '../components/FieldArt';

const API_BASE = import.meta.env.VITE_API_URL || '';
function Section({ title, link, children }) {
  return <section className="z-panel z-overview-section"><div className="z-section-heading"><h2>{title}</h2><Link to={link} className="z-text-link">View all <ArrowUpRight size={15}/></Link></div>{children}</section>;
}
function Empty({children}) { return <p className="z-empty-note">{children}</p>; }

export default function Dashboard() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [reload, setReload] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true); setError(''); setData(null);
    fetch(`${API_BASE}/api/petcare/dashboard`, {signal: controller.signal}).then(async res => {
      if (!res.ok) throw new Error(res.status === 401 || res.status === 403 ? 'This workspace requires authentication. The current frontend has no configured sign-in flow.' : 'Pet care service is not reachable.');
      const payload = await res.json();
      if (!Array.isArray(payload.pets)) throw new Error('Unexpected pet care response.');
      setData(payload);
    }).catch(err => { if (err.name !== 'AbortError') setError(err.message); }).finally(() => {if (!controller.signal.aborted) setLoading(false);});
    return () => controller.abort();
  }, [reload]);
  const pets = data?.pets || [], tasks = data?.due_care_tasks || [], vaccines = data?.due_vaccinations || [], vets = data?.emergency_vets || [];
  return <div className="z-overview">
    <section className="z-hero">
      <div className="z-hero-copy"><div className="z-eyebrow"><span/> THE SOUND OF CONNECTION</div>
        <h1>Listen closer.<br/><em>Care better.</em></h1>
        <p>Explore animal vocalizations with an experimental audio lab. Keep pet profiles and everyday care in one considered workspace.</p>
        <div className="z-hero-actions"><Link className="z-primary z-primary-ink" to="/translate"><Activity size={20}/> Open sound lab <ArrowUpRight size={18}/></Link><Link className="z-hero-link" to="/pets">My pets <ArrowRight size={16}/></Link></div>
        <div className="z-hero-disclaimer">Sound labels are illustrative, not validated translations of emotion or health.</div>
      </div><FieldArt/>
    </section>
    <div className="z-section-heading z-overview-heading"><div><span className="z-kicker">YOUR FIELD JOURNAL</span><h2>Care at a glance</h2></div><button className="z-outline" onClick={()=>setReload(x=>x+1)} disabled={loading} aria-label="Refresh care overview"><RefreshCw size={17}/> Refresh</button></div>
    <p className="z-caution">This is a prototype workspace. Demo environments may use shared sample records; do not enter private pet or owner information here.</p>
    {loading ? <div role="status" className="z-panel z-empty-note">Loading care records…</div> : error ? <div role="alert" className="z-panel z-error"><AlertCircle size={21}/><div><b>Care overview is unavailable</b><p>{error} No sample counts are substituted.</p></div><button className="z-outline" onClick={()=>setReload(x=>x+1)}>Retry</button></div> : <>
      <div className="z-metrics">{[{icon:PawPrint,label:'Pet profiles',value:pets.length,to:'/pets'},{icon:CalendarDays,label:'Care tasks due',value:tasks.length,to:'/care-schedules'},{icon:Syringe,label:'Vaccinations due',value:vaccines.length,to:'/health'},{icon:Stethoscope,label:'Emergency contacts',value:vets.length,to:'/vet-directory'}].map(({icon:Icon,label,value,to})=><Link className="z-panel z-metric" to={to} key={label}><Icon size={20}/><span>{label}</span><strong>{value}</strong><ArrowUpRight className="z-metric-arrow" size={17}/></Link>)}</div>
      <div className="z-overview-grid">
        <Section title="Pet profiles" link="/pets">{pets.length ? pets.map(p=><Link key={p.id} to="/pets" className="z-data-row"><span className="z-pet-icon">{p.avatar_emoji || <PawPrint size={19}/>}</span><div><b>{p.name}</b><small>{p.breed || p.species}{p.age_years != null ? ` · ${Math.floor(p.age_years)} years` : ''}</small></div><ArrowUpRight size={17}/></Link>) : <><Empty>No pets saved yet.</Empty><Link className="z-outline" to="/pets"><Plus size={17}/> Add a pet</Link></>}</Section>
        <Section title="Care tasks due" link="/care-schedules">{tasks.length ? tasks.map((t,i)=><div key={i} className="z-data-row"><div><b>{t.task}</b><small>{t.pet || t.category}</small></div><span className="z-status-chip">{t.status}</span></div>) : <Empty>No due care tasks returned.</Empty>}</Section>
        <Section title="Vaccinations due" link="/health">{vaccines.length ? vaccines.map((v,i)=><div className="z-data-row" key={i}><div><b>{v.name || v.vaccine || 'Vaccination'}</b><small>{v.due_on || 'Date unavailable'}</small></div><span className="z-status-chip">{v.status || 'Due'}</span></div>) : <Empty>No due vaccinations returned. This does not establish health status.</Empty>}</Section>
        <Section title="Emergency contacts" link="/vet-directory">{vets.length ? vets.map(v=><div className="z-data-row" key={v.id}><div><b>{v.name}</b><small>{v.phone || 'No phone saved'}</small></div></div>) : <Empty>No emergency contacts saved. Consult a local veterinary professional for urgent concerns.</Empty>}</Section>
      </div>
    </>}
    <section className="z-workflow"><div><span className="z-kicker">THE LAB, IN THREE STEPS</span><h2>From audio to an<br/>illustrative interpretation.</h2></div><ol><li><b>01</b><span><strong>Capture</strong><small>Record or upload a short, authorized clip.</small></span></li><li><b>02</b><span><strong>Inspect</strong><small>See the available event score and model label.</small></span></li><li><b>03</b><span><strong>Review</strong><small>Uncertain audio may be rejected without an answer.</small></span></li></ol></section>
  </div>;
}
