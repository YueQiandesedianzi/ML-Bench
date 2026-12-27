// Layout and parent-path logic adapted from Anionex/treeAI, src/components/ChatFlow.tsx
// (2d04c4e, MIT, copyright 2025–2026 Anionex). See docs/licenses/TreeAI-MIT.txt.
// Nodes arrive in insertion order. Walk iteratively so long experiments don't
// exhaust the JS stack. Child order is stable across reloads and renames.
(() => {
  'use strict';
  function index(nodes) {
    const map=new Map(nodes.map((n,i)=>[n.id,{...n,number:i,children:[]}]));
    for(const n of map.values())if(n.parent)map.get(n.parent).children.push(n);
    return map;
  }
  function path(map,id){
    const chain=[];
    for(let n=map.get(id);n;n=map.get(n.parent))chain.push(n);
    return chain.reverse();
  }
  // Chat records mark exactly where a fork happened, but have no visual node.
  // A thread can continue after a fork without changing that fork's history.
  function project(events){
    const anchors=new Map(),pending=new Map(),visible=[];
    for(const n of events.values()){
      const previous=anchors.get(n.parent);
      if(n.kind==='chat'||n.kind==='note'){
        anchors.set(n.id,previous);
        previous.tip=n.id;
        continue;
      }
      const parent=previous?.kind==='branch'?previous.parent:previous?.id;
      const item={...n,tip:n.id,parent};
      anchors.set(n.id,item);
      if(n.kind==='branch')pending.set(n.id,item);
      else{
        if(previous?.kind==='branch')pending.delete(previous.id);
        visible.push(item);
      }
    }
    return {graph:index(visible),pending,anchors};
  }
  function layout(map){
    const width=234,height=112,space=26,level=height+54;
    const spans=new Map(),coords=new Map(),nodes=[...map.values()];
    let bottom=0;
    for(let i=nodes.length-1;i>=0;i--){
      const n=nodes[i];
      const sum=n.children.reduce((total,child)=>total+spans.get(child.id)+space,0);
      spans.set(n.id,Math.max(width,sum-space));
    }
    const starts=new Map([['root',{x:28,y:28}]]);
    for(const n of nodes){
      const start=starts.get(n.id);
      const x=start.x+(spans.get(n.id)-width)/2,y=start.y;
      coords.set(n.id,{x,y});
      bottom=Math.max(bottom,y+height);
      let cursor=start.x;
      for(const c of n.children){
        starts.set(c.id,{x:cursor,y:y+level});
        cursor+=spans.get(c.id)+space;
      }
    }
    return {coords,width,height,w:spans.get('root')+56,h:bottom+56};
  }
  window.LabTree={index,path,project,layout};
})();
