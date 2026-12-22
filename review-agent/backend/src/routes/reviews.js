import { Router } from 'express';
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import multer from 'multer';
import { prisma } from '../db.js';
import { config } from '../config.js';
import { startReview } from '../services/jobRunner.js';
import { buildCrsWorkbook } from '../services/excelExport.js';

export const reviews = Router();

// ------------------------------------------------------------------ uploads
const storage = multer.diskStorage({
  destination: (_req, _file, cb) => {
    const dir = path.join(config.dataDir, 'uploads', new Date().toISOString().slice(0, 7));
    fs.mkdirSync(dir, { recursive: true });
    cb(null, dir);
  },
  filename: (_req, _file, cb) => cb(null, `${crypto.randomUUID()}.pdf`),
});
const upload = multer({
  storage,
  limits: { fileSize: config.maxUploadMb * 1024 * 1024 },
  fileFilter: (_req, file, cb) => {
    const ok = file.mimetype === 'application/pdf' || file.originalname.toLowerCase().endsWith('.pdf');
    cb(ok ? null : Object.assign(new Error('Only PDF files are accepted'), { status: 400 }), ok);
  },
});

const rel = (abs) => path.relative(config.dataDir, abs);

const fullInclude = {
  project: true,
  vendorDoc: true,
  designBasisDoc: true,
  pages: { orderBy: { pageNo: 'asc' } },
  facts: { orderBy: [{ parameter: 'asc' }, { pageNo: 'asc' }] },
  requirements: { orderBy: { pageNo: 'asc' } },
  findings: { orderBy: { slNo: 'asc' } },
};

async function getReviewOr404(id, res, include = fullInclude) {
  const r = await prisma.review.findUnique({ where: { id }, include });
  if (!r) res.status(404).json({ error: 'Review not found' });
  return r;
}

// ------------------------------------------------------------------ list / create
reviews.get('/', async (_req, res) => {
  const list = await prisma.review.findMany({
    orderBy: { createdAt: 'desc' },
    include: {
      project: true,
      vendorDoc: { select: { originalName: true } },
      _count: { select: { findings: true } },
      findings: { where: { severity: 'MANDATORY', status: { not: 'REJECTED' } }, select: { id: true } },
    },
  });
  res.json(list.map(({ findings, ...r }) => ({ ...r, mandatoryCount: findings.length })));
});

reviews.post('/', upload.fields([{ name: 'vendorPdf', maxCount: 1 }, { name: 'designBasisPdf', maxCount: 1 }]),
  async (req, res) => {
    const vendor = req.files?.vendorPdf?.[0];
    const db = req.files?.designBasisPdf?.[0];
    if (!vendor) return res.status(400).json({ error: 'vendorPdf is required' });
    const { projectId, projectName, client, equipmentType = 'circuit_breaker', context, docNumber } = req.body;

    let project;
    if (projectId) project = await prisma.project.findUnique({ where: { id: projectId } });
    else if (projectName?.trim()) project = await prisma.project.create({ data: { name: projectName.trim(), client: client || null } });
    if (!project) return res.status(400).json({ error: 'Choose a project or enter a new project name' });

    const mkDoc = (f, kind) => prisma.document.create({
      data: { projectId: project.id, kind, originalName: f.originalname, storedPath: rel(f.path), sizeBytes: f.size },
    });
    const vendorDoc = await mkDoc(vendor, 'VENDOR');
    const dbDoc = db ? await mkDoc(db, 'DESIGN_BASIS') : null;

    const review = await prisma.review.create({
      data: {
        projectId: project.id, vendorDocId: vendorDoc.id, designBasisDocId: dbDoc?.id ?? null,
        equipmentType, context: context || null, docNumber: docNumber || null,
      },
    });
    startReview(review.id);
    res.status(201).json(review);
  });

// ------------------------------------------------------------------ read / update / delete
reviews.get('/:id', async (req, res) => {
  const r = await getReviewOr404(req.params.id, res);
  if (r) res.json(r);
});

reviews.get('/:id/status', async (req, res) => {
  const r = await prisma.review.findUnique({
    where: { id: req.params.id }, select: { id: true, status: true, progress: true, message: true, error: true },
  });
  if (!r) return res.status(404).json({ error: 'Review not found' });
  res.json(r);
});

reviews.patch('/:id', async (req, res) => {
  const { finalCode, docNumber, context } = req.body;
  if (finalCode && !['A', 'B', 'C', 'D', 'E'].includes(finalCode)) return res.status(400).json({ error: 'Invalid code' });
  const r = await prisma.review.update({
    where: { id: req.params.id },
    data: { finalCode: finalCode === undefined ? undefined : finalCode || null, docNumber: docNumber ?? undefined, context: context ?? undefined },
  });
  res.json(r);
});

reviews.post('/:id/rerun', async (req, res) => {
  const r = await getReviewOr404(req.params.id, res, {});
  if (!r) return;
  if (r.status === 'PROCESSING') return res.status(409).json({ error: 'Review is already running' });
  await prisma.review.update({ where: { id: r.id }, data: { status: 'QUEUED', progress: 0, message: 'Queued', error: null } });
  startReview(r.id);
  res.json({ ok: true });
});

reviews.delete('/:id', async (req, res) => {
  const { id } = req.params;
  // delete the review and any uploaded document no other review uses, then their files
  const orphans = await prisma.$transaction(async (tx) => {
    const r = await tx.review.delete({ where: { id } });
    const docs = await tx.document.findMany({
      where: {
        id: { in: [r.vendorDocId, r.designBasisDocId].filter(Boolean) },
        vendorReviews: { none: {} }, dbReviews: { none: {} },
      },
    });
    await tx.document.deleteMany({ where: { id: { in: docs.map((d) => d.id) } } });
    return docs;
  });
  for (const p of [path.join('pages', id), ...orphans.map((d) => d.storedPath)]) {
    try {
      fs.rmSync(path.join(config.dataDir, p), { recursive: true, force: true });
    } catch (e) { console.error(`could not delete ${p}:`, e.message); }
  }
  res.status(204).end();
});

// ------------------------------------------------------------------ page images & files
reviews.get('/:id/pages/:pageNo/image', async (req, res) => {
  const p = await prisma.page.findUnique({
    where: { reviewId_pageNo: { reviewId: req.params.id, pageNo: Number(req.params.pageNo) } },
  });
  if (!p?.imageFile) return res.status(404).end();
  res.sendFile(path.join(config.dataDir, 'pages', req.params.id, path.basename(p.imageFile)));
});

reviews.get('/:id/vendor.pdf', async (req, res) => {
  const r = await getReviewOr404(req.params.id, res, { vendorDoc: true });
  if (!r) return;
  res.type('application/pdf').sendFile(path.join(config.dataDir, r.vendorDoc.storedPath));
});

// ------------------------------------------------------------------ CRS export
reviews.get('/:id/export.xlsx', async (req, res) => {
  const r = await getReviewOr404(req.params.id, res);
  if (!r) return;
  const wb = await buildCrsWorkbook(r);
  const base = (r.docNumber || r.vendorDoc.originalName.replace(/\.pdf$/i, '')).replace(/[^\w.-]+/g, '_');
  res.setHeader('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet');
  res.setHeader('Content-Disposition', `attachment; filename="${base}_CRS.xlsx"`);
  await wb.xlsx.write(res);
  res.end();
});

// ------------------------------------------------------------------ manual findings
reviews.post('/:id/findings', async (req, res) => {
  const { title, comment, required, severity = 'MANDATORY', pages = [] } = req.body;
  if (!title?.trim() || !comment?.trim()) return res.status(400).json({ error: 'title and comment are required' });
  const max = await prisma.finding.aggregate({ where: { reviewId: req.params.id }, _max: { slNo: true } });
  const f = await prisma.finding.create({
    data: {
      reviewId: req.params.id, slNo: (max._max.slNo || 0) + 1, category: 'MANUAL',
      severity: severity === 'ADVISORY' ? 'ADVISORY' : 'MANDATORY', title: title.trim(), comment: comment.trim(),
      required: (required || '').trim(), pages: pages.map(Number).filter(Number.isInteger), references: [],
      sourceIds: [], origin: 'MANUAL', status: 'ACCEPTED',
    },
  });
  res.status(201).json(f);
});
