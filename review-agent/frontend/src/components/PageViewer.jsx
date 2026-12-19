import { useEffect, useState } from 'react';
import { api } from '../lib/api.js';
import { PAGE_TYPES } from '../lib/labels.js';

export default function PageViewer({ review, pageNo, onClose, onNavigate }) {
  const [zoom, setZoom] = useState(false);
  const page = review.pages.find((p) => p.pageNo === pageNo);
  const facts = review.facts.filter((f) => f.pageNo === pageNo);
  const comments = review.findings.filter((f) => f.pages?.includes(pageNo));
  const max = review.pages.length;

  useEffect(() => {
    const key = (e) => {
      if (e.key === 'Escape') onClose();
      if (e.key === 'ArrowRight' && pageNo < max) onNavigate(pageNo + 1);
      if (e.key === 'ArrowLeft' && pageNo > 1) onNavigate(pageNo - 1);
    };
    window.addEventListener('keydown', key);
    return () => window.removeEventListener('keydown', key);
  }, [pageNo, max, onClose, onNavigate]);

  return (
    <div className="fixed inset-0 z-50 flex bg-slate-900/70" onClick={onClose}>
      <div className="m-4 flex flex-1 overflow-hidden rounded-lg bg-white shadow-xl" onClick={(e) => e.stopPropagation()}>
        <div className="flex flex-1 flex-col">
          <div className="flex items-center gap-2 border-b border-slate-200 px-4 py-2 text-sm">
            <button className="btn btn-ghost" disabled={pageNo <= 1} onClick={() => onNavigate(pageNo - 1)}>‹</button>
            <span className="font-medium">Page {pageNo} / {max}</span>
            <button className="btn btn-ghost" disabled={pageNo >= max} onClick={() => onNavigate(pageNo + 1)}>›</button>
            <span className="text-slate-500">{PAGE_TYPES[page?.pageType] || page?.pageType} · {page?.title} {page?.drawingNumber && `· ${page.drawingNumber}`}</span>
            <button className="btn btn-ghost ml-auto" onClick={() => setZoom(!zoom)}>{zoom ? 'Fit' : 'Zoom'}</button>
            <button className="btn btn-ghost" onClick={onClose}>✕</button>
          </div>
          <div className="flex-1 overflow-auto bg-slate-100 p-4">
            <img src={api.pageImage(review.id, pageNo)} alt={`Page ${pageNo}`}
              className={`mx-auto bg-white shadow ${zoom ? 'max-w-none w-[200%]' : 'max-h-full max-w-full object-contain'}`} />
          </div>
        </div>
        <aside className="w-96 overflow-y-auto border-l border-slate-200 p-4 text-sm">
          <h3 className="mb-2 font-semibold">CRS comments on this page ({comments.length})</h3>
          {comments.map((c) => (
            <div key={c.id} className="mb-2 rounded border border-slate-200 p-2">
              <div className="text-xs font-semibold text-slate-500">#{c.slNo} · {c.severity === 'MANDATORY' ? 'Mandatory' : 'Advisory'}</div>
              <div className="font-medium">{c.title}</div>
            </div>
          ))}
          {page?.existingComments?.length > 0 && (
            <>
              <h3 className="mb-2 mt-4 font-semibold">Markups already in the PDF</h3>
              {page.existingComments.map((c, i) => (
                <div key={i} className="mb-2 rounded border border-violet-200 bg-violet-50 p-2">
                  <div className="text-xs font-semibold text-violet-700">{c.ref}</div>
                  <div className="text-slate-700">{c.text}</div>
                </div>
              ))}
            </>
          )}
          <h3 className="mb-2 mt-4 font-semibold">Values read from this page ({facts.length})</h3>
          <table className="w-full text-xs">
            <tbody>
              {facts.map((f) => (
                <tr key={f.id} className="border-t border-slate-100">
                  <td className="py-1 pr-2 text-slate-600">{f.label}</td>
                  <td className="py-1 font-medium">{f.display}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </aside>
      </div>
    </div>
  );
}
