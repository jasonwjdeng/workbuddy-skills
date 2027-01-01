'use strict';

/**
 * evaluate.js — Tier-2 (deterministic) skill routing eval, pure logic.
 *
 * Adapted from addyosmani/agent-skills scripts/run-evals.js (MIT). The rules
 * are the upstream ones, trimmed to the trigger/routing tier this catalog
 * uses:
 *
 *   1. Coverage  — every target skill (default: names starting with `lean-`)
 *                  has a case file; every case maps to a real skill and its
 *                  skill_name matches the filename; minimum prompt counts.
 *   2. Positive  — each positive prompt ranks its skill inside top_k with a
 *                  non-zero score. Only #1 counts toward the rank-1 rate.
 *   3. Negative  — a negative prompt must not rank the skill #1. With an
 *                  `owner`, it becomes a pairwise routing test: the declared
 *                  owner must outrank the skill and match something.
 *   4. Collision — no two descriptions may be near-duplicates.
 *
 * No filesystem or process access here: run-evals.js does the I/O, tests
 * inject fixtures directly.
 */

const fs = require('fs');
const path = require('path');
const { parseFrontmatter } = require('./frontmatter');
const { buildCorpus, rankSkills, vec, cosine, promptLanguage, hasCjk, tokenize } = require('./tokenizer');

const MIN_POSITIVE = 3;
const MIN_NEGATIVE = 2;
const COLLISION_WARN = 0.5;
const COLLISION_ERROR = 0.75;
const MAX_DESCRIPTION = 1024;
const NAME_RE = /^[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*$/;
const SLASH_REFS = new Set(['tmp', 'path', 'zxx', 'ketchup', 'worktree', 'healthz']); // `/foo` mentions that are paths, HTTP endpoints, pstack-only or harness-level, not local skills

function loadSkills(skillsDir) {
  const skills = [];
  const problems = [];
  let entries;
  try {
    entries = fs.readdirSync(skillsDir, { withFileTypes: true });
  } catch (e) {
    return { skills, problems: [`cannot read skills dir ${skillsDir}: ${e.message}`] };
  }
  for (const entry of entries) {
    if (!entry.isDirectory()) continue;
    const dir = entry.name;
    const file = path.join(skillsDir, dir, 'SKILL.md');
    if (!fs.existsSync(file)) continue; // _shared, _evals, half-installed dirs
    const src = fs.readFileSync(file, 'utf8');
    const fm = parseFrontmatter(src);
    if (!fm || !fm.name || !fm.description) {
      problems.push(`${dir}: SKILL.md has no parsable name/description — skipped`);
      continue;
    }
    skills.push({
      name: String(fm.name).trim(),
      description: String(fm.description).trim(),
      dir,
      file,
      invocation: fm.invocation ? String(fm.invocation).trim() : null,
      disableModelInvocation: String(fm['disable-model-invocation'] || '').trim() === 'true',
      body: src,
    });
  }
  skills.sort((a, b) => a.name.localeCompare(b.name));
  return { skills, problems };
}

/**
 * A catalog only has "mirror twins" when both language variants of a target
 * skill exist side by side (e.g. `lean-debug-CN` + `lean-debug`). After the
 * bilingual merge this catalog has none, so the language filter must stay off:
 * otherwise a Chinese prompt drops every English-described `lean-*` from the
 * competition and the eval silently stops seeing its own targets.
 */
function hasMirrorTwins(skills, targetPrefix = 'lean-') {
  const counts = new Map();
  for (const s of skills) {
    if (!s.name.startsWith(targetPrefix)) continue;
    const base = s.name.replace(/-(CN|cn)$/, '');
    counts.set(base, (counts.get(base) || 0) + 1);
  }
  return [...counts.values()].some((n) => n > 1);
}

/**
 * Tier-1 catalog contract: frontmatter shape, invocation gating, and local
 * references. Pure apart from reading `skill.file` when present.
 */
function checkCatalog(skills) {
  const errors = [];
  const warnings = [];
  const names = new Set(skills.map((s) => s.name));

  for (const s of skills) {
    const label = s.dir || s.name;
    if (s.dir && s.name !== s.dir) {
      errors.push(`catalog: ${label}: frontmatter name "${s.name}" does not match the directory name`);
    }
    if (!NAME_RE.test(s.name)) {
      errors.push(`catalog: ${s.name}: name must be letters/digits separated by hyphens`);
    }
    const desc = s.description || '';
    if (!desc.trim()) {
      errors.push(`catalog: ${label}: description is empty`);
    } else if (desc.length > MAX_DESCRIPTION) {
      errors.push(`catalog: ${label}: description is ${desc.length} chars (max ${MAX_DESCRIPTION})`);
    }

    if (!s.invocation) {
      errors.push(`catalog: ${s.name}: missing invocation (declare "invocation: model" or "invocation: user")`);
    } else if (s.invocation !== 'user' && s.invocation !== 'model') {
      errors.push(`catalog: ${s.name}: invocation "${s.invocation}" must be "model" or "user"`);
    } else if (s.invocation === 'user' && !s.disableModelInvocation) {
      errors.push(`catalog: ${s.name}: invocation: user requires disable-model-invocation: true`);
    } else if (s.invocation === 'model' && s.disableModelInvocation) {
      errors.push(`catalog: ${s.name}: invocation: model conflicts with disable-model-invocation: true`);
    }

    if (!s.body) continue;
    // markdown links to sibling skill dirs: ../<skill>/...
    const dirPath = s.file ? path.dirname(s.file) : null;
    for (const m of s.body.matchAll(/\]\((\.\.\/[^)#\s]+)/g)) {
      const rel = m[1].replace(/\/$/, '');
      const target = rel.split('/')[1];
      if (!target || target === '..') continue;
      const ok = names.has(target) || (dirPath && fs.existsSync(path.resolve(dirPath, rel)));
      if (!ok) errors.push(`catalog: ${s.name}: link target ${rel} does not exist`);
    }
    // backticked slash commands: `/unslop`, `/bro`...
    for (const m of s.body.matchAll(/`\/([a-z][a-z0-9-]+)`/g)) {
      const cmd = m[1];
      if (names.has(cmd) || SLASH_REFS.has(cmd)) continue;
      warnings.push(`catalog: ${s.name}: mentions \`/${cmd}\`, which is not an installed skill`);
    }
  }
  return { errors, warnings };
}

function loadCases(casesDir) {
  if (!fs.existsSync(casesDir)) return [];
  return fs
    .readdirSync(casesDir)
    .filter((f) => f.endsWith('.json'))
    .sort()
    .map((f) => {
      const raw = fs.readFileSync(path.join(casesDir, f), 'utf8');
      try {
        return { file: f, data: JSON.parse(raw) };
      } catch (e) {
        return { file: f, parseError: e.message };
      }
    });
}

/**
 * A catalog may ship bilingual twins (e.g. `lean-debug-CN` zh and
 * `lean-debug` en) encoding the same workflow. In a pure lexical proxy a Chinese prompt
 * that contains one English loanword ("worktree", "review", "diff") rides
 * the shared ASCII tokens into the English twin and the ranking flips on
 * noise. So a scoring pass lets only the prompt's own language twin of the
 * target family compete; every other skill (both languages) always competes.
 */
function participantsFor(prompt, skills, targetPrefix) {
  const lang = promptLanguage(prompt);
  const set = new Set();
  for (const s of skills) {
    if (s.name.startsWith(targetPrefix)) {
      const skillLang = hasCjk(s.description) ? 'zh' : 'en';
      if (skillLang !== lang) continue;
    }
    set.add(s.name);
  }
  return set;
}

function evaluate({
  skills,
  cases,
  minRank1 = null,
  targetPrefix = 'lean-',
  mirrorTwins = true,
  collisionWarn = COLLISION_WARN,
  collisionError = COLLISION_ERROR,
  minPositive = MIN_POSITIVE,
  minNegative = MIN_NEGATIVE,
}) {
  const corpus = buildCorpus(skills);
  const skillNames = new Set(skills.map((s) => s.name));
  const errors = [];
  const warnings = [];
  const positives = [];
  const negatives = [];
  const collisions = [];

  let passed = 0;
  let rank1 = 0;

  const targets = skills.filter((s) => s.name.startsWith(targetPrefix));
  const caseFiles = new Set(cases.map((c) => c.file));
  const descTokens = new Map(skills.map((s) => [s.name, new Set(tokenize(s.description))]));
  const modelSkills = skills.filter((s) => s.invocation === 'model');
  const untested = modelSkills.filter((s) => !caseFiles.has(`${s.name}.json`)).map((s) => s.name);
  if (untested.length) {
    warnings.push(
      `${untested.length} model-invoked skill(s) have no eval case (add cases/${untested[0]}.json or similar): ${untested.join(', ')}`,
    );
  }

  // 1. Coverage
  for (const s of targets) {
    if (!caseFiles.has(`${s.name}.json`)) {
      errors.push(`${s.name}: no eval case file (cases/${s.name}.json)`);
    }
  }

  for (const c of cases) {
    if (c.parseError) {
      errors.push(`${c.file}: invalid JSON — ${c.parseError}`);
      continue;
    }
    const d = c.data || {};
    const expected = c.file.replace(/\.json$/, '');
    if (d.skill_name !== expected) {
      errors.push(`${c.file}: skill_name "${d.skill_name}" does not match filename`);
    }
    if (!skillNames.has(expected)) {
      errors.push(`${c.file}: no such skill directory`);
      continue;
    }

    const pos = Array.isArray(d.trigger && d.trigger.positive) ? d.trigger.positive : [];
    const neg = Array.isArray(d.trigger && d.trigger.negative) ? d.trigger.negative : [];
    if (pos.length < minPositive || neg.length < minNegative) {
      errors.push(
        `${expected}: below required minimums (${pos.length} positive/${neg.length} negative; need ${minPositive}/${minNegative})`,
      );
    }

    // 2. Positives
    for (const t of pos) {
      const topK = Number.isInteger(t.top_k) && t.top_k > 0 ? t.top_k : 3;
      const promptTokens = new Set(tokenize(t.prompt));
      if (promptTokens.size >= 4 && descTokens.has(expected)) {
        const dset = descTokens.get(expected);
        const shared = [...promptTokens].filter((w) => dset.has(w)).length;
        if (shared / promptTokens.size >= 0.9) {
          warnings.push(
            `${expected}: positive prompt reuses ${Math.round((shared / promptTokens.size) * 100)}% of its words from the description — write it the way a user would type it\n` +
              `       "${t.prompt}"`,
          );
        }
      }
      const participants = mirrorTwins ? participantsFor(t.prompt, skills, targetPrefix) : undefined;
      const ranking = rankSkills(t.prompt, corpus, participants);
      const idx = ranking.findIndex((r) => r.name === expected);
      const hit = idx >= 0 ? ranking[idx] : null;
      const record = {
        skill: expected,
        prompt: t.prompt,
        top_k: topK,        rank: hit && hit.score > 0 ? idx + 1 : null,
        score: hit ? hit.score : 0,
        passed: false,
        top3: ranking.slice(0, 3).map((r) => ({ name: r.name, score: r.score })),
      };
      if (hit && hit.score > 0 && idx === 0) rank1++;
      if (hit && hit.score > 0 && idx < topK) {
        record.passed = true;
        passed++;
      } else if (!hit || hit.score === 0) {
        errors.push(
          `${expected}: description shares no vocabulary with a prompt users would say\n` +
            `       "${t.prompt}"`,
        );
      } else {
        errors.push(
          `${expected}: positive prompt ranked #${idx + 1} (need top ${topK})\n` +
            `       "${t.prompt}"\n` +
            `       top 3: ${record.top3.map((r) => `${r.name} (${r.score.toFixed(2)})`).join(', ')}`,
        );
      }
      positives.push(record);
    }

    // 3. Negatives
    for (const t of neg) {
      const participants = mirrorTwins ? participantsFor(t.prompt, skills, targetPrefix) : undefined;
      const ranking = rankSkills(t.prompt, corpus, participants);
      const selfIdx = ranking.findIndex((r) => r.name === expected);
      const record = {
        skill: expected,
        prompt: t.prompt,
        owner: t.owner || null,
        passed: true,
        selfRank: selfIdx + 1,
        selfScore: ranking[selfIdx] ? ranking[selfIdx].score : 0,
        ownerRank: null,
        ownerScore: null,
      };
      let ok = true;
      if (ranking[0].name === expected && ranking[0].score > 0) {
        errors.push(
          `${expected}: ranked #1 for a negative prompt (over-broad description)\n` +
            `       "${t.prompt}"`,
        );
        ok = false;
      }
      if (t.owner) {
        if (!skillNames.has(t.owner)) {
          errors.push(`${c.file}: negative declares unknown owner "${t.owner}"`);
          ok = false;
        } else {
          const ownerIdx = ranking.findIndex((r) => r.name === t.owner);
          const ownerHit = ownerIdx >= 0 ? ranking[ownerIdx] : null;
          record.ownerRank = ownerIdx >= 0 ? ownerIdx + 1 : null;
          record.ownerScore = ownerHit ? ownerHit.score : 0;
          if (!ownerHit || ownerHit.score === 0 || ownerIdx > selfIdx) {
            errors.push(
              `${expected}: declared owner ${t.owner} does not outrank it for negative prompt\n` +
                `       "${t.prompt}" (owner ${ownerHit ? `#${ownerIdx + 1} @ ${ownerHit.score.toFixed(2)}` : 'not in ranking'}, self #${selfIdx + 1} @ ${record.selfScore.toFixed(2)})`,
            );
            ok = false;
          }
        }
      }
      record.passed = ok;
      if (ok) passed++;
      negatives.push(record);
    }
  }

  // 4. Collisions across the catalog
  const names = [...corpus.docs.keys()];
  const docVecs = new Map(names.map((n) => [n, vec(corpus.docs.get(n), corpus.idf)]));
  for (let i = 0; i < names.length; i++) {
    for (let j = i + 1; j < names.length; j++) {
      const sim = cosine(docVecs.get(names[i]), docVecs.get(names[j]));
      if (sim >= collisionError) {
        errors.push(`collision: ${names[i]} <-> ${names[j]} descriptions ${(sim * 100).toFixed(0)}% similar`);
        collisions.push({ a: names[i], b: names[j], sim, level: 'error' });
      } else if (sim >= collisionWarn) {
        warnings.push(`overlap: ${names[i]} <-> ${names[j]} descriptions ${(sim * 100).toFixed(0)}% similar`);
        collisions.push({ a: names[i], b: names[j], sim, level: 'warn' });
      }
    }
  }

  const positivesCount = positives.length;
  const rank1Rate = positivesCount ? (rank1 / positivesCount) * 100 : 0;
  if (minRank1 !== null) {
    if (!positivesCount || rank1Rate < minRank1) {
      errors.push(`trigger rank-1 rate ${rank1Rate.toFixed(0)}% is below required ${minRank1}%`);
    }
  }

  return {
    skillsCount: skills.length,
    casesCount: cases.length,
    targetsCount: targets.length,
    errors,
    warnings,
    positives,
    negatives,
    collisions,
    passed,
    rank1,
    positivesCount,
    rank1Rate,
  };
}

module.exports = {
  evaluate,
  participantsFor,
  hasMirrorTwins,
  checkCatalog,
  loadSkills,
  loadCases,
  MIN_POSITIVE,
  MIN_NEGATIVE,
  COLLISION_WARN,
  COLLISION_ERROR,
  MAX_DESCRIPTION,
};
