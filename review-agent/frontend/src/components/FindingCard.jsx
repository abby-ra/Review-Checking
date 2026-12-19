import { useState } from 'react';
import { api } from '../lib/api.js';
import { CATEGORIES } from '../lib/labels.js';

const STATUS_STYLE = {
  DRAFT: 'border-slate-200',
  ACCEPTED: 'border-emerald-300 bg-emerald-50/30',
  REJECTED: 'border-slate-200 opacity-50',
};

export default function FindingCard({ f, onChange, onOpenPage }) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState({ title: f.title, comment: f.comment, required: f.required, severity: f.severity });
  const [busy, setBusy] = useState(false);

  async function patch(data) {
    setBusy(true);
    try { onChange(await api.updateFinding(f.id, data)); } finally { setBusy(false); }
  }
  async function save() {
    await patch(draft);
    setEditing(false);
  }
  async function remove() {
    if (!confirm('Delete this comment?')) return;
    await api.deleteFinding(f.id);
    onChange(null, f.id);
  }

  const mandatory = f.severity === 'MANDATORY';
  return (
    <div className={`card border-l-4 p-4 ${STATUS_STYLE[f.status]} ${mandatory ? 'border-l-red-600' : 'border-l-amber-400'}`}>
      <div className="mb-2 flex flex-wrap items-center gap-2 text-xs">
        <span className="font-mono font-semibold text-slate-500">#{f.slNo}</span>
        <span className={`rounded px-1.5 py-0.5 font-semibold ${mandatory ? 'bg-red-100 text-red-800' : 'bg-amber-100 text-amber-800'}`}>
          [IN] [{mandatory ? 'Mandatory' : 'Advisory'}]
        </span>
        <span className="rounded bg-slate-100 px-1.5 py-0.5 text-slate-600">{CATEGORIES[f.category] || f.category}</span>
        {f.origin === 'MANUAL' && <span className="rounded bg-violet-100 px-1.5 py-0.5 text-violet-800">Added by reviewer</span>}
        {f.edited && <span className="rounded bg-blue-50 px-1.5 py-0.5 text-blue-700">Edited</span>}
        {f.pages?.map((p) => (
          <button key={p} onClick={() => onOpenPage(p)} className="rounded border border-slate-300 px-1.5 py-0.5 text-slate-600 hover:bg-slate-100">
            p.{p}
          </button>
        ))}
        {f.references?.map((r) => <span key={r} className="text-slate-500">{r}</span>)}
        <span className="ml-auto font-medium text-slate-500">
          {f.status === 'ACCEPTED' ? '✓ Accepted' : f.status === 'REJECTED' ? '✕ Rejected – not in CRS' : 'Draft'}
        </span>
      </div>

      {editing ? (
        <div className="space-y-2">
          <input className="input font-medium" value={draft.title} onChange={(e) => setDraft({ ...draft, title: e.target.value })} />
          <textarea className="input min-h-24" value={draft.comment} onChange={(e) => setDraft({ ...draft, comment: e.target.value })} />
          <textarea className="input min-h-16" value={draft.required} onChange={(e) => setDraft({ ...draft, required: e.target.value })}
            placeholder="Required: …" />
          <div className="flex items-center gap-2">
            <select className="input w-auto" value={draft.severity} onChange={(e) => setDraft({ ...draft, severity: e.target.value })}>
              <option value="MANDATORY">Mandatory</option>
              <option value="ADVISORY">Advisory</option>
            </select>
            <button className="btn btn-primary" disabled={busy} onClick={save}>Save</button>
            <button className="btn btn-ghost" onClick={() => setEditing(false)}>Cancel</button>
          </div>
        </div>
      ) : (
        <>
          <h3 className="font-medium text-slate-900">{f.title}</h3>
          <p className="mt-1 whitespace-pre-line text-sm text-slate-700">{f.comment}</p>
          {f.required && (
            <p className="mt-2 whitespace-pre-line text-sm"><span className="font-semibold text-slate-800">Required: </span>{f.required}</p>
          )}
        </>
      )}

      {!editing && (
        <div className="mt-3 flex flex-wrap gap-1.5">
          {f.status !== 'ACCEPTED' && <button className="btn btn-secondary" disabled={busy} onClick={() => patch({ status: 'ACCEPTED' })}>✓ Accept</button>}
          {f.status !== 'REJECTED' && <button className="btn btn-secondary" disabled={busy} onClick={() => patch({ status: 'REJECTED' })}>✕ Reject</button>}
          {f.status !== 'DRAFT' && <button className="btn btn-ghost" disabled={busy} onClick={() => patch({ status: 'DRAFT' })}>Undo</button>}
          <button className="btn btn-ghost" onClick={() => setEditing(true)}>Edit</button>
          {f.origin === 'MANUAL' && <button className="btn btn-ghost text-red-700" onClick={remove}>Delete</button>}
        </div>
      )}
    </div>
  );
}

export function AddFinding({ reviewId, onAdded }) {
  const [open, setOpen] = useState(false);
  const [d, setD] = useState({ title: '', comment: '', required: '', severity: 'MANDATORY', pages: '' });
  const [err, setErr] = useState('');
  async function submit() {
    setErr('');
    try {
      const f = await api.addFinding(reviewId, {
        ...d, pages: d.pages.split(/[ ,]+/).filter(Boolean).map(Number),
      });
      onAdded(f);
      setD({ title: '', comment: '', required: '', severity: 'MANDATORY', pages: '' });
      setOpen(false);
    } catch (e) { setErr(e.message); }
  }
  if (!open) return <button className="btn btn-secondary" onClick={() => setOpen(true)}>+ Add reviewer comment</button>;
  return (
    <div className="card space-y-2 p-4">
      <h3 className="font-medium">New reviewer comment</h3>
      <input className="input" placeholder="Title" value={d.title} onChange={(e) => setD({ ...d, title: e.target.value })} />
      <textarea className="input min-h-20" placeholder="Comment / observation" value={d.comment} onChange={(e) => setD({ ...d, comment: e.target.value })} />
      <textarea className="input min-h-14" placeholder="Required action" value={d.required} onChange={(e) => setD({ ...d, required: e.target.value })} />
      <div className="flex flex-wrap items-center gap-2">
        <select className="input w-auto" value={d.severity} onChange={(e) => setD({ ...d, severity: e.target.value })}>
          <option value="MANDATORY">Mandatory</option>
          <option value="ADVISORY">Advisory</option>
        </select>
        <input className="input w-40" placeholder="Pages e.g. 3, 10" value={d.pages} onChange={(e) => setD({ ...d, pages: e.target.value })} />
        <button className="btn btn-primary" onClick={submit}>Add</button>
        <button className="btn btn-ghost" onClick={() => setOpen(false)}>Cancel</button>
        {err && <span className="text-sm text-red-700">{err}</span>}
      </div>
    </div>
  );
}
