// Starts AI review jobs and polls them; stores the result in Postgres when done.
import { prisma } from '../db.js';
import { config } from '../config.js';
import { ai } from './aiClient.js';

const active = new Set();
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

export async function startReview(reviewId) {
  const review = await prisma.review.findUnique({
    where: { id: reviewId },
    include: { vendorDoc: true, designBasisDoc: true },
  });
  if (!review) throw new Error('Review not found');
  try {
    const { job_id } = await ai.startJob({
      review_id: review.id,
      vendor_pdf: review.vendorDoc.storedPath,
      design_basis_pdf: review.designBasisDoc?.storedPath ?? null,
      equipment_type: review.equipmentType,
      context: review.context || '',
    });
    await prisma.review.update({
      where: { id: reviewId },
      data: { status: 'PROCESSING', aiJobId: job_id, progress: 0, message: 'Started', error: null },
    });
    poll(reviewId, job_id);
  } catch (e) {
    await fail(reviewId, `Could not start AI job: ${e.message}`);
  }
}

async function fail(reviewId, error) {
  await prisma.review.update({ where: { id: reviewId }, data: { status: 'FAILED', error } });
}

async function poll(reviewId, jobId) {
  if (active.has(reviewId)) return;
  active.add(reviewId);
  let misses = 0;
  try {
    for (;;) {
      await sleep(config.pollMs);
      let job;
      try {
        job = await ai.getJob(jobId);
        misses = 0;
      } catch (e) {
        if (e.status === 404) return await fail(reviewId, 'AI job lost (AI service restarted). Click "Re-run".');
        if (++misses > 20) return await fail(reviewId, `AI service unreachable: ${e.message}`);
        continue;
      }
      if (job.status === 'RUNNING') {
        await prisma.review.update({ where: { id: reviewId }, data: { progress: job.progress, message: job.message } });
        continue;
      }
      if (job.status === 'FAILED') return await fail(reviewId, job.error || 'AI job failed');
      if (job.status === 'DONE') return await saveResult(reviewId, job.result);
    }
  } catch (e) {
    console.error('poll error', reviewId, e);
    await fail(reviewId, `Saving result failed: ${e.message}`).catch(() => {});
  } finally {
    active.delete(reviewId);
  }
}

const num = (v) => (typeof v === 'number' && Number.isFinite(v) ? v : null);
const str = (v) => (v === null || v === undefined ? null : String(v));

function display(f) {
  const c = f.comparator;
  const unit = f.unit_canonical || f.unit || '';
  if (c === 'text' || num(f.value) === null) return f.raw_value || '';
  const sym = { '<=': '≤ ', '<': '< ', '>=': '≥ ', '>': '> ' }[c] || '';
  let s = `${f.value}`;
  if (c === 'range' && num(f.value_max) !== null) s += ` – ${f.value_max}`;
  if (num(f.tolerance)) s += ` ± ${f.tolerance}`;
  return `${sym}${s} ${unit}`.trim();
}

export async function saveResult(reviewId, r) {
  await prisma.$transaction(async (tx) => {
    await tx.page.deleteMany({ where: { reviewId } });
    await tx.fact.deleteMany({ where: { reviewId } });
    await tx.requirement.deleteMany({ where: { reviewId } });
    await tx.finding.deleteMany({ where: { reviewId, origin: 'AI' } });

    await tx.page.createMany({
      data: (r.pages || []).map((p) => ({
        reviewId, pageNo: p.page, pageType: p.page_type || 'OTHER', title: str(p.title),
        drawingNumber: str(p.drawing_number), revision: str(p.revision), imageFile: str(p.image_file),
        existingComments: p.existing_review_comments || [], listedDocuments: p.listed_documents || [],
      })),
    });
    await tx.fact.createMany({
      data: (r.facts || []).map((f) => ({
        reviewId, parameter: f.parameter || 'unknown', label: f.label || '', rawValue: str(f.raw_value) || '',
        display: display(f), comparator: str(f.comparator), value: num(f.value_n ?? f.value),
        valueMax: num(f.value_max_n ?? f.value_max), tolerance: num(f.tolerance_n ?? f.tolerance),
        unit: str(f.unit), condition: str(f.condition), quote: str(f.quote), placeholder: !!f.placeholder,
        unitProblem: str(f.unit_problem), pageNo: f.page, pageType: f.page_type || 'OTHER',
      })),
    });
    await tx.requirement.createMany({
      data: (r.requirements || []).map((q) => ({
        reviewId, parameter: q.parameter || 'unknown', label: q.label || '', rawValue: str(q.raw_value) || '',
        display: display(q), clause: str(q.clause), pageNo: q.page || 0, mandatory: q.mandatory !== false,
      })),
    });
    const manual = await tx.finding.count({ where: { reviewId, origin: 'MANUAL' } });
    await tx.finding.createMany({
      data: (r.comments || []).map((c, i) => ({
        reviewId, slNo: i + 1, category: c.category || 'ENGINEERING',
        severity: c.severity === 'ADVISORY' ? 'ADVISORY' : 'MANDATORY',
        title: c.title || '', comment: c.comment || '', required: c.required || '',
        pages: (c.pages || []).filter(Number.isInteger), references: c.references || [],
        sourceIds: c.source_ids || [], origin: 'AI',
      })),
    });
    if (manual) { // keep manual comments after the AI ones
      const m = await tx.finding.findMany({ where: { reviewId, origin: 'MANUAL' }, orderBy: { slNo: 'asc' } });
      for (const [i, f] of m.entries()) {
        await tx.finding.update({ where: { id: f.id }, data: { slNo: (r.comments || []).length + i + 1 } });
      }
    }
    await tx.review.update({
      where: { id: reviewId },
      data: {
        status: 'DONE', progress: 1, message: 'Done', completedAt: new Date(),
        suggestedCode: str(r.suggested_code), summary: str(r.summary), warnings: r.warnings || [],
        rawFindings: r.raw_findings || [], observations: r.observations || [],
      },
    });
  }, { timeout: 60000 });
}

// On boot: resume polling running jobs; jobs that were only queued get restarted.
export async function resumeJobs() {
  const open = await prisma.review.findMany({ where: { status: { in: ['QUEUED', 'PROCESSING'] } } });
  for (const r of open) {
    if (r.status === 'PROCESSING' && r.aiJobId) poll(r.id, r.aiJobId);
    else startReview(r.id);
  }
}
