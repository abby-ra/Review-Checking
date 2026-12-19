import { useMemo, useState } from 'react';
import { PAGE_TYPES } from '../lib/labels.js';

export default function FactsTable({ facts, flaggedParams, onOpenPage }) {
  const [q, setQ] = useState('');
  const [onlyFlagged, setOnlyFlagged] = useState(false);

  const groups = useMemo(() => {
    const m = new Map();
    for (const f of facts) {
      if (!m.has(f.parameter)) m.set(f.parameter, []);
      m.get(f.parameter).push(f);
    }
    const needle = q.toLowerCase();
    return [...m.entries()]
      .filter(([k, fs]) => !onlyFlagged || flaggedParams.has(k))
      .filter(([k, fs]) => !needle || k.includes(needle) || fs.some((f) => `${f.label} ${f.rawValue}`.toLowerCase().includes(needle)))
      .sort(([a], [b]) => (flaggedParams.has(b) - flaggedParams.has(a)) || a.localeCompare(b));
  }, [facts, q, onlyFlagged, flaggedParams]);

  return (
    <div>
      <div className="mb-3 flex items-center gap-3">
        <input className="input max-w-sm" placeholder="Filter parameters…" value={q} onChange={(e) => setQ(e.target.value)} />
        <label className="flex items-center gap-2 text-sm text-slate-600">
          <input type="checkbox" checked={onlyFlagged} onChange={(e) => setOnlyFlagged(e.target.checked)} />
          Only parameters with comments
        </label>
        <span className="ml-auto text-xs text-slate-500">{facts.length} values · {groups.length} parameters</span>
      </div>
      <div className="card overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
            <tr>
              <th className="px-3 py-2 w-64">Parameter</th>
              <th className="px-3 py-2">Value</th>
              <th className="px-3 py-2">As written</th>
              <th className="px-3 py-2">Condition</th>
              <th className="px-3 py-2">Source</th>
            </tr>
          </thead>
          <tbody>
            {groups.map(([key, fs]) => (
              fs.map((f, i) => (
                <tr key={f.id} className={`${i === 0 ? 'border-t border-slate-200' : ''} ${flaggedParams.has(key) ? 'bg-red-50/50' : ''}`}>
                  {i === 0 && (
                    <td rowSpan={fs.length} className="px-3 py-2 align-top">
                      <div className="font-medium">{fs[0].label}</div>
                      <div className="font-mono text-xs text-slate-400">{key}</div>
                      {flaggedParams.has(key) && <span className="mt-1 inline-block rounded bg-red-100 px-1.5 text-xs text-red-800">has comment</span>}
                    </td>
                  )}
                  <td className="px-3 py-2 font-medium tabular-nums">
                    {f.display || '—'}
                    {f.placeholder && <span className="ml-2 rounded bg-amber-100 px-1 text-xs text-amber-800">deferred</span>}
                    {f.unitProblem && <span className="ml-2 rounded bg-red-100 px-1 text-xs text-red-800" title={f.unitProblem}>unit?</span>}
                  </td>
                  <td className="px-3 py-2 text-slate-600">{f.rawValue} <span className="text-slate-400">{f.unit}</span></td>
                  <td className="px-3 py-2 text-slate-500">{f.condition}</td>
                  <td className="px-3 py-2">
                    <button onClick={() => onOpenPage(f.pageNo)} className="text-blue-700 hover:underline">
                      {PAGE_TYPES[f.pageType] || f.pageType} p.{f.pageNo}
                    </button>
                  </td>
                </tr>
              ))
            ))}
            {groups.length === 0 && <tr><td colSpan={5} className="px-3 py-8 text-center text-slate-400">No values</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  );
}
