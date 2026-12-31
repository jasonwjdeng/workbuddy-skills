#!/usr/bin/env node
'use strict';

/**
 * run-evals.js — Tier-2 (deterministic, zero-dependency) skill routing evals
 * for this skill catalog.
 *
 * Adapted from addyosmani/agent-skills scripts/run-evals.js (MIT).
 * What it answers:
 *   - Does every lean-* skill's description carry the vocabulary its users
 *     actually type? (positive prompts -> skill ranks inside top_k; #1 rate
 *     is the ratcheted metric)
 *   - Do two skills claim the same vocabulary? (negative prompts with an
 *     `owner` must be outranked by the owner; descriptions must not be
 *     near-duplicates)
 *
 * Difference from upstream: this catalog is bilingual (en `lean-*` + zh
 * `lean-*-CN` twins), so prompts are scored with the Chinese-aware tokenizer
 * in lib/tokenizer.js, and a scoring pass lets only the prompt's own
 * language twin of the target family compete (see participantsFor in
 * lib/evaluate.js).
 *
 * Usage:
 *   node ~/.workbuddy/skills/_evals/run-evals.js
 *   node ~/.workbuddy/skills/_evals/run-evals.js --verbose
 *   node ~/.workbuddy/skills/_evals/run-evals.js --explain "这个 bug 帮我修一下"
 *   node ~/.workbuddy/skills/_evals/run-evals.js --min-rank1 95
 *   node ~/.workbuddy/skills/_evals/run-evals.js --update-baseline
 *
 * Exit codes: 0 pass, 1 eval failure, 2 usage error.
 */

const fs = require('fs');
const path = require('path');
const { evaluate, hasMirrorTwins, checkCatalog, loadSkills, loadCases } = require('./lib/evaluate');
const { buildCorpus, explainRanking, rankSkills, promptLanguage, hasCjk } = require('./lib/tokenizer');

const HERE = __dirname;
const DEFAULT_SKILLS_DIR = path.resolve(HERE, '..');
const DEFAULT_CASES_DIR = path.join(HERE, 'cases');
const DEFAULT_BASELINE = path.join(HERE, 'baseline.json');
const TARGET_PREFIX = 'lean-';

function usage() {
  return [
    'Usage: node run-evals.js [options]',
    '',
    'Options:',
    '  --skills-dir <dir>   skills root (default: parent of _evals/)',
    '  --cases-dir <dir>    case files directory (default: ./cases)',
    '  --baseline <file>    rank-1 floor file (default: ./baseline.json)',
    '  --min-rank1 <pct>    override the floor from baseline.json (0-100)',
    '  --mirror             force zh/en twin exclusion (only useful with -CN twin dirs)',
    '  --no-mirror          force scoring against the full catalog',
    '  --verbose            print a per-skill rank table',
    '  --explain "<prompt>" print top-8 ranking and shared terms for one prompt',
    '  --update-baseline    write the current rank-1 rate to baseline.json',
    '  --force              with --update-baseline: write even if errors exist',
    '  --json               machine-readable summary only',
    '  --help               show this help',
  ].join('\n');
}

function parseArgs(argv) {
  const opts = {
    skillsDir: DEFAULT_SKILLS_DIR,
    casesDir: DEFAULT_CASES_DIR,
    baseline: DEFAULT_BASELINE,
    minRank1: null,
    mirror: 'auto',
    verbose: false,
    explain: null,
    updateBaseline: false,
    force: false,
    json: false,
    help: false,
  };
  const seen = new Set();
  const needValue = (i, flag) => {
    if (i + 1 >= argv.length || argv[i + 1].startsWith('--')) {
      throw new Error(`${flag} needs a value`);
    }
    return argv[i + 1];
  };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (seen.has(a) && !['--verbose', '--json', '--force', '--help'].includes(a)) {
      throw new Error(`duplicate option ${a}`);
    }
    seen.add(a);
    switch (a) {
      case '--skills-dir':
        opts.skillsDir = path.resolve(needValue(i, a));
        i++;
        break;
      case '--cases-dir':
        opts.casesDir = path.resolve(needValue(i, a));
        i++;
        break;
      case '--baseline':
        opts.baseline = path.resolve(needValue(i, a));
        i++;
        break;
      case '--min-rank1': {
        const raw = needValue(i, a);
        const n = Number(raw);
        if (!Number.isFinite(n) || n < 0 || n > 100) throw new Error(`--min-rank1 must be a number 0-100, got "${raw}"`);
        opts.minRank1 = n;
        i++;
        break;
      }
      case '--explain':
        opts.explain = needValue(i, a);
        i++;
        break;
      case '--mirror':
        opts.mirror = true;
        break;
      case '--no-mirror':
        opts.mirror = false;
        break;
      case '--verbose':
        opts.verbose = true;
        break;
      case '--update-baseline':
        opts.updateBaseline = true;
        break;
      case '--force':
        opts.force = true;
        break;
      case '--json':
        opts.json = true;
        break;
      case '--help':
      case '-h':
        opts.help = true;
        break;
      default:
        throw new Error(`unknown option ${a}`);
    }
  }
  return opts;
}

function readBaselineRecord(file) {
  if (!file || !fs.existsSync(file)) return null;
  try {
    return JSON.parse(fs.readFileSync(file, 'utf8'));
  } catch (e) {
    throw new Error(`baseline file ${file} is not valid JSON: ${e.message}`);
  }
}

function runExplain(prompt, skills, mirror) {
  const corpus = buildCorpus(skills);
  const lang = promptLanguage(prompt);
  let participants;
  if (mirror) {
    participants = new Set();
    for (const s of skills) {
      if (s.name.startsWith(TARGET_PREFIX)) {
        const skillLang = hasCjk(s.description) ? 'zh' : 'en';
        if (skillLang !== lang) continue;
      }
      participants.add(s.name);
    }
  }
  const ranking = rankSkills(prompt, corpus, participants);
  const top = explainRanking(prompt, corpus, 8, participants);
  console.log(`Prompt: ${prompt}`);
  console.log(`Language: ${lang}${mirror ? ` (mirror twins excluded: other-language lean-* targets)` : ''}\n`);
  top.slice(0, 8).forEach((r, i) => {
    const terms = r.terms.length
      ? r.terms.map((t) => `${t.term}(${t.weight.toFixed(2)})`).join(' ')
      : '(no shared vocabulary)';
    console.log(`  ${String(i + 1).padStart(2)}. ${r.name.padEnd(28)} ${r.score.toFixed(3)}  ${terms}`);
  });
  if (ranking.length > 8) {
    console.log(`  ... ${ranking.length - 8} more skills with lower scores`);
  }
  console.log('');
}

function main() {
  let opts;
  try {
    opts = parseArgs(process.argv.slice(2));
  } catch (e) {
    console.error(`error: ${e.message}\n\n${usage()}`);
    process.exit(2);
  }
  if (opts.help) {
    console.log(usage());
    process.exit(0);
  }

  const { skills, problems } = loadSkills(opts.skillsDir);
  for (const p of problems) console.error(`warning: ${p}`);
  const mirrorActive = opts.mirror === 'auto' ? hasMirrorTwins(skills, TARGET_PREFIX) : opts.mirror;

  if (opts.explain !== null) {
    if (!skills.length) {
      console.error(`error: no skills found in ${opts.skillsDir}`);
      process.exit(2);
    }
    runExplain(opts.explain, skills, mirrorActive);
    process.exit(0);
  }

  let baseline = null;
  let baselineFloor = null;
  try {
    baseline = readBaselineRecord(opts.baseline);
    baselineFloor = baseline && Number.isFinite(baseline.min_rank1) ? baseline.min_rank1 : null;
  } catch (e) {
    console.error(`error: ${e.message}`);
    process.exit(2);
  }
  const minRank1 = opts.minRank1 !== null ? opts.minRank1 : baselineFloor;

  const cases = loadCases(opts.casesDir);
  const result = evaluate({ skills, cases, minRank1, mirrorTwins: mirrorActive });
  const catalogIssues = checkCatalog(skills);
  result.errors = [...catalogIssues.errors, ...result.errors];
  result.warnings = [...catalogIssues.warnings, ...result.warnings];
  if (baseline && Number.isFinite(baseline.skills_count) && baseline.skills_count !== result.skillsCount) {
    result.warnings.push(
      `catalog drift: baseline recorded ${baseline.skills_count} skills, catalog now has ${result.skillsCount} (competition changed; re-baseline deliberately)`,
    );
  }
  result.mirrorActive = mirrorActive;

  if (opts.json) {
    console.log(
      JSON.stringify(
        {
          skills: result.skillsCount,
          targets: result.targetsCount,
          cases: result.casesCount,
          passed: result.passed,
          errors: result.errors,
          warnings: result.warnings,
          rank1: result.rank1,
          positives: result.positivesCount,
          rank1_rate: Number(result.rank1Rate.toFixed(2)),
          min_rank1: minRank1,
          mirror_active: mirrorActive,
        },
        null,
        2,
      ),
    );
    process.exit(result.errors.length ? 1 : 0);
  }

  console.log(
    `Skill routing evals — ${result.skillsCount} skills (${result.targetsCount} targets), ${result.casesCount} case files\n`,
  );

  if (result.errors.length) {
    console.log(`ERRORS (${result.errors.length})`);
    for (const e of result.errors) console.log(`  ✗ ${e}`);
    console.log('');
  }
  if (result.warnings.length) {
    console.log(`WARNINGS (${result.warnings.length})`);
    for (const w of result.warnings) console.log(`  ⚠ ${w}`);
    console.log('');
  }

  const nearMisses = result.positives.filter((p) => p.passed && p.rank !== 1);
  if (nearMisses.length) {
    console.log(`INSIDE TOP-K BUT NOT #1 (${nearMisses.length}) — counts against the rank-1 rate`);
    for (const p of nearMisses) {
      const top = p.top3[0];
      console.log(`  · ${p.skill}: ranked #${p.rank} (need top ${p.top_k})\n       "${p.prompt}"\n       #1: ${top.name} (${top.score.toFixed(3)}) vs ${p.score.toFixed(3)}`);
    }
    console.log('');
  }

  if (opts.verbose) {
    const bySkill = new Map();
    for (const p of result.positives) {
      const row = bySkill.get(p.skill) || { pos: 0, rank1: 0, ok: 0, neg: 0, negOk: 0 };
      row.pos++;
      if (p.rank === 1) row.rank1++;
      if (p.passed) row.ok++;
      bySkill.set(p.skill, row);
    }
    for (const n of result.negatives) {
      const row = bySkill.get(n.skill) || { pos: 0, rank1: 0, ok: 0, neg: 0, negOk: 0 };
      row.neg++;
      if (n.passed) row.negOk++;
      bySkill.set(n.skill, row);
    }
    console.log('PER SKILL');
    console.log('  skill                      pos  #1  top-k   neg  ok');
    for (const [skill, r] of [...bySkill.entries()].sort((a, b) => a[0].localeCompare(b[0]))) {
      console.log(
        `  ${skill.padEnd(26)} ${String(r.pos).padStart(3)} ${String(r.rank1).padStart(3)} ${String(r.ok).padStart(5)}   ${String(r.neg).padStart(3)} ${String(r.negOk).padStart(3)}`,
      );
    }
    console.log('');
  }

  const floorText = minRank1 === null ? 'no floor' : `floor ${minRank1}%`;
  console.log(
    `  ${result.passed}/${result.positivesCount + result.negatives.length} checks passed — ${result.errors.length} error(s), ${result.warnings.length} warning(s)`,
  );
  console.log(
    `  trigger rank-1 rate: ${result.rank1Rate.toFixed(0)}% (${result.rank1}/${result.positivesCount} positive prompts rank their skill first; ${floorText})`,
  );

  if (opts.updateBaseline) {
    if (result.errors.length && !opts.force) {
      console.log('  ✗ refusing to update baseline: fix errors first or pass --force');
      console.log('FAILED');
      process.exit(1);
    }
    const next = {
      min_rank1: Math.floor(result.rank1Rate),
      updated: new Date().toLocaleDateString('sv-SE'),
      skills_count: result.skillsCount,
      positives: result.positivesCount,
      rank1: result.rank1,
    };
    fs.writeFileSync(opts.baseline, JSON.stringify(next, null, 2) + '\n');
    console.log(`  baseline updated: ${opts.baseline} -> min_rank1 ${next.min_rank1} (${next.rank1}/${next.positives})`);
    console.log('PASSED');
    process.exit(0);
  }

  console.log(result.errors.length ? 'FAILED' : 'PASSED');
  process.exit(result.errors.length ? 1 : 0);
}

if (require.main === module) main();

module.exports = { parseArgs };
