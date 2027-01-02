import { useState } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import { LayoutDashboard, PawPrint, HeartPulse, CalendarDays, Stethoscope, MessagesSquare, Activity, Crown, Pill, Clock, Menu, X, ArrowUpRight } from 'lucide-react';
import { ToastProvider } from '../components/Toast';
import { MotionConfig } from 'framer-motion';

const GROUPS = [
  { title: 'Discover', items: [
    { to: '/', label: 'Overview', icon: LayoutDashboard },
    { to: '/translate', label: 'Sound lab', icon: Activity },
  ]},
  { title: 'Pet care', items: [
    { to: '/pets', label: 'Pet profiles', icon: PawPrint },
    { to: '/health', label: 'Health records', icon: HeartPulse },
    { to: '/care-schedules', label: 'Care schedules', icon: CalendarDays },
    { to: '/medication-schedules', label: 'Medication', icon: Pill },
    { to: '/reminders', label: 'Reminders', icon: Clock },
    { to: '/vet-directory', label: 'Vet directory', icon: Stethoscope },
    { to: '/expert', label: 'Care guidance', icon: MessagesSquare },
  ]},
  { title: 'Account', items: [{ to: '/pricing', label: 'Plans & usage', icon: Crown }] },
];

function Brand() { return <span className="z-brand"><img src="/zoolingo-mark.svg" alt="" width="38" height="38"/><span>ZooLingo<small>FIELD &amp; CARE</small></span></span>; }

function AppShell() {
  const [open, setOpen] = useState(false);
  const location = useLocation();
  const selected = GROUPS.flatMap(g => g.items).find(i => i.to === location.pathname);
  return (
    <MotionConfig reducedMotion="user">
      <ToastProvider>
        <a href="#main-content" className="z-skip">Skip to content</a>
        <div className="z-shell">
          <header className="z-mobile-bar">
            <NavLink to="/" onClick={() => setOpen(false)}><Brand/></NavLink>
            <button className="z-menu" aria-label={open ? 'Close navigation' : 'Open navigation'} aria-expanded={open} aria-controls="z-navigation" onClick={() => setOpen(!open)}>{open ? <X/> : <Menu/>}</button>
          </header>
          <aside id="z-navigation" className={`z-sidebar ${open ? 'is-open' : ''}`}>
            <NavLink className="z-desktop-brand" to="/" onClick={() => setOpen(false)}><Brand/></NavLink>
            <nav aria-label="Main navigation" className="z-nav" onKeyDown={e => {if(e.key === 'Escape') setOpen(false);}}>
              {GROUPS.map(({ title, items }) => <div key={title} className="z-nav-group"><div className="z-nav-title">{title}</div>{items.map(({ to, label, icon: Icon }) => (
                <NavLink key={to} to={to} end={to === '/'} onClick={() => setOpen(false)} className={({ isActive }) => `z-nav-link${isActive ? ' active' : ''}`}><Icon aria-hidden="true" size={19}/><span>{label}</span>{to === '/translate' && <span className="z-nav-indicator"/>}</NavLink>
              ))}</div>)}
            </nav>
            <div className="z-sidebar-footer"><span className="z-lab-dot"/> Research prototype <a href="https://github.com/JSR2406/zoolingo-" target="_blank" rel="noopener noreferrer">Source <ArrowUpRight size={13}/></a></div>
          </aside>
          <main id="main-content" className="z-main" tabIndex={-1}>
            <div className="z-topline"><span>Workspace <b>/</b> {selected?.label || 'ZooLingo'}</span><span>EXPERIMENTAL • NOT A DIAGNOSTIC TOOL</span></div>
            <div className="z-content"><Outlet /></div>
          </main>
        </div>
      </ToastProvider>
    </MotionConfig>
  );
}
export default AppShell;
