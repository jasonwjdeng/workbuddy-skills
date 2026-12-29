'use strict';

/**
 * frontmatter.js — minimal YAML-frontmatter reader for SKILL.md.
 *
 * Only needs `name` and `description`. Deliberately forgiving: the skills in
 * this catalog were hand-written across several tools, so the parser must
 * survive:
 *   - a colon inside a double-quoted value (`description: "foo: bar"`)
 *   - single-quoted YAML strings ('' is an escaped ')
 *   - block scalars (`description: >` / `|` with indented continuation lines)
 *   - plain multi-line values (indented continuation)
 *   - CRLF line endings
 *
 * Anything it cannot parse is reported as null rather than guessed at.
 */

function unquote(v) {
  const t = v.trim();
  if (t.length >= 2 && t.startsWith('"') && t.endsWith('"')) {
    return t
      .slice(1, -1)
      .replace(/\\(["\\/])/g, '$1')
      .replace(/\\n/g, '\n')
      .replace(/\\t/g, '\t');
  }
  if (t.length >= 2 && t.startsWith("'") && t.endsWith("'")) {
    return t.slice(1, -1).replace(/''/g, "'");
  }
  return t;
}

function parseFrontmatter(content) {
  const match = String(content).match(/^---[ \t]*\r?\n([\s\S]*?)\r?\n---[ \t]*(?:\r?\n|$)/);
  if (!match) return null;
  const lines = match[1].split(/\r?\n/);
  const result = {};
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (/^\s*#/.test(line) || !line.trim()) { i++; continue; }
    const m = line.match(/^([A-Za-z0-9_-]+)\s*:\s*(.*)$/);
    if (!m) { i++; continue; }
    const key = m[1];
    const rest = m[2];
    const blockScalar = rest.match(/^([>|])[+-]?(\s*#.*)?$/);
    if (blockScalar) {
      // Collect indented continuation lines, folding according to the scalar.
      const collected = [];
      i++;
      while (i < lines.length && (/^[ \t]/.test(lines[i]) || !lines[i].trim())) {
        collected.push(lines[i].trim());
        i++;
      }
      while (collected.length && !collected[collected.length - 1]) collected.pop();
      result[key] = blockScalar[1] === '>' ? collected.join(' ').trim() : collected.join('\n').trim();
      continue;
    }
    let value = rest;
    // Plain multi-line scalar: continuation lines are indented.
    i++;
    if (!/^["']/.test(rest.trim())) {
      while (i < lines.length && /^[ \t]+\S/.test(lines[i])) {
        value += ' ' + lines[i].trim();
        i++;
      }
    }
    result[key] = unquote(value);
  }
  return result;
}

module.exports = { parseFrontmatter };
