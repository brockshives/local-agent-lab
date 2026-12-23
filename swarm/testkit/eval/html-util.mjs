// Small helpers for static HTML checks (no dependencies).
export function tags(html, name) {
  const out = [];
  const re = new RegExp(`<${name}\\b([^>]*)>`, 'gi');
  let m;
  while ((m = re.exec(html))) {
    const attrs = {};
    const are = /([\w:-]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+)))?/g;
    let a;
    while ((a = are.exec(m[1]))) attrs[a[1].toLowerCase()] = a[2] ?? a[3] ?? a[4] ?? '';
    out.push(attrs);
  }
  return out;
}

// Text between the opening tag that has id="<id>" and its matching close tag (simple, same-name nesting aware).
export function blockById(html, name, id) {
  const open = new RegExp(`<${name}\\b[^>]*\\bid\\s*=\\s*["']?${id}["']?[^>]*>`, 'i').exec(html);
  if (!open) return null;
  const start = open.index + open[0].length;
  const re = new RegExp(`<(/?)${name}\\b[^>]*>`, 'gi');
  re.lastIndex = start;
  let depth = 1;
  let m;
  while ((m = re.exec(html))) {
    depth += m[1] ? -1 : 1;
    if (depth === 0) return html.slice(start, m.index);
  }
  return html.slice(start);
}

export const hasId = (html, id) => new RegExp(`\\bid\\s*=\\s*["']?${id}["']?(?=[\\s>/])`, 'i').test(html);
