// Builds the public privacy policy page, /privacy, from
// docs/legal/privacy-policy.md, so the policy has one source. It is a static
// page with no script, styled by /privacy.css, which the Content-Security-Policy
// in public/_headers allows.
//
// The converter knows only what the policy uses: headings, paragraphs, bold,
// lists (nested by two spaces), tables and rules. Every piece of text is
// escaped, so the Markdown can't add HTML of its own.

const EMAIL = /[\w.+-]+@[\w-]+(?:\.[\w-]+)+/g;

function escape(text) {
  return text
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;');
}

// Escaped text, **bold**, and email addresses as links.
export function inline(text) {
  return escape(text)
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(EMAIL, (address) => `<a href="mailto:${address}">${address}</a>`);
}

function cells(line) {
  return line
    .trim()
    .replace(/^\||\|$/g, '')
    .split('|')
    .map((cell) => cell.trim());
}

function table(rows) {
  const [head, , ...body] = rows.map(cells);
  const th = head.map((cell) => `<th scope="col">${inline(cell)}</th>`).join('');
  const trs = body
    .map((row) => `<tr>${row.map((cell) => `<td>${inline(cell)}</td>`).join('')}</tr>`)
    .join('\n');
  return `<div class="table"><table>\n<thead><tr>${th}</tr></thead>\n<tbody>\n${trs}\n</tbody>\n</table></div>`;
}

// Items indented by two spaces belong to the item above.
function list(lines) {
  const out = [];
  let depth = -1;
  for (const line of lines) {
    const level = (line.length - line.trimStart().length) / 2;
    const text = line.trim().slice(2);
    if (level > depth) {
      out.push('<ul>');
    } else {
      out.push('</li>');
      for (let d = depth; d > level; d -= 1) out.push('</ul></li>');
    }
    depth = level;
    out.push(`<li>${inline(text)}`);
  }
  out.push('</li>');
  for (let d = depth; d > 0; d -= 1) out.push('</ul></li>');
  out.push('</ul>');
  return out.join('');
}

export function markdownToHtml(markdown) {
  const lines = markdown.replaceAll('\r\n', '\n').split('\n');
  const blocks = [];
  let i = 0;
  const take = (test) => {
    const taken = [];
    while (i < lines.length && test(lines[i])) taken.push(lines[i++]);
    return taken;
  };
  while (i < lines.length) {
    const line = lines[i];
    const heading = line.match(/^(#{1,3}) (.+)$/);
    if (!line.trim()) {
      i += 1;
    } else if (heading) {
      const level = heading[1].length;
      blocks.push(`<h${level}>${inline(heading[2])}</h${level}>`);
      i += 1;
    } else if (/^-{3,}$/.test(line.trim())) {
      blocks.push('<hr>');
      i += 1;
    } else if (line.startsWith('|')) {
      blocks.push(table(take((l) => l.startsWith('|'))));
    } else if (/^\s*- /.test(line)) {
      blocks.push(list(take((l) => /^\s*- /.test(l))));
    } else {
      const text = take((l) => l.trim() && !/^(#|\||-{3,}|\s*- )/.test(l));
      blocks.push(`<p>${text.map(inline).join('<br>\n')}</p>`);
    }
  }
  return blocks.join('\n');
}

// A published policy must be complete: no [placeholder] and no draft notice.
export function unfinished(markdown) {
  const problems = [];
  const placeholder = markdown.match(/\[[^\]]+\]/);
  if (placeholder) problems.push(`it still has the placeholder ${placeholder[0]}`);
  if (/\bdraft\b/i.test(markdown)) problems.push('it still says it is a draft');
  return problems;
}

export function privacyPage(markdown) {
  const title = markdown.match(/^# (.+)$/m)?.[1] ?? 'Privacy Policy';
  return `<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <meta name="theme-color" content="#0e1014" />
    <title>${escape(title)}</title>
    <link rel="icon" type="image/png" href="/brand/favicon.png" />
    <link rel="stylesheet" href="/privacy.css" />
  </head>
  <body>
    <header class="brand">
      <img src="/brand/velora-mark-48.png" srcset="/brand/velora-mark-48.png 1x, /brand/velora-mark-96.png 2x" width="32" height="32" alt="" />
      <span>Velora<span class="brand-suffix">UG</span></span>
    </header>
    <main>
${markdownToHtml(markdown)}
    </main>
  </body>
</html>
`;
}
