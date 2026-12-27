'use strict';
const $ = id => document.getElementById(id);
const names = {ridge: '岭回归', gbr: '梯度提升树', rf: '随机森林'};
const groups = {M1:'M1 · 结构与配方', 'M1-Test':'M1 加测试方式', 'M1-Process':'M1 加工艺', M2:'M2 · 全部 33 列'};
const checked = id => [...$(id).querySelectorAll('input:checked')].map(e => e.value);
const fmt = (v,n=2) => v == null ? '—' : v.toFixed(n);
const delta = v => (v > 0 ? '+' : '') + fmt(v,3);
const set = (id,t) => {$(id).textContent = t;};
const show = (id,yes) => {$(id).hidden = !yes;};
let config, current, output, plotURL, selected, working = false;
function notify(message='', error=false) {
  $('message').classList.toggle('error',error);
  set('message',message);
}
function download(name, data) {
  const a=document.createElement('a');
  a.download=name;
  a.href=URL.createObjectURL(data);
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(()=>URL.revokeObjectURL(a.href),5000);
}
async function post(action, payload) {
  const res=await fetch('/api/tg/'+action,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
  if (!res.ok) throw Error((await res.json()).error || '服务暂不可用。');
  return action==='export' ? res.blob() : res.json();
}
function list(id, labels) {
  for (const [v,label] of Object.entries(labels)) {
    const box=document.createElement('input'), el=document.createElement('label');
    box.type='checkbox';box.value=v;box.disabled=v==='M2';
    el.className='check';el.append(box,label);$(id).append(el);
  }
}
function apply(p) {
  $('splitSeeds').value=p.split_seeds.join(', ');
  $('modelSeeds').value=p.model_seeds.join(', ');
  $('folds').value=p.folds;$('ks').value=p.k.join(', ');$('cross').checked=p.interaction;
  for(const [id,values] of [['models',p.models],['groups',p.groups],['drops',(p.drop||[]).map(String)]]) {
    for(const box of $(id).querySelectorAll('input')) box.checked=values.includes(box.value);
  }
  update();
}
function preset() {
  const p=config.default;
  apply($('preset').value==='full'?p:{...p,folds:3,k:[0,3,9,19],models:['ridge','gbr'],split_seeds:[11,29],model_seeds:[7,19]});
}
function numbers(id,label,max=4294967295) {
  const s=$(id).value.trim();
  if (!s && id==='ks') return [];
  const arr=s.split(/[,，]/).map(x=>x.trim());
  if (arr.some(n=>!/^\d+$/.test(n)||Number(n)>max) || arr.length>100 || new Set(arr.map(Number)).size!==arr.length)
    throw Error(label+' 请填写不重复的整数，范围 0–'+max+'，用逗号分隔，最多 '+Math.min(100,max+1)+' 个。');
  return arr.map(Number);
}
function readPlan() {
  const p={schema:config.default.schema, split_seeds:numbers('splitSeeds','划分种子'),
    model_seeds:numbers('modelSeeds','模型种子'),folds:Number($('folds').value),models:checked('models'),
    k:numbers('ks','结构描述符数量',19),groups:checked('groups'),interaction:$('cross').checked};
  const drop=checked('drops').map(Number);
  if (drop.length) p.drop=drop;
  if (!p.models.length) throw Error('请至少选择一个模型。');
  return p;
}
function budget(p) {
  const variants=p.groups.length+p.k.filter(k=>k!==19).length+Number(p.interaction)+(p.drop||[]).length;
  const repeats=p.models.reduce((s,m)=>s+(m==='ridge'?1:p.model_seeds.length),0);
  return {variants,repeats,fits:variants*repeats*p.folds*p.split_seeds.length};
}
function cards(id, entries) {
  $(id).replaceChildren();
  for(const [label,n] of entries) {
    const el=document.createElement('div'),text=document.createElement('small'),b=document.createElement('b');
    text.textContent=label;b.textContent=n;el.append(text,b);$(id).append(el);
  }
}
function intro(p,variants,repeats,fits) {
  cards('counts',[['预计拟合次数',fits.toLocaleString('en-US')],['特征方案',variants],['模型种类',p.models.length]]);
  set('formula',`${p.split_seeds.length} 次划分 × ${p.folds} 折 × ${variants} 种输入 × ${repeats} 个模型实例`);
  $('preview').replaceChildren();
  const lines=[
    ['相同划分，比较模型',p.models.map(m=>names[m]).join('、'),p.models.length+' 种'],
    ['特征组对照',p.groups.join(' / '),p.groups.length+' 组'],
    ['结构描述符数量',p.k.length?'k = '+p.k.join('、')+'，全量与 M2 合并':'不扫描',p.k.filter(k=>k!==19).length+' 组新增'],
    ['单独删除一列',(p.drop||[]).map(i=>config.columns[i]).join('、')||'未选择',(p.drop||[]).length+' 组'],
    ['派生特征',p.interaction?'保留全部输入，并加入 CHS × R':'保留原表',p.interaction?'34 列':'关闭']
  ];
  for (const [i,[name,hint,value]] of lines.entries()) {
    const line=document.createElement('div');
    line.className='line';
    line.innerHTML='<i></i><div><b></b><small></small></div><strong></strong>';
    for(const [sel,val] of [['i',i+1],['b',name],['small',hint],['strong',value]]) line.querySelector(sel).textContent=val;
    $('preview').append(line);
  }
}
function update() {
  if (working) return;
  output=null;current=null;
  if (plotURL) URL.revokeObjectURL(plotURL);
  $('app').classList.remove('active');
  show('after',false);show('comparison',false);show('before',true);show('during',false);
  set('chartTitle','实验计划');set('badge','待运行');notify();
  const paper=$('source').value==='paper';
  set('origin',paper?'论文补充表 · 仅原始记录 · 按基础输入分组':'模拟数据 · 60 个虚构配方 · 每组两种测试方式');
  show('pick',paper);
  set('fileState',!$('workbook').files.length?'请使用未另存的原始工作簿。':'运行前会校验工作簿版本。');
  set('dropTitle','逐列删除 · '+checked('drops').length+' 项');
  $('widths').replaceChildren();
  try {
    const p=readPlan(),{variants,repeats,fits}=budget(p);
    for (const k of p.k) {
      const chip=document.createElement('span');chip.textContent=(k+14)+' 列';$('widths').append(chip);
    }
    intro(p,variants,repeats,fits);
    if (fits>config.maxFits) throw Error('本轮超过 '+config.maxFits+' 次拟合，请减少组合。');
    current=p;set('run','运行实验 · '+fits.toLocaleString('en-US'));
  } catch (err) {
    show('before',false);notify(err.message,true);set('badge','需调整');set('run','运行实验');
  }
  for (const id of ['run','zip','save']) $(id).disabled=!current;
  if (current) {
    const v=config.versions, missing=Object.entries(v).some(([k,value])=>!value&&(paper||k!=='openpyxl'));
    if (missing || /^0\.|^1\.[0-5](\.|$)/.test(v['scikit-learn'])) {
      notify('本机缺少兼容的实验依赖。请按说明安装后刷新，或直接下载代码包。',true);
      $('run').disabled=true;
    }
  }
}
function asset(name,type) {
  return new Blob([Uint8Array.from(atob(output.files[name]),ch=>ch.charCodeAt(0))],{type});
}
function details(row) {
  const panel=$('detail');
  panel.replaceChildren();
  const pairs=output.paired.filter(x=>x.model===row.model && x.variant===row.variant);
  const title=document.createElement('b');
  title.textContent=row.label+'　·　MAE '+fmt(row.mae)+' K　·　高温 RMSE '+fmt(row.high)+' K';
  panel.append(title);
  const table=document.createElement('table');
  table.innerHTML='<thead><tr><th>划分种子</th><th>当前</th><th>参照</th><th>Δ / K</th></tr></thead>';
  for (const r of pairs) {
    const tr=table.insertRow(-1);
    for(const v of [r.split_seed,fmt(r.rmse),fmt(r.ref_rmse),delta(r.delta_rmse)]) tr.insertCell().textContent=v;
  }
  panel.append(table);
  const d=document.createElement('details'),sum=document.createElement('summary'),ol=document.createElement('ol');
  sum.textContent='查看每一折的实际输入列';
  for(const [s,folds] of output.selections.entries()) for(const f of folds) {
    const li=document.createElement('li');
    const cols=f.indices[row.variant].map(i=>output.meta.columns[i]);
    li.textContent=`种子 ${current.split_seeds[s]} · 第 ${f.fold+1} 折　${cols.join('、')}`;
    ol.append(li);
  }
  d.append(sum,ol);panel.append(d);
  const scores=output.scores.filter(x=>x.model===row.model && x.variant===row.variant);
  const repeat=document.createElement('details'),head=document.createElement('summary'),lst=document.createElement('ol');
  head.textContent='查看每个模型种子的折外分数';
  for(const r of scores) {
    const li=document.createElement('li');
    li.textContent=`划分 ${r.split} · 模型 ${r.seed??'确定性'}　RMSE ${fmt(r.rmse,3)} K · R² ${fmt(r.r2,3)}`;
    lst.append(li);
  }
  repeat.append(head,lst);panel.append(repeat);
}
function tableView() {
  const rows=output.summary.filter(r=>r.model===$('algorithm').value);
  const chosen=rows.find(r=>r.variant===selected) || rows.find(r=>r.variant==='M1-Test') || rows[0];
  selected=chosen.variant;
  cards('metrics',[['RMSE / K',fmt(chosen.rmse)],['R²',fmt(chosen.r2,3)],['改善的划分',chosen.variant===chosen.reference?'—':chosen.improved_splits+'/'+chosen.splits]]);
  set('chartTitle',names[chosen.model]+' · '+chosen.label);
  $('table').replaceChildren();
  for (const r of rows) {
    const tr=$('table').insertRow(),b=document.createElement('button');
    if (r===chosen) tr.className='chosen';
    b.textContent=r.variant+' · '+r.label;b.setAttribute('aria-pressed',String(r===chosen));
    b.onclick=()=>{selected=r.variant;tableView();$('table').querySelector('.chosen button').focus({preventScroll:true});};
    tr.insertCell().append(b);
    for (const v of [r.n_features,fmt(r.rmse),fmt(r.r2,3),r.reference,delta(r.delta_rmse)]) tr.insertCell().textContent=v;
  }
  details(chosen);
}
function render() {
  show('before',false);show('during',false);show('after',true);show('comparison',true);
  const meta=output.meta;
  set('origin',`${meta.source==='synthetic'?'虚构样本':'论文补充表'} · ${meta.samples} 条记录 · ${meta.groups} 组 · 高温区 ${meta.high_Tg} 条 · ${meta.fits} 次拟合`);
  set('badge','已逐行复核');set('run','重新运行');
  $('algorithm').replaceChildren(...current.models.map(m=>new Option(names[m],m)));
  if (current.models.includes('gbr')) $('algorithm').value='gbr';
  selected=null;tableView();
  plotURL=URL.createObjectURL(asset('ablation.svg','image/svg+xml'));$('plot').src=plotURL;
  $('downloads').replaceChildren();
  for(const [label,name,type] of [['实验报告','report.html','text/html'],['消融图 SVG','ablation.svg','image/svg+xml'],['指标 CSV','summary.csv','text/csv'],['配对 CSV','paired.csv','text/csv']]) {
    const btn=document.createElement('button');btn.textContent=label;
    btn.onclick=()=>download(name,asset(name,type));$('downloads').append(btn);
  }
}
async function run() {
  if(!current||working) return;
  const payload={plan:current,source:$('source').value}, file=$('workbook').files[0];
  if (payload.source==='paper' && (!file||file.size!==31551)) {
    notify('请选择未修改的论文原版 XLSX。没有使用模拟数据代替。',true);$('workbook').focus();return;
  }
  const locked=[...document.querySelectorAll('aside input,aside select,header button,#preset,#run')].filter(el=>!el.disabled);
  working=true;notify();locked.forEach(el=>el.disabled=true);
  show('before',false);show('after',false);show('comparison',false);show('during',true);
  set('badge','运行中');set('chartTitle','分组交叉验证');$('app').classList.add('active');
  if (matchMedia('(max-width:780px)').matches) $('run').scrollIntoView({block:'start'});
  const start=Date.now();
  const tick=()=>set('elapsed',budget(current).fits+' 次拟合 · 已用 '+Math.round((Date.now()-start)/1000)+' 秒');
  tick();const timer=setInterval(tick,1000);
  try {
    if (payload.source==='paper') {
      const bytes=new Uint8Array(await file.arrayBuffer());
      payload.workbook=btoa(String.fromCharCode(...bytes));
    }
    output=await post('run',payload);
    if (plotURL) URL.revokeObjectURL(plotURL);
    render();
  } catch (err) {
    show('during',false);show('before',true);set('chartTitle','实验计划');set('badge','未完成');
    notify(err.message,true);
  } finally {
    clearInterval(timer);working=false;locked.forEach(el=>el.disabled=false);
  }
}
async function init() {
  const local=/^https?:$/.test(location.protocol)&&['127.0.0.1','localhost'].includes(location.hostname);
  config=local?await (await fetch('/api/tg/config')).json():{enabled:false};
  notify();
  if (!config.enabled) {
    show('offline',true);
    for (const b of document.querySelectorAll('header button')) b.disabled=true;
    return;
  }
  show('app',true);
  list('models',names);list('groups',groups);list('drops',config.columns);
  $('folds').replaceChildren(...[3,4,5,6,7,8,9,10].map(n=>new Option(n+' 折',n)));
  $('source').value='demo';$('preset').value='fast';
  set('versions',Object.entries(config.versions).map(([k,v])=>k+' '+(v||'未安装')).join(' · '));
  for (const el of document.querySelectorAll('aside input,aside select')) el.addEventListener('input',()=>{
    if(!['source','workbook'].includes(el.id)) $('preset').value='custom';
    if (el.id==='source' && el.value==='demo') $('workbook').value='';
    update();
  });
  $('algorithm').onchange=tableView;
  $('preset').onchange=preset;
  $('run').onclick=run;
  $('save').onclick=()=>download('plan.json',new Blob([JSON.stringify(current,null,2)],{type:'application/json'}));
  $('zip').onclick=async()=>{
    try {download('tg-reproduce.zip',await post('export',{plan:current,source:$('source').value}));}
    catch (err) {notify(err.message,true);}
  };
  $('load').onclick=()=>$('planFile').click();
  $('planFile').onchange=async()=>{
    const file=$('planFile').files[0];
    if(!file||working) return;
    try {
      if(file.size>16384) throw Error('请选择 16 KB 以内的实验计划。');
      const p=JSON.parse(await file.text());
      // Validate even hidden or unexpected fields using the same server-side contract.
      await post('export',{plan:p,source:$('source').value});
      if (working) return;
      $('preset').value='custom';apply(p);
      notify('计划已导入，数据来源保持当前选择。');
    } catch(e) {notify(e.message,true);}
    finally {$('planFile').value='';}
  };
  preset();
}
init().catch(()=>notify('本机配置读取失败，请确认服务已启动并刷新。',true));
