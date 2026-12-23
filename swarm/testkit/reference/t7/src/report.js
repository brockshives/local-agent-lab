// Weekly time report for the service desk.

const isCounted = (row) => typeof row.minutes === 'number' && row.minutes > 0;

export function formatHours(minutes) {
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return `${h}:${String(m).padStart(2, '0')}`;
}

export function groupTotals(rows, key) {
  const groups = {};
  for (const row of rows) {
    if (!isCounted(row)) continue;
    const name = row[key];
    if (!groups[name]) groups[name] = { minutes: 0, billableMinutes: 0 };
    groups[name].minutes += row.minutes;
    if (row.billable) groups[name].billableMinutes += row.minutes;
  }
  return Object.keys(groups)
    .sort()
    .map((name) => ({ name, ...groups[name] }));
}

function totalsLine(label, labelWidth, minutes, billableMinutes) {
  return `${label.padEnd(labelWidth)}${formatHours(minutes).padStart(6)}  (billable ${formatHours(billableMinutes)})`;
}

export function buildReport(rows) {
  const lines = ['TIME REPORT', '==========='];

  for (const [title, key] of [['By technician', 'tech'], ['By client', 'client']]) {
    lines.push(title);
    for (const g of groupTotals(rows, key)) {
      lines.push(totalsLine(`  ${g.name}`, 18, g.minutes, g.billableMinutes));
    }
  }

  let total = 0;
  let totalBillable = 0;
  for (const row of rows) {
    if (!isCounted(row)) continue;
    total += row.minutes;
    if (row.billable) totalBillable += row.minutes;
  }
  lines.push(totalsLine('Total', 18, total, totalBillable));
  lines.push(`Billable ratio: ${total > 0 ? Math.round((totalBillable / total) * 100) : 0}%`);

  return lines.join('\n');
}
