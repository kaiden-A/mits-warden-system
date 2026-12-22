/**
 * Render one official A4 PDF per report from the archive bundle.
 *
 * Reuses the same renderer as the app (client/app/lib/dailyReportPdf.ts), so
 * the archive matches what the school would print from the UI. The only
 * additions are the injected logo and a small archive/status footer.
 *
 * Usage (from client/):
 *   npx --yes tsx@4 scripts/render_report_pdfs.ts
 *   npx --yes tsx@4 scripts/render_report_pdfs.ts --limit 1 --out ../report-2026
 */

import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { buildDailyReportPdf, type ReportDetail } from '@/app/lib/dailyReportPdf';

const PAGE_W = 210;
const PAGE_H = 297;
const M = 12;

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(__dirname, '..', '..');

function arg(name: string): string | undefined {
  const index = process.argv.indexOf(name);
  return index >= 0 ? process.argv[index + 1] : undefined;
}

function sha256(buffer: Buffer): string {
  return createHash('sha256').update(buffer).digest('hex');
}

function pdfFilename(report: { id: string; date: string; hostel: string }): string {
  const hostel = report.hostel.replace(/ /g, '-');
  return `${report.date}_${hostel}_${report.id.slice(0, 8)}.pdf`;
}

async function main(): Promise<void> {
  const outDir = path.resolve(arg('--out') ?? path.join(repoRoot, 'report-2026'));
  const limit = arg('--limit') ? Number(arg('--limit')) : undefined;

  const bundlePath = path.join(outDir, 'data', 'reports.json');
  if (!existsSync(bundlePath)) {
    throw new Error(`Missing bundle: ${bundlePath}. Run server/scripts/export_archive.py first.`);
  }

  const bundle = JSON.parse(readFileSync(bundlePath, 'utf8')) as {
    exported_at: string;
    count: number;
    reports: ReportDetail[];
  };

  const smallLogo = path.join(outDir, 'data', 'logo_mits_small.png');
  const fullLogo = path.join(__dirname, '..', 'public', 'logo_mits.png');
  const logoPath = arg('--logo') ?? (existsSync(smallLogo) ? smallLogo : fullLogo);
  const logoDataUrl = existsSync(logoPath)
    ? `data:image/png;base64,${readFileSync(logoPath).toString('base64')}`
    : null;
  if (!logoDataUrl) {
    console.warn('warning: logo not found; PDFs will have no logo');
  } else if (logoPath === fullLogo) {
    console.warn(
      'warning: using the full-size logo; each PDF will be several MB. ' +
        'Run server/scripts/make_archive_logo.py first.'
    );
  }

  const pdfDir = path.join(outDir, 'pdf');
  mkdirSync(pdfDir, { recursive: true });

  const reports = limit ? bundle.reports.slice(0, limit) : bundle.reports;
  const index: Array<Record<string, unknown>> = [];
  const started = Date.now();

  for (const [i, report] of reports.entries()) {
    const doc = await buildDailyReportPdf({
      date: report.date,
      reports: [report],
      logoDataUrl,
    });

    const pages = doc.getNumberOfPages();
    for (let page = 1; page <= pages; page += 1) {
      doc.setPage(page);
      doc.setFont('helvetica', 'normal');
      doc.setFontSize(5.8);
      doc.setTextColor(120, 120, 120);
      doc.text(
        `ARKIB 2026  |  ID: ${report.id}  |  STATUS: ${report.status.toUpperCase()}`,
        PAGE_W - M,
        PAGE_H - 5,
        { align: 'right' }
      );
    }

    const buffer = Buffer.from(doc.output('arraybuffer'));
    const filename = pdfFilename(report);
    const filePath = path.join(pdfDir, filename);
    writeFileSync(filePath, buffer);

    index.push({
      report_id: report.id,
      date: report.date,
      hostel: report.hostel,
      status: report.status,
      file: `pdf/${filename}`,
      pages,
      bytes: buffer.byteLength,
      sha256: sha256(buffer),
    });

    if ((i + 1) % 10 === 0 || i + 1 === reports.length) {
      console.log(`  rendered ${i + 1}/${reports.length}`);
    }
  }

  const indexPath = path.join(outDir, 'data', 'pdf_index.json');
  writeFileSync(
    indexPath,
    JSON.stringify(
      {
        generated_at: new Date().toISOString(),
        count: index.length,
        partial: Boolean(limit),
        duration_ms: Date.now() - started,
        pdfs: index,
      },
      null,
      2
    ) + '\n',
    'utf8'
  );

  const pdfFiles = readdirSync(pdfDir).filter(name => name.endsWith('.pdf'));
  console.log();
  console.log(`PDFs written: ${index.length}`);
  console.log(`Folder:       ${pdfDir}`);
  console.log(`Files in dir: ${pdfFiles.length}`);
  console.log(`Index:        ${indexPath}`);
  if (limit) {
    console.warn('warning: --limit was used; pdf_index.json is marked partial');
  }
}

main().catch(error => {
  console.error(error instanceof Error ? error.message : error);
  process.exit(1);
});
