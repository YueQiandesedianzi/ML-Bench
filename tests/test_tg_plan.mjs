import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import test from 'node:test';
import '../frontend/tg-plan.js';

const {fromPlan, compile, budget, numbers, fast} = globalThis.TgPlan;

// Only the standard library is needed for the contract check.
function python(code, input = []) {
  return JSON.parse(execFileSync(process.env.PYTHON || 'python', ['-B', '-c',
    'import json, sys\nfrom workbench import tg_study as study\n' + code], {
    cwd: new URL('../', import.meta.url), input: JSON.stringify(input), encoding: 'utf8',
  }));
}
const full = python('print(json.dumps(study.default_plan()))');

test('full and quick presets match the standalone workflow and keep their own arrays', () => {
  const quick = fast(full);
  assert.deepEqual(budget(full), {variants: 11, repeats: 7, fits: 1925});
  assert.deepEqual(budget(quick), {variants: 8, repeats: 3, fits: 144});
  for (const p of [full, quick, {...quick, drop: [0, 32]}]) {
    const draft = fromPlan(p);
    assert.deepEqual(draft.blocks, {features: true, ablation: true, seeds: true});
    const result = compile(draft);
    assert.deepEqual(result, p);
    result.groups.pop();
    assert.deepEqual(draft.plan, p);
    draft.plan.k.push(4);
    assert.ok(!p.k.includes(4));
  }
  quick.groups.pop();
  assert.equal(full.groups.length, 4);
});

test('all eight canvas combinations compile to Python plans with identical fit counts', () => {
  const original = {...full, drop: [0, 1, 32]};
  const draft = fromPlan(original);
  const plans = [];
  for (const features of [false, true]) {
    for (const ablation of [false, true]) {
      for (const seeds of [false, true]) {
        draft.blocks = {features, ablation, seeds};
        const p = compile(draft);
        assert.deepEqual(fromPlan(p).blocks, draft.blocks);
        assert.deepEqual(p.groups, ablation ? original.groups : ['M2']);
        assert.deepEqual(p.k, ablation ? original.k : []);
        assert.deepEqual(p.drop, ablation ? original.drop : undefined);
        assert.deepEqual(p.split_seeds, seeds ? original.split_seeds : [11]);
        assert.deepEqual(p.model_seeds, seeds ? original.model_seeds : [7]);
        assert.equal(p.interaction, features);
        plans.push(p);
      }
    }
  }
  assert.deepEqual(compile(draft), original);
  assert.deepEqual(draft.plan, original);
  assert.equal(budget(plans[0]).fits, 15);
  plans.push({...plans[0], k: [19], models: ['ridge'], model_seeds: [0, 4294967295]});
  assert.equal(budget(plans.at(-1)).fits, 5);
  assert.deepEqual(plans.map(p => budget(p).fits),
    python('print(json.dumps([study.estimate(p) for p in json.load(sys.stdin)]))', plans));
});

test('disable costly blocks before estimating the effective plan', () => {
  const draft = fromPlan(full);
  draft.plan.drop = Array.from({length: 33}, (_, i) => i);
  assert.throws(() => compile(draft), /4000/);
  draft.blocks.seeds = false;
  assert.equal(budget(compile(draft)).fits, 660);
  draft.blocks.features = false;
  draft.blocks.ablation = false;
  const baseline = fromPlan(compile(draft));
  baseline.blocks.features = true;
  assert.equal(compile(baseline).interaction, true);
});

test('invalid plans are rejected before block inference can erase invalid settings', () => {
  for (const bad of [
    {schema: 'wrong'}, {unknown: 0}, {interaction: 0}, {folds: 2}, {folds: 3.5}, {folds: 11},
    {models: []}, {models: ['unknown']}, {models: ['ridge', 'ridge']},
    {groups: ['M1']}, {groups: ['M2', 'other']}, {k: [false]}, {k: [20]}, {k: [1, 1]},
    {drop: [33]}, {drop: ['1']}, {drop: null}, {split_seeds: []}, {model_seeds: [-1]},
    {split_seeds: [4294967296]}, {split_seeds: [1, 1]}, {model_seeds: [false]},
    {model_seeds: Array.from({length: 101}, (_, i) => i), models: ['ridge']},
  ]) assert.throws(() => fromPlan({...full, ...bad}));
  assert.throws(() => compile({plan: full, blocks: {}}));
  assert.throws(() => compile({plan: {...full, models: []}, blocks: fromPlan(full).blocks}));
});

test('integer fields support Chinese and English commas and reject ambiguous entries', () => {
  assert.deepEqual(numbers('0， 4294967295, 07', '种子'), [0, 4294967295, 7]);
  assert.deepEqual(numbers(' ', '数量', 19, true), []);
  for (const text of ['', '1e2', '-1', '1.5', '1 2', '0x10', '1,', '1,01', '4294967296']) {
    assert.throws(() => numbers(text, '种子'), /种子/);
  }
  assert.throws(() => numbers('20', '数量', 19, true), /数量/);
  assert.throws(() => numbers(Array.from({length: 101}, (_, i) => i).join(','), '种子'));
});
