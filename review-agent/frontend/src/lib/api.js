async function request(method, url, body, isForm = false) {
  const res = await fetch(`/api${url}`, {
    method,
    headers: body && !isForm ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? (isForm ? body : JSON.stringify(body)) : undefined,
  });
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
  return data;
}

export const api = {
  health: () => request('GET', '/health'),
  equipment: () => request('GET', '/equipment'),
  projects: () => request('GET', '/projects'),
  reviews: () => request('GET', '/reviews'),
  review: (id) => request('GET', `/reviews/${id}`),
  reviewStatus: (id) => request('GET', `/reviews/${id}/status`),
  createReview: (form) => request('POST', '/reviews', form, true),
  updateReview: (id, data) => request('PATCH', `/reviews/${id}`, data),
  rerun: (id) => request('POST', `/reviews/${id}/rerun`),
  deleteReview: (id) => request('DELETE', `/reviews/${id}`),
  addFinding: (id, data) => request('POST', `/reviews/${id}/findings`, data),
  updateFinding: (id, data) => request('PATCH', `/findings/${id}`, data),
  deleteFinding: (id) => request('DELETE', `/findings/${id}`),
  pageImage: (id, n) => `/api/reviews/${id}/pages/${n}/image`,
  exportUrl: (id) => `/api/reviews/${id}/export.xlsx`,
  pdfUrl: (id) => `/api/reviews/${id}/vendor.pdf`,
};
