import { config } from '../config.js';

async function call(method, url, body) {
  const res = await fetch(`${config.aiServiceUrl}${url}`, {
    method,
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
    signal: AbortSignal.timeout(30000),
  });
  const text = await res.text();
  let data;
  try { data = text ? JSON.parse(text) : null; } catch { data = { detail: text }; }
  if (!res.ok) {
    const err = new Error(data?.detail || `AI service ${res.status}`);
    err.status = res.status;
    throw err;
  }
  return data;
}

export const ai = {
  health: () => call('GET', '/health'),
  equipment: () => call('GET', '/equipment'),
  startJob: (payload) => call('POST', '/jobs', payload),
  getJob: (jobId) => call('GET', `/jobs/${jobId}`),
};
