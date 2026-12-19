import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api } from '../lib/api.js';
import { CODES, STATUS } from '../lib/labels.js';

export default function ReviewsList() {
  const [list, setList] = useState(null);
  const [error, setError] = useState('');
  const nav = useNavigate();

  useEffect(() => {
    let timer;
    const load = () => api.reviews().then((l) => {
      setList(l);
      if (l.some((r) => r.status === 'PROCESSING' || r.status === 'QUEUED')) timer = setTimeout(load, 4000);
    }).catch((e) => setError(e.message));
    load();
    return () => clearTimeout(timer);
  }, []);

  return (
    <div>
      <div className="mb-5 flex items-end justify-between">
        <div>
          <h1 className="text-xl font-semibold">Document reviews</h1>
          <p className="text-sm text-slate-500">Vendor submissions checked by the review agent.</p>
        </div>
        <Link to="/new" className="btn btn-primary">+ New review</Link>
      </div>

      {error && <div className="card mb-4 border-red-200 bg-red-50 p-3 text-sm text-red-800">{error}</div>}

      <div className="card overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
            <tr>
              <th className="px-4 py-2.5">Document</th>
              <th className="px-4 py-2.5">Project</th>
              <th className="px-4 py-2.5">Status</th>
              <th className="px-4 py-2.5">Code</th>
              <th className="px-4 py-2.5 text-right">Comments</th>
              <th className="px-4 py-2.5">Created</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {list === null && <tr><td colSpan={6} className="px-4 py-8 text-center text-slate-400">Loading…</td></tr>}
            {list?.length === 0 && (
              <tr><td colSpan={6} className="px-4 py-10 text-center text-slate-500">
                No reviews yet. <Link to="/new" className="text-blue-700 underline">Upload a vendor document</Link> to start.
              </td></tr>
            )}
            {list?.map((r) => {
              const code = r.finalCode || r.suggestedCode;
              return (
                <tr key={r.id} onClick={() => nav(`/reviews/${r.id}`)} className="cursor-pointer hover:bg-slate-50">
                  <td className="px-4 py-3">
                    <div className="font-medium">{r.docNumber || r.vendorDoc?.originalName}</div>
                    <div className="text-xs text-slate-500">{r.context || r.equipmentType}</div>
                  </td>
                  <td className="px-4 py-3 text-slate-600">{r.project?.name}</td>
                  <td className="px-4 py-3">
                    <span className={`rounded px-2 py-0.5 text-xs font-medium ${STATUS[r.status].cls}`}>
                      {STATUS[r.status].label}{r.status === 'PROCESSING' ? ` ${Math.round(r.progress * 100)}%` : ''}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    {code ? <span className={`rounded border px-2 py-0.5 text-xs font-semibold ${CODES[code].cls}`}>
                      {code}{!r.finalCode && <span className="font-normal"> (AI)</span>}
                    </span> : '—'}
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums">
                    {r._count.findings}{r.mandatoryCount > 0 && <span className="ml-1 text-xs text-red-700">({r.mandatoryCount} mand.)</span>}
                  </td>
                  <td className="px-4 py-3 text-slate-500">{new Date(r.createdAt).toLocaleString()}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
