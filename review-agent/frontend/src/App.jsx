import { Link, NavLink, Route, Routes } from 'react-router-dom';
import { useEffect, useState } from 'react';
import ReviewsList from './pages/ReviewsList.jsx';
import NewReview from './pages/NewReview.jsx';
import ReviewDetail from './pages/ReviewDetail.jsx';
import { api } from './lib/api.js';

function HealthDot() {
  const [h, setH] = useState(null);
  useEffect(() => {
    api.health().then(setH).catch(() => setH({ ok: false }));
  }, []);
  if (!h) return null;
  const msg = h.ok ? `AI ready · ${h.ai?.model}`
    : !h.db ? 'Database not reachable'
      : h.ai?.api_key_configured === false ? 'GEMINI_API_KEY not set' : 'AI service not reachable';
  return (
    <span className="flex items-center gap-2 text-xs text-slate-500" title={JSON.stringify(h)}>
      <span className={`h-2 w-2 rounded-full ${h.ok ? 'bg-emerald-500' : 'bg-red-500'}`} />
      {msg}
    </span>
  );
}

export default function App() {
  return (
    <div className="min-h-screen">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex h-14 max-w-7xl items-center justify-between px-6">
          <div className="flex items-center gap-8">
            <Link to="/" className="flex items-center gap-2 font-semibold text-slate-900">
              <span className="grid h-7 w-7 place-items-center rounded bg-blue-700 text-xs font-bold text-white">RA</span>
              Review Agent
            </Link>
            <nav className="flex gap-1 text-sm">
              <NavLink to="/" end className={({ isActive }) => `rounded px-3 py-1.5 ${isActive ? 'bg-slate-100 font-medium' : 'text-slate-600 hover:bg-slate-50'}`}>Reviews</NavLink>
              <NavLink to="/new" className={({ isActive }) => `rounded px-3 py-1.5 ${isActive ? 'bg-slate-100 font-medium' : 'text-slate-600 hover:bg-slate-50'}`}>New review</NavLink>
            </nav>
          </div>
          <HealthDot />
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-6 py-6">
        <Routes>
          <Route path="/" element={<ReviewsList />} />
          <Route path="/new" element={<NewReview />} />
          <Route path="/reviews/:id" element={<ReviewDetail />} />
        </Routes>
      </main>
    </div>
  );
}
