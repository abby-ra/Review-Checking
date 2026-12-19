import express from 'express';
import cors from 'cors';
import { config } from './config.js';
import { prisma } from './db.js';
import { reviews } from './routes/reviews.js';
import { projects, findings, system } from './routes/misc.js';
import { resumeJobs } from './services/jobRunner.js';

const app = express();
app.use(cors({ origin: config.corsOrigin }));
app.use(express.json({ limit: '2mb' }));

app.use('/api', system);
app.use('/api/projects', projects);
app.use('/api/reviews', reviews);
app.use('/api/findings', findings);

app.use((_req, res) => res.status(404).json({ error: 'Not found' }));
// eslint-disable-next-line no-unused-vars
app.use((err, _req, res, _next) => {
  if (err.code === 'P2025') return res.status(404).json({ error: 'Not found' });
  if (err.code === 'LIMIT_FILE_SIZE') return res.status(413).json({ error: `File larger than ${config.maxUploadMb} MB` });
  console.error(err);
  res.status(err.status || 500).json({ error: err.message || 'Server error' });
});

app.listen(config.port, async () => {
  console.log(`API listening on :${config.port}`);
  try { await resumeJobs(); } catch (e) { console.error('resumeJobs failed', e.message); }
});

process.on('SIGTERM', async () => { await prisma.$disconnect(); process.exit(0); });
