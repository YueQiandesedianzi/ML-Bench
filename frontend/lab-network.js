// Only attached to the same-origin lab iframe. The standalone V5 page and
// downloadable HTML retain their browser-only training and export behavior.
(() => {
  'use strict';
  if (!window.frameElement || !window.parent.MLBenchLab) return;

  const fingerprints = new WeakMap();
  let pending = 0;
  function loading() {
    pending++;
    return () => { pending--; };
  }
  const busy = () => !!p5.worker || !!pending;
  function checkIdle() {
    if (busy()) throw Error('网络正在训练、归档或载入，请稍后再切换。');
  }

  async function register(checkpoint, recipe) {
    // Include layer IDs, order, type and dimensions in addition to the tensor
    // values. Never match weights based on display names or other branches.
    const bytes = new TextEncoder().encode(p5signature(recipe));
    const size = recipe.blocks.reduce((n,b) => n + checkpoint[b.id].length, 0);
    const data = new DataView(new ArrayBuffer(bytes.length + 8*size));
    new Uint8Array(data.buffer).set(bytes);
    let offset = bytes.length;
    for (const b of recipe.blocks) {
      for (const v of checkpoint[b.id]) {
        data.setFloat64(offset, v, true);
        offset += 8;
      }
    }
    const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', data.buffer));
    const fingerprint = [...digest].map(v => v.toString(16).padStart(2,'0')).join('');
    fingerprints.set(checkpoint, fingerprint);
    return fingerprint;
  }

  function capture(tab) {
    const recipe = p5recipe(p5.r);
    let start = null;
    if (p5.start) {
      const fingerprint = p5.start.missing ? p5.start.fingerprint : fingerprints.get(p5.start.checkpoint);
      if (!fingerprint) throw Error('请重新载入起始权重。');
      start = {name:p5.start.name, fingerprint};
    }
    return {canvas:'network', source:'demo', model:'pipeline',
      variant:'stage-' + recipe.stages.length, tab, plan:{recipe, start}};
  }

  function snapshot() {
    checkIdle();
    if (dlPage === 'flow') return capture(modal.open && $('.p5results') ? 'results' : 'flow');
    return {canvas:'architecture', source:'demo', model:dlModel, tab:dlPage, variant:dlPage,
      plan:{config:dlValidate(dlNow()), chart:dlChart, series:dlS, theme:dlTheme, advanced:dlAdv}};
  }

  async function record(data) {
    const finish = loading();
    try {
      const snap = capture('results');
      const stages = data.stages.map(({before, train, val, pred, checkpoint}) =>
        ({before, train, val, pred, checkpoint}));
      const saved = await window.LabBridge.save(snap, {initial:p5.start?.checkpoint || null, stages});
      stages.forEach((s,i) => fingerprints.set(s.checkpoint, saved.stages[i].fingerprint));
    } finally {
      finish();
    }
  }

  function reset() {
    checkIdle();
    // The card library is user-managed and independent of any run.
    Object.assign(p5, {r:p5root(), sel:1, past:[], result:null, start:null, tab:'base', view:0,
      choice:null, how:null, editCard:[], edit:0, draftTitle:'', next:''});
    for (const model of Object.keys(DL)) dlSaved[model] = dlSeed(model);
    dlModel = 'transformer';
    dlPage = 'flow';
    dlChart = 'epoch';
    dlS = 0;
    dlSet = '常用';
    dlAdv = false;
    dlOldView = 'map';
    dlTheme = 'ocean';
  }

  function readWeights(result, key, name) {
    if (!result?.meta?.weightKeys?.includes(key)) return null;
    const checkpoint = JSON.parse(atob(result.files[key + '.json']));
    const start = p5weightCheck({schema:'MLBench.Weights/1', signature:p5signature(p5.r),
      name, checkpoint}, p5.r);
    fingerprints.set(start.checkpoint, key);
    return start;
  }

  function restore(snap, result, ancestor) {
    // The bridge has reset all active and dormant canvases before dispatch.
    const plan = snap.plan;
    if (snap.canvas === 'architecture') {
      const config = dlValidate(plan.config);
      dlModel = config.model;
      dlSaved[dlModel] = config;
      dlPage = snap.tab;
      dlAdv = plan.advanced;
      dlSet = dlTop.includes(dlModel) ? '常用' : DL[dlModel][1];
      dlChart = plan.chart;
      dlS = plan.series;
      dlTheme = plan.theme;
    } else {
      p5.r = p5recipe(plan.recipe);
      p5.sel = Math.min(1,p5.r.blocks.length-2);
      if (plan.start) {
        const {name, fingerprint} = plan.start;
        p5.start = readWeights(result, fingerprint, name) || readWeights(ancestor, fingerprint, name)
          || {name, fingerprint, missing:true};
      }
      if (result && result.meta.canvas === 'network') {
        p5.result = {stages:result.stages.map(stage => {
          const weights = readWeights(result, stage.fingerprint, '阶段权重');
          if (!weights) throw Error('找不到该阶段的权重。');
          return {...stage, checkpoint:weights.checkpoint};
        })};
        p5.view = p5.result.stages.length-1;
      }
    }
    close();
    view = 'deep';
    sheet = closed = false;
    filter = query = '';
    paint();
    if (p5.result && snap.tab === 'results') p5results();
    if (p5.start?.missing) notice('该草稿使用外部权重。请重选原件，或明确改为随机初始化。');
  }

  window.LabNetwork = Object.freeze({busy, loading, register, record, snapshot, reset, restore});
})();
