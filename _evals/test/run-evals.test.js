'use strict';

/**
 * Unit + smoke tests for the skill routing evals.
 * Run: node --test ~/.workbuddy/skills/_evals/test/
 *
 * Fixtures are in-memory so the tests do not depend on the current state of
 * the live catalog (the CLI smoke test builds a throwaway skills tree).
 */

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawnSync } = require('child_process');

const { tokenize, stem, buildCorpus, rankSkills, promptLanguage, hasCjk } = require('../lib/tokenizer');
const { parseFrontmatter } = require('../lib/frontmatter');
const { evaluate, participantsFor, checkCatalog, hasMirrorTwins } = require('../lib/evaluate');

const CLI = path.join(__dirname, '..', 'run-evals.js');

// ---------- frontmatter ----------

test('frontmatter: plain, quoted, single-quoted, block scalar, CRLF', () => {
  const plain = parseFrontmatter('---\nname: foo\ndescription: 简单描述: 带冒号也可以\n---\n# body');
  assert.equal(plain.name, 'foo');
  assert.equal(plain.description, '简单描述: 带冒号也可以');

  const dq = parseFrontmatter('---\nname: bar\ndescription: "a: b \\"quoted\\""\n---\n');
  assert.equal(dq.description, 'a: b "quoted"');

  const sq = parseFrontmatter("---\nname: baz\ndescription: 'it''s fine'\n---\n");
  assert.equal(sq.description, "it's fine");

  const block = parseFrontmatter('---\nname: b\ndescription: >\n  line one\n  line two\n---\n');
  assert.equal(block.description, 'line one line two');

  const crlf = parseFrontmatter('---\r\nname: c\r\ndescription: hello\r\n---\r\n');
  assert.equal(crlf.description, 'hello');

  assert.equal(parseFrontmatter('# no frontmatter\n'), null);
});

// ---------- tokenizer ----------

test('english: stop words, short terms, aliases, stemming', () => {
  assert.deepEqual(tokenize('configs and docs'), ['configur', 'document']);
  assert.deepEqual(tokenize('verification verify reviewed'), ['verifi', 'verifi', 'review']);
  // 2-letter tokens only survive when whitelisted
  assert.deepEqual(tokenize('pr and go to db'), ['pr', 'db']);
  assert.ok(!tokenize('this is a test').includes('this'));
  assert.equal(stem('committing'), 'commit');
  assert.equal(tokenize('ai ml').includes('ai'), false);
});

test('chinese: bigrams, mixed script, stop bigrams', () => {
  const t = tokenize('修复bug：接口超时');
  assert.ok(t.includes('c:修复'));
  assert.ok(t.includes('c:超时'));
  assert.ok(t.includes('bug'));
  const q = tokenize('帮我查一下这个 bug');
  assert.ok(!q.includes('c:帮我'));
  assert.ok(!q.includes('c:一下'));
  assert.ok(!q.includes('c:这个'));
  assert.ok(q.includes('bug'));
  // single CJK char produces no bigram
  assert.deepEqual(tokenize('好'), []);
});

test('prompt language classification', () => {
  assert.equal(promptLanguage('这个接口超时了，帮我排查'), 'zh');
  assert.equal(promptLanguage('review my diff before commit'), 'en');
  assert.equal(promptLanguage('帮我 review 下这个 diff'), 'zh');
  assert.equal(promptLanguage(''), 'en');
  assert.equal(hasCjk('纪律类 skill'), true);
  assert.equal(hasCjk('Discipline skill — dash'), false);
});

// ---------- ranking ----------

const FIXTURE_SKILLS = [
  { name: 'lean-bugfix-CN', description: '排查 修复 服务器崩溃 接口超时 报错 测试失败。触发词：排查、报错、挂了、debug。', dir: 'lean-bugfix-CN' },
  { name: 'lean-tests-CN', description: '测试驱动开发：写失败测试 实现 功能 重构。触发词：tdd、写测试、test first。', dir: 'lean-tests-CN' },
  { name: 'lean-bugfix', description: 'Discipline skill: debug broken server crashes, failing tests and errors. Triggers: debug, diagnose, failing test.', dir: 'lean-bugfix' },
  { name: 'unrelated', description: '把文本读成音频 TTS 朗读 生成 m4a 文件。', dir: 'unrelated' },
];

test('ranking: expected skill and owner comparisons', () => {
  const corpus = buildCorpus(FIXTURE_SKILLS);
  const zhRanking = rankSkills('服务器崩溃了接口一直超时，帮我排查一下', corpus);
  assert.equal(zhRanking[0].name, 'lean-bugfix-CN');
  assert.ok(zhRanking[0].score > 0);

  const enRanking = rankSkills('debug this failing test on the server', corpus);
  assert.equal(enRanking[0].name, 'lean-bugfix');

  // A prompt with no shared vocabulary scores 0 everywhere.
  const none = rankSkills('今天天气怎么样', corpus);
  assert.ok(none.every((r) => r.score === 0));
});

test('mirror twins: participants exclude the other language twin of the target family', () => {
  const zhSet = participantsFor('帮我 debug 一下', FIXTURE_SKILLS, 'lean-');
  assert.ok(zhSet.has('lean-bugfix-CN'));
  assert.ok(zhSet.has('lean-tests-CN'));
  assert.ok(!zhSet.has('lean-bugfix'));
  assert.ok(zhSet.has('unrelated')); // non-target skills always compete

  const enSet = participantsFor('debug this failing test', FIXTURE_SKILLS, 'lean-');
  assert.ok(enSet.has('lean-bugfix'));
  assert.ok(!enSet.has('lean-bugfix-CN'));
  assert.ok(!enSet.has('lean-tests-CN'));
  assert.ok(enSet.has('unrelated'));
});

// ---------- evaluate ----------

function makeCase(name, positive, negative) {
  return {
    file: `${name}.json`,
    data: { skill_name: name, trigger: { positive, negative } },
  };
}

const GOOD_CASES = [
  makeCase(
    'lean-bugfix-CN',
    [
      { prompt: '服务器崩溃了接口一直超时，帮我排查一下' },
      { prompt: '测试失败报错了，帮我看看为什么挂了' },
      { prompt: '接口超时了，帮我排查为什么报错' },
    ],
    [
      { prompt: '帮我写测试，先写失败测试实现功能', owner: 'lean-tests-CN' },
      { prompt: '把文本读成音频生成 m4a 文件', owner: 'unrelated' },
    ],
  ),
  makeCase(
    'lean-tests-CN',
    [
      { prompt: '给这个功能写测试，用 tdd 测试先行' },
      { prompt: '先写失败测试再实现功能' },
      { prompt: '我要重构这个类，先写测试' },
    ],
    [
      { prompt: '服务器崩溃了报错，帮我排查', owner: 'lean-bugfix-CN' },
      { prompt: '把文本读成音频生成 m4a 文件', owner: 'unrelated' },
    ],
  ),
  makeCase(
    'lean-bugfix',
    [
      { prompt: 'debug this failing test on the server' },
      { prompt: 'the server crashes, help me debug it' },
      { prompt: 'a failing test after the deploy, diagnose it' },
    ],
    [
      { prompt: 'write tests first, test first', owner: 'lean-tests-CN' },
      { prompt: '把文本读成音频生成 m4a 文件', owner: 'unrelated' },
    ],
  ),
];

test('evaluate: happy path is clean and rank-1 is 100%', () => {
  // mirrorTwins off: the zh fixture catalog uses one language for all owners.
  const res = evaluate({ skills: FIXTURE_SKILLS, cases: GOOD_CASES, mirrorTwins: false });
  assert.deepEqual(res.errors, []);
  assert.equal(res.rank1Rate, 100);
  assert.equal(res.positivesCount, 9);
  assert.equal(res.negatives.length, 6);
  assert.equal(res.passed, 15);
});

test('evaluate: coverage, positive misses, negative over-broad, owner outranked', () => {
  // missing case file for lean-bugfix
  const missing = evaluate({ skills: FIXTURE_SKILLS, cases: GOOD_CASES.slice(0, 2), mirrorTwins: false });
  assert.ok(missing.errors.some((e) => e.includes('lean-bugfix: no eval case file')));

  // positive with zero overlap + a negative that ranks self #1
  const badPos = makeCase(
    'lean-bugfix-CN',
    [
      { prompt: '服务器崩溃了接口一直超时，帮我排查一下' },
      { prompt: 'today is a sunny day with no shared tokens' },
      { prompt: '测试失败报错了，帮我看看为什么挂了' },
    ],
    [
      { prompt: '帮我写测试，先写失败测试实现功能', owner: 'lean-tests-CN' },
      { prompt: '把文本读成音频生成 m4a 文件' },
    ],
  );
  const r1 = evaluate({ skills: FIXTURE_SKILLS, cases: [badPos], mirrorTwins: false });
  assert.ok(r1.errors.some((e) => e.includes('shares no vocabulary')));

  const overBroad = makeCase(
    'lean-bugfix-CN',
    [
      { prompt: '服务器崩溃了接口一直超时，帮我排查一下' },
      { prompt: '测试失败报错了，帮我看看为什么挂了' },
      { prompt: '接口超时了，帮我排查为什么报错' },
    ],
    [
      { prompt: '服务器崩溃了接口一直超时，帮我排查一下', owner: 'lean-tests-CN' }, // self is #1
      { prompt: '把文本读成音频生成 m4a 文件', owner: 'unrelated' },
    ],
  );
  const r2 = evaluate({ skills: FIXTURE_SKILLS, cases: [overBroad], mirrorTwins: false });
  assert.ok(r2.errors.some((e) => e.includes('ranked #1 for a negative prompt')));
  assert.ok(r2.errors.some((e) => e.includes('does not outrank')));

  // top_k force: prompt shares debug with lean-bugfix-CN but audio tokens with unrelated,
  // so at top_k=1 lean-bugfix-CN lands at #2
  const topK = makeCase(
    'lean-bugfix-CN',
    [
      { prompt: '帮我 debug 一下音频文件', top_k: 1 },
      { prompt: '测试失败报错了，帮我看看为什么挂了' },
      { prompt: '接口超时了，帮我排查为什么报错' },
    ],
    [
      { prompt: '帮我写测试，先写失败测试实现功能', owner: 'lean-tests-CN' },
      { prompt: '把文本读成音频生成 m4a 文件', owner: 'unrelated' },
    ],
  );
  const r3 = evaluate({ skills: FIXTURE_SKILLS, cases: [topK], mirrorTwins: true });
  assert.ok(r3.errors.some((e) => e.includes('positive prompt ranked #2')));
});

test('evaluate: description collision detection', () => {
  const twins = [
    { name: 'a', description: '排查 修复 服务器崩溃 接口超时 报错 测试失败', dir: 'a' },
    { name: 'b', description: '排查 修复 服务器崩溃 接口超时 报错 测试失败', dir: 'b' },
  ];
  const res = evaluate({ skills: twins, cases: [], targetPrefix: 'no-such-prefix' });
  assert.ok(res.errors.some((e) => e.includes('collision: a <-> b')));
  assert.equal(res.collisions[0].level, 'error');
});

test('evaluate: rank-1 floor', () => {
  const broken = JSON.parse(JSON.stringify(GOOD_CASES));
  broken[0].data.trigger.positive.push({ prompt: 'today is a sunny day with no shared tokens', top_k: 3 });
  const res = evaluate({ skills: FIXTURE_SKILLS, cases: broken, mirrorTwins: false, minRank1: 95 });
  assert.ok(res.errors.some((e) => e.includes('below required 95%')));
});

test('evaluate: schema and minimum counts', () => {
  const tooFew = makeCase('lean-bugfix-CN', [{ prompt: '服务器崩溃了帮我排查' }], []);
  const res = evaluate({ skills: FIXTURE_SKILLS, cases: [tooFew], mirrorTwins: false });
  assert.ok(res.errors.some((e) => e.includes('below required minimums')));

  const wrongName = { file: 'lean-bugfix-CN.json', data: { skill_name: 'lean-other', trigger: { positive: [], negative: [] } } };
  const res2 = evaluate({ skills: FIXTURE_SKILLS, cases: [wrongName], mirrorTwins: false });
  assert.ok(res2.errors.some((e) => e.includes('does not match filename')));

  const badJson = { file: 'lean-bugfix-CN.json', parseError: 'Unexpected token' };
  const res3 = evaluate({ skills: FIXTURE_SKILLS, cases: [badJson], mirrorTwins: false });
  assert.ok(res3.errors.some((e) => e.includes('invalid JSON')));
});

// ---------- CLI smoke (throwaway skills tree) ----------

test('cli: hermetic run, --json, --explain, usage error', () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'skill-evals-'));
  try {
    const skillsDir = path.join(tmp, 'skills');
    const casesDir = path.join(tmp, 'cases');
    fs.mkdirSync(skillsDir);
    fs.mkdirSync(casesDir);

    const writeSkill = (name, desc) => {
      fs.mkdirSync(path.join(skillsDir, name));
      fs.writeFileSync(
        path.join(skillsDir, name, 'SKILL.md'),
        `---\nname: ${name}\ndescription: ${desc}\ninvocation: model\n---\n\n# ${name}\n`,
      );
    };
    writeSkill('lean-bugfix-CN', '排查 修复 服务器崩溃 接口超时 报错 测试失败');
    writeSkill('unrelated', '把文本读成音频生成 m4a 文件');

    fs.writeFileSync(
      path.join(casesDir, 'lean-bugfix-CN.json'),
      JSON.stringify({
        skill_name: 'lean-bugfix-CN',
        trigger: {
          positive: [
            { prompt: '服务器崩溃报错，帮我排查', top_k: 3 },
            { prompt: '接口超时了怎么排查', top_k: 3 },
            { prompt: '修复这个测试失败的报错', top_k: 3 },
          ],
          negative: [
            { prompt: '把文本读成音频生成 m4a 文件', owner: 'unrelated' },
            { prompt: '今天天气不错' },
          ],
        },
      }),
    );

    const baseline = path.join(tmp, 'baseline.json');
    const run = (args) =>
      spawnSync(
        process.execPath,
        [CLI, '--skills-dir', skillsDir, '--cases-dir', casesDir, '--baseline', baseline, ...args],
        { encoding: 'utf8' },
      );

    const ok = run(['--verbose']);
    assert.equal(ok.status, 0, ok.stderr + ok.stdout);
    assert.match(ok.stdout, /PASSED/);
    assert.match(ok.stdout, /; no floor\)/);
    assert.match(ok.stdout, /182|4\/4|PER SKILL/);

    const json = run(['--json']);
    assert.equal(json.status, 0);
    const parsed = JSON.parse(json.stdout);
    assert.equal(parsed.errors.length, 0);
    assert.equal(parsed.positives, 3);
    assert.equal(parsed.rank1_rate, 100);

    const explain = run(['--explain', '服务器崩溃报错']);
    assert.equal(explain.status, 0);
    assert.match(explain.stdout, /1\. lean-bugfix-CN/);

    const bad = run(['--nope']);
    assert.equal(bad.status, 2);
    assert.match(bad.stderr, /unknown option/);

    // baseline ratchet: write 100, then lower it with --force to prove the floor is read
    const upd = run(['--update-baseline']);
    assert.equal(upd.status, 0, upd.stderr + upd.stdout);
    assert.equal(JSON.parse(fs.readFileSync(baseline, 'utf8')).min_rank1, 100);

    const okWithFloor = run([]);
    assert.equal(okWithFloor.status, 0);
    assert.match(okWithFloor.stdout, /floor 100%/);

    const outOfRange = run(['--min-rank1', '101']);
    assert.equal(outOfRange.status, 2);
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test('cli: duplicate flags and missing values are usage errors', () => {
  const dup = spawnSync(process.execPath, [CLI, '--verbose', '--verbose'], { encoding: 'utf8' });
  // --verbose is idempotent by design; duplicate value flags are rejected
  assert.equal(dup.status, 0);
  const missing = spawnSync(process.execPath, [CLI, '--min-rank1'], { encoding: 'utf8' });
  assert.equal(missing.status, 2);
  const dupValue = spawnSync(process.execPath, [CLI, '--skills-dir', '.', '--skills-dir', '.'], { encoding: 'utf8' });
  assert.equal(dupValue.status, 2);
});

// ---------- catalog contract & mirror auto-detection ----------

test('hasMirrorTwins: only true when a target has both language variants', () => {
  assert.equal(hasMirrorTwins(FIXTURE_SKILLS, 'lean-'), true); // lean-bugfix + lean-bugfix-CN
  const single = FIXTURE_SKILLS.filter((s) => s.name !== 'lean-bugfix');
  assert.equal(hasMirrorTwins(single, 'lean-'), false);
});

test('checkCatalog: invocation gating, naming and description limits', () => {
  const base = { dir: 'demo', description: 'short desc', invocation: 'model', disableModelInvocation: false };
  assert.deepEqual(checkCatalog([{ ...base, name: 'demo' }]).errors, []);

  const noInv = checkCatalog([{ ...base, name: 'demo', invocation: null }]).errors;
  assert.ok(noInv.some((e) => e.includes('missing invocation')));

  const userNoFlag = checkCatalog([{ ...base, name: 'demo', invocation: 'user' }]).errors;
  assert.ok(userNoFlag.some((e) => e.includes('requires disable-model-invocation')));

  const modelFlag = checkCatalog([{ ...base, name: 'demo', disableModelInvocation: true }]).errors;
  assert.ok(modelFlag.some((e) => e.includes('conflicts with disable-model-invocation')));

  const wrongName = checkCatalog([{ ...base, name: 'other' }]).errors;
  assert.ok(wrongName.some((e) => e.includes('does not match the directory name')));

  const huge = checkCatalog([{ ...base, name: 'demo', description: 'x'.repeat(2000) }]).errors;
  assert.ok(huge.some((e) => e.includes('max 1024')));

  const badLinks = checkCatalog([
    { ...base, name: 'demo', body: 'see [x](../missing-skill/SKILL.md) and `/' + 'ghostcmd' + '`' },
  ]);
  assert.ok(badLinks.errors.some((e) => e.includes('does not exist')));
  assert.ok(badLinks.warnings.some((w) => w.includes('`/ghostcmd`')));
});

test('evaluate: warns when a positive prompt copies description wording', () => {
  const skills = [
    { name: 'lean-bugfix', description: 'debug broken server crashes failing tests and errors', dir: 'lean-bugfix', invocation: 'model' },
    { name: 'unrelated', description: '把文本读成音频生成 m4a 文件', dir: 'unrelated', invocation: 'model' },
  ];
  const copied = makeCase(
    'lean-bugfix',
    [
      { prompt: 'debug broken server crashes failing tests' },
      { prompt: 'the deploy crashed, help me debug the errors' },
      { prompt: 'failing test after merging, diagnose it' },
    ],
    [
      { prompt: '把文本读成音频生成 m4a 文件', owner: 'unrelated' },
      { prompt: '今天天气不错' },
    ],
  );
  const res = evaluate({ skills, cases: [copied], mirrorTwins: false });
  assert.ok(res.warnings.some((w) => w.includes('reuses')));
  assert.equal(res.errors.length, 0);
});

test('cli: mirror auto-detection keeps English-described targets visible for Chinese prompts', () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'skill-evals-mirror-'));
  try {
    const skillsDir = path.join(tmp, 'skills');
    const casesDir = path.join(tmp, 'cases');
    fs.mkdirSync(skillsDir);
    fs.mkdirSync(casesDir);
    fs.mkdirSync(path.join(skillsDir, 'lean-bugfix'));
    fs.writeFileSync(
      path.join(skillsDir, 'lean-bugfix', 'SKILL.md'),
      '---\nname: lean-bugfix\ndescription: debug broken server crashes, failing tests and errors\ninvocation: model\n---\n\n# lean-bugfix\n',
    );
    fs.mkdirSync(path.join(skillsDir, 'unrelated'));
    fs.writeFileSync(
      path.join(skillsDir, 'unrelated', 'SKILL.md'),
      '---\nname: unrelated\ndescription: 把文本读成音频生成 m4a 文件\ninvocation: model\n---\n\n# unrelated\n',
    );
    fs.writeFileSync(
      path.join(casesDir, 'lean-bugfix.json'),
      JSON.stringify({
        skill_name: 'lean-bugfix',
        trigger: {
          positive: [
            { prompt: 'debug this failing test on the server', top_k: 3 },
            { prompt: 'the server crashes, help me debug it', top_k: 3 },
            { prompt: '帮我 debug 一下这个报错', top_k: 3 },
          ],
          negative: [
            { prompt: '把文本读成音频生成 m4a 文件', owner: 'unrelated' },
            { prompt: '今天天气不错' },
          ],
        },
      }),
    );
    const run = (args) =>
      spawnSync(process.execPath, [CLI, '--skills-dir', skillsDir, '--cases-dir', casesDir, '--baseline', path.join(tmp, 'none.json'), ...args], { encoding: 'utf8' });
    const explain = run(['--explain', '帮我 debug 一下这个报错']);
    assert.match(explain.stdout, /1\. lean-bugfix/);
    assert.doesNotMatch(explain.stdout, /mirror twins excluded/);
    const json = run(['--json']);
    assert.equal(json.status, 0, json.stdout + json.stderr);
    assert.equal(JSON.parse(json.stdout).mirror_active, false);
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});
