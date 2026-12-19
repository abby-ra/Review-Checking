import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../lib/api.js';

function FileDrop({ label, hint, file, onChange, required }) {
  const [over, setOver] = useState(false);
  return (
    <div>
      <span className="label">{label}{required && <span className="text-red-600"> *</span>}</span>
      <label
        onDragOver={(e) => { e.preventDefault(); setOver(true); }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); onChange(e.dataTransfer.files[0] || null); }}
        className={`flex cursor-pointer flex-col items-center justify-center rounded-lg border-2 border-dashed px-4 py-6 text-center text-sm transition
          ${over ? 'border-blue-500 bg-blue-50' : file ? 'border-emerald-400 bg-emerald-50' : 'border-slate-300 bg-white hover:bg-slate-50'}`}
      >
        <input type="file" accept="application/pdf,.pdf" className="hidden" onChange={(e) => onChange(e.target.files[0] || null)} />
        {file ? (
          <>
            <span className="font-medium text-emerald-800">{file.name}</span>
            <span className="text-xs text-emerald-700">{(file.size / 1024 / 1024).toFixed(1)} MB · click to change</span>
          </>
        ) : (
          <>
            <span className="font-medium text-slate-700">Drop PDF here or click to browse</span>
            <span className="text-xs text-slate-500">{hint}</span>
          </>
        )}
      </label>
    </div>
  );
}

export default function NewReview() {
  const nav = useNavigate();
  const [projects, setProjects] = useState([]);
  const [equipment, setEquipment] = useState([]);
  const [projectId, setProjectId] = useState('');
  const [projectName, setProjectName] = useState('');
  const [client, setClient] = useState('');
  const [equipmentType, setEquipmentType] = useState('circuit_breaker');
  const [context, setContext] = useState('');
  const [docNumber, setDocNumber] = useState('');
  const [vendorPdf, setVendorPdf] = useState(null);
  const [designBasisPdf, setDesignBasisPdf] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    api.projects().then((p) => { setProjects(p); if (p[0]) setProjectId(p[0].id); }).catch(() => {});
    api.equipment().then(setEquipment).catch(() => {});
  }, []);

  const isNewProject = projectId === '' || projectId === '__new';

  async function submit(e) {
    e.preventDefault();
    setError('');
    if (!vendorPdf) return setError('Choose the vendor document PDF.');
    if (isNewProject && !projectName.trim()) return setError('Enter a project name.');
    const form = new FormData();
    form.append('vendorPdf', vendorPdf);
    if (designBasisPdf) form.append('designBasisPdf', designBasisPdf);
    if (isNewProject) { form.append('projectName', projectName); form.append('client', client); }
    else form.append('projectId', projectId);
    form.append('equipmentType', equipmentType);
    form.append('context', context);
    form.append('docNumber', docNumber);
    setBusy(true);
    try {
      const r = await api.createReview(form);
      nav(`/reviews/${r.id}`);
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="mx-auto max-w-3xl">
      <h1 className="mb-1 text-xl font-semibold">New document review</h1>
      <p className="mb-6 text-sm text-slate-500">
        Upload the vendor submission. Add the project design basis / customer specification to check the documents against it.
      </p>

      <div className="card mb-5 space-y-4 p-5">
        <h2 className="font-medium">Project</h2>
        <div>
          <span className="label">Project</span>
          <select className="input" value={projectId || '__new'} onChange={(e) => setProjectId(e.target.value)}>
            {projects.map((p) => <option key={p.id} value={p.id}>{p.name}{p.client ? ` – ${p.client}` : ''}</option>)}
            <option value="__new">+ New project…</option>
          </select>
        </div>
        {isNewProject && (
          <div className="grid grid-cols-2 gap-4">
            <div>
              <span className="label">Project name <span className="text-red-600">*</span></span>
              <input className="input" value={projectName} onChange={(e) => setProjectName(e.target.value)}
                placeholder="200 MW Solapur – 220/33 kV Pooling Substation" />
            </div>
            <div>
              <span className="label">Client</span>
              <input className="input" value={client} onChange={(e) => setClient(e.target.value)} placeholder="Client name" />
            </div>
          </div>
        )}
      </div>

      <div className="card mb-5 space-y-4 p-5">
        <h2 className="font-medium">Document</h2>
        <div className="grid grid-cols-2 gap-4">
          <div>
            <span className="label">Equipment type</span>
            <select className="input" value={equipmentType} onChange={(e) => setEquipmentType(e.target.value)}>
              {(equipment.length ? equipment : [{ type: 'circuit_breaker', label: 'HV SF6 Circuit Breaker' }])
                .map((x) => <option key={x.type} value={x.type}>{x.label}</option>)}
            </select>
          </div>
          <div>
            <span className="label">Document no. / revision</span>
            <input className="input" value={docNumber} onChange={(e) => setDocNumber(e.target.value)}
              placeholder="IND0019EPCRJIS99-PSS-EVD-06.1 R0" />
          </div>
        </div>
        <div>
          <span className="label">Equipment description</span>
          <input className="input" value={context} onChange={(e) => setContext(e.target.value)}
            placeholder="245 kV SF6 circuit breaker for 220 kV bays, CG Power 200-SFM-50AA" />
          <p className="mt-1 text-xs text-slate-500">Helps the agent pick the right rows from the design basis (voltage level, bay type).</p>
        </div>
        <div className="grid grid-cols-2 gap-4">
          <FileDrop label="Vendor document" hint="GTP, drawings, BOM, … in one PDF" file={vendorPdf} onChange={setVendorPdf} required />
          <FileDrop label="Design basis / customer spec" hint="Optional – enables compliance checks" file={designBasisPdf} onChange={setDesignBasisPdf} />
        </div>
      </div>

      {error && <div className="mb-4 rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-800">{error}</div>}
      <div className="flex justify-end gap-2">
        <button type="button" className="btn btn-secondary" onClick={() => nav('/')}>Cancel</button>
        <button className="btn btn-primary" disabled={busy}>{busy ? 'Uploading…' : 'Start review'}</button>
      </div>
    </form>
  );
}
