// Loaded only at the end of the embedded V5 page. Canvas adapters own their
// model-specific state. The parent owns persistence, selection and dialogs.
(() => {
  'use strict';
  if(!window.frameElement || !window.parent.MLBenchLab)return;
  document.documentElement.classList.add('embedded-lab');
  const lab=window.parent.MLBenchLab, tg=window.MLCanvas;
  const owner = name => {
    switch(name){
      case 'tg':return tg;
      case 'network':case 'architecture':return window.LabNetwork;
      case 'quick':case 'regression':return window.LabTables;
      default:throw Error('未识别的实验画布');
    }
  };
  function current(){
    if(window.LabTables?.exploring())return 'quick';
    if(view==='deep')return p5active()?'network':'architecture';
    return view==='tg'?'tg':'regression';
  }
  function busy(){
    return tg.busy() || !!window.LabNetwork?.busy() || !!window.LabTables?.busy();
  }
  function available(){
    if(busy())throw Error('请等当前导入或训练完成后再切换。');
  }
  function select(name){
    available();
    if(current()===name)return;
    close();sheet=false;filter=query='';closed=false;
    switch(name){
      case 'quick':dataStart('last','fields');break;
      case 'regression':switchView('map');break;
      case 'network':case 'architecture':
        dlOldView='map';dlPage=name==='network'?'flow':'setup';
        view='deep';paint();break;
      case 'tg':view='tg';paint();break;
      default:throw Error('未识别的实验画布');
    }
    lab.changed(current());
  }
  function restore(snap,result,ancestor){
    available();
    const adapter=owner(snap?.canvas||'tg');
    if(!adapter)throw Error('缺少画布组件，请刷新页面后重试。');
    // Switching a tree node resets dormant canvases, undo stacks and File
    // references too. Simply switching tools within a branch keeps drafts.
    close();sheet=false;closed=false;query=filter='';
    for(const canvas of [window.LabNetwork,window.LabTables,tg])canvas?.reset();
    for(const input of document.querySelectorAll('input[type=file]'))input.value='';
    adapter.restore(snap,result,ancestor);
    lab.changed(current());
  }
  function snapshot(){
    available();
    const adapter=owner(current());
    if(!adapter)throw Error('请刷新页面后重试。');
    return adapter.snapshot();
  }
  window.LabBridge=Object.freeze({save:(snapshot,output)=>lab.record(snapshot,output)});
  window.MLCanvas=Object.freeze({snapshot,restore,busy,current,select});
  // Native V5 navigation, keyboard shortcuts and folder imports can all
  // change the active canvas without touching the parent toolbar.
  let last=current();
  function sync(){
    const next=current();
    if(next!==last){last=next;lab.changed(next)}
  }
  const observer=new MutationObserver(sync);
  observer.observe(document.getElementById('center'),{childList:true,attributes:true,attributeFilter:['data-view']});
  observer.observe(modal,{attributes:true,attributeFilter:['open','class'],childList:true,subtree:true});
  for(const event of ['click','input','change'])document.addEventListener(event,()=>{
    queueMicrotask(()=>lab.changed(current()));
  });
})();
