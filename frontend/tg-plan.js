// Pure translation from canvas state to the plan accepted by tg_study.validate.
(() => {
  'use strict';
  const maxSeed = 2 ** 32 - 1;
  const fields = ['schema', 'split_seeds', 'model_seeds', 'folds', 'models', 'k', 'groups', 'interaction'];
  const integer = max => n => Number.isInteger(n) && n >= 0 && n <= max;

  function numbers(text, label, max = maxSeed, allowEmpty = false) {
    const limit = Math.min(100, max + 1);
    const tokens = text.trim().split(/[,，]/).map(t => t.trim());
    if (allowEmpty && tokens.length === 1 && !tokens[0]) return [];
    const values = tokens.map(Number);
    if (values.length > limit || tokens.some(t => !/^\d+$/.test(t)) ||
        !values.every(integer(max)) || new Set(values).size !== values.length) {
      throw Error(`${label}请填写 0–${max} 的整数，用逗号分隔，最多 ${limit} 个且不能重复。`);
    }
    return values;
  }

  function budget(p) {
    // K19 and M2 use the same columns. Ridge has no model-seed variation.
    const variants = p.groups.length + p.k.filter(k => k !== 19).length +
      Number(p.interaction) + (p.drop || []).length;
    const repeats = p.models.reduce((n, m) => n + (m === 'ridge' ? 1 : p.model_seeds.length), 0);
    return {variants, repeats, fits: variants * repeats * p.folds * p.split_seeds.length};
  }

  function validate(p) {
    if (!p || p.schema !== 'mlbench.pilot/1' || fields.some(k => !Object.hasOwn(p, k)) ||
        Object.keys(p).some(k => k !== 'drop' && !fields.includes(k))) {
      throw Error('实验计划字段或版本不符。');
    }
    if (!Number.isInteger(p.folds) || p.folds < 3 || p.folds > 10) throw Error('折数须为 3 至 10 的整数。');
    if (typeof p.interaction !== 'boolean') throw Error('交互项开关须为布尔值。');
    function list(values, label, limit, allowed, empty = false) {
      if (!Array.isArray(values) || values.length > limit || (!empty && !values.length) ||
          new Set(values).size !== values.length || ![...values].every(allowed)) {
        throw Error(`请检查${label}是否缺失、重复或越界。`);
      }
    }
    list(p.split_seeds, '划分种子', 100, integer(maxSeed));
    list(p.model_seeds, '模型种子', 100, integer(maxSeed));
    list(p.models, '回归模型', 3, v => ['ridge', 'gbr', 'rf'].includes(v));
    list(p.k, '结构描述符数量', 20, integer(19), true);
    list(p.groups, '特征组', 4, v => ['M1', 'M1-Test', 'M1-Process', 'M2'].includes(v));
    if (Object.hasOwn(p, 'drop')) list(p.drop, '删除列', 33, integer(32), true);
    if (!p.groups.includes('M2')) throw Error('必须保留全量对照 M2。');
    if (budget(p).fits > 4000) throw Error('单次最多 4000 次拟合，请减少实验组合。');
    return structuredClone(p);
  }

  function fromPlan(p) {
    const plan = validate(p);
    const blocks = {
      features: plan.interaction,
      ablation: plan.k.length > 0 || plan.groups.length > 1 || (plan.drop || []).length > 0,
      seeds: plan.split_seeds.length > 1 || plan.model_seeds.length > 1,
    };
    return {plan, blocks};
  }

  function compile({plan, blocks}) {
    if (!blocks || ['features', 'ablation', 'seeds'].some(k => typeof blocks[k] !== 'boolean')) {
      throw Error('请检查积木开关。');
    }
    // Only the effective settings reach the server. Leave dormant values intact
    // in the draft, so reattaching a block restores its previous settings.
    const p = {...plan, interaction: blocks.features};
    if (!blocks.ablation) {
      p.k = [];
      p.groups = ['M2'];
      delete p.drop;
    }
    if (!blocks.seeds) {
      for (const key of ['split_seeds', 'model_seeds']) {
        if (Array.isArray(p[key])) p[key] = p[key].slice(0, 1);
      }
    }
    return validate(p);
  }

  function fast(p) {
    return validate({...p, folds: 3, k: [0, 3, 9, 19], models: ['ridge', 'gbr'],
      split_seeds: [11, 29], model_seeds: [7, 19]});
  }

  globalThis.TgPlan = Object.freeze({fromPlan, compile, budget, numbers, fast});
})();
