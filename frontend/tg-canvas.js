// V5's tabular experiment graph. The shell owns focus, pointer capture,
// navigation and the library. Only the compiled plan crosses the HTTP boundary.
const TgCanvas = (() => {
  'use strict';
  // Allow editing with the static V5 demo and the default read-only server.
  // Contract tests compare these public constants to workbench.tg_study.
  const defaults = {"schema": "mlbench.pilot/1", "split_seeds": [11, 29, 47, 71, 101], "model_seeds": [7, 19, 41], "folds": 5, "models": ["ridge", "gbr", "rf"], "k": [0, 3, 6, 9, 12, 15, 19], "groups": ["M1", "M1-Test", "M1-Process", "M2"], "interaction": true};
  const columns = ["CHS", "R", "poly_MW", "Aggregation steps_2stpes", "Aggregation steps_half stpes", "Aggregation steps_1stpes", "step1_temperature", "step2_temperature", "catalyst", "solvent", "Molding method_Casting", "Molding method_Vulcanization", "Test_methods_DSC", "Test_methods_DMA", "ploy_PEOE_VSA7", "ploy_PEOE_VSA10", "poly_Kappa3", "poly_ISF", "poly_NPR1", "poly_EState_VSA2", "iso_CH3", "iso_CH2", "iso_SP3", "iso_Aromatic_Rings", "iso_NPR2", "ce_CH", "ce_C", "ce_Molwt", "ce_RotBonds", "ce_Saturated_Rings", "ce_NPR1", "ce_HBA", "ce_EState_VSA4"];
  const nodes = {
    source: ['数据划分','Database','blue','按配方分组','数据集 xlsx 折数'],
    seeds: ['多随机种子','Dices','orange','划分与模型','seed 重复训练'],
    features: ['特征工程','SquareFunction','violet','加入 CHS × R','乘积 交互'],
    ablation: ['特征消融','Layers3','teal','数量、分组与删列','对照 k 扫描'],
    models: ['回归模型','Network','cyan','选择对照算法','训练'],
  };
  const optional = ['features','ablation','seeds'];
  const models = {ridge:'岭回归', gbr:'梯度提升树', rf:'随机森林'};
  const modelIcons = {ridge:['ChartSpline','blue'], gbr:['TreeDeciduous','teal'], rf:['Trees','orange']};
  const groups = {M1:'结构与配方', 'M1-Test':'加入测试方式', 'M1-Process':'加入工艺', M2:'全量参照'};
  const files = {
    'report.html':['实验报告','text/html','FileText'],
    'ablation.svg':['报告图 SVG','image/svg+xml','ImageDown'],
    'summary.csv':['指标 CSV','text/csv','Table2'],
    'paired.csv':['配对 CSV','text/csv','Columns2'],
  };
  const name = key => nodes[key]?.[0] || models[key];
  const text = value => escapeText(String(value));
  const display = (n,d=2) => n==null?'—':n.toFixed(d);
  const signed = n => (n>0?'+':'')+display(n,3);
  const fast = TgPlan.fast(defaults);
  const initial = (plan,preset) => ({
    ...TgPlan.fromPlan(plan), preset, raw:{
      split_seeds:plan.split_seeds.join(', '), model_seeds:plan.model_seeds.join(', '), k:plan.k.join(', ')
    }
  });
  let state = initial(fast,'fast'), source = 'demo', book = null, focus = 'ablation';
  let tab = 'build', visited = false, working = false, status = '', api, pending;
  let output = null, model, variant, plotMode='', started=0;
  // Bounded to the current tab. Keep the File reference separate from the
  // serializable plan, so neither the plan nor exported code includes data.
  const recent=[];
  let runId=0;
  function snapshot(){
    return {state:structuredClone(state),focus,source,book};
  }
  function restore(snap){
    state=structuredClone(snap.state);
    ({focus,source,book}=snap);
    if(!enabled(focus))focus='source';
    output=null;status='';tab='build';
  }
  // Imported plans may reorder fields. Preserve the order of seeds and models.
  const planKey=plan=>JSON.stringify(plan,Object.keys(plan).sort());
  function match(entry,plan){
    return entry.source===source&&entry.book===book&&entry.key===planKey(plan);
  }
  function rememberResult(plan,result){
    const i=recent.findIndex(r=>match(r,plan));
    if(i>=0)recent.splice(i,1);
    recent.unshift({...snapshot(),id:++runId,key:planKey(plan),result,model,variant,plotMode,
      time:new Date().toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit',second:'2-digit'})});
    if(recent.length>3)recent.pop();
  }
  function selectResult(r){
    output=r.result;
    ({model,variant,plotMode}=r);
  }
  function showHistory(){
    dialog('最近实验',`<div class="tgRecent">${recent.map(r=>{
      const m=r.result.meta, plan=r.state.plan;
      const row=r.result.summary.find(x=>x.model===r.model&&x.variant===r.variant);
      return `<section><div class="flex-b rowwrap"><strong>第 ${r.id} 轮 · ${r.source==='demo'?'模拟数据':'论文补充表'}</strong>
        <small>${r.time}</small></div>
        <p>${models[r.model]} · ${text(row.label)} · ${row.n_features} 列</p>
        <div class="flex-b rowwrap"><span><b>${display(row.rmse)} K</b> RMSE</span>
        ${btn('tgRestore','打开结果','MoveRight','soft tiny',`data-v="${r.id}"`)}</div>
        <small>${plan.folds} 折 · ${row.splits} 次划分 · ${m.fits} 次拟合</small></section>`;
    }).join('')}</div><small>本页保留最近 3 份不同的成功计划，刷新后清空。打开时同时恢复计划和数据来源。</small>`,
      btn('close','返回画布','','outline'));
  }
  const past = [];
  const active = () => view==='tg';
  const isPaper = () => source==='paper';
  const editable = key => optional.includes(key);
  const enabled = key => !editable(key)||state.blocks[key];
  const local = /^https?:$/.test(location.protocol) && ['127.0.0.1','localhost'].includes(location.hostname);
  // frameElement is null for a cross-origin parent. Only the same-origin lab
  // owns this bridge; a direct V5 visit keeps its original transport and history.
  const lab = local && window.frameElement && window.parent.MLBenchLab;
  const defaultModel = p => p.models.includes('gbr')?'gbr':p.models[0];
  const defaultVariant = p => p.k.some(k=>k!==19)?'M2':p.groups.includes('M1-Test')?'M1-Test':'M2';
  let branchVersion=0;
  function newBranch(){
    branchVersion++;
    recent.length=past.length=0;
  }
  if(lab)window.MLCanvas=Object.freeze({
    busy:()=>working,
    reset(){
      newBranch();
      visited=false;plotMode='';
      restore({state:initial(fast,'fast'),focus:'ablation',source:'demo',book:null});
    },
    snapshot(){
      if(!active())throw Error('请先回到 Tg 消融实验，再记录此步骤。');
      if(working)throw Error('请等待当前训练完成。');
      const plan=resolve();
      // No workbook, raw fields, dormant settings or previous runs are serialized.
      return {source,plan,tab,model:output?model:defaultModel(plan),variant:output?variant:defaultVariant(plan)};
    },
    restore(snap,result){
      if(working)throw Error('训练中，暂不能切换实验。');
      if(snap&&!['demo','paper'].includes(snap.source))throw Error('实验数据来源无效。');
      const next=initial(snap?snap.plan:fast,snap?'custom':'fast');
      const p=next.plan;
      if(!snap)result=null;
      if(result&&(result.meta.source!==(snap.source==='paper'?'jin_encoded_121':'synthetic')||
          result.meta.fits!==TgPlan.budget(p).fits||
          !result.summary.some(r=>r.model===snap.model&&r.variant===snap.variant))){
        throw Error('实验结果与当前方案不匹配。');
      }
      next.newAblation=!next.blocks.ablation;
      next.newSeeds=!next.blocks.seeds;
      newBranch();
      restore({state:next,focus:next.blocks.ablation?'ablation':'source',source:snap?.source||'demo',book:null});
      if(result){
        output=result;model=snap.model;variant=snap.variant;plotMode='';
        tab=['pairs','results'].includes(snap.tab)?snap.tab:'build';
        rememberResult(p,output);
      }
      if(!active()){view='tg';closed=false}
      sheet=false;query=filter='';close();paint();
    }
  });
  function checkService(){
    if(pending || api) return;
    if(!local){api={enabled:false};return}
    pending=fetch('/api/tg/config',{cache:'no-store'}).then(r=>r.json()).then(data=>{
      api=data;
      if(data.enabled && (JSON.stringify(data.columns)!==JSON.stringify(columns) ||
          data.default?.schema!==defaults.schema)) {
        api={enabled:false};status='本机服务与画布版本不同，请更新后刷新。';
      }
    }).catch(()=>{api={enabled:false}}).finally(()=>{
      pending=null;
      if(active()) update();
    });
  }
  function resolve(){
    const p={...state.plan}, raw=state.raw;
    if(state.blocks.ablation) p.k=TgPlan.numbers(raw.k,'描述符数量',19,true);
    if(state.blocks.seeds){
      p.split_seeds=TgPlan.numbers(raw.split_seeds,'划分种子');
      p.model_seeds=TgPlan.numbers(raw.model_seeds,'模型种子');
    }
    if(!p.models.length)throw Error('请至少选择一种回归模型。');
    return TgPlan.compile({...state,plan:p});
  }
  function remember(){
    past.push(snapshot());
    if(past.length>32)past.shift();
  }
  function invalidate(){
    output=null;status='';tab='build';state.preset='custom';
  }
  function modify(fn){
    if(working)return;
    remember();invalidate();fn();paint({keep:true});
  }
  // Seed strings and k are kept as typed. Invalid text stays editable and can
  // never silently run or export the last valid plan.
  function editText(el){
    const key=el.dataset.tgField;
    if(!key||working)return;
    if(!el.dataset.dirty){remember();el.dataset.dirty='1'}
    invalidate();state.raw[key]=el.value;
    const input = key==='k'? [19,true] : [];
    try{state.plan[key]=TgPlan.numbers(el.value,'',...input)}catch{/* resolve() displays the reason */}
    update();
  }
  function seedError(){
    if(!state.blocks.seeds)return '';
    try{
      TgPlan.numbers(state.raw.split_seeds,'划分种子');
      TgPlan.numbers(state.raw.model_seeds,'模型种子');
      return '';
    }catch(e){return e.message}
  }
  function revealEditor(){
    const el=$('.tgEditor'),scroll=$('.tgScroll');
    if(!el||!scroll)return;
    const bounds=el.getBoundingClientRect(),area=scroll.getBoundingClientRect();
    if(bounds.bottom>area.bottom||bounds.top<area.top)
      scroll.scrollTop+=bounds.top-area.top-10;
  }
  function open(key){
    if(!visited && key){
      state.blocks={features:false,ablation:false,seeds:false};
      state.preset='custom';
    }
    if(!active()){view='tg';closed=false}
    sheet=false;query=filter='';close();
    if(key)pick(key);else{tab='build';paint()}
  }
  function pick(key){
    if(!active())return open(key);
    // The editor sits below the graph on short phones. Reveal it after
    // repaint, including the early-return paths for newly inserted blocks.
    requestAnimationFrame(()=>{if(active())revealEditor()});
    if(working){paint({keep:true});return notice('本轮正在训练，完成后可更换积木')}
    sheet=false;query=filter='';tab='build';
    if(Object.hasOwn(models,key)){
      focus='models';
      if(!state.plan.models.includes(key))return modify(()=>state.plan.models.push(key));
    }else if(Object.hasOwn(nodes,key)){
      focus=key;
      if(!enabled(key))return modify(()=>{
        state.blocks[key]=true;
        // An imported baseline omits inactive settings. Give a newly added
        // block a useful starting point without changing an existing recipe.
        if(key==='ablation'&&state.newAblation){
          state.newAblation=false;
          state.raw.k=fast.k.join(', ');state.plan.k=fast.k.slice();
        }
        if(key==='seeds'&&state.newSeeds){
          state.newSeeds=false;
          for(const field of ['split_seeds','model_seeds']){
            const seq=state.plan[field];
            if(seq.length===1){
              seq.push(fast[field].find(v=>v!==seq[0]));
              state.raw[field]=seq.join(', ');
            }
          }
        }
      });
    }
    paint();
  }
  function brick(key,selected=false){
    const [title,icon,tone,desc]=nodes[key]||[models[key],...modelIcons[key],''];
    return `<button class="brick tgBrick" data-a="pick" data-v="tg-${key}" aria-pressed="${selected}" title="${selected?'查看':'加入'}${title}">${mark(icon,tone,20)}
      <span><b>${title}</b>${desc&&active()?'<small>'+desc+'</small>':''}</span>
      <span class="handle">${ic(selected?'Check':'GripVertical',18)}</span></button>`;
  }
  function group(q){
    const keys=optional.filter(k=>('tg '+nodes[k].join(' ')).toLowerCase().includes(q));
    if(!keys.length)return '';
    return `<section class="group tgGroup"><h3 class="grouphead">${active()?'实验设计':'Tg 消融实验'}<small>${active()?'拖入或点击':'拖入切换画布'}</small></h3>
      <div class="blockset">${keys.map(k=>brick(k,active()&&enabled(k))).join('')}</div></section>`;
  }
  function rows(){
    const q=query.toLowerCase().trim();
    const keys=Object.keys(models).filter(k=>(models[k]+' '+k+' 回归模型').includes(q));
    const html=group(q)+(keys.length?`<section class="group"><h3 class="grouphead">回归模型<small>可多选</small></h3>
      <div class="blockset">${keys.map(k=>brick(k,state.plan.models.includes(k))).join('')}</div></section>`:'');
    $('#blocks').innerHTML=html||`<div class="empty">没有匹配的积木${btn('clearFilter','清空搜索','','outline tiny')}</div>`;
  }
  function shelfUI(lib,old){
    lib.innerHTML=`<div class="libhead"><div class="flex-b"><h2 class="flex">${ic('Boxes',22)}积木库</h2>${ib('hideLib',small()?'X':'PanelRightClose','收起积木库')}</div>
      <label class="field">${ic('Search',18)}<input id="search" type="search" placeholder="搜索积木" aria-label="搜索积木" autocomplete="off"><kbd>/</kbd></label></div>
      <div id="blocks"></div><div class="tgBottom">${btn('tgBase','从全量基线开始','RotateCcw','outline',working?'disabled':'')}</div>`;
    $('#search').value=query;rows();$('#blocks').scrollTop=old;
  }
  function mast(){
    $('#mast').innerHTML=`<div class="brand flex"><div class="symbol mid">${ic('Blocks',25,2)}</div><span class="name">ML Bench</span>
      <button class="project" data-a="tgHelp">Tg 预测</button></div>
      ${seg('tgTab',[['build','积木画布','Workflow'],['results','实验结果','ChartLine'],['pairs','同折对照','Columns2']],tab,'views','消融实验视图')}
      <div class="endactions flex">${ib('tgUndo','Undo2','撤销编辑')}${ib('tgSave','Save','保存计划')}${ib('tgExport','Code2','导出 Python 代码包')}
      ${btn('tgRun',working?'训练中':'运行实验',working?'LoaderCircle':'Play','primary','disabled')}</div>`;
  }
  function nav(item){
    $('#nav').innerHTML=item('home','LayoutGrid','实验池')+item('deep','Blocks','积木组合')+
      item('tgOpen','ChartSpline','消融实验','active')+item('tgImport','FileUp','导入计划')+
      item('tgHelp','BookOpen','使用说明')+'<div class="grow"></div>'+item('library','Boxes','积木库','mobileOnly')+
      '<input type="file" id="tgPlanFile" accept=".json" hidden>';
  }
  const summary = (key,p) => {
    if(!enabled(key)){
      if(key==='seeds'&&p)return p.split_seeds[0]+' / '+p.model_seeds[0];
      return '点击或拖入';
    }
    switch(key){
      case 'source':return (isPaper()?'论文表':'模拟数据')+' · '+state.plan.folds+' 折';
      case 'features':return 'CHS × R';
      case 'ablation':return p?'新增 '+(TgPlan.budget(p).variants-Number(p.interaction)-1)+' 组':'检查配置';
      case 'seeds':return p?p.split_seeds.length+' 划分 × '+p.model_seeds.length+' 种子':'检查配置';
      case 'models':return state.plan.models.map(k=>({gbr:'GBR',ridge:'Ridge',rf:'RF'})[k]).join(' · ')||'未选择';
    }
  };
  function node(key,p){
    const [title,icon,tone]=nodes[key], on=enabled(key);
    return `<button class="tgNode ${on?'':'tgVacant'}" data-tg-node="${key}" data-a="tgSelect" data-v="${key}"
      aria-pressed="${on&&key===focus&&tab==='build'}" ${working?'disabled':''}>
      ${mark(on?icon:'Plus',on?tone:'gray',21)}<b>${title}</b><small>${summary(key,p)}</small></button>`;
  }
  function board(){
    // Feature engineering and ablations branch from the same M2 inputs.
    // Multi-seed repeats apply to every variant, including the baseline.
    return `<div id="tgBoard" aria-label="Tg 表格回归画布">
      ${node('source')}${ic('MoveRight',25)}${node('seeds')}
      <svg class="tgFork" viewBox="0 0 44 150" preserveAspectRatio="none" aria-hidden="true">
        <path d="M0 75H12Q22 75 22 65V12Q22 1 33 1H44 M0 75H12Q22 75 22 85V138Q22 149 33 149H44 M0 75H44"/></svg>
      <div class="tgAlternatives">${node('features')}<span class="tgBaseline">M2 · 全量 33 列</span>${node('ablation')}</div>
      <svg class="tgFork tgJoin" viewBox="0 0 44 150" preserveAspectRatio="none" aria-hidden="true">
        <path d="M0 75H12Q22 75 22 65V12Q22 1 33 1H44 M0 75H12Q22 75 22 85V138Q22 149 33 149H44 M0 75H44"/></svg>
      ${node('models')}
    </div>`;
  }
  function heading(){
    const preset=state.preset;
    return `<div class="flex-b rowwrap tgTitle"><div class="flex rowwrap"><h1>Tg 特征消融</h1>
      ${badge(isPaper()?'论文补充表':'模拟数据',isPaper()?'blue':'green')}</div>
      <div class="flex">${libButton()}${!lab&&recent.length?btn('tgHistory','最近实验','History','outline tiny',working?'disabled':''):''}<select id="tgPreset" aria-label="实验预设" ${working?'disabled':''}>
      ${[['fast','快速对照'],['full','完整实验'],['base','仅全量基线'],['custom','自定义']].map(([k,t])=>
        `<option value="${k}" ${k===preset?'selected':''} ${k==='custom'?'disabled':''}>${t}</option>`).join('')}</select></div></div>`;
  }
  function box(label,id,field){
    return `<label class="tgField">${label}<input type="text" id="${id}" autocomplete="off" maxlength="1400" data-tg-field="${field}" value="${text(state.raw[field])}"></label>`;
  }
  function checks(values,field){
    const chosen=state.plan[field]||[];
    return Object.entries(values).map(([k,label])=>{
      const checked=chosen.includes(field==='drop'?+k:k);
      return `<label class="tgCheck"><input type="checkbox" data-tg-list="${field}" value="${k}" ${checked?'checked':''} ${k==='M2'?'disabled':''}>${text(label)}</label>`;
    }).join('');
  }
  function options(){
    switch(focus){
      case 'source':return `<div class="tgFields"><label class="tgField">数据来源<select id="tgSource"><option value="demo">模拟数据 · 120 条</option><option value="paper" ${isPaper()?'selected':''}>论文原始记录 · 121 条</option></select></label>
        <label class="tgField">分组交叉验证<select id="tgFolds">${Array.from({length:8},(_,i)=>`<option value="${i+3}" ${state.plan.folds===i+3?'selected':''}>${i+3} 折</option>`).join('')}</select></label></div>
        ${isPaper()?`<div class="flex rowwrap">${btn('tgFile',book?'更换工作簿':'选择原版 XLSX','FileSpreadsheet','outline tiny')}<input id="tgWorkbook" type="file" hidden accept=".xlsx"><small>${book?'已选择文件，训练前校验原始版本':'仅在本机处理，不写入代码包'}</small></div>`:''}
        <p>按 22 列基础输入分组，同组样本始终一起留出。所有模型与方案共用同一批验证折。</p>`;
      case 'models':return `<div class="tgChecks">${checks(models,'models')}</div>
        <p>每种算法独立训练。岭回归每折只拟合一次，树模型按模型种子重复。</p>`;
      case 'seeds':return `<div class="tgFields">${box('划分种子','tgSplitSeeds','split_seeds')}${box('模型种子','tgModelSeeds','model_seeds')}</div>
        <p>逗号分隔。划分种子决定分组，模型种子控制树模型。移除后各保留第一个有效种子。</p>`;
      case 'features':return `<div class="tgMath"><b>CHS</b> × <b>R</b> ${ic('MoveRight')} <strong>新增 1 列</strong></div>
        <p>用全量 33 列和加入乘积项后的 34 列单独对照。其他消融分支保持原始输入。</p>`;
      case 'ablation':return `<div class="tgFields tgWidths">${box('保留前 k 个结构描述符','tgK','k')}
        <div><div class="tgLegend">对应总列数</div><div id="tgSizes"></div></div></div>
        <p>固定 14 列，按训练折内的 F 值排序。k 可取 0–19，留空关闭数量扫描。</p>
        <div class="tgChecks">${checks(groups,'groups')}</div>
        <details id="tgDropList"><summary>逐列删除 · ${state.plan.drop?.length||0} 项</summary>
        <div class="tgColumnTools"><label class="field">${ic('Search',17)}<input id="tgColumnSearch" type="search" placeholder="查找输入列" aria-label="查找输入列"></label>
        ${btn('tgClearDrop','清空选择','','outline tiny')}</div>
        <p>每次只删一列，与全量 M2 比较。</p><div class="tgColumns">${checks(columns,'drop')}<small id="tgColumnEmpty" hidden>没有匹配的输入列</small></div></details>`;
    }
  }
  function filterColumns(){
    const q=$('#tgColumnSearch').value.toLowerCase().trim();
    let n=0;
    for(const label of $$('.tgColumns label')){
      label.hidden=!label.textContent.toLowerCase().includes(q);
      if(!label.hidden)n++;
    }
    $('#tgColumnEmpty').hidden=!!n;
    $('.tgColumns').scrollTop=0;
  }
  function editor(){
    return `<section class="tgPanel tgEditor"><div class="flex-b"><h2 class="flex">${mark(nodes[focus][1],nodes[focus][2],19)}${name(focus)}</h2>
      ${editable(focus)?btn('tgRemove','移除积木','Minus','tiny outline',`data-v="${focus}"`):''}</div>
      <div id="tgError" role="alert" hidden></div>${options()}</section>`;
  }
  function asset(name){
    const bytes=Uint8Array.from(atob(output.files[name]),ch=>ch.charCodeAt(0));
    return new Blob([bytes],{type:files[name][1]});
  }
  function chosen(){
    return output.summary.find(r=>r.model===model && r.variant===variant);
  }
  function downloads(){
    return `<div class="tgDownloads flex rowwrap">${Object.entries(files).map(([k,[label,,icon]])=>
      btn('tgDownload',label,icon,'outline tiny',`data-v="${k}"`)).join('')}
      ${btn('tgManifest','复现清单','ClipboardList','outline tiny')}</div>`;
  }
  function table(headers,rows){
    return `<div class="tgOverflow"><table><thead><tr>${headers.map(t=>'<th>'+t+'</th>').join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`;
  }
  function pairs(row){
    const selected=r=>r.model===model&&r.variant===variant;
    const trials=output.paired.filter(selected);
    const inputs=output.selections.map((folds,i)=>folds.map(f=>{
      const cols=f.indices[variant].map(j=>output.meta.columns[j]);
      return `<li><b>划分 ${trials[i].split_seed} · 第 ${f.fold+1} 折</b>　${text(cols.join('、'))}</li>`;
    }).join('')).join('');
    const line=(r,cls='')=>'<tr '+cls+'>'+r.map(x=>'<td>'+x+'</td>').join('')+'</tr>';
    return `<p>Δ 为当前 RMSE 减去参照 RMSE，负值表示改善。选择方案查看每次划分。</p>
      ${table(['输入方案','列数','RMSE / K','R²','参照','Δ / K'],output.summary.filter(r=>r.model===model).map(r=>
        line([`<button data-a="tgVariant" data-v="${text(r.variant)}">${text(r.variant)} · ${text(r.label)}</button>`,r.n_features,
          display(r.rmse),display(r.r2,3),text(r.reference),signed(r.delta_rmse)],selected(r)?'class="tgChosen"':'')))}
      <h3>${text(row.label)} · 按划分种子查看</h3>
      ${table(['划分种子','当前 / K','参照 / K','Δ / K'],trials.map(r=>line([r.split_seed,display(r.rmse),display(r.ref_rmse),signed(r.delta_rmse)])))}
      <details><summary>查看各折实际输入</summary><ol>${inputs}</ol></details>
      <details><summary>查看模型种子与折外分数</summary>
        ${table(['划分种子','模型种子','RMSE / K','R²'],output.scores.filter(selected).map(r=>line([r.split,r.seed??'确定性',display(r.rmse,3),display(r.r2,3)])))}
      </details>`;
  }
  function chart(){
    const keys=output.meta.variants;
    const both=keys.some(k=>k.startsWith('K'))&&keys.some(k=>k!=='M2'&&!k.startsWith('K'));
    const mode=variant.startsWith('K')||variant==='M2'&&plotMode!=='groups'?'scan':'groups';
    return `<section id="tgPlot">
      ${both?seg('tgChart',[['scan','特征数量'],['groups','分组与删列']],mode,'tgChartSwitch','切换对照方式'):''}
      <div class="tgCompact">${interactivePlot(true,mode)}</div>
      <div class="tgWidePlot">${interactivePlot(false,mode)}</div></section>`;
  }
  // Draw verified aggregates only. The downloadable figure stays byte-for-byte
  // identical to the Python report. M2 is also the 19-descriptor endpoint.
  function interactivePlot(compact,mode=''){
    const palette={ridge:'#3160b5',gbr:'#00765f',rf:'#b2491c'};
    const codes={'M1-Process':'工艺','M1-Test':'测试','M2+cross':'交互'};
    const series=[...new Set(output.summary.map(r=>r.model))];
    const rows=output.summary.filter(r=>r.model===model);
    const scan=rows.some(r=>r.variant.startsWith('K')) &&
      (variant.startsWith('K') || (variant==='M2' && mode!=='groups'));
    const keys=scan ? rows.filter(r=>/^K|^M2$/.test(r.variant)).sort((a,b)=>a.n_features-b.n_features)
      : rows.filter(r=>!r.variant.startsWith('K'));
    const byKey=new Map(output.summary.map(r=>[r.model+'|'+r.variant,r]));
    const points=m=>keys.map(k=>byKey.get(m+'|'+k.variant));
    const data=series.flatMap(points);
    const low=Math.min(...data.map(r=>r.rmse-(r.rmse_sd||0)));
    const high=Math.max(...data.map(r=>r.rmse+(r.rmse_sd||0)));
    const pad=Math.max(.05,(high-low)*.10);
    const [w,h,left,right,font,ticks,rad]=compact?[346,214,64,320,13,4,3.4]:[860,302,86,817,16,5,5];
    const bottom=h-font-16;
    const y=v=>bottom-(bottom-9)*(v-low+pad)/(high-low+2*pad);
    const x=i=>keys.length===1?(left+right)/2:scan?
      left+(right-left)*(keys[i].n_features-keys[0].n_features)/(33-keys[0].n_features):
      left+(right-left)*i/(keys.length-1);
    const current=keys.findIndex(r=>r.variant===variant);
    const hitWidth=Math.min(28,(right-left)/(scan?33-keys[0].n_features:keys.length-1));
    const color=palette[model],step=(high-low+2*pad)/ticks;
    let grid='',lines='',dots='';
    for(let i=0;i<=ticks;i++){
      const value=low-pad+i*step,py=y(value);
      grid+=`<path d="M${left-12} ${py}H${w-7}" stroke="#dce6e4"/>
        <text x="${left-18}" y="${py+font*.34}" text-anchor="end">${display(value,step<.1?2:1)}</text>`;
    }
    // Give the selected label priority. Skip crowded ticks, never points.
    const shown=[current], gap=font*(scan?1.9:2.5);
    for(const i of [0,keys.length-1,...keys.keys()]){
      if(shown.every(j=>Math.abs(x(i)-x(j))>=gap))shown.push(i);
    }
    for(const i of shown){
      const k=keys[i],label=scan?k.n_features:codes[k.variant]||k.variant;
      if(i===current)grid+=`<path d="M${x(i)} 9V${bottom}" stroke="${color}" opacity=".38" stroke-dasharray="4 4"/>`;
      grid+=`<text x="${x(i)}" y="${h-6}" text-anchor="middle" ${i===current?'fill="'+color+'" font-weight="700"':''}>${text(label)}</text>`;
    }
    // Draw the chosen model last, leaving coincident points reachable by
    // switching the legend or using the keyboard. Only error bars are offset.
    for(const m of [...series.filter(k=>k!==model), model]){
      const pts=points(m),stroke=palette[m],active=m===model;
      const dx=(series.indexOf(m)-(series.length-1)/2)*(compact?4:8);
      if(scan)lines+=`<polyline points="${pts.map((r,i)=>x(i)+','+y(r.rmse)).join(' ')}" stroke="${stroke}"
        stroke-width="${active?2.6:1.8}" opacity="${active?1:.71}" fill="none"/>`;
      pts.forEach((r,i)=>{
        const u=x(i),v=y(r.rmse),selected=active&&i===current;
        const label=`${models[m]} · ${r.label} · ${display(r.rmse,3)} K${r.rmse_sd==null?'':' ± '+display(r.rmse_sd,3)+' K'}`;
        if(r.rmse_sd!=null){
          const top=y(r.rmse+r.rmse_sd),base=y(r.rmse-r.rmse_sd);
          lines+=`<path d="M${u} ${v}h${dx} M${u+dx} ${top}V${base} M${u+dx-rad} ${top}h${2*rad} M${u+dx-rad} ${base}h${2*rad}"
            fill="none" stroke="${stroke}" stroke-width="1.3" opacity=".8"/>`;
        }
        // Split target areas at the midpoint between adjacent observations.
        let above=14,below=14;
        for(const other of series){
          const half=(y(byKey.get(other+'|'+r.variant).rmse)-v)/2;
          if(half<0)above=Math.min(above,-half);
          if(half>0)below=Math.min(below,half);
        }
        dots+=`<g class="tgPoint" transform="translate(${u} ${v})" role="button" tabindex="0" data-a="tgPoint"
          data-v="${text(m+'|'+r.variant)}" aria-label="${text(label)}" aria-pressed="${selected}" color="${stroke}">
          <title>${text(label)}</title>
          <rect x="${-hitWidth/2}" y="${-above}" width="${hitWidth}" height="${above+below}" fill="transparent"/>
          <rect class="tgHalo" pointer-events="none" x="-10" y="-10" width="20" height="20" rx="10" fill="transparent"/>
          <circle pointer-events="none" r="${selected?rad+1:rad}" fill="currentColor" stroke="white" stroke-width="1.5"/></g>`;
      });
    }
    const legend=series.map(k=>`<button class="tgLegendPick" style="--series:${palette[k]}" data-a="tgPoint"
      data-v="${text(k+'|'+variant)}" aria-pressed="${k===model}">${models[k]}</button>`).join('');
    return `<figure class="tgFigure" data-plot-mode="${scan?'scan':'groups'}">
      <div class="tgChartHead"><b>RMSE / K ↓</b><div class="tgSeries">${legend}</div></div>
      <svg viewBox="0 0 ${w} ${h}" role="group" aria-label="按${scan?'输入列数':'输入方案'}比较各模型折外误差"
        font-size="${font}" fill="#536961">${grid}${lines}${dots}</svg>
      <figcaption>${scan?'输入列数':'输入方案'} · ${keys[0].splits>1?'误差条为划分间标准差':'单次划分'}</figcaption>
    </figure>`;
  }

  function results(){
    const row=chosen(),m=output.meta, same=row.reference===row.variant;
    const opts=(list,val)=>list.map(([k,v])=>`<option value="${text(k)}" ${k===val?'selected':''}>${text(v)}</option>`).join('');
    return `<section id="tgResults" class="tgPanel">
      <div class="flex-b rowwrap"><h2>${tab==='pairs'?'同折对照':'折外验证'}</h2>
        <div class="flex rowwrap tgChoose">
          <select id="tgModel" aria-label="结果模型">${opts(state.plan.models.map(k=>[k,models[k]]),model)}</select>
          <select id="tgVariant" aria-label="输入方案">${opts(output.summary.filter(r=>r.model===model).map(r=>[r.variant,r.label]),variant)}</select>
        </div>
      </div>
      <div class="tgMetrics">${[['RMSE / K',display(row.rmse)],['R²',display(row.r2,3)],['MAE / K',display(row.mae)],
        [same?'高温 RMSE / K':'较 '+text(row.reference)+' 改善',same?display(row.high):row.improved_splits+' / '+row.splits+' 次']].map(([k,v])=>
          `<div><small>${k}</small><b>${v}</b></div>`).join('')}</div>
      ${tab==='pairs'?pairs(row):`${chart()}
        <div class="flex-b rowwrap"><p>${m.samples} 条记录 · ${m.groups} 组 · ${m.fits} 次拟合</p>
        <button class="link" data-a="tgTab" data-v="pairs">查看同折对照 ${ic('MoveRight',17)}</button></div>`}
      ${downloads()}</section>`;
  }
  function center(host,scroll){
    visited=true;checkService();
    host.innerHTML=`<div class="scrollview tgScroll"><div class="tgWrap">
      ${heading()}<div id="tgService" hidden></div>
      ${tab==='build'?`<section class="tgGraph">${board()}<div id="tgSummary" aria-live="polite"></div></section>
        ${working?'<div class="tgPanel tgWait" role="status">'+ic('LoaderCircle',28)+'<div>正在训练并核对折外预测<small id="tgElapsed"></small></div></div>':editor()}`:results()}
    </div></div>`;
    update();$('.tgScroll').scrollTop=scroll;
    if(working)elapsed();
  }
  function update(){
    if(!active())return;
    let p,problem='';
    try{p=resolve()}catch(e){problem=e.message}
    const noApi=!api?.enabled;
    const deps=api?.versions||{};
    const missing=!noApi&&(Object.entries(deps).some(([k,v])=>!v&&(isPaper()||k!=='openpyxl'))||/^0\.|^1\.[0-5](\.|$)/.test(deps['scikit-learn']));
    const error=$('#tgError'),info=$('#tgService');
    if(error){
      error.textContent=problem||status;
      error.hidden=!error.textContent;
    }
    if(p&&!working&&!output){
      const previous=recent.find(r=>match(r,p));
      if(previous)selectResult(previous);
    }
    if(output){
      const previous=recent.find(r=>r.result===output);
      if(previous)Object.assign(previous,{model,variant,plotMode});
    }
    const invalidSeed=seedError();
    if(focus==='seeds'&&$('[data-a=tgRemove]'))$('[data-a=tgRemove]').disabled=!!invalidSeed;
    if($('#tgPreset'))$('#tgPreset option[value=base]').disabled=!!invalidSeed;
    if($('[data-a=tgBase]'))$('[data-a=tgBase]').disabled=!!invalidSeed||working;
    info.hidden=!api||(!noApi&&!missing);
    if(!info.hidden)info.innerHTML=`<span>${noApi?'只读模式 · 可搭建并保存计划':'本机训练依赖不完整'}</span>
      <button class="link" data-a="tgHelp">如何启用训练 ${ic('ChevronRight',16)}</button>`;
    $('[data-a=tgRun]').disabled=!p||working||noApi||missing;
    $('[data-a=tgSave]').disabled=!p||working;
    $('[data-a=tgExport]').disabled=!p||working||noApi;
    $('[data-a=tgUndo]').disabled=!past.length||working;
    $('[data-a=tgImport]').disabled=working;
    $('#tgPreset').value=state.preset;
    for(const button of $$('[data-a=tgTab]'))if(button.dataset.v!=='build')button.disabled=!output;
    if(lab&&!working)queueMicrotask(()=>lab.changed?.());
    if(!$('#tgBoard'))return;
    for(const el of $$('[data-tg-node]'))$('small',el).textContent=summary(el.dataset.tgNode,p);
    if($('#tgSizes'))$('#tgSizes').innerHTML=!p?'—':p.k.length?p.k.map(k=>`<b>${k+14}</b>`).join(''):'未扫描';
    if(!p){$('#tgSummary').textContent='请先检查实验设置';return}
    const b=TgPlan.budget(p);
    $('#tgSummary').innerHTML=`<span class="flex">${ic('Layers2',18)}${b.variants} 组输入 <i>×</i> ${b.repeats} 个模型实例 <i>×</i> ${p.split_seeds.length} 次划分 <i>×</i> ${p.folds} 折</span>
      <span>${working?'本轮':'预计'}拟合 <b>${b.fits.toLocaleString('en-US')}</b> 次</span>`;
  }
  function reset(key){
    modify(()=>{
      if(key==='base'){
        // Baseline follows the current models, folds and first seeds.
        state.preset='base';
        state.blocks={features:false,ablation:false,seeds:false};
        focus='source';
      }else{
        state=initial(key==='full'?defaults:fast,key);
        focus='ablation';
      }
    });
  }
  function change(el){
    if(!active()||working)return;
    if(el.dataset.tgList){
      const key=el.dataset.tgList;
      const values=$$('[data-tg-list="'+key+'"]:checked').map(x=>key==='drop'?+x.value:x.value);
      if(key==='models'&&!values.length){el.checked=true;notice('请至少保留一个回归模型');return}
      if(key==='drop'){
        // Keep the disclosure open, including its scroll position.
        remember();invalidate();
        if(values.length)state.plan.drop=values;else delete state.plan.drop;
        $('#tgDropList summary').textContent='逐列删除 · '+values.length+' 项';update();
      }else modify(()=>state.plan[key]=values);
      return;
    }
    switch(el.id){
      case 'tgPreset':reset(el.value);break;
      case 'tgSource':remember();source=el.value;book=null;status='';output=null;paint({keep:true});break;
      case 'tgWorkbook':
        if(!el.files[0])return;
        if(el.files[0].size!==31551){
          status='工作簿不匹配，未更换数据。请使用论文原始 XLSX 文件。';
          el.value='';update();return;
        }
        remember();book=el.files[0];status='';output=null;
        paint({keep:true});break;
      case 'tgFolds':modify(()=>state.plan.folds=+el.value);break;
      case 'tgModel':model=el.value;paint({keep:true});break;
      case 'tgVariant':variant=el.value;plotMode='';paint({keep:true});break;
      case 'tgPlanFile':load(el.files[0]);el.value='';break;
    }
  }
  async function load(file){
    if(!file)return;
    const version=branchVersion;
    try{
      if(file.size>16384)throw Error('实验计划不能超过 16 KB。');
      const data=initial(JSON.parse(await file.text()),'custom');
      data.newAblation=!data.blocks.ablation;
      data.newSeeds=!data.blocks.seeds;
      if(working||!active()||version!==branchVersion)return;
      modify(()=>{state=data;focus='source'});
      notice('已恢复计划，数据来源保持不变');
    }catch(e){notice(e instanceof SyntaxError?'请导入有效的 JSON 计划':e.message)}
  }
  async function post(route,payload){
    if(!api?.enabled||!local)throw Error('请先启用本机训练。');
    const response=await fetch('/api/tg/'+route,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
    if(!response.ok)throw Error((await response.json()).error||'本机训练请求失败。');
    return route==='run'?response.json():response.blob();
  }
  function elapsed(){
    const target=$('#tgElapsed');
    if(target)target.textContent='已用 '+Math.floor((performance.now()-started)/1000)+' 秒';
  }
  async function run(){
    if(working)return;
    if(isPaper()&&!book){
      status='请先选择未修改的论文原版工作簿。';tab='build';focus='source';paint();revealEditor();return;
    }
    const plan=resolve(),payload={plan,source};
    output=null;status='';working=true;tab='build';started=performance.now();paint();
    const timer=setInterval(elapsed,1000);
    try{
      if(isPaper()){
        const bytes=new Uint8Array(await book.arrayBuffer());
        payload.workbook=btoa(String.fromCharCode(...bytes));
      }
      output=lab?await lab.run(payload):await post('run',payload);
      if(lab)newBranch();
      model=defaultModel(plan);
      variant=defaultVariant(plan);
      plotMode='';
      rememberResult(plan,output);
      tab='results';
    }catch(e){status=e.message||'无法连接本机服务。'}
    finally{
      clearInterval(timer);working=false;
      if(active()){
        paint();
        if(status)revealEditor();
      }
    }
  }
  function help(){
    dialog('Tg 消融实验',`<div class="tgHelp">
      <p>把右侧积木拖到画布，或点击添加。点击节点修改参数，移除后再加回可恢复本次编辑。全量参照 M2 始终保留。</p>
      <p>只支持内置模拟数据和 Lu Jin 等的原版编码表。按基础输入分组，每一折只用训练集筛选特征。实际测试方式须在预测前可知。</p>
      <p>点击图上的点切换模型和方案。「复现清单」可下载计划和运行信息。</p>
      ${lab?`<p>运行成功后，实验树会记录计划、结果和报告。切换节点前，请保存尚未运行的调整。重新运行论文实验时需再次选择原始工作簿。</p>`
        :`<p>「最近实验」保留本页最近 3 份成功计划和结果，刷新后清空。</p>
      <p>在完整仓库中运行以下命令。解压版可直接运行 python start.py。</p><pre>python -m pip install -r requirements-tg.txt
python frontend/server.py 8772 --tg-study</pre>
      <p>打开 <a href="http://127.0.0.1:8772/bench-v5#tg">本机训练画布</a>。也可打开 <a href="/tg" rel="noopener" target="_blank">独立表单</a>。切换页面前可下载计划，计划不含工作簿或数据来源。</p>`}
      <p>表格模型与时序网络使用不同输入。切回实验池或积木组合时，未保存的两份草稿都在本页保留。刷新页面后需重新导入。</p>
      <p>模型种子先在同一次划分内平均，再汇总划分间的均值与标准差。高温区为 Tg &gt; 273.15 K。筛选最优方案后仍需独立测试。</p>
      </div>`,btn('close','知道了','','primary'));
  }
  async function action(a,v){
    try{
      if(a==='tgOpen'){open();return}
      if(!active())return;
      if(a==='tgHelp'){help();return}
      if(working)return;
      switch(a){
        case 'tgSelect':pick(v);break;
        case 'tgRemove':modify(()=>{state.blocks[v]=false;focus='source'});break;
        case 'tgBase':sheet=false;reset('base');break;
        case 'tgTab':if(v==='build'||output){tab=v;paint()}break;
        case 'tgUndo':{
          if(!past.length)return;
          restore(past.pop());paint({keep:true});revealEditor();break;
        }
        case 'tgHistory':showHistory();break;
        case 'tgRestore':{
          const r=recent.find(x=>x.id===+v);
          if(!r)return;
          remember();restore(r);selectResult(r);tab='results';close();paint();break;
        }
        case 'tgClearDrop':
          if(state.plan.drop?.length){
            remember();invalidate();delete state.plan.drop;
            for(const el of $$('[data-tg-list=drop]'))el.checked=false;
            $('#tgDropList summary').textContent='逐列删除 · 0 项';update();
          }
          break;
        case 'tgImport':$('#tgPlanFile').click();break;
        case 'tgFile':$('#tgWorkbook').click();break;
        case 'tgSave':saveLocal('plan.json',new Blob([JSON.stringify(resolve(),null,2)],{type:'application/json'}));break;
        case 'tgExport':saveLocal('tg-reproduce.zip',await post('export',{source,plan:resolve()}));break;
        case 'tgRun':await run();break;
        case 'tgVariant':variant=v;plotMode='';paint({keep:true});break;
        case 'tgChart':
          plotMode=v;
          variant='M2';
          paint({keep:true});break;
        case 'tgPoint':{
          const [nextModel,nextVariant]=v.split('|');
          if(!output?.summary.some(r=>r.model===nextModel&&r.variant===nextVariant))return;
          plotMode=$('.tgFigure').dataset.plotMode;
          model=nextModel;variant=nextVariant;
          paint({keep:true});break;
        }
        case 'tgManifest':{
          const content=JSON.stringify({plan:resolve(),meta:output.meta},null,2);
          saveLocal('experiment.json',new Blob([content],{type:'application/json'}));break;
        }
        case 'tgDownload':saveLocal(v,asset(v));break;
      }
    }catch(e){notice(e.message)}
  }
  document.addEventListener('input',e=>{
    if(!active())return;
    if(e.target.id==='tgColumnSearch')filterColumns();
    if(!e.target.dataset.tgField)return;
    editText(e.target);
    const error=$('#tgError');
    if(!error.hidden){
      const scroll=$('.tgScroll');
      const diff=error.getBoundingClientRect().top-scroll.getBoundingClientRect().top;
      if(diff<0)scroll.scrollTop+=diff-8;
    }
  });
  document.addEventListener('keydown',e=>{
    if(!active()||!['Enter',' '].includes(e.key)||!e.target.matches('.tgPoint'))return;
    e.preventDefault();
    const key=e.target.dataset.v;
    action('tgPoint',key);
    const next=$$('.tgPoint').find(el=>el.dataset.v===key&&el.getClientRects().length);
    next?.focus({preventScroll:true});
  });
  document.addEventListener('focusout',e=>{if(e.target.dataset?.tgField)delete e.target.dataset.dirty});
  document.addEventListener('change',e=>change(e.target));
  return {name,group,rows,shelf:shelfUI,nav,mast,center,pick,action};
})();
