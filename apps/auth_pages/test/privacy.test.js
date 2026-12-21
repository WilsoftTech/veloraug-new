// The public privacy policy page, /privacy, built from
// docs/legal/privacy-policy.md by src/privacy.js.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

import { inline, markdownToHtml, privacyPage, unfinished } from '../src/privacy.js';

const policy = readFileSync(new URL('../../../docs/legal/privacy-policy.md', import.meta.url), 'utf8');
const css = readFileSync(new URL('../src/privacy.css', import.meta.url), 'utf8');

test('the published policy is finished', () => {
  assert.deepEqual(unfinished(policy), []);
});

test('a placeholder or a draft notice stops it', () => {
  assert.match(unfinished('Run by [legal name].')[0], /\[legal name\]/);
  assert.match(unfinished('**Draft for review.**')[0], /draft/);
});

test('the page has every section, the contact details and the AI search wording', () => {
  const page = privacyPage(policy);
  assert.match(page, /<title>VeloraUG Privacy Policy<\/title>/);
  for (let n = 1; n <= 10; n += 1) assert.match(page, new RegExp(`<h2>${n}\\. `));
  assert.match(page, /<a href="mailto:info@wilsoftlabs\.com">info@wilsoftlabs\.com<\/a>/);
  assert.match(page, /0782 622 950/);
  assert.match(page, /<strong>OpenAI<\/strong>/);
  assert.match(page, /Last updated:<\/strong> 21 December 2026/);
});

test('the page runs no script and loads nothing from elsewhere', () => {
  const page = privacyPage(policy);
  assert.doesNotMatch(page, /<script|\sstyle=|\son\w+=/i);
  for (const [, url] of page.matchAll(/(?:href|src)="([^"]+)"/g)) {
    assert.match(url, /^(\/|mailto:)/, url);
  }
  assert.doesNotMatch(css, /url\(|@import/);
});

test('text is escaped, so the Markdown cannot add HTML', () => {
  assert.equal(inline('<b onclick="x">& **bold**'), '&lt;b onclick=&quot;x&quot;&gt;&amp; <strong>bold</strong>');
});

test('headings, nested lists, tables and rules convert', () => {
  const html = markdownToHtml(
    ['## Title', '', '- one', '  - inner', '- two', '', '---', '', '| A | B |', '|---|---|', '| 1 | 2 |'].join('\n'),
  );
  assert.equal(
    html,
    [
      '<h2>Title</h2>',
      '<ul><li>one<ul><li>inner</li></ul></li><li>two</li></ul>',
      '<hr>',
      '<div class="table"><table>\n<thead><tr><th scope="col">A</th><th scope="col">B</th></tr></thead>\n<tbody>\n<tr><td>1</td><td>2</td></tr>\n</tbody>\n</table></div>',
    ].join('\n'),
  );
});
