(() => {
  'use strict';
  const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
  const token=$('meta[name=ml-bench]').content;
  const icons={
    tree:'M9 3h6v5H9z M12 8v4m-7 4v-4h14v4 M2 16h6v5H2z M16 16h6v5h-6z',
    layout:'M3 4h18v16H3z M10 4v16',bars:'M4 20v-7h4v7zM10 20V4h4v16zM16 20V9h4v11z',
    refresh:'M20 6v5h-5 M4 18v-5h5 M20 11a8 8 0 00-14-4 M4 13a8 8 0 0014 4',
    help:'M21 12a9 9 0 11-18 0 9 9 0 1118 0 M9 9a3 3 0 015.8 1c-.5 2-2.8 2-2.8 4m0 3h.01',
    down:'M6 9l6 6 6-6',right:'M9 6l6 6-6 6',fork:'M6 3v12a4 4 0 004 4h2 M6 11h7q5 0 5-5V3 M15 6l3-3 3 3 M9 16l3 3-3 3',
    hide:'M3 4h18v16H3zM9 4v16M16 9l-3 3 3 3',show:'M3 4h18v16H3zM9 4v16M14 9l3 3-3 3',
    plus:'M5 12h14M12 5v14',minus:'M5 12h14',run:'M3 3v17h18 M6 14l4-5 4 3 6-8',
    chat:'M6 18H3V4h18v14h-9l-6 4zM7 9h10M7 13h6',
    pencil:'M5 14L16 3l5 5L10 19l-7 2zM13 6l5 5',clip:'M9 13l6-6a2 2 0 013 3l-8 8a4 4 0 01-6-6l9-9a6 6 0 018 8l-9 9',
    send:'M4 12l8-8 8 8M12 4v16',download:'M12 3v12M7 10l5 5 5-5M4 15v5h16v-5',
    trash:'M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7',
    dot:'M19 12a7 7 0 11-14 0 7 7 0 1114 0',check:'M4 13l5 5L20 6'
  };
  const icon=k=>`<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${icons[k]}"/></svg>`;
  const esc=s=>String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
  const kind={root:'起点',chat:'对话',run:'实验',branch:'分支',note:'笔记'};
  const symbol={root:'tree',chat:'chat',run:'run',branch:'fork',note:'pencil'};
  const canvasNames={tg:'Tg 消融',regression:'回归预计算',quick:'快速验证',network:'组合训练',architecture:'单模型设计'};
  const canvas=n=>n.snapshot?.canvas||'tg';
  const score=n=>row(n).rmse.toFixed(canvas(n)==='network'?4:2)+
    (canvas(n)==='tg'?' K':n.meta?.unit?' '+esc(n.meta.unit):'');
  const metrics=(n,detail=false)=>{
    const r=row(n),parts=[`RMSE <b>${score(n)}</b>`];
    if(Number.isFinite(r.r2))parts.push(`R² <b>${r.r2.toFixed(3)}</b>`);
    if(detail&&Number.isFinite(r.mae))parts.push(`MAE <b>${r.mae.toFixed(canvas(n)==='network'?4:2)}</b>`);
    if(canvas(n)==='network'&&!detail) return parts[0]+' · 末阶段';
    if(detail)return parts.map(part=>`<span class="stat">${part}</span>`).join('');
    return parts.join(' · ');
  };
  const marker=n=>`<span class="marker ${n.kind} ${canvas(n)}" title="${n.kind==='run'?canvasNames[canvas(n)]:kind[n.kind]}">${icon(symbol[n.kind])}</span>`;
  const row=n=>n.summary?.find(r=>r.model===n.snapshot.model&&r.variant===n.snapshot.variant);
  const stamp=n=>new Date(n.created).toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit'});
  const frame=$('#canvas'),mobile=matchMedia('(max-width: 800px)');
  const views=['work','map','compare'];
  let data,map,graph,pending,anchors,current='root',active='work',busy=false,writing=false,attached='',ready=false,mode='chat';
  const drafts=new Map(),selection=new Set(),folded=new Set();
  let scale=1,geo,toastTimer,briefVersion=0;
  const apiCanvas=()=>frame.contentWindow.MLCanvas;
  const snap=()=>apiCanvas().snapshot();
  const lineage=id=>LabTree.path(map,id);
  const currentPath=()=>lineage(current);
  const onPath=()=>new Set(currentPath().map(n=>n.id));
  const currentNode=()=>anchors.get(current);
  const activeRun=()=>currentNode().kind==='branch'?graph.get(currentNode().parent):currentNode();

  function toast(msg){
    clearTimeout(toastTimer);$('#toast').textContent=msg;$('#toast').hidden=false;
    toastTimer=setTimeout(()=>$('#toast').hidden=true,4200);
  }
  async function api(op,fields={}){
    const res=await fetch(op==='record'?'/api/lab/record':'/api/lab',{method:'POST',cache:'no-store',headers:{'Content-Type':'application/json','X-ML-Bench':token},
      body:JSON.stringify({op,id:current,...fields})});
    const reply=await res.json();
    if(!res.ok)throw Error(reply.error||'本机工作台请求失败');
    return reply;
  }
  function lock(value){
    busy=value;
    for(const s of ['#send','#fork','#refresh','#mode','#attach','#canvasPicker'])$(s).disabled=value;
    $('#work').setAttribute('aria-busy',String(value));
    $('#send').innerHTML=value?'处理中…':icon('send')+(mode==='note'?'记录':'提问');
    frame.inert=value;
  }
  async function guarded(fn){
    if(busy||!ready){toast('请等待当前操作完成');return}
    if(apiCanvas()?.busy?.()){toast('当前画布正在导入或训练，请稍候');return}
    lock(true);
    try{await fn()}catch(e){toast(e.message)}finally{lock(false)}
  }
  function dialog(title,body,label,warning=false){
    const box=$('#dialog');
    $('#dTitle').textContent=title;$('#dBody').innerHTML=body;
    $('#confirm').textContent=label;$('#confirm').className=warning?'danger':'primary';
    $('#cancel').hidden=label==='知道了';
    return new Promise(resolve=>{
      let value=null;
      $('#cancel').onclick=()=>box.close();
      $('#form').onsubmit=e=>{e.preventDefault();value=$('#dBody input')?.value?.trim()??true;box.close()};
      box.onclose=()=>resolve(value);
      box.showModal();$('#dBody input')?.select();
    });
  }
  function resetBrief(){
    ++briefVersion;attached='';$('#brief').hidden=true;$('#brief').textContent='';
    $('#attach').setAttribute('aria-pressed','false');$('#attach').innerHTML=icon('clip')+'附实验摘要';
  }
  async function attach(){
    if(attached){resetBrief();return}
    const version=++briefVersion;
    const response=await api('brief',{snapshot:snap()});
    if(version!==briefVersion)return;
    attached=response.brief;$('#brief').hidden=false;$('#brief').textContent=attached;
    $('#attach').innerHTML=icon('minus')+'移除摘要';$('#attach').setAttribute('aria-pressed','true');
  }
  const prompts={
    检查划分:'这套划分怎样避免数据泄漏？',设计消融:'如何比较不同特征数量的效果？',
    解读结果:'如何解读本次误差和划分间的稳定性？',检查冻结:'如何检查各个阶段的冻结和微调？',
    设计对照:'下一组对照实验该固定哪些条件？',检查输入:'这套网络的输入需要满足什么条件？',
    选择模型:'怎样判断这套模型适不适合当前任务？',检查特征:'这组输入特征有哪些泄漏风险？'
  };
  function ideas(name){
    const labels={tg:['检查划分','设计消融','解读结果'],quick:['检查划分','检查特征','解读结果'],
      regression:['检查划分','设计对照','解读结果'],network:['检查冻结','设计对照','解读结果'],
      architecture:['检查输入','选择模型','设计对照']};
    $('#ideas').innerHTML=labels[name].map(t=>`<button data-idea="${t}">${t}</button>`).join('');
  }
  function composer(){
    const note=mode==='note';
    $('#mode').setAttribute('aria-pressed',String(note));
    $('#mode').innerHTML=icon(note?'chat':'pencil')+(note?'返回对话':'笔记');
    $('#attach').hidden=note;$('#ideas').hidden=note;
    $('#scope').textContent=note?'只保存在本分支，不发送给模型':data.remote?
      `仅沿当前路径 · 最多 ${data.turns} 轮 · 发送前确认`:'本地规则 · 仅解析当前实验，不联网';
    $('#question').placeholder=note?'记录此步的观察与判断…':'沿当前分支提问…';
    ideas($('#canvasPicker').value);
    if(!busy)lock(false);
  }
  function renderTree(){
    const path=onPath(),stack=[[graph.get('root'),0]],rows=[],chosen=currentNode().id;
    while(stack.length){
      const [n,depth]=stack.pop(),show=n.children.length,short=folded.has(n.id);
      if(!short)for(let i=n.children.length-1;i>=0;i--)stack.push([n.children[i],depth+1]);
      const metric=row(n);
      rows.push(`<div class="treeItem ${n.id===chosen?'chosen':path.has(n.id)?'ancestor':''}" style="--level:${Math.min(depth,10)}" title="${esc(n.title)}">
        <button class="caret" data-fold="${n.id}" ${show?'':'disabled'} aria-label="${short?'展开':'折叠'}子节点">${show?icon(short?'right':'down'):''}</button>
        <button class="open" data-node="${n.id}" aria-current="${n.id===chosen}">${marker(n)}
        <span>${depth>10?'… ':''}${esc(n.title)}</span>${metric?`<b>${score(n)}</b>`:`<small>${short&&show?show+' 步':kind[n.kind]}</small>`}</button></div>`);
    }
    if(pending.size){
      rows.push('<div class="draftHeading">待运行</div>');
      for(const n of pending.values()){
        rows.push(`<button data-node="${n.id}" class="draftRow ${n.id===chosen?'chosen':''}" aria-current="${n.id===chosen}">${marker(n)}
          <span class="ellipsis">${esc(n.title)}</span><small class="ellipsis">来自 ${esc(graph.get(n.parent).title)}</small></button>`);
      }
    }
    $('#tree').innerHTML=rows.join('');
    $('#count').textContent=graph.size-1;
    $('#tree .chosen')?.scrollIntoView({block:'nearest'});
  }
  function renderThread(){
    const n=currentNode();
    $('#threadTitle').innerHTML=`<span class="ellipsis" title="${esc(n.title)}">${esc(n.title)}</span>
      <button data-rename="${n.id}" aria-label="重命名" title="重命名">${icon('pencil')}</button>
      ${n.parent?`<button data-delete="${n.id}" aria-label="删除分支" title="删除分支">${icon('trash')}</button>`:''}`;
    const content=currentPath().slice(1).filter(n=>n.kind!=='branch').map(item=>{
      const reply=item.kind==='chat',metric=row(item);
      const message=reply?`<p class="ask">${esc(item.question)}</p><div class="answer"><b>${esc(item.provider)}</b><p>${esc(item.answer)}</p></div>`:
        metric?`<div class="runBrief"><span class="source">${canvasNames[canvas(item)]}${canvas(item)==='network'?' · 末阶段':''}</span><strong>${esc(item.title)}</strong><div>${metrics(item,true)}</div></div>`:
        `<p class="note">${esc(item.question||item.title)}</p>`;
      return `<article>${message}<footer>${kind[item.kind]} · ${stamp(item)} ${metric?`<button data-fork="${item.id}" title="从这次实验新建分支">${icon('fork')} 从此分支</button>`:''}</footer></article>`;
    }).join('');
    $('#thread').innerHTML=content||`<div class="startHint">${icon('tree')}<h3>从第一组实验开始</h3><p>在画布上运行实验，结果会自动存入分支。<br>在这里提问或记下你的判断。</p></div>`;
    $('#thread').scrollTop=$('#thread').scrollHeight;
  }
  function repaint(){
    $('#provider').textContent=data.remote?data.provider:'本地规则';
    $('#provider').title=data.remote?'使用单独的 DeepSeek API':'未启用在线模型';
    renderTree();renderThread();composer();
    if(active==='map')renderMap();
    if(active==='compare')renderCompare();
  }
  async function reload(preferred){
    data=await api('tree');map=LabTree.index(data.nodes);
    ({graph,pending,anchors}=LabTree.project(map));
    for(const collection of [drafts,selection,folded])for(const id of collection.keys())if(!map.has(id))collection.delete(id);
    const old=current;
    if(map.has(old))drafts.set(old,$('#question').value);
    const target=map.has(preferred)?preferred:map.has(old)?old:'root';
    current=anchors.get(target).tip;
    currentPath().forEach(n=>folded.delete(n.id));
    $('#question').value=drafts.get(current)||'';
    resetBrief();repaint();
  }
  async function openNode(id){
    if(!map.has(id))throw Error('请刷新分支列表');
    const unit=anchors.get(id);
    const response=await api('open',{id:unit.kind==='run'?unit.id:unit.tip});
    apiCanvas().restore(response.snapshot,response.result,response.ancestor);
    drafts.set(current,$('#question').value);
    current=unit.tip;
    $('#question').value=drafts.get(current)||'';
    currentPath().forEach(n=>folded.delete(n.id));
    resetBrief();view('work');repaint();
    if(mobile.matches)collapse(true);
  }
  async function branch(id){
    const n=anchors.get(id),isHere=n.id===currentNode().id;
    // A second draft is a sibling, never a child of an unrun draft.
    const origin=n.kind==='branch'?map.get(n.id).parent:n.tip;
    const from=anchors.get(origin);
    const title=await dialog('新建分支',`<p>从「${esc(from.title)}」${isHere?'的当前画布':'的已存配置'}继续。新方案先存为草稿，运行后进入实验树。</p>
      <label>分支名<input required maxlength="80" value="方案 ${1+data.nodes.filter(x=>x.kind==='branch').length}"></label>`,'创建分支');
    if(!title)return;
    const snapshot=isHere?snap():n.snapshot;
    const result=await api('branch',{id:origin,title,snapshot});
    await reload(result.id);
    if(!isHere)await openNode(result.id);
    else if(mobile.matches)collapse(true);
  }
  async function rename(id){
    const title=await dialog('重命名方案',`<input aria-label="节点名称" required maxlength="80" value="${esc(map.get(id).title)}">`,'保存');
    if(title){await api('rename',{id,title});await reload(current)}
  }
  async function remove(id){
    const n=map.get(id),preview=await api('preview',{id});
    const ok=await dialog('删除这条分支？',`<p>将永久移除「${esc(n.title)}」的专属内容。</p>
      <div class="impact"><b>${preview.runs} 次实验</b><b>${preview.chats} 轮对话</b><b>${preview.notes} 条笔记</b><b>${preview.files} 个文件</b></div>
      <p>只清除工作台内的记录和附件。其他分支、共享历史、导入原件和下载件都会保留。</p>`,'确认删除',true);
    if(!ok)return;
    const fallback=anchors.get(id).parent;
    await api('delete',{id,token:preview.token});await reload(fallback);
    await openNode(current);
    toast('已删除分支及其专属文件');
  }
  async function send(){
    const question=$('#question').value.trim();
    if(!question){$('#question').focus();return}
    const snapshot=snap();
    if(mode==='chat'&&data.remote){
      const length=Math.min(data.turns,currentPath().filter(n=>n.kind==='chat').length);
      const ok=await dialog('发送到 DeepSeek？',`<p>发送本次问题和当前路径最近 ${length} 轮对话（含先前附过的摘要）。笔记和其他分支不会发送。</p>
        ${attached?`<p class="note">${esc(attached)}</p>`:''}<p class="ask">${esc(question)}</p>`,'确认发送');
      if(!ok)return;
    }
    writing=true;$('#question').readOnly=true;
    try{
      const result=await api(mode,{snapshot,question,attach:!!attached,brief:attached,confirm:data.remote});
      $('#question').value='';await reload(result.id);
    }finally{writing=false;$('#question').readOnly=false}
  }
  // Keep the selected parent stable through validation, training and storage.
  async function saveRun(op, fields){
    if(busy||!ready)throw Error('请先完成当前操作。');
    lock(true);
    try{
      const saved=await api(op,fields);
      await reload(saved.id);
      return saved.result;
    }finally{lock(false)}
  }
  window.MLBenchLab=Object.freeze({
    changed(name){
      if(attached)resetBrief();
      if(name&&canvasNames[name]&&$('#canvasPicker').value!==name){
        $('#canvasPicker').value=name;ideas(name);
      }
    },
    run:payload=>saveRun('run',{payload}),
    record:(snapshot,output)=>saveRun('record',{snapshot,output})
  });
  $('#canvasPicker').onchange=async e=>{
    const picker=e.target;
    await guarded(()=>{
      apiCanvas().select(picker.value);
      resetBrief();ideas(picker.value);view('work');
      if(mobile.matches)collapse(true);
    });
    picker.value=apiCanvas().current();
  };

  function focusMap(n){
    const {x,y}=geo.coords.get(n.id),space=$('#mapSpace'),size=$('#mapSize');
    space.scrollTo({left:size.offsetLeft+(x+geo.width/2)*scale-space.clientWidth/2,
      top:(y+geo.height/2)*scale-space.clientHeight/2,behavior:'smooth'});
  }
  function zoom(next){
    scale=Math.min(1.75,Math.max(.22,next));
    $('#mapSize').style.width=geo.w*scale+'px';$('#mapSize').style.height=geo.h*scale+'px';
    $('#graph').style.transform='scale('+scale+')';
  }
  function fit(){
    const space=$('#mapSpace');
    zoom(Math.max(.62,Math.min(1,space.clientWidth/geo.w,space.clientHeight/geo.h)));
    space.scrollTo(0,0);
    if(geo.w*scale>space.clientWidth||geo.h*scale>space.clientHeight)focusMap(activeRun());
  }
  function compareLabel(){
    $('#toCompare').textContent=selection.size?'对比已选 · '+selection.size:'对比全部实验';
    $('#toCompare').disabled=!data.nodes.some(n=>n.hasResult);
  }
  function renderMap(){
    geo=LabTree.layout(graph);
    const chosen=activeRun().id;
    const {coords,width,height,w,h}=geo,path=onPath();
    const edges=[],cards=[];
    for(const n of graph.values()){
      const {x,y}=coords.get(n.id);
      if(n.parent){
        const p=coords.get(n.parent),a=p.x+width/2,b=p.y+height,c=x+width/2;
        edges.push(`<path class="${path.has(n.id)?'traced':''}" d="M${a} ${b} C${a} ${b+34},${c} ${y-34},${c} ${y}"/>`);
      }
      const metric=row(n);
      cards.push(`<div class="nodeBox ${n.id===chosen?'selected':''}" data-box="${n.id}" style="left:${x}px;top:${y}px;width:${width}px;height:${height}px">
        <button class="mapNode" data-node="${n.id}" title="打开 ${esc(n.title)}">
          <span>${marker(n)} ${metric?canvasNames[canvas(n)]:kind[n.kind]} · ${String(n.number).padStart(2,'0')}</span>
          <strong class="ellipsis">${esc(n.title)}</strong>
          <span>${metric?metrics(n):n.id===chosen?'当前节点':n.children.length+' 个后续步骤'}</span>
        </button>
        ${metric?`<label class="pick"><input type="checkbox" data-pick="${n.id}" ${selection.has(n.id)?'checked':''}>对比</label>`:''}
      </div>`);
    }
    $('#graph').innerHTML=`<svg width="${w}" height="${h}" fill="none">${edges.join('')}</svg>`+cards.join('');
    $('#mapCount').textContent=`${graph.size-1} 次实验 · 点击节点恢复画布，勾选后横向对比`;
    compareLabel();fit();filterMap();
  }
  function filterMap(){
    const q=$('#search').value.trim().toLowerCase();
    let first;
    $$('.nodeBox').forEach(el=>{
      const n=graph.get(el.dataset.box),hit=n.title.toLowerCase().includes(q);
      el.classList.toggle('dim',!hit);if(hit&&!first)first=n;
    });
    if(q&&first)focusMap(first);
  }
  function renderCompare(){
    window.LabCompare.render({nodes:[...graph.values()],selection,open:id=>guarded(()=>openNode(id))});
  }
  function view(name){
    active=name;
    for(const v of views)$('#'+v).hidden=v!==name;
    $$('[data-view]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.view===name)));
    if(name==='map')renderMap();
    if(name==='compare')renderCompare();
    if(name==='work')$('#tree .chosen')?.scrollIntoView({block:'nearest'});
  }
  const grip=$('#grip'),work=$('#work');
  let ratio=35;
  function split(p){
    const min=Math.min(44,Math.max(21,31800/window.innerWidth));
    const max=Math.max(min,Math.min(65,100-40200/window.innerWidth));
    ratio=Math.min(max,Math.max(min,p));
    work.style.setProperty('--split',ratio+'%');
    grip.setAttribute('aria-valuenow',String(Math.round(ratio)));
    grip.setAttribute('aria-valuemin',String(Math.round(min)));
    grip.setAttribute('aria-valuemax',String(Math.round(max)));
  }
  function collapse(v){
    work.classList.toggle('collapsed',v);$('#expand').hidden=!v;
    $('#left').inert=v;
  }
  function endDrag(){work.classList.remove('dragging')}
  grip.onpointerdown=e=>{
    if(e.button!==0)return;
    grip.setPointerCapture(e.pointerId);work.classList.add('dragging');
  };
  grip.onpointermove=e=>{
    if(grip.hasPointerCapture(e.pointerId))split(100*e.clientX/work.clientWidth);
  };
  grip.onpointerup=grip.onlostpointercapture=grip.onpointercancel=endDrag;
  grip.ondblclick=()=>split(35);
  grip.onkeydown=e=>{
    if(['ArrowLeft','ArrowRight','Home','Enter'].includes(e.key)){
      e.preventDefault();split(e.key==='ArrowLeft'?ratio-2:e.key==='ArrowRight'?ratio+2:35);
    }
  };
  $('#collapse').onclick=()=>collapse(true);$('#expand').onclick=()=>collapse(false);
  $('#foldTree').onclick=()=>{
    const folded=$('#tree').hidden=!$('#tree').hidden;
    $('#foldTree').innerHTML=icon(folded?'right':'down');
    $('#foldTree').setAttribute('aria-label',folded?'展开节点列表':'收起节点列表');
  };
  function resize(){
    if(!mobile.matches)split(ratio);
    if(active==='map')fit();
  }
  mobile.onchange=()=>collapse(mobile.matches);
  window.addEventListener('resize',resize);
  $('#mode').onclick=()=>{mode=mode==='note'?'chat':'note';resetBrief();composer()};
  $('#attach').onclick=()=>guarded(attach);
  $('#send').onclick=()=>guarded(send);
  $('#question').onkeydown=e=>{
    if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();guarded(send)}
  };
  $('#fork').onclick=()=>guarded(()=>branch(current));
  $('#refresh').onclick=()=>guarded(async()=>{
    const before=current;await reload(current);
    if(before!==current)await openNode(current);
    toast('已更新分支列表');
  });
  $('#zoomIn').onclick=()=>zoom(scale*1.15);$('#zoomOut').onclick=()=>zoom(scale/1.15);
  $('#fit').onclick=fit;
  $('#search').oninput=filterMap;
  $('#graph').onchange=e=>{
    const id=e.target.dataset.pick;
    if(id){if(e.target.checked)selection.add(id);else selection.delete(id);compareLabel()}
  };
  $('#toCompare').onclick=()=>view('compare');
  $('#help').onclick=()=>dialog('使用实验树',`
    <p>左上角切换画布。成功运行消融、回归试跑、快速验证或组合训练才增加节点。预计算结果单独标记。对话和笔记留在当前分支。点旧节点恢复当时的配置，选择「新建分支」可并行尝试另一套方案。</p>
    <p>「分支总览」显示完整路线。勾选运行节点，在「横向对比」中查看各画布的指标。只有相同画布、数据和验证条件才计算差值。</p>
    <p>只能删除没有后续实验或草稿的末端方案。切换分支前请保存未运行的改动。自有表格仅归档匿名摘要，重跑需重选原表。单模型设计可存为草稿，示例记录不会新增实验。</p>
    <p>拖动分隔条调整比例，双击回到 35%。小屏幕用左栏按钮切换。</p>
    <p>${data?.remote?'DeepSeek 只在确认后接收问题、勾选的摘要和本路径最近 12 轮对话。':'当前为本地规则模式。用 --ai deepseek 并配置 ML_BENCH_API_KEY 可启用在线问答。'}</p>`,'知道了');
  document.addEventListener('click',event=>{
    const b=event.target.closest('button');
    if(!b)return;
    const d=b.dataset;
    if(d.view&&ready)view(d.view);
    else if(d.node)guarded(()=>openNode(d.node));
    else if(d.fold){if(folded.has(d.fold))folded.delete(d.fold);else folded.add(d.fold);renderTree()}
    else if(d.rename)guarded(()=>rename(d.rename));
    else if(d.delete)guarded(()=>remove(d.delete));
    else if(d.fork)guarded(()=>branch(d.fork));
    else if(d.idea&&!writing){
      $('#question').value=prompts[d.idea];
      $('#question').focus();
    }
  });
  $$('[data-icon]').forEach(el=>el.insertAdjacentHTML('afterbegin',icon(el.dataset.icon)));
  split(35);collapse(mobile.matches);lock(true);
  frame.addEventListener('load',async()=>{
    try{
      if(!apiCanvas()?.select)throw Error('未连接到 V5 画布，请刷新页面');
      await reload(current);ready=true;lock(false);
    }catch(e){toast(e.message)}
  },{once:true});
  frame.src='/bench-v5#tg';
})();
