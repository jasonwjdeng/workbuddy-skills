'use strict';

/**
 * tokenizer.js — lexical scoring for skill routing evals.
 *
 * Adapted from addyosmani/agent-skills scripts/run-evals.js (MIT) with one
 * structural addition: this catalog is bilingual (Chinese + English lean-*
 * pairs), so the token stream carries two namespaces.
 *
 *   English : lowercased, stop-word filtered, lightly stemmed, alias-folded.
 *             Same pipeline as the upstream script so its behaviour notes
 *             still hold ("configurations"/"configuration" fold together).
 *   CJK     : character bigrams prefixed `c:`. Chinese has no whitespace, so
 *             bigrams are the smallest unit that carries a word sense;
 *             bigrams are stable under "调研"/"调研一下" style inflection.
 *             A tiny stop-bigram set drops question filler ("怎么", "帮我").
 *
 * This is a lexical proxy for routing, not a semantic model: it measures
 * whether a skill's description carries the vocabulary users actually say,
 * and whether two descriptions claim the same vocabulary. A miss usually
 * means "fix the description", not "fix the eval".
 */

// ---------- English pipeline (upstream-compatible) ----------

const STOP = new Set([
  'a', 'an', 'and', 'any', 'are', 'as', 'at', 'be', 'before', 'by', 'for',
  'from', 'in', 'into', 'is', 'it', 'its', 'my', 'need', 'needs', 'of', 'on',
  'or', 'our', 'so', 'that', 'the', 'them', 'this', 'to', 'use', 'want',
  'we', 'when', 'with', 'you', 'your', 'help', 'me', 'i',
]);

function stem(t) {
  // Light suffix stripping. "ifications?" folds to the verb's "-ifi" stem
  // first so "specification" does not collide with "specific".
  if (t.length > 10 && /ifications?$/.test(t)) t = t.replace(/ications?$/, 'i');
  for (const suf of ['ally', 'ing', 'ations', 'ation', 'ed', 'es', 'al']) {
    if (t.length > suf.length + 3 && t.endsWith(suf)) {
      t = t.slice(0, -suf.length);
      break;
    }
  }
  if (t.length > 3 && t.endsWith('s') && !t.endsWith('ss')) t = t.slice(0, -1);
  if (t.length > 4 && t.endsWith('e')) t = t.slice(0, -1);
  if (t.length > 4 && t[t.length - 1] === t[t.length - 2] && !'aeiou'.includes(t[t.length - 1])) {
    t = t.slice(0, -1);
  }
  if (t.length > 3 && t.endsWith('y')) t = t.slice(0, -1) + 'i';
  return t;
}

// Clipped forms users type that never share a stem with the long form.
const TOKEN_ALIASES = new Map(
  Object.entries({
    doc: 'document',
    docs: 'document',
    config: 'configuration',
    configs: 'configuration',
    auth: 'authenticate',
    authentication: 'authenticate',
    repo: 'repository',
    repos: 'repository',
    dep: 'dependency',
    deps: 'dependency',
  }),
);

// Two-letter tokens that are domain words in this catalog, not noise.
const SHORT_TERMS = new Set(['ui', 'ux', 'ci', 'cd', 'pr', 'mr', 'db', 'qa']);

// ---------- Chinese pipeline ----------

const CJK_RUN = /[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+/g;

// Bigrams that are question filler or grammatical glue in prompts. They are
// dropped on both sides (descriptions too) so neither can ride on them.
const CJK_STOP_BIGRAMS = new Set([
  '一下', '一个', '一些', '一种', '什么', '为什', '怎么', '怎样', '哪些', '哪个', '哪里',
  '这个', '那个', '这些', '那些', '这样', '那样', '我们', '你们', '他们', '它们',
  '帮我', '请问', '可以', '需要', '应该', '已经', '还是', '就是', '不是', '然后',
  '但是', '如果', '因为', '所以', '现在', '我要', '我想', '想要', '给我', '用于',
  '以及', '或者', '时候', '的话', '了吗', '没有', '如何', '是否', '能否', '进行',
  '通过', '使用', '关于', '对于', '基于', '包括', '支持', '我的', '你的', '一起',
  '是不是', '能不能', '有没有', '这种', '那种', '这边', '那边', '处理',
]);

// ---------- language helpers (bilingual catalog support) ----------

const CJK_CHAR = /[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]/;

function countCjk(text) {
  const m = String(text || '').match(new RegExp(CJK_RUN.source, 'g'));
  return m ? m.reduce((n, run) => n + run.length, 0) : 0;
}

function countAsciiLetters(text) {
  const m = String(text || '').match(/[A-Za-z]/g);
  return m ? m.length : 0;
}

function hasCjk(text) {
  return CJK_CHAR.test(String(text || ''));
}

/**
 * Language class of a prompt, by script share.
 * "帮我 review 一下这个 diff" is zh (5 CJK vs 10 letters = 0.33);
 * "review my diff" is en. Threshold 0.2 classifies mixed prompts with a
 * Chinese frame as zh, which is how this user writes.
 */
function promptLanguage(prompt) {
  const cjk = countCjk(prompt);
  const ascii = countAsciiLetters(prompt);
  if (cjk + ascii === 0) return 'en';
  return cjk / (cjk + ascii) >= 0.2 ? 'zh' : 'en';
}

function tokenize(text) {
  const out = [];
  const src = String(text || '');
  const lower = src.toLowerCase();

  // English / ASCII stream: CJK runs are blanked first so "修复bug" splits cleanly.
  const ascii = lower.replace(CJK_RUN, ' ').replace(/[^a-z0-9\s-]/g, ' ');
  for (const raw of ascii.split(/[\s-]+/)) {
    if (!raw) continue;
    if (!(raw.length > 2 || SHORT_TERMS.has(raw))) continue;
    if (STOP.has(raw)) continue;
    out.push(stem(TOKEN_ALIASES.get(raw) || raw));
  }

  // CJK stream: character bigrams over each contiguous run.
  const runs = src.match(CJK_RUN) || [];
  for (const run of runs) {
    if (run.length < 2) continue;
    for (let i = 0; i < run.length - 1; i++) {
      const bg = run.slice(i, i + 2);
      if (!CJK_STOP_BIGRAMS.has(bg)) out.push('c:' + bg);
    }
  }
  return out;
}

// ---------- TF-IDF ranking ----------

function termFreq(tokens) {
  const tf = new Map();
  for (const t of tokens) tf.set(t, (tf.get(t) || 0) + 1);
  return tf;
}

function buildCorpus(skills) {
  const docs = new Map();
  for (const s of skills) {
    const nameTokens = tokenize(s.name.replace(/-/g, ' '));
    const tokens = [...nameTokens, ...nameTokens, ...tokenize(s.description)];
    docs.set(s.name, termFreq(tokens));
  }
  const df = new Map();
  for (const tf of docs.values()) {
    for (const term of tf.keys()) df.set(term, (df.get(term) || 0) + 1);
  }
  const n = docs.size;
  const idf = (term) => Math.log(1 + n / (1 + (df.get(term) || 0)));
  return { docs, idf, n };
}

function vec(tf, idf) {
  const v = new Map();
  for (const [term, f] of tf) v.set(term, f * idf(term));
  return v;
}

function cosine(a, b) {
  let dot = 0;
  let na = 0;
  let nb = 0;
  for (const [t, w] of a) {
    na += w * w;
    const bw = b.get(t);
    if (bw) dot += w * bw;
  }
  for (const w of b.values()) nb += w * w;
  if (!na || !nb) return 0;
  return dot / (Math.sqrt(na) * Math.sqrt(nb));
}

/**
 * @param {string} prompt
 * @param {object} corpus      buildCorpus() result
 * @param {Set<string>} [participants]  optional allow-list of skill names.
 *   The bilingual catalog ships zh/en twins of the same workflow; a scoring
 *   pass only lets the prompt's own language twin compete (see evaluate.js).
 */
function rankSkills(prompt, corpus, participants) {
  const pv = vec(termFreq(tokenize(prompt)), corpus.idf);
  const scores = [];
  for (const [name, tf] of corpus.docs) {
    if (participants && !participants.has(name)) continue;
    scores.push({ name, score: cosine(pv, vec(tf, corpus.idf)) });
  }
  scores.sort((a, b) => b.score - a.score || a.name.localeCompare(b.name));
  return scores;
}

// Human-readable term for explain output ("c:调研" -> "调研").
function prettyTerm(t) {
  return t.startsWith('c:') ? t.slice(2) : t;
}

/**
 * Top shared terms between a prompt and each of the top-N skills.
 * Weight = prompt-weight x doc-weight, same product cosine uses, so the
 * listed terms are the ones that actually moved the score.
 */
function explainRanking(prompt, corpus, limit = 5, participants) {
  const pv = vec(termFreq(tokenize(prompt)), corpus.idf);
  const ranking = rankSkills(prompt, corpus, participants);
  return ranking.slice(0, limit).map(({ name, score }) => {
    const dv = vec(corpus.docs.get(name), corpus.idf);
    const shared = [];
    for (const [t, w] of pv) {
      const dw = dv.get(t);
      if (dw) shared.push({ term: prettyTerm(t), weight: w * dw });
    }
    shared.sort((a, b) => b.weight - a.weight);
    return { name, score, terms: shared.slice(0, 8) };
  });
}

module.exports = {
  tokenize,
  stem,
  termFreq,
  buildCorpus,
  vec,
  cosine,
  rankSkills,
  explainRanking,
  hasCjk,
  promptLanguage,
  STOP,
  SHORT_TERMS,
  CJK_STOP_BIGRAMS,
};
