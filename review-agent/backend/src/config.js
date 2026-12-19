import path from 'node:path';

export const config = {
  port: Number(process.env.PORT || 4000),
  dataDir: path.resolve(process.env.DATA_DIR || '/data'),
  aiServiceUrl: (process.env.AI_SERVICE_URL || 'http://ai-service:8000').replace(/\/$/, ''),
  pollMs: Number(process.env.AI_POLL_MS || 3000),
  maxUploadMb: Number(process.env.MAX_UPLOAD_MB || 200),
  corsOrigin: process.env.CORS_ORIGIN || '*',
};
