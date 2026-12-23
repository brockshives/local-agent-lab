// Weekly time report for the service desk. Grew over time; nobody wants to touch it.

export function buildReport(rows) {
  var lines = [];
  lines.push('TIME REPORT');
  lines.push('===========');

  // ---- technicians ----
  var techs = {};
  for (var i = 0; i < rows.length; i++) {
    var r = rows[i];
    if (typeof r.minutes !== 'number' || !(r.minutes > 0)) continue;
    if (!techs[r.tech]) techs[r.tech] = { minutes: 0, billable: 0 };
    techs[r.tech].minutes += r.minutes;
    if (r.billable) techs[r.tech].billable += r.minutes;
  }
  lines.push('By technician');
  var techNames = Object.keys(techs).sort();
  for (var j = 0; j < techNames.length; j++) {
    var t = techs[techNames[j]];
    var th = Math.floor(t.minutes / 60);
    var tm = t.minutes % 60;
    var tbh = Math.floor(t.billable / 60);
    var tbm = t.billable % 60;
    lines.push(
      '  ' + techNames[j].padEnd(16) +
      (th + ':' + (tm < 10 ? '0' + tm : tm)).padStart(6) +
      '  (billable ' + tbh + ':' + (tbm < 10 ? '0' + tbm : tbm) + ')'
    );
  }

  // ---- clients ----
  var clients = {};
  for (var k = 0; k < rows.length; k++) {
    var r2 = rows[k];
    if (typeof r2.minutes !== 'number' || !(r2.minutes > 0)) continue;
    if (!clients[r2.client]) clients[r2.client] = { minutes: 0, billable: 0 };
    clients[r2.client].minutes += r2.minutes;
    if (r2.billable) clients[r2.client].billable += r2.minutes;
  }
  lines.push('By client');
  var clientNames = Object.keys(clients).sort();
  for (var n = 0; n < clientNames.length; n++) {
    var c = clients[clientNames[n]];
    var ch = Math.floor(c.minutes / 60);
    var cm = c.minutes % 60;
    var cbh = Math.floor(c.billable / 60);
    var cbm = c.billable % 60;
    lines.push(
      '  ' + clientNames[n].padEnd(16) +
      (ch + ':' + (cm < 10 ? '0' + cm : cm)).padStart(6) +
      '  (billable ' + cbh + ':' + (cbm < 10 ? '0' + cbm : cbm) + ')'
    );
  }

  // ---- totals ----
  var total = 0;
  var totalBillable = 0;
  for (var q = 0; q < rows.length; q++) {
    var r3 = rows[q];
    if (typeof r3.minutes !== 'number' || !(r3.minutes > 0)) continue;
    total += r3.minutes;
    if (r3.billable) totalBillable += r3.minutes;
  }
  var toth = Math.floor(total / 60);
  var totm = total % 60;
  var totbh = Math.floor(totalBillable / 60);
  var totbm = totalBillable % 60;
  lines.push(
    'Total'.padEnd(18) +
    (toth + ':' + (totm < 10 ? '0' + totm : totm)).padStart(6) +
    '  (billable ' + totbh + ':' + (totbm < 10 ? '0' + totbm : totbm) + ')'
  );
  lines.push('Billable ratio: ' + (total > 0 ? Math.round((totalBillable / total) * 100) : 0) + '%');

  return lines.join('\n');
}
