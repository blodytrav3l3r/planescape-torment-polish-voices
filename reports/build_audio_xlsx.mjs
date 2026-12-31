import fs from 'node:fs/promises';
import { pathToFileURL } from 'node:url';
const moduleUrl = pathToFileURL('C:\\Program Files\\WindowsApps\\OpenAI.CodexPrimaryRuntime.v26-1221-1159-0_26.1221.1159.0_x64__3k8sg7r9htsxt\\dependencies\\node\\node_modules\\@oai\\artifact-tool\\dist\\artifact_tool.mjs');
const { SpreadsheetFile, Workbook, FileBlob } = await import(moduleUrl.href);
const workspace = 'I:/GitHub/Planescape Torment AI Voices';
const outputPath = `${workspace}/porownanie_audio_EN_EN2_PL.xlsx`;
const summaryPreviewPath = `${workspace}/reports/audio_comparison_summary_preview.png`;
const fullCsv = (await fs.readFile(`${workspace}/reports/porownanie_audio_compact.csv`, 'utf8')).replace(/^\uFEFF/, '');
const missingCsv = (await fs.readFile(`${workspace}/reports/brak_polskiego_audio_compact.csv`, 'utf8')).replace(/^\uFEFF/, '');
const workbook = Workbook.create({ defaultFont: 'Helvetica Neue' });
await workbook.fromCSV(fullCsv, { sheetName: 'Pełne porównanie' });
const fullSheet = workbook.worksheets.getItem('Pełne porównanie');
const rowCount = 61614;
function styleRecordSheet(sheet, tableName, count) {
  const end = count + 1;
  const header = sheet.getRange('A1:G1');
  header.format.fill = '#1F342C';
  header.format.font = { name: 'Helvetica Neue', size: 10, bold: true, color: '#FFFFFF' };
  header.format.horizontalAlignment = 'center';
  header.format.verticalAlignment = 'center';
  header.format.rowHeight = 28;
  [13,14,14,18,22,28,30].forEach((width,index) => sheet.getRangeByIndexes(0,index,end,1).format.columnWidth = width);
  sheet.freezePanes.freezeRows(1);
  const table = sheet.tables.add(`A1:G${end}`, true, tableName);
  table.showFilterButton = true;
}
styleRecordSheet(fullSheet, 'AudioComparisonTable', rowCount);
const parseCsv = (text) => {
  const rows=[]; let row=[], field='', quoted=false;
  for (let i=0;i<text.length;i++) {
    const ch=text[i];
    if (quoted) {
      if (ch==='"' && text[i+1]==='"') { field+='"'; i++; }
      else if (ch==='"') quoted=false;
      else field+=ch;
    } else if (ch==='"') quoted=true;
    else if (ch===',') { row.push(field); field=''; }
    else if (ch==='\n') { row.push(field.replace(/\r$/, '')); rows.push(row); row=[]; field=''; }
    else field+=ch;
  }
  if (field.length || row.length) { row.push(field.replace(/\r$/, '')); rows.push(row); }
  return rows;
};
const missingRows = parseCsv(missingCsv);
const missingSheet = workbook.worksheets.add('Brak polskiego');
missingSheet.getRange(`A1:G${missingRows.length}`).values = missingRows;
styleRecordSheet(missingSheet, 'MissingPolishAudioTable', missingRows.length-1);
const summary = workbook.worksheets.add('Podsumowanie');
summary.showGridLines = false;
summary.getRange('A1:C1').values = [['Porównanie audio EN, EN2 i PL', '', '']];
summary.getRange('A1:C1').format.font = { name: 'Helvetica Neue', size: 18, bold: true, color: '#1F342C' };
summary.getRange('A2:C2').values = [['Porównanie plików audio przypisanych do STRREF-ów', '', '']];
summary.getRange('A2:C2').format.font = { name: 'Helvetica Neue', size: 10, italic: true, color: '#53645B' };
summary.getRange('A4:C12').values = [
 ['Wynik','STRREF-y','Znaczenie'],
 ['Audio EN',14303,'STRREF-y z fizycznym plikiem audio z moda EN'],
 ['Audio EN2',18093,'STRREF-y z fizycznym plikiem audio z moda EN2'],
 ['Audio EN i EN2',14196,'STRREF-y mające angielskie audio w obu modach'],
 ['Audio EN lub EN2',18200,'Unikalne STRREF-y z angielskim audio w co najmniej jednym modzie'],
 ['Angielskie i polskie audio',15785,'STRREF-y z audio EN lub EN2 oraz z polskim audio'],
 ['Brak polskiego audio',2415,'STRREF-y z audio EN lub EN2, bez polskiego audio'],
 ['Polskie audio bez EN i EN2',43414,'STRREF-y z polskim audio, bez angielskiego audio'],
 ['Łącznie w porównaniu',61614,'Unia STRREF-ów z angielskim lub polskim audio']
];
summary.getRange('A4:C4').format.fill = '#1F342C';
summary.getRange('A4:C4').format.font = { name: 'Helvetica Neue', size: 10, bold: true, color: '#FFFFFF' };
summary.getRange('A4:C4').format.horizontalAlignment = 'center';
summary.getRange('A5:C12').format.font = { name: 'Helvetica Neue', size: 10, color: '#1D2924' };
summary.getRange('B5:B12').format.numberFormat = '#,##0';
summary.getRange('A10:C10').format.fill = '#FCE8E6';
summary.getRange('A11:C11').format.fill = '#F4E7C8';
summary.getRange('A12:C12').format.fill = '#E6F2E9';
summary.getRange('A14:B17').values = [
 ['Zakres audio','Definicja'],
 ['EN / EN2','Fizyczny plik angielskiego audio przypisany do STRREF-u w katalogu modów.'],
 ['Polskie audio','Fizyczny plik polskiego audio projektu, Sigil lub Bezimiennego.'],
 ['Zatwierdzenie','Status zatwierdzenia polskiego audio jest w pełnym porównaniu.']
];
summary.getRange('A14:B14').format.fill = '#1F342C';
summary.getRange('A14:B14').format.font = { name: 'Helvetica Neue', size: 10, bold: true, color: '#FFFFFF' };
summary.getRange('A15:B17').format.font = { name: 'Helvetica Neue', size: 10, color: '#1D2924' };
summary.getRange('A1:C17').format.verticalAlignment = 'center';
summary.getRange('A1:A17').format.columnWidth = 34;
summary.getRange('B1:B17').format.columnWidth = 16;
summary.getRange('C1:C17').format.columnWidth = 82;
summary.getRange('B15:B17').format.wrapText = true;
summary.getRange('A15:B17').format.rowHeight = 30;
workbook.recalculate();
const preview = await workbook.render({ sheetName: 'Podsumowanie', range: 'A1:C17', scale: 1, format: 'png' });
await fs.writeFile(summaryPreviewPath, new Uint8Array(await preview.arrayBuffer()));
const xlsx = await SpreadsheetFile.exportXlsx(workbook);
await xlsx.save(outputPath);
const reopened = await SpreadsheetFile.importXlsx(await FileBlob.load(outputPath));
const inspection = await reopened.inspect({ kind: 'workbook,sheet,table', maxChars: 4000, tableMaxRows: 2, tableMaxCols: 6 });
console.log(JSON.stringify({ outputPath, fullRows: rowCount, missingRows: missingRows.length-1, sheets: reopened.worksheets.items.map(sheet => sheet.name), inspect: inspection.ndjson }));
