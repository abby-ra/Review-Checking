import { Router } from 'express';
import { prisma } from '../db.js';
import { ai } from '../services/aiClient.js';

// ------------------------------------------------------------------ projects
export const projects = Router();

projects.get('/', async (_req, res) => {
  res.json(await prisma.project.findMany({ orderBy: { createdAt: 'desc' }, include: { _count: { select: { reviews: true } } } }));
});

projects.post('/', async (req, res) => {
  const { name, client } = req.body;
  if (!name?.trim()) return res.status(400).json({ error: 'name is required' });
  res.status(201).json(await prisma.project.create({ data: { name: name.trim(), client: client || null } }));
});

// ------------------------------------------------------------------ findings (edit / accept / reject)
export const findings = Router();

findings.patch('/:id', async (req, res) => {
  const { status, title, comment, required, severity, reviewerNote } = req.body;
  const data = {};
  if (status) {
    if (!['DRAFT', 'ACCEPTED', 'REJECTED'].includes(status)) return res.status(400).json({ error: 'Invalid status' });
    data.status = status;
  }
  if (severity) data.severity = severity === 'ADVISORY' ? 'ADVISORY' : 'MANDATORY';
  if (reviewerNote !== undefined) data.reviewerNote = reviewerNote;
  for (const [k, v] of Object.entries({ title, comment, required })) {
    if (v !== undefined) { data[k] = v; data.edited = true; }
  }
  res.json(await prisma.finding.update({ where: { id: req.params.id }, data }));
});

findings.delete('/:id', async (req, res) => {
  await prisma.finding.delete({ where: { id: req.params.id } });
  res.status(204).end();
});

// ------------------------------------------------------------------ system
export const system = Router();

system.get('/health', async (_req, res) => {
  let aiStatus;
  try { aiStatus = await ai.health(); } catch (e) { aiStatus = { ok: false, error: e.message }; }
  let dbOk = true;
  try { await prisma.$queryRaw`SELECT 1`; } catch { dbOk = false; }
  res.json({ ok: dbOk && !!aiStatus.ok && !!aiStatus.api_key_configured, db: dbOk, ai: aiStatus });
});

system.get('/equipment', async (_req, res) => {
  try { res.json(await ai.equipment()); } catch { res.json([{ type: 'circuit_breaker', label: 'HV SF6 Circuit Breaker' }]); }
});
