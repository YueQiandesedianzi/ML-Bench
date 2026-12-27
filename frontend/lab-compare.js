// Compare completed runs without changing the plan or result saved in any node.
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const modelName = {ridge:'岭回归',gbr:'梯度提升树',rf:'随机森林'};
  const names={tg:'Tg 消融',regression:'回归 · 预计算',quick:'快速验证',network:'组合训练'};
  const type=n=>n.snapshot.canvas || 'tg';
  const describe=(n,k)=>n.meta?.modelLabel||modelName[k]||k;
  const unit=n=>type(n)==='tg'?'K':n.meta?.unit||'';
  const origin=n=>n.meta?.dataset||(n.snapshot.source==='demo'?'模拟数据':'论文补充表');
  const choices = new Map();
  const number = (n, digits=2) => Number.isFinite(n) ? n.toFixed(digits) : '—';
  const sign = n => (n>0 ? '+' : '') + number(n,3);
  const list = values => values.join(', ');
  const mark = n => '#' + String(n.number).padStart(2, '0');

  function el(tag, cls, content) {
    const elem = document.createElement(tag);
    if (cls) elem.className = cls;
    if (content != null) elem.textContent = content;
    return elem;
  }

  function picker(label, entries, selected, change) {
    const select = el('select');
    select.setAttribute('aria-label',label);
    for (const [value,name] of entries) select.add(new Option(name,value));
    select.value = selected;
    select.title = select.selectedOptions[0].text;
    select.disabled = entries.length === 1;
    select.onchange = () => change(select.value);
    return select;
  }

  // Sort the split seeds only: their order does not change the validation rows.
  // Different model seeds are allowed, and are shown explicitly in the table.
  function incompatibility(a,b) {
    if(type(a)!==type(b))return '画布不同';
    if(type(a)!=='tg'){
      if(!a.meta?.compareKey||!b.meta?.compareKey)return '缺少验证条件';
      if(unit(a)!==unit(b))return '单位不同';
      if(a.meta.compareKey!==b.meta.compareKey)return '数据或验证条件不同';
      return '';
    }
    if (!a.meta?.data_sha256 || !b.meta?.data_sha256) return '缺少数据指纹';
    if (a.meta.data_sha256!==b.meta.data_sha256 || a.snapshot.source!==b.snapshot.source ||
        a.meta.samples!==b.meta.samples) return '数据不同';
    if (a.meta.code_sha256!==b.meta.code_sha256 ||
        ['numpy','scikit-learn'].some(k=>a.meta.versions?.[k]!==b.meta.versions?.[k])) return '计算版本不同';
    if (a.meta.groups!==b.meta.groups) return '分组不同';
    const x=a.snapshot.plan, y=b.snapshot.plan;
    if (!x.folds || !y.folds || !x.split_seeds?.length || !y.split_seeds?.length) return '划分信息缺失';
    if (x.folds!==y.folds) return '折数不同';
    if (list([...x.split_seeds].sort())!==list([...y.split_seeds].sort())) return '划分种子不同';
    return '';
  }

  function exportTable(rows) {
    // Titles are user input. Keep genuine negative measurements numeric.
    const cell = value => {
      let s=String(value ?? '');
      if (typeof value==='string' && /^[\s\u0000-\u001f]*[=+@\-]/.test(s.normalize('NFKC'))) s="'"+s;
      return '"'+s.replaceAll('"','""')+'"';
    };
    const csv = rows.map(row=>row.map(cell).join(',')).join('\r\n');
    const url=URL.createObjectURL(new Blob(['\uFEFF',csv],{type:'text/csv;charset=utf-8'}));
    const a=el('a');
    a.href=url; a.download='ML-Bench-实验对比.csv'; a.click();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  }

  function render({nodes,selection,open}) {
    const map = LabTree.index(nodes);
    const runs = [...map.values()].filter(n=>n.hasResult && n.summary?.length);
    const available = new Set(runs.map(n=>n.id));
    for (const key of choices.keys()) if (!available.has(key)) choices.delete(key);
    for (const key of selection) if (!available.has(key)) selection.delete(key);
    if (!selection.size) for (const n of runs) selection.add(n.id);

    const body=$('compareBody'), all=$('all'), csv=$('csv');
    const choicesBar=el('div','lc-choices'), area=el('div','lc-area');
    choicesBar.setAttribute('role','group');
    choicesBar.setAttribute('aria-label','选择要对比的实验');
    area.tabIndex=0;
    area.setAttribute('aria-label','横向滚动查看更多实验');
    body.replaceChildren(choicesBar,area);
    const boxes = new Map(), titles = new Map();
    for (const n of runs) titles.set(n.title,(titles.get(n.title)||0)+1);
    for (const n of runs) {
      const chain=LabTree.path(map,n.id).slice(0,-1);
      n.path=chain.map(parent=>parent.title).join(' › ');
      n.branch=chain.findLast(parent=>parent.kind==='branch')?.title || chain.at(-1)?.title || '';
      const label=el('label'), input=el('input');
      label.title=n.path+' › '+n.title;
      input.type='checkbox';
      input.onchange=()=>{
        if (input.checked) selection.add(n.id);
        else selection.delete(n.id);
        draw();
      };
      boxes.set(n.id,input);
      const caption=titles.get(n.title)>1 && n.branch ? n.branch+' › '+n.title : n.title;
      label.append(input,el('b','',mark(n)),el('span','',caption));
      choicesBar.append(label);
    }
    all.disabled=!runs.length;
    all.onclick=()=>{
      if (selection.size===runs.length) selection.clear();
      else for (const n of runs) selection.add(n.id);
      draw();
    };
    let baseline=selection.values().next().value;
    function draw() {
      for (const [id,box] of boxes) box.checked=selection.has(id);
      all.textContent=runs.length && selection.size===runs.length ? '清空选择' : '选择全部';
      csv.disabled=!selection.size;
      $('compareCount').textContent='已选 '+selection.size+' / '+runs.length+' 次实验 · 仅同一画布、数据与划分计算差值';
      if (!selection.size) {
        area.replaceChildren(el('p','lc-empty',runs.length?'勾选上方的实验开始对比。':'在任一可运行画布完成实验，完成的分支会出现在这里。'));
        csv.onclick=null;
        return;
      }
      if (!selection.has(baseline)) baseline=selection.values().next().value;
      const base=map.get(baseline);
      const columns=[...selection].map(id=>{
        const n=map.get(id), choice=choices.get(id) || n.snapshot;
        const row=n.summary.find(r=>r.model===choice.model && r.variant===choice.variant) || n.summary[0];
        return {n,row,plan:n.snapshot.plan,reason:incompatibility(n,base)};
      });
      const onlyTg=columns.every(c=>type(c.n)==='tg');
      const has=kind=>columns.some(c=>type(c.n)===kind);
      const ref=columns.find(c=>c.n===base).row;
      const table=el('table'), head=table.createTHead().insertRow();
      const top=el('th','', '实验分支');
      top.append(el('small','','点击名称打开原节点'));
      head.append(top);
      for (const {n,row} of columns) {
        const th=el('th',n===base?'lc-base':'');
        th.scope='col';
        const meta=el('div','lc-meta');
        meta.append(el('span','',mark(n)+' · '+names[type(n)]));
        meta.firstChild.title=n.path;
        const button=el('button','',n===base?'基准':'设为基准');
        button.disabled=n===base;
        button.setAttribute('aria-label',mark(n)+' '+button.textContent);
        button.onclick=()=>{baseline=n.id;draw()};
        meta.append(button);
        const title=el('button','lc-title',n.title);
        title.title=n.path+' › '+n.title;
        title.onclick=()=>open(n.id);
        const models=[...new Set(n.summary.map(r=>r.model))].map(k=>[k,describe(n,k)]);
        const variants=n.summary.filter(r=>r.model===row.model).map(r=>[r.variant,r.label]);
        function choose(model,variant,index) {
          choices.set(n.id,{model,variant});
          draw();
          area.querySelectorAll('thead th')[columns.findIndex(c=>c.n===n)+1].querySelectorAll('select')[index].focus({preventScroll:true});
        }
        th.append(meta,title,
          picker(mark(n)+' 模型',models,row.model,m=>choose(m,row.variant,0)),
          picker(mark(n)+' 特征方案',variants,row.variant,v=>choose(row.model,v,1)));
        head.append(th);
      }
      const data=[
        ['实验节点',...columns.map(({n})=>mark(n)+' '+n.title)],
        ['路径',...columns.map(({n})=>n.path)],
        ['对照条件',...columns.map(({n,reason})=>n===base?'基准':reason||'相同数据和划分')],
        ['画布',...columns.map(({n})=>names[type(n)])],
        ['模型',...columns.map(({n,row})=>describe(n,row.model))],
        ['特征方案',...columns.map(({row})=>row.variant+' '+row.label)]
      ];
      const content=table.createTBody();
      function line(label,read,style='',show=String) {
        const tr=content.insertRow();
        tr.className=style;
        const th=el('th','',label);
        th.scope='row';
        tr.append(th);
        const values=columns.map(read);
        data.push([label,...values]);
        values.forEach((value,i)=>{
          const {n,reason}=columns[i];
          const td=tr.insertCell();
          if (n===base) td.className='lc-base';
          td.textContent=value==null?'—':show(value,columns[i]);
          if (style==='lc-delta' && n!==base) {
            if (reason) {
              td.className='lc-warn';
              td.textContent='— '+reason;
            } else if (value!==0) td.className=value<0?'lc-lower':'lc-higher';
          }
        });
      }
      const score=(v,{n})=>number(v,type(n)==='network'?4:2);
      const metric=label=>label+(onlyTg?' / K':'');
      line(metric('RMSE')+' ↓',c=>c.row.rmse,'lc-score',score);
      line(metric('Δ RMSE'),c=>c.n===base||c.reason?null:c.row.rmse-ref.rmse,'lc-delta',
        (v,{n})=>type(n)==='network'?(v>0?'+':'')+number(v,4):sign(v));
      if(!onlyTg)line('单位',c=>unit(c.n)||(type(c.n)==='quick'?'原表目标单位':'无量纲'));
      if(has('tg'))line(metric('划分间标准差'),c=>c.row.rmse_sd,'',v=>number(v,3));
      line(metric('MAE')+' ↓',c=>c.row.mae,'lc-value',score);
      line('R² ↑',c=>c.row.r2,'lc-value',v=>number(v,3));
      line('输入特征',c=>c.row.n_features,'lc-section',v=>v+' 列');
      line('数据来源',c=>origin(c.n));
      line('样本 / 分组',({n})=>n.meta?.samples==null?null:
        n.meta.samples+' 条'+(n.meta.groups?' / '+n.meta.groups+' 组':''));
      line('验证方式',c=>type(c.n)==='tg'?c.plan.folds+' 折分组交叉验证':c.n.meta.protocol);
      if(has('tg')||has('quick'))line('划分种子',c=>type(c.n)==='tg'?list(c.plan.split_seeds):c.n.meta.splitSeed);
      if(has('network')||has('tg'))line('模型种子',c=>type(c.n)==='tg'?
        (c.row.model==='ridge'?'确定性模型':list(c.plan.model_seeds)):c.n.meta.seed);
      if(has('network')){
        line('训练起点',c=>type(c.n)==='network'?(c.n.meta.warm?'已有权重':'随机初始化'):null,'lc-section');
        line('阶段 / 总轮数',c=>type(c.n)==='network'?c.n.meta.stages+' 阶段 / '+c.n.meta.epochs+' 轮':null);
        line('末阶段可训练 / 总参数',c=>type(c.n)==='network'?c.n.meta.trainable+' / '+c.n.meta.parameters:null);
      }
      data.push(['数据指纹',...columns.map(c=>c.n.meta.data_sha256||c.plan.digest)]);
      data.push(['画布内对比依据',...columns.map(c=>c.n.meta.compareKey)]);
      csv.onclick=()=>exportTable(data);
      const x=area.scrollLeft, y=area.scrollTop;
      area.replaceChildren(table);
      area.scrollLeft=x;area.scrollTop=y;
    }
    draw();
  }
  window.LabCompare={render};
})();
