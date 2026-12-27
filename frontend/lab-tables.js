// Loaded after bench-v5.js, only inside the same-origin experiment workspace.
(() => {
  'use strict';
  if(!window.frameElement || !window.parent.MLBenchLab)return;
  let reading=false, saving=false, archived=null;

  const exploring=()=>modal.open && !!(modal.querySelector('#dataStage,#archivedTable') ||
    (modal.classList.contains('export3') && exportSource));

  function replaySnapshot(){
    const active=choice() || base();
    return {canvas:'regression',source:'demo',model:active.m,variant:scope,tab:view,
      plan:structuredClone({profile,rounds,baseId,selectedId,draft,slot,step,metric,diffOnly})};
  }
  function quickSnapshot(d){
    // Whitelist metadata: a File, column name, cell or local path never enters a snapshot.
    const plan={profile,digest:d.file?d.digest:DB.dataset,cv:d.cv,target:d.target,group:d.group,
      chosen:[...d.chosen],types:d.fields.map(f=>f.t),x:d.x,y:d.y,focus:d.focus,method:d.method};
    return {canvas:'quick',source:d.file?'import':'demo',tab:d.view,model:d.model,variant:'oof',plan};
  }
  function capture(){
    if(!exploring())return replaySnapshot();
    if(modal.querySelector('#archivedTable'))return structuredClone(archived.snap);
    return quickSnapshot(eda);
  }

  async function replay(candidate,existing){
    const snap=replaySnapshot(), p=snap.plan;
    if(!existing)p.rounds.push({...candidate,id:p.rounds.length+1});
    p.selectedId=existing?.id || p.rounds.length;
    p.draft=null;
    p.step=2;
    if(snap.tab==='guide')snap.tab='compare';
    // The server re-reads the fixture from the matching split, not from the DOM.
    await window.LabBridge.save(snap,{});
  }
  async function validate(d){
    if(reading || saving)return;
    saving=true;
    try{
      const snapshot=quickSnapshot(d);
      const {rmse,mae,r2,pred,pool,...other}=localRun(d);
      const groups=d.group===-1?pool.length:new Set(pool.map(i=>d.fields[d.group].vals[i])).size;
      const output={rmse,mae,r2,groups,samples:pool.length};
      // Only the built-in synthetic table can retain predictions for fast replay.
      if(!d.file)output.demoPred=pred;
      await window.LabBridge.save(snapshot,output);
      d.outputs={rmse,mae,r2,pred,pool,...other};
      d.warn='';
    }catch(e){
      d.warn=e.message;
      d.outputs=null;
    }finally{
      saving=false;
      if(eda===d && modal.open)paintData();
    }
  }

  function reset(){
    ++importSeq;
    personData=demoTable=eda=exportSource=archived=null;
    dataPrefs={};openedSource='main';editPage='visual';
    stylePrefs=defaults();mainPrefs=stylePrefs;
    profile=staged='60-5';DB=SETS[profile];
    workspaces.clear();rounds=initial();undos=[];
    baseId=1;selectedId=2;draft=null;slot='m';step=2;diffOnly=true;
    metric=detailMetric='rmse';scope=scopeDetail='oof';
    folded=new Set(['more','adv']);dx=dy=0;zoom=1;
    clearTimeout(msgTimer);
    $('#toast').classList.remove('show');
    $('#toast').replaceChildren();
    // close() leaves the previous file name, raw rows or user chart in the DOM.
    if(!modal.open)modal.replaceChildren();
  }
  function applySettings(d,snap){
    const p=snap.plan;
    if(d.fields.length!==p.types.length)throw Error('表格列数与存档不一致。');
    d.fields=d.fields.map((f,i)=>f.t===p.types[i]?f:field3(f.name,i,f.raw,p.types[i]));
    for(const key of ['cv','target','group','focus','method','x','y'])d[key]=p[key];
    d.chosen=[...p.chosen];d.model=snap.model;d.view=snap.tab;
    d.outputs=null;d.cache.clear();
  }

  function restore(snap,result){
    const p=snap.plan;
    profile=staged=p.profile;DB=SETS[profile];
    if(snap.canvas==='regression'){
      ({rounds,baseId,selectedId,draft,step,slot,metric,diffOnly}=structuredClone(p));
      view=snap.tab;scope=snap.variant;
      if(view==='guide'&&step===2)filter=slot;
      paint();
      return;
    }
    view='map';paint();
    if(snap.source==='import'){
      archived={snap:structuredClone(snap),result};
      showArchive();
      return;
    }
    if(DB.dataset!==p.digest)throw Error('示例数据版本与存档不符。');
    demoTable=trainTable();
    applySettings(demoTable,snap);
    if(result?.demoPred){
      const d=demoTable, target=d.fields[d.target];
      const pool=target.vals.map((v,i)=>finite(v)?i:-1).filter(i=>i>=0);
      const {n,folds}=allocate3(pool.map(i=>d.fields[d.group].vals[i]),d.cv);
      if(pool.length!==result.demoPred.length)throw Error('示例数据与存档的行数不一致。');
      d.outputs={...result.summary[0],pool,n,folds,Y:pool.map(i=>target.vals[i]),pred:result.demoPred};
    }
    dataStart('demo');
  }
  function showArchive(){
    const {snap,result}=archived, p=snap.plan, row=result?.summary[0];
    const summary=row?`<div class="values3">${metrics.map(([k,name])=>
      `<div><small>${name}</small><b>${nice(row[k],3)}</b></div>`).join('')}</div>`:'';
    const cv=p.cv==='loo'?'留一法':p.cv+' 折';
    const hint=p.target>=0?'第 '+(p.target+1)+' 列':'未选择';
    dialog('本地表格 · '+(row?'验证结果':'方案草稿'),`<div id="archivedTable" class="card3 cvResult">
      <div class="flex-b"><h3>${label(snap.model)} · ${cv}</h3>${badge('本机存档','green')}</div>
      ${summary}${facts([['目标',hint],['输入',p.chosen.length+' 列'],
        ['分组',p.group<0?'逐行':'第 '+(p.group+1)+' 列'],...(row?[['样本',result.meta.samples+' 条']]:[])])}
      <div class="description3">存档不含原表、列名或逐行预测。重新选择同一份文件后，可恢复设置并再次验证。</div>
      <div id="importHint" class="warn3" role="status" hidden></div>
      <input type="file" hidden id="localFile" accept=".xlsx,.csv,.tsv,.txt" aria-label="重新选择原表"></div>`,
      btn('close','关闭','','outline')+btn('openFile','重新选择原表','Upload','primary'));
  }

  async function importFile(el,file){
    if(reading||saving)return;
    const id=++importSeq, match=modal.querySelector('#archivedTable')?archived:null;
    const valid=()=>id===importSeq && modal.open && el.isConnected;
    reading=true;warnData('正在本机校验文件…');
    try{
      if(!file.size || file.size>10*1024*1024)throw Error('请选择非空、10 MB 以内的表格。');
      const bytes=await crypto.subtle.digest('SHA-256',await file.arrayBuffer());
      const digest=[...new Uint8Array(bytes)].map(b=>b.toString(16).padStart(2,'0')).join('');
      if(!valid())return;
      if(match && digest!==match.snap.plan.digest)throw Error('文件与原表不符，未载入。请重新选择原文件。');
      const input=await readData3(file);
      if(!valid())return;
      const next=inspect3(input,file);
      next.digest=digest;
      if(match)applySettings(next,match.snap);
      else initQuick(next);
      archived=null;personData=next;dataStart('file');
      if(match)warnData('已核对文件并恢复配置。重新运行后可以查看逐行预测。');
    }catch(e){if(valid())warnData(e.message||'无法读取文件。')}
    finally{el.value='';reading=false}
  }

  window.LabTables=Object.freeze({snapshot:capture,exploring,replay,validate,reset,restore,importFile,
    busy:()=>busy||reading||saving});
})();
