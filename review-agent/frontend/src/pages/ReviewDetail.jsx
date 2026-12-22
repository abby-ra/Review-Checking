import { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { api } from '../lib/api.js';
import { CODES, PAGE_TYPES, STATUS } from '../lib/labels.js';
import FindingCard, { AddFinding } from '../components/FindingCard.jsx';
import FactsTable from '../components/FactsTable.jsx';
import PageViewer from '../components/PageViewer.jsx';

function Progress({ status }) {
  return (
    <div className="card p-6">
      <div className="mb-2 flex justify-between text-sm">
        <span className="font-medium">{status.message || 'Starting…'}</span>
        <span className="tabular-nums text-slate-500">{Math.round((status.progress || 0) * 100)}%</span>
      </div>
      <div className="h-2 overflow-hidden rounded bg-slate-100">
        <div className="h-full bg-blue-600 transition-all" style={{ width: `${Math.max(3, (status.progress || 0) * 100)}%` }} />
      </div>
      <p className="mt-3 text-xs text-slate-500">
        The agent reads every page (text and drawings), extracts the values, checks them and drafts the CRS. A 25-page submission takes a few minutes.
      </p>
    </div>
  );
}

export default function ReviewDetail() {
  const { id } = useParams();
  const nav = useNavigate();
  const [review, setReview] = useState(null);
  const [status, setStatus] = useState(null);
  const [error, setError] = useState('');
  const [tab, setTab] = useState('crs');
  const [viewPage, setViewPage] = useState(null);
  const [filter, setFilter] = useState('ALL');

  const load = useCallback(() => api.review(id).then((r) => { setReview(r); setStatus(r); }).catch((e) => setError(e.message)), [id]);
  useEffect(() => { load(); }, [load]);

  // poll while running
  useEffect(() => {
    if (!status || !['QUEUED', 'PROCESSING'].includes(status.status)) return;
    const t = setTimeout(async () => {
      const s = await api.reviewStatus(id).catch(() => null);
      if (!s) return;
      if (s.status === 'DONE' || s.status === 'FAILED') load(); else setStatus(s);
    }, 3000);
    return () => clearTimeout(t);
  }, [status, id, load]);

  const flaggedParams = useMemo(() => {
    if (!review) return new Set();
    const byId = Object.fromEntries((review.rawFindings || []).map((f) => [f.id, f.parameter]));
    return new Set(review.findings.filter((f) => f.status !== 'REJECTED')
      .flatMap((f) => f.sourceIds.map((s) => byId[s])).filter(Boolean));
  }, [review]);

  const markups = useMemo(() => (review?.pages || []).flatMap((p) => (p.existingComments || []).map((c) => ({ ...c, page: p.pageNo }))), [review]);

  if (error) return <div className="card border-red-200 bg-red-50 p-4 text-red-800">{error}</div>;
  if (!review) return <div className="text-slate-400">Loading…</div>;

  const updateFinding = (f, deletedId) => setReview((r) => ({
    ...r, findings: deletedId ? r.findings.filter((x) => x.id !== deletedId) : r.findings.map((x) => (x.id === f.id ? f : x)),
  }));
  const code = review.finalCode || review.suggestedCode;
  const active = review.findings.filter((f) => f.status !== 'REJECTED');
  const counts = {
    mandatory: active.filter((f) => f.severity === 'MANDATORY').length,
    advisory: active.filter((f) => f.severity === 'ADVISORY').length,
    accepted: review.findings.filter((f) => f.status === 'ACCEPTED').length,
  };
  const shown = review.findings.filter((f) => filter === 'ALL' || (filter === 'DRAFT' ? f.status === 'DRAFT' : f.severity === filter));
  const running = ['QUEUED', 'PROCESSING'].includes(status?.status);

  async function setFinalCode(c) {
    const r = await api.updateReview(id, { finalCode: c || null });
    setReview((x) => ({ ...x, finalCode: r.finalCode }));
  }
  async function rerun() {
    if (!confirm('Run the AI review again? AI comments will be replaced; your manually added comments are kept.')) return;
    await api.rerun(id);
    load();
  }
  async function del() {
    if (!confirm('Delete this review?')) return;
    await api.deleteReview(id);
    nav('/');
  }

  return (
    <div>
      {/* header */}
      <div className="mb-5 flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="text-sm text-slate-500">{review.project?.name}{review.project?.client ? ` · ${review.project.client}` : ''}</div>
          <h1 className="text-xl font-semibold">{review.docNumber || review.vendorDoc.originalName}</h1>
          <div className="mt-1 flex items-center gap-2 text-sm text-slate-600">
            <span>{review.context || review.equipmentType}</span>
            <span className={`rounded px-2 py-0.5 text-xs font-medium ${STATUS[status?.status || review.status].cls}`}>
              {STATUS[status?.status || review.status].label}
            </span>
            {review.designBasisDoc ? <span className="text-xs text-slate-500">· checked against {review.designBasisDoc.originalName}</span>
              : <span className="text-xs text-amber-700">· no design basis uploaded (consistency & completeness checks only)</span>}
          </div>
        </div>
        <div className="flex gap-2">
          <a className="btn btn-secondary" href={api.pdfUrl(id)} target="_blank" rel="noreferrer">Open PDF</a>
          <button className="btn btn-secondary" onClick={rerun} disabled={running}>Re-run</button>
          <button className="btn btn-ghost text-red-700" onClick={del}>Delete</button>
          {review.status === 'DONE' && <a className="btn btn-primary" href={api.exportUrl(id)}>Download CRS (Excel)</a>}
        </div>
      </div>

      {running && <Progress status={status} />}
      {status?.status === 'FAILED' && (
        <div className="card border-red-200 bg-red-50 p-4 text-sm text-red-800">
          <div className="font-semibold">Review failed</div>{review.error || status.error}
        </div>
      )}

      {review.status === 'DONE' && (
        <>
          {/* summary */}
          <div className="mb-5 grid gap-4 md:grid-cols-3">
            <div className="card p-4 md:col-span-2">
              <div className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Agent summary</div>
              <p className="text-sm text-slate-700">{review.summary}</p>
              <div className="mt-3 flex gap-4 text-sm">
                <span><b className="text-red-700">{counts.mandatory}</b> mandatory</span>
                <span><b className="text-amber-700">{counts.advisory}</b> advisory</span>
                <span><b className="text-emerald-700">{counts.accepted}</b> accepted by reviewer</span>
                <span className="text-slate-500">{review.pages.length} pages · {review.facts.length} values read</span>
              </div>
              {review.warnings?.length > 0 && (
                <details open className="mt-3 text-xs text-amber-800">
                  <summary className="cursor-pointer">{review.warnings.length} warning(s) during processing</summary>
                  <ul className="mt-1 list-disc pl-5">{review.warnings.map((w, i) => <li key={i}>{w}</li>)}</ul>
                </details>
              )}
            </div>
            <div className="card p-4">
              <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Review status</div>
              {review.suggestedCode && (
                <div className={`mb-3 rounded border px-3 py-2 text-sm font-semibold ${CODES[review.suggestedCode].cls}`}>
                  AI suggests: {CODES[review.suggestedCode].label}
                </div>
              )}
              <label className="label">Final code (reviewer)</label>
              <select className="input" value={review.finalCode || ''} onChange={(e) => setFinalCode(e.target.value)}>
                <option value="">— not decided —</option>
                {Object.entries(CODES).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
              </select>
              {code && !review.finalCode && <p className="mt-2 text-xs text-slate-500">The Excel CRS will show the AI suggestion until you set a final code.</p>}
            </div>
          </div>

          {/* tabs */}
          <div className="mb-4 flex gap-1 border-b border-slate-200 text-sm">
            {[
              ['crs', `CRS comments (${review.findings.length})`],
              ['facts', `Extracted values (${review.facts.length})`],
              ['pages', `Pages (${review.pages.length})`],
              ...(review.requirements.length ? [['reqs', `Design basis (${review.requirements.length})`]] : []),
              ...(markups.length ? [['markups', `Existing markups (${markups.length})`]] : []),
            ].map(([k, label]) => (
              <button key={k} onClick={() => setTab(k)}
                className={`-mb-px border-b-2 px-4 py-2 ${tab === k ? 'border-blue-700 font-medium text-blue-800' : 'border-transparent text-slate-600 hover:text-slate-900'}`}>
                {label}
              </button>
            ))}
          </div>

          {tab === 'crs' && (
            <div className="space-y-3">
              <div className="flex gap-1 text-sm">
                {[['ALL', 'All'], ['MANDATORY', 'Mandatory'], ['ADVISORY', 'Advisory'], ['DRAFT', 'Not yet reviewed']].map(([k, l]) => (
                  <button key={k} onClick={() => setFilter(k)} className={`rounded-full px-3 py-1 ${filter === k ? 'bg-slate-800 text-white' : 'bg-white text-slate-600 border border-slate-200'}`}>{l}</button>
                ))}
              </div>
              {shown.map((f) => <FindingCard key={f.id} f={f} onChange={updateFinding} onOpenPage={setViewPage} />)}
              {shown.length === 0 && <div className="card p-6 text-center text-sm text-slate-500">No comments in this view.</div>}
              <AddFinding reviewId={id} onAdded={(f) => setReview((r) => ({ ...r, findings: [...r.findings, f] }))} />
            </div>
          )}

          {tab === 'facts' && <FactsTable facts={review.facts} flaggedParams={flaggedParams} onOpenPage={setViewPage} />}

          {tab === 'pages' && (
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-5">
              {review.pages.map((p) => {
                const n = review.findings.filter((f) => f.status !== 'REJECTED' && f.pages?.includes(p.pageNo)).length;
                return (
                  <button key={p.pageNo} onClick={() => setViewPage(p.pageNo)} className="card overflow-hidden text-left hover:ring-2 hover:ring-blue-200">
                    <div className="relative aspect-[3/4] bg-slate-100">
                      <img src={api.pageImage(id, p.pageNo)} alt="" loading="lazy" className="h-full w-full object-contain" />
                      {n > 0 && <span className="absolute right-1 top-1 rounded bg-red-600 px-1.5 text-xs font-semibold text-white">{n}</span>}
                    </div>
                    <div className="p-2 text-xs">
                      <div className="font-medium">p.{p.pageNo} · {PAGE_TYPES[p.pageType] || p.pageType}</div>
                      <div className="truncate text-slate-500">{p.drawingNumber || p.title}</div>
                    </div>
                  </button>
                );
              })}
            </div>
          )}

          {tab === 'reqs' && (
            <div className="card overflow-hidden">
              <table className="w-full text-sm">
                <thead className="bg-slate-50 text-left text-xs uppercase text-slate-500">
                  <tr><th className="px-3 py-2">Clause</th><th className="px-3 py-2">Requirement</th><th className="px-3 py-2">Limit</th><th className="px-3 py-2">Page</th></tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {review.requirements.map((r) => (
                    <tr key={r.id}>
                      <td className="px-3 py-2 text-slate-600">{r.clause}</td>
                      <td className="px-3 py-2">{r.label} <span className="font-mono text-xs text-slate-400">{r.parameter}</span></td>
                      <td className="px-3 py-2 font-medium">{r.display}</td>
                      <td className="px-3 py-2 text-slate-500">p.{r.pageNo}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {tab === 'markups' && (
            <div>
              <p className="mb-3 text-sm text-slate-600">
                Comments a previous reviewer already marked on this PDF. Compare them with the agent's CRS to see what it caught and what it missed.
              </p>
              <div className="space-y-2">
                {markups.map((m, i) => (
                  <div key={i} className="card p-3 text-sm">
                    <button onClick={() => setViewPage(m.page)} className="mr-2 text-xs text-blue-700 hover:underline">p.{m.page}</button>
                    <span className="font-semibold text-violet-800">{m.ref}</span>
                    <p className="mt-1 text-slate-700">{m.text}</p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </>
      )}

      {viewPage && <PageViewer review={review} pageNo={viewPage} onClose={() => setViewPage(null)} onNavigate={setViewPage} />}
    </div>
  );
}
