// Standalone CPU demo. All model state is local to one call.
// Arrays in a checkpoint follow layer parameter order, never optimizer state.
function runP5(config) {
  'use strict';
  const {blocks, stages, seed = 42, checkpoint = null} = config || {};
  const L = 24, batchSize = 8, validationLength = 24;
  const requireP5 = (condition, message) => { if (!condition) throw new Error(message); };
  const vector = n => new Float64Array(n);
  const randStream = key => () => {
    key = (Math.imul(key, 1664525) + 1013904223) >>> 0;
    return key / 4294967296;
  };
  requireP5(Number.isSafeInteger(seed), '随机种子应是整数。');
  requireP5(Array.isArray(blocks) && blocks.length >= 1 && blocks.length <= 12, '演示支持 1 至 12 个积木，末尾为预测头。');
  requireP5(Array.isArray(stages) && stages.length >= 1 && stages.length <= 12, '演示支持 1 至 12 个训练阶段。');
  const random = randStream(seed);
  const known = new Set();
  let channels = 1;
  const layers = blocks.map((b, index) => {
    requireP5(b && (typeof b.id === 'string' || Number.isSafeInteger(b.id)), '缺少积木编号。');
    const {id, kind} = b, key = String(id);
    requireP5(key.length > 0 && key.length <= 128 && !known.has(key), '积木编号为空、重复或过长。');
    known.add(key);
    requireP5(['conv','dense','gru','tanh','relu','head'].includes(kind), '目前只能训练演示支持的积木。');
    requireP5((index === blocks.length - 1) === (kind === 'head'), '预测头只能出现一次且必须在末尾。');
    const f = channels, w = kind === 'head' ? 1 : ['relu','tanh'].includes(kind) ? f : b.width;
    if (!['relu','tanh','head'].includes(kind)) requireP5([4,8,16].includes(w), '积木宽度仅支持 4、8、16。');
    const count = kind === 'gru' ? 3 * (f + w + 2) * w :
      kind === 'conv' ? (3 * f + 1) * w : ['dense','head'].includes(kind) ? (f + 1) * w : 0;
    const a = vector(count), n = kind === 'head' ? 1 : L * w;
    if (checkpoint !== null) {
      const raw = checkpoint && Object.hasOwn(checkpoint, id) && checkpoint[id];
      requireP5(Array.isArray(raw) && raw.length === count, '载入权重失败，请核对积木编号、顺序和维度。');
      for (let j = 0; j < count; j++) {
        requireP5(Number.isFinite(raw[j]), '载入的权重必须全部为有限数值。');
        a[j] = raw[j];
      }
    } else if (count) {
      const fanIn = kind === 'conv' ? f*3 : f;
      const weightN = kind === 'gru' ? 3*w*(f+w) : fanIn*w;
      const bound = kind === 'gru' ? 1 / Math.sqrt(w) : Math.sqrt(6 / (fanIn+w));
      for (let j = 0; j < weightN; j++) a[j] = (2*random()-1)*bound;
      if (kind === 'conv' || kind === 'dense') a.fill(0.01, weightN);
    }
    channels = w;
    return {id,kind,f,w,count,a,g:vector(count),m:vector(count),v:vector(count),
      y:vector(n),dy:vector(n),cache:vector(kind === 'gru' ? n*4 : 0)};
  });
  if (checkpoint !== null) requireP5(Object.keys(checkpoint).length === layers.length, '权重文件与当前积木数不一致。');
  const counts = Object.fromEntries(layers.map(b => [b.id,b.count]));
  const total = layers.reduce((s,b) => s+b.count,0);
  const plans = stages.map(s => {
    requireP5(s && (s.source === 'pre' || s.source === 'target'), '请选择源域或目标域数据。');
    requireP5(Number.isInteger(s.epochs) && s.epochs >= 1 && s.epochs <= 500, '每个阶段的轮数应在 1 至 500 之间。');
    requireP5(Number.isFinite(s.lr) && s.lr > 0 && s.lr <= 1, '学习率应大于 0 且不超过 1。');
    requireP5(Array.isArray(s.train), '请选择要更新的积木。');
    const ids = new Set(s.train.map(String));
    requireP5(ids.size === s.train.length && [...ids].every(id => known.has(id)), '更新范围包含重复或不存在的积木。');
    const first = layers.findIndex(b => b.count && ids.has(String(b.id)));
    requireP5(first >= 0, '本阶段没有可更新的参数，请解冻至少一个带参数的积木。');
    return {...s, ids, first};
  });

  // Distinct synthetic series and fixed time boundaries. Targets at time t never
  // occur in their input [t-24,t). Earlier validation observations are available
  // as history for a rolling, one-step-ahead forecast.
  function dataset(target) {
    const rnd = randStream(target ? 917 : 531);
    const n = target ? 32 : 96;
    const signal = Float64Array.from({length:L+n+validationLength}, (_,i) => {
      const a = target ? 0.91 : 0.35, b = target ? 1.47 : 0.28;
      return (target ? 0.24 : 0) + (target ? 0.78 : 0.85)*Math.sin(2*Math.PI*i/(target ? 27 : 25) + a)
             + 0.20*Math.sin(2*Math.PI*i/(target ? 12 : 10) + b) + 0.04*(rnd()-.5);
    });
    const rows = Array.from({length:n+validationLength},(_,i) => ({x:signal.subarray(i,i+L),y:signal[i+L]}));
    return {train:rows.slice(0,n), val:rows.slice(n)};
  }
  const pools = {pre:dataset(false), target:dataset(true)};
  const sigmoid = x => 1 / (1 + Math.exp(-x));
  function forwardGRU(b,x) {
    const {f,w,a,y,cache} = b;
    const hh = 3*w*f, bi = hh + 3*w*w, bh = bi + 3*w, side = 3*w;
    for (let t = 0; t < L; t++) {
      const start = t*w, q = 4*start, prev = start-w;
      for (let i = 0; i < side; i++) {
        let v = a[bi+i], h = a[bh+i];
        for (let j = 0; j < f; j++) v += a[i*f+j]*x[t*f+j];
        if (t) for (let j = 0; j < w; j++) h += a[hh+i*w+j]*y[prev+j];
        if (i < 2*w) cache[q+i] = sigmoid(v+h);
        else {
          const k = i-2*w, r = cache[q+k], z = cache[q+w+k];
          const candidate = Math.tanh(v+r*h);
          cache[q+i] = candidate;
          cache[q+i+w] = h;
          y[start+k] = (1-z)*candidate + (t ? z*y[prev+k] : 0);
        }
      }
    }
  }
  function forward(x0) {
    let x = x0;
    for (const b of layers) {
      const {kind,f,w,a,y} = b;
      if (kind === 'gru') forwardGRU(b,x);
      else if (kind === 'head') {
        let value = a[f];
        for (let j = 0; j < f; j++) value += a[j]*x[(L-1)*f+j];
        y[0] = value;
      } else if (kind === 'relu' || kind === 'tanh') {
        for (let i = 0; i < y.length; i++) y[i] = kind === 'relu' ? Math.max(0,x[i]) : Math.tanh(x[i]);
      } else {
        const K = kind === 'conv' ? 3 : 1, pad = K === 3 ? 1 : 0;
        for (let t = 0; t < L; t++) for (let i = 0; i < w; i++) {
          let v = a[K*f*w+i];
          for (let k = 0; k < K; k++) {
            const s = t+k-pad;
            if (s < 0 || s >= L) continue;
            for (let j = 0; j < f; j++) v += a[(i*f+j)*K+k]*x[s*f+j];
          }
          y[t*w+i] = Math.max(0,v);
        }
      }
      x = y;
    }
    return x[0];
  }
  function backwardGRU(b,x,dx) {
    const {f,w,a,y,g,dy,cache} = b;
    const hh = 3*w*f, bi = hh + 3*w*w, bh = bi + 3*w;
    for (let t = L-1; t >= 0; t--) {
      const start = t*w, q = 4*start, prev = start-w;
      for (let i = 0; i < w; i++) {
        const r = cache[q+i], z = cache[q+w+i], n = cache[q+2*w+i], h = cache[q+3*w+i];
        const up = dy[start+i], dn = up*(1-z)*(1-n*n);
        const dr = dn*h*r*(1-r), dz = up*((t ? y[prev+i] : 0)-n)*z*(1-z);
        if (t) dy[prev+i] += up*z;
        for (let k = 0; k < 3; k++) {
          const row = k*w+i, gx = k === 0 ? dr : k === 1 ? dz : dn, gh = k === 2 ? gx*r : gx;
          g[bi+row] += gx; g[bh+row] += gh;
          for (let j = 0; j < f; j++) {
            g[row*f+j] += gx*x[t*f+j];
            if (dx) dx[t*f+j] += gx*a[row*f+j];
          }
          if (t) for (let j = 0; j < w; j++) {
            g[hh+row*w+j] += gh*y[prev+j];
            dy[prev+j] += gh*a[hh+row*w+j];
          }
        }
      }
    }
  }
  // A frozen block still propagates the input gradient to any trainable
  // predecessor. Only a fully frozen prefix can be skipped.
  function backward(x0,error,first) {
    for (let i = first; i < layers.length; i++) layers[i].dy.fill(0);
    layers[layers.length-1].dy[0] = error;
    for (let n = layers.length-1; n >= first; n--) {
      const b = layers[n], {kind,f,w,a,y,g,dy} = b;
      const x = n ? layers[n-1].y : x0, dx = n > first ? layers[n-1].dy : null;
      if (kind === 'gru') backwardGRU(b,x,dx);
      else if (kind === 'head') {
        g[f] += error;
        for (let j = 0; j < f; j++) {
          g[j] += error*x[(L-1)*f+j];
          if (dx) dx[(L-1)*f+j] += error*a[j];
        }
      } else if (kind === 'relu' || kind === 'tanh') {
        if (dx) for (let i = 0; i < y.length; i++) dx[i] = dy[i]*(kind === 'relu' ? +(x[i]>0) : 1-y[i]*y[i]);
      } else {
        const K = kind === 'conv' ? 3 : 1, pad = K === 3 ? 1 : 0;
        for (let t = 0; t < L; t++) for (let i = 0; i < w; i++) {
          if (y[t*w+i] <= 0) continue;
          const v = dy[t*w+i];
          g[K*f*w+i] += v;
          for (let k = 0; k < K; k++) {
            const s = t+k-pad;
            if (s < 0 || s >= L) continue;
            for (let j = 0; j < f; j++) {
              const ix = (i*f+j)*K+k;
              g[ix] += v*x[s*f+j];
              if (dx) dx[s*f+j] += v*a[ix];
            }
          }
        }
      }
    }
  }
  function update(b,n,s,lr) {
    const {a,g,m,v} = b;
    const c1 = 1 - Math.pow(.9,s), c2 = 1 - Math.pow(.999,s);
    for (let i = 0; i < a.length; i++) {
      const d = g[i]/n;
      m[i] = .9*m[i]+.1*d;
      v[i] = .999*v[i]+.001*d*d;
      a[i] -= lr*(m[i]/c1)/(Math.sqrt(v[i]/c2)+1e-8);
    }
  }
  function evaluate(rows) {
    let s = 0;
    for (const r of rows) s += (forward(r.x)-r.y)**2;
    requireP5(Number.isFinite(s),'训练数值超出范围，请降低学习率或检查权重。');
    return Math.sqrt(s/rows.length);
  }
  const snapshot = () => Object.fromEntries(layers.map(b => [b.id,Array.from(b.a)]));
  function execute(plan) {
    const {source,epochs,lr,ids,first} = plan;
    const pool = pools[source];
    const trainable = layers.filter(b => b.count && ids.has(String(b.id)));
    const initial = snapshot(), before = evaluate(pool.val), order = pool.train.slice();
    const train = [], val = [];
    // Reinitialize the shuffle stream and Adam buffers at each stage, so
    // a separately loaded checkpoint is identical to continuation in this run.
    const rand = randStream(seed ^ 0x7a31ec2b);
    for (const b of layers) { b.m.fill(0); b.v.fill(0); }
    let step = 0;
    for (let epoch = 0; epoch < epochs; epoch++) {
      for (let i = order.length-1; i > 0; i--) {
        const j = Math.floor(rand()*(i+1));
        [order[i],order[j]] = [order[j],order[i]];
      }
      for (let i = 0; i < order.length; i += batchSize) {
        const end = Math.min(i+batchSize,order.length);
        for (const b of layers) b.g.fill(0);
        for (let j = i; j < end; j++) {
          const {x,y} = order[j];
          backward(x,forward(x)-y,first);
        }
        step++;
        for (const b of trainable) update(b,end-i,step,lr);
      }
      train.push(evaluate(pool.train)); val.push(evaluate(pool.val));
    }
    const drift = Object.fromEntries(layers.map(b => [b.id,Math.sqrt(b.a.reduce((s,v,i) => s+(v-initial[b.id][i])**2,0))]));
    const changed = layers.filter(b => b.a.some((v,i) => v !== initial[b.id][i])).map(b => b.id);
    requireP5(changed.every(id => ids.has(String(id))), '冻结校验失败。');
    requireP5(Object.values(drift).every(Number.isFinite),'参数变化超出数值范围。');
    return {source,epochs,lr,train,val,before,after:val[val.length-1],changed,drift,
      counts:{...counts},total,trainable:trainable.reduce((s,b) => s+b.count,0),
      nTrain:pool.train.length,nVal:pool.val.length,
      pred:pool.val.map(row => forward(row.x)),truth:pool.val.map(row => row.y),checkpoint:snapshot()};
  }
  const output = plans.map(execute);
  return {stages:output,checkpoint:output[output.length-1].checkpoint,counts,total};
}
self.onmessage = event => {
  try { self.postMessage({data: runP5(event.data)}); }
  catch (error) { self.postMessage({err: error.message}); }
};
