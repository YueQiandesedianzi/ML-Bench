import test from 'node:test';
import assert from 'node:assert/strict';

globalThis.window = {};
await import('../frontend/lab-tree.js');
const {index, path, project, layout} = window.LabTree;
const root = {id:'root', kind:'root'};
const step = (id, parent, kind) => ({id, parent, kind});

test('only completed runs are numbered; draft questions and notes stay in the thread', () => {
  const events = [root, step('a','root','chat'), step('b','a','branch'),
    step('c','b','note'), step('d','c','chat')];
  const before=project(index(events));
  assert.deepEqual([...before.graph.keys()], ['root']);
  assert.equal(before.pending.get('b').tip,'d');
  assert.equal(before.anchors.get('a').tip,'a');
  const after=project(index([...events, step('r','d','run'), step('e','r','chat')]));
  assert.equal(after.pending.size,0);
  assert.equal(after.graph.get('r').number,1);
  assert.equal(after.graph.get('r').tip,'e');
  assert.equal(after.graph.get('r').parent,'root');
});

test('a later turn on the parent cannot leak into an earlier fork', () => {
  const map=index([root,step('base','root','run'),step('q1','base','chat'),
    step('a','q1','branch'),step('q2','q1','chat'),step('b','q2','branch'),
    step('u','a','chat'),step('A','u','run'),step('B','b','run'),step('next','A','run')]);
  const {graph,anchors}=project(map);
  assert.deepEqual(path(map,'A').map(x=>x.id),['root','base','q1','a','u','A']);
  assert.deepEqual(path(map,'B').map(x=>x.id),['root','base','q1','q2','b','B']);
  assert.equal(anchors.get('base').tip,'q2');
  assert.deepEqual(graph.get('base').children.map(x=>x.id),['A','B']);
  assert.deepEqual(path(graph,'next').map(x=>x.id),['root','base','A','next']);
  const {coords,width}=layout(graph);
  assert.ok(coords.get('B').x - coords.get('A').x >= width);
  assert.ok(coords.get('A').y < coords.get('next').y);
});

test('deep timelines use iterative traversal', () => {
  const events=[root];
  for(let i=1;i<=12000;i++)events.push(step(String(i),events.at(-1).id,i%2?'chat':'run'));
  const {graph}=project(index(events));
  assert.equal(layout(graph).coords.size,6001);
  assert.equal(path(graph,'12000').length,6001);
});
