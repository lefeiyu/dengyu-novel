const test=require('node:test');
const assert=require('node:assert/strict');
const {Graph,prepare,init,inverse,local,mul,sync,resolve}=require('../frontend/shared/nodes.js');
const fs=require('node:fs'), vm=require('node:vm');
const context=vm.createContext({});
for(const file of ['shared/playback.js','creator/studio-assets/lanes.js'])
  vm.runInContext(fs.readFileSync('frontend/'+file,'utf8'),context);
const lanes=vm.runInContext('TimelineLanes',context);
const eq=(a,b)=>a.forEach((v,i)=>assert.ok(Math.abs(v-b[i])<1e-8));
function fixture(){
  const c={nodes:[{id:'first'},{id:'last'}],imageTracks:[
    {id:'hero',assetId:'asset',x:45,y:35,startIndex:0,duration:3,lane:1},
    {id:'blade',assetId:'asset',x:67,y:32,startIndex:0,duration:2,lane:2}]};
  const d={nodes:[{id:'new'}]};
  const story={chapters:[c,d]};
  prepare(story);
  const g=sync(story), [hero,blade]=c.imageTracks.map(t=>g.refs.get(t));
  return {story,g,c,d,hero,blade};
}
test('nested transforms preserve shear, reflection and visual position',()=>{
  const {g,hero,blade}=fixture();
  Object.assign(hero.transform,{scaleX:2,scaleY:.5,angle:41,flipY:true});
  const before=g.world(blade);
  g.bind(blade,hero);
  eq(before,g.world(blade));
  const group=g.group([hero,blade]);
  eq(before,g.world(blade));
  Object.assign(group.transform,{angle:27,scaleX:1.4});
  const after=g.world(blade);
  eq(after,mul(g.world(hero),local(blade.transform)));
  eq(local(blade.transform),mul(inverse(g.world(hero)),after));
  g.remove(group);
  eq(after,g.world(blade));
  g.remove(hero);
  eq(after,g.world(blade));
  assert.equal(blade.parentId,null);
});
test('invalid and singular bindings fail without modifying the original draft',()=>{
  const {story,g,hero,blade,c,d}=fixture();
  g.bind(blade,hero);
  assert.throws(()=>g.bind(hero,blade));
  assert.throws(()=>g.bind(hero,hero));
  assert.throws(()=>g.bind(hero,g.refs.get(d.nodes[0])));
  assert.throws(()=>g.get('missing'));
  const before=JSON.stringify(story);
  assert.throws(()=>Graph.edit(story,x=>{
    const n=x.get(hero.nodeId);
    n.transform.scaleX=0;
    x.bind(x.get(blade.nodeId),n);
  }));
  assert.equal(JSON.stringify(story),before);
  assert.equal(c.imageTracks.length,2);
});
test('scope and clip timing are independent, including jumps and cross-chapter reuse',()=>{
  const {story,c,d,hero,blade}=fixture();
  const {draft}=Graph.edit(story,g=>{
    const [a,b]=g.story.chapters, p=g.get(hero.nodeId), child=g.get(blade.nodeId);
    g.changeScope(p,'Global',a);
    g.addClip(p,b,1,lanes.place);
    g.changeScope(child,'Scene',a,a.nodes[0]);
    g.bind(child,p);
  });
  const saved=JSON.parse(JSON.stringify(draft)),g=init(saved),[a,b]=saved.chapters;
  const [p,t]=a.imageTracks;
  assert.equal(b.imageTracks[0].sceneNodeId,p.sceneNodeId);
  assert.equal(b.imageTracks[0].startIndex,1);
  assert.equal(g.refs.get(p),g.refs.get(b.imageTracks[0]));
  assert.equal(g.refs.get(a.nodes[1]).scope,'Chapter');
  assert.equal(g.covers(g.refs.get(a.nodes[1]),b,b.nodes[0]),false);
  assert.ok(resolve(a,t,a.nodes[0]).visible);
  assert.ok(!resolve(a,t,a.nodes[1]).visible);
  a.nodes.reverse();
  assert.ok(resolve(a,t,a.nodes[1]).visible);
  g.refs.get(p).visible=false;
  assert.ok(!resolve(a,t,a.nodes[1]).visible);
  assert.equal(g.refs.get(t).visible,true);
  assert.equal(c.id,a.id);assert.equal(d.id,b.id);
});
test('subtree clone retains assets, not IDs or lane conflicts',()=>{
  const {g,c,hero,blade}=fixture();
  const before=JSON.stringify(c);
  g.bind(blade,hero);
  assert.equal(JSON.stringify(c),before);
  const clone=g.duplicate(hero,lanes.place);
  assert.notEqual(clone.nodeId,hero.nodeId);
  assert.equal(clone.assetId,hero.assetId);
  assert.equal(g.children(clone.nodeId).length,1);
  clone.transform.x+=2;
  assert.notEqual(clone.transform.x,hero.transform.x);
  assert.deepEqual(c.imageTracks.map(t=>t.lane),[1,2,3,4]);
});
test('linked clips sync only node properties and never move their ranges or lanes',()=>{
  const {story,hero}=fixture();
  const {draft}=Graph.edit(story,g=>{
    g.addClip(g.get(hero.nodeId),g.story.chapters[0],4,lanes.place);
  });
  sync(draft);
  const [one,other,two]=draft.chapters[0].imageTracks;
  const size=two.width;
  two.x+=8;two.width=size*1.5;two.startIndex=7;
  sync(draft);
  assert.equal(one.x,two.x);
  assert.equal(one.width,two.width);
  assert.equal(other.width,30);
  assert.equal(one.startIndex,0);
  assert.equal(two.startIndex,7);
  assert.equal(one.duration,3);
  assert.equal(two.duration,1);
});
test('deleting a parent through a legacy clip control detaches its children',()=>{
  const {story,hero,blade}=fixture();
  const {draft}=Graph.edit(story,g=>{
    g.bind(g.get(blade.nodeId),g.get(hero.nodeId));
    g.get(hero.nodeId).transform.angle=40;
  });
  const g=sync(draft),world=g.world(g.get(blade.nodeId));
  const c=draft.chapters[0];
  c.imageTracks.shift();
  const next=sync(draft);
  eq(world,next.world(next.get(blade.nodeId)));
  assert.equal(next.get(blade.nodeId).parentId,null);
  assert.equal(c.imageTracks[0].x,world[4]+50);
});
