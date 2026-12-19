export const CODES = {
  A: { label: 'Code A – Approved', cls: 'bg-emerald-100 text-emerald-800 border-emerald-300' },
  B: { label: 'Code B – Approved with comments', cls: 'bg-lime-100 text-lime-800 border-lime-300' },
  C: { label: 'Code C – Not approved', cls: 'bg-red-100 text-red-800 border-red-300' },
  D: { label: 'Code D – For information', cls: 'bg-slate-100 text-slate-700 border-slate-300' },
  E: { label: 'Code E – Returned without review', cls: 'bg-amber-100 text-amber-800 border-amber-300' },
};

export const CATEGORIES = {
  CONSISTENCY: 'Inconsistency',
  UNIT: 'Unit error',
  NOT_STATED: 'Value not stated',
  DESIGN_BASIS: 'Design basis',
  MISSING_DOCUMENT: 'Missing document',
  ENGINEERING: 'Engineering',
  MANUAL: 'Reviewer',
};

export const PAGE_TYPES = {
  REVIEW_STAMP: 'Cover / stamp', TRANSMITTAL: 'Transmittal', DRAWING_LIST: 'Drawing list', GTP: 'GTP',
  GA_DRAWING: 'GA drawing', SCHEMATIC: 'Schematic', BOM: 'BOM', RATING_PLATE: 'Rating plate',
  SUPPORT_STRUCTURE: 'Support structure', TERMINAL_CONNECTOR: 'Terminal connector', QAP: 'QAP',
  TEST_REPORT: 'Test report', CALCULATION: 'Calculation', CATALOGUE: 'Catalogue', OTHER: 'Other',
};

export const STATUS = {
  QUEUED: { label: 'Queued', cls: 'bg-slate-100 text-slate-700' },
  PROCESSING: { label: 'Reviewing…', cls: 'bg-blue-100 text-blue-800' },
  DONE: { label: 'Ready', cls: 'bg-emerald-100 text-emerald-800' },
  FAILED: { label: 'Failed', cls: 'bg-red-100 text-red-800' },
};
