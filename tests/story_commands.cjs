const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm');
const context=vm.createContext({structuredClone});
for(const path of ['shared/nodes','creator/studio-assets/story-flow','creator/studio-assets/story-commands'])
  vm.runInContext(fs.readFileSync('frontend/'+path+'.js','utf8'),context);
const [commands,flow,scene]=vm.runInContext('[StoryCommands,StoryFlow,SceneNodes]',context);

test('clipboard remaps beats, shared transforms, scene scope and every media track',()=>{
  const chapter={id:'one',title:'一',flow:{blocks:[]}};
  const a=flow.block(chapter,'A'),b=flow.block(chapter,'B');
  chapter.flow.blocks.push(a,b);
  a.next=b.id;
  a.skip=b.id;
  b.skip='external';
  a.timeline.nodes.push({id:'line',text:'a',videoId:'movie',nextId:'end'});
  b.timeline.nodes.push({id:'end',text:'b'});
  for(const key of flow.media)a.timeline[key].push({id:key,assetId:'asset',lane:2,duration:3,startIndex:0});
  const story={chapters:[chapter]};
  const graph=scene.sync(story);
  const image=graph.refs.get(a.timeline.imageTracks[0]);
  const bg=graph.refs.get(a.timeline.backgroundTracks[0]);
  const parent=graph.group([image,bg]);
  image.scope='Scene';image.scopeId='line';image.sceneChapter='one';
  story.sceneNodes=[...graph.nodes.values()];
  for(const n of story.sceneNodes)for(const {t} of graph.links.get(n.nodeId)||[])t.sceneNodeId=n.nodeId;
  const source=structuredClone(story);
  const data=commands.capture(chapter.flow,new Set([a.id,b.id]),story.sceneNodes);
  const dest={id:'two',title:'二',flow:{blocks:[]}};
  const first=commands.instantiate(data,dest),second=commands.instantiate(data,dest);
  const [x,y]=first.blocks,t=x.timeline;
  assert.equal(x.next,y.id);
  assert.equal(x.skip,y.id);
  assert.ok(!y.skip);
  assert.equal(t.id,'two');
  assert.equal(t.nodes[0].videoId,'movie');
  assert.equal(t.nodes[0].nextId,y.timeline.nodes[0].id);
  const node=first.objects.find(n=>n.nodeId===t.imageTracks[0].sceneNodeId);
  assert.equal(node.scopeId,t.nodes[0].id);
  assert.equal(node.sceneChapter,'two');
  assert.notEqual(node.parentId,parent.nodeId);
  assert.equal(first.objects.find(n=>n.nodeId===node.parentId).scopeId,'two');
  for(const key of flow.media){
    const clip=t[key][0];
    assert.notEqual(clip.id,key);
    assert.notEqual(clip.id,second.blocks[0].timeline[key][0].id);
    assert.notEqual(clip.sceneNodeId,a.timeline[key][0].sceneNodeId);
    assert.equal(clip.assetId,'asset');
    assert.equal(clip.duration,3);
    assert.equal(clip.lane,2);
  }
  node.transform.x=1234;
  t.nodes[0].text='changed';
  assert.equal(second.blocks[0].timeline.nodes[0].text,'a');
  assert.deepEqual(structuredClone(story),source);
  dest.flow.blocks=first.blocks;
  new scene.Graph({sceneNodes:first.objects,chapters:[dest]}).validate();
});
