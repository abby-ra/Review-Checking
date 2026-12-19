// Builds the Comment Resolution Sheet (CRS) workbook for a review.
import ExcelJS from 'exceljs';

const CODE_TEXT = {
  A: 'CODE A – APPROVED',
  B: 'CODE B – APPROVED WITH COMMENTS',
  C: 'CODE C – NOT APPROVED',
  D: 'CODE D – FOR INFORMATION / RECORD',
  E: 'CODE E – RETURNED WITHOUT REVIEW',
};
const CATEGORY_TEXT = {
  CONSISTENCY: 'Inconsistency within submission',
  UNIT: 'Unit / value error',
  NOT_STATED: 'Value not stated',
  DESIGN_BASIS: 'Deviation from design basis',
  MISSING_DOCUMENT: 'Document not submitted',
  ENGINEERING: 'Engineering observation',
  MANUAL: 'Reviewer comment',
};

const thin = { style: 'thin', color: { argb: 'FF9CA3AF' } };
const border = { top: thin, left: thin, bottom: thin, right: thin };
const headFill = { type: 'pattern', pattern: 'solid', fgColor: { argb: 'FF1E3A8A' } };

function header(ws, row, values) {
  const r = ws.getRow(row);
  r.values = values;
  r.eachCell((c) => {
    c.font = { bold: true, color: { argb: 'FFFFFFFF' } };
    c.fill = headFill;
    c.border = border;
    c.alignment = { vertical: 'middle', wrapText: true };
  });
  r.height = 30;
}

export async function buildCrsWorkbook(review) {
  const wb = new ExcelJS.Workbook();
  wb.creator = 'Review Agent';
  wb.created = new Date();

  // ---------------------------------------------------------------- CRS
  const ws = wb.addWorksheet('CRS', { views: [{ state: 'frozen', ySplit: 10 }] });
  ws.columns = [
    { width: 7 }, { width: 14 }, { width: 22 }, { width: 14 }, { width: 70 }, { width: 55 }, { width: 35 }, { width: 14 },
  ];
  ws.mergeCells('A1:H1');
  ws.getCell('A1').value = 'COMMENT RESOLUTION SHEET (CRS)';
  ws.getCell('A1').font = { bold: true, size: 14 };
  const code = review.finalCode || review.suggestedCode;
  const meta = [
    ['Project', review.project?.name],
    ['Client', review.project?.client],
    ['Equipment', review.context || review.equipmentType],
    ['Document no.', review.docNumber || review.vendorDoc?.originalName],
    ['Review date', (review.completedAt || new Date()).toISOString().slice(0, 10)],
    ['Review status', code ? `${CODE_TEXT[code] || code}${review.finalCode ? '' : ' (AI suggestion – confirm)'}` : '—'],
    ['Summary', review.summary],
  ];
  meta.forEach(([k, v], i) => {
    const r = ws.getRow(2 + i);
    r.getCell(1).value = k;
    r.getCell(1).font = { bold: true };
    ws.mergeCells(2 + i, 1, 2 + i, 2);
    ws.mergeCells(2 + i, 3, 2 + i, 8);
    r.getCell(3).value = v || '';
    r.getCell(3).alignment = { wrapText: true, vertical: 'top' };
  });
  ws.getRow(8).height = 45;

  header(ws, 10, ['Sl. No.', 'Page / Ref.', 'Category', 'Classification', "Owner's Engineer comment",
    'Required action', 'Vendor reply', 'Status']);
  const rows = review.findings.filter((f) => f.status !== 'REJECTED').sort((a, b) => a.slNo - b.slNo);
  rows.forEach((f, i) => {
    const r = ws.getRow(11 + i);
    const ref = [f.pages?.length ? `p. ${f.pages.join(', ')}` : '', ...(f.references || [])].filter(Boolean).join('\n');
    r.values = [
      i + 1, ref, CATEGORY_TEXT[f.category] || f.category,
      `[IN] [${f.severity === 'MANDATORY' ? 'Mandatory' : 'Advisory'}]`,
      `${f.title}\n${f.comment}`, f.required, '', 'Open',
    ];
    r.eachCell({ includeEmpty: true }, (c) => {
      c.border = border;
      c.alignment = { wrapText: true, vertical: 'top' };
    });
    if (f.severity === 'MANDATORY') r.getCell(4).font = { bold: true, color: { argb: 'FFB91C1C' } };
  });

  // ---------------------------------------------------------------- Extracted values
  const wf = wb.addWorksheet('Extracted values', { views: [{ state: 'frozen', ySplit: 1 }] });
  wf.columns = [{ width: 30 }, { width: 38 }, { width: 22 }, { width: 28 }, { width: 24 }, { width: 8 }, { width: 18 },
    { width: 40 }, { width: 30 }];
  header(wf, 1, ['Parameter', 'Label in document', 'Value', 'As written', 'Condition', 'Page', 'Page type', 'Quote',
    'Note']);
  [...review.facts].sort((a, b) => a.parameter.localeCompare(b.parameter) || a.pageNo - b.pageNo).forEach((f, i) => {
    const r = wf.getRow(2 + i);
    r.values = [f.parameter, f.label, f.display, f.rawValue, f.condition || '', f.pageNo, f.pageType, f.quote || '',
      f.unitProblem || (f.placeholder ? 'Value deferred' : '')];
    r.eachCell({ includeEmpty: true }, (c) => { c.border = border; c.alignment = { wrapText: true, vertical: 'top' }; });
  });
  wf.autoFilter = { from: 'A1', to: 'I1' };

  // ---------------------------------------------------------------- Pages
  const wp = wb.addWorksheet('Pages');
  wp.columns = [{ width: 8 }, { width: 20 }, { width: 50 }, { width: 22 }, { width: 8 }];
  header(wp, 1, ['Page', 'Type', 'Title', 'Drawing no.', 'Rev']);
  [...review.pages].sort((a, b) => a.pageNo - b.pageNo).forEach((p, i) => {
    const r = wp.getRow(2 + i);
    r.values = [p.pageNo, p.pageType, p.title || '', p.drawingNumber || '', p.revision || ''];
    r.eachCell({ includeEmpty: true }, (c) => { c.border = border; });
  });

  return wb;
}
