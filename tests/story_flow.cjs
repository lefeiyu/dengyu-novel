// node --test tests/story_flow.cjs, or pipe a legacy JSON story to --roundtrip.
const fs=require('node:fs');
const vm=require('node:vm');
const assert=require('node:assert/strict');
const context=vm.createContext({structuredClone});
for(const name of ['shared/playback','shared/nodes','creator/studio-assets/story-flow'])
  vm.runInContext(fs.readFileSync('frontend/'+name+'.js','utf8'),context);
const [Flow,Nodes,following,visible,audioKey]=vm.runInContext('[StoryFlow,SceneNodes,followingIndex,nextVisible,audioClipKey]',context);
function convert(story) {
  const copy=structuredClone(story);
  Nodes.prepare(copy);
  for(const c of copy.chapters) Flow.unpack(c);
  return JSON.parse(JSON.stringify(Flow.pack(copy)));
}
function roundtrip(story) {
  const flat=convert(story);
  assert.deepEqual(convert(flat),flat);
  for(const [i,c] of story.chapters.entries()){
    const saved=flat.chapters[i];
    assert.equal(saved.nodes.length,c.nodes.length);
    for(const n of c.nodes) {
      const t=saved.nodes.find(t=>t.id===n.id);
      for(const key of Object.keys(n)) {
        if(['choices','type','order','timelineCol','nextId'].includes(key)) continue;
        assert.deepEqual(t[key],n[key],key);
      }
      if(n.nextId) assert.equal(t.nextId,n.nextId);
      for(const [j,e] of (n.choices||[]).entries()){
        const edge=t.choices[j];
        for(const key of Object.keys(e)) if(key!=='id'||e.id)assert.deepEqual(edge[key],e[key]);
      }
    }
    for(const key of Flow.media) for(const t of c[key]||[]) {
      assert(saved[key].some(item=>item.id===t.id&&item.assetId===t.assetId));
    }
  }
  return flat;
}
if(process.argv.includes('--roundtrip')){
  const story=JSON.parse(fs.readFileSync(0,'utf8'));
  Nodes.prepare(story);
  process.stdout.write(JSON.stringify(roundtrip(story)));
} else {
  const test=require('node:test');
  const chapter=()=>({id:'c',nodes:[
    {id:'a',type:'choice',text:'选路',choices:[{text:'左',targetId:'b'},{text:'右',targetId:'c'}]},
    {id:'b',type:'narration',nextId:'d'},
    {id:'c',type:'choice',choices:[{text:'转向',targetId:'b'},{text:'继续',targetId:'d'}]},
    {id:'d',type:'end',text:'结束'}],
    backgroundTracks:[{id:'train',assetId:'train',startIndex:0,duration:4,lane:3}]});
  test('branch-only text does not absorb the linear successor',()=>{
    const c={id:'ch',nodes:[{id:'a',type:'narration'},{id:'b',type:'narration',branchOnly:true},{id:'c',type:'end'}]};
    const {nodes}=roundtrip({chapters:[c]}).chapters[0];
    assert.equal(following(nodes,0),2);
  });
  test('visual groups round-trip separately from playback and media',()=>{
    const story=roundtrip({chapters:[chapter()]});
    const graph=story.chapters[0].storyGraph;
    const blockIds=graph.blocks.slice(0,2).map(b=>b.id);
    const before=structuredClone(story);
    graph.groups=[{id:'g',name:'分组',collapsed:true,blockIds,anchorId:blockIds[0]}];
    const after=convert(story);
    assert.deepEqual(after.chapters[0].storyGraph.groups,graph.groups);
    delete after.chapters[0].storyGraph.groups;
    assert.deepEqual(after,before);
  });
  test('split music occupies every beat with a single trigger',()=>{
    const c=chapter();
    c.bgmTracks=[{id:'music',startIndex:0,duration:4,lane:5}];
    const {bgmTracks}=roundtrip({chapters:[c]}).chapters[0];
    assert.equal(bgmTracks.reduce((total,t)=>total+t.duration,0),4);
    assert.equal(bgmTracks.filter(t=>!t.flowContinuation).length,1);
    assert.equal(new Set(bgmTracks.map(audioKey)).size,1);
  });
  test('stable nested fork, shared destination, split media and unchanged source',()=>{
    const c=chapter(), result=roundtrip({chapters:[c]}).chapters[0];
    assert.equal(result.storyGraph.blocks.length,4);
    assert.equal(result.backgroundTracks.length,4);
    assert.equal(new Set(result.backgroundTracks.map(t=>t.id)).size,4);
    for(const [i,t] of result.backgroundTracks.entries()){
      assert.equal(t.startIndex,i);assert.equal(t.duration,1);assert.equal(t.assetId,'train');
    }
    assert.deepEqual(c,chapter());
  });
  test('changing start and disconnecting preserves all timelines, prevents fallthrough',()=>{
    const c=chapter();
    Flow.unpack(c);
    const b=c.flow.blocks[1];
    c.flow.startId=b.id;
    b.next=null;
    const {nodes}=Flow.compile(c);
    assert.equal(nodes[0].id,'b');assert.equal(nodes.length,4);
    assert.equal(following(nodes,0),nodes.length);
    assert.equal(nodes.filter(n=>n.id==='d').length,1);
  });
  test('a conditionally skipped legacy entry still reaches its original successor',()=>{
    const c=chapter();
    c.nodes[1].conditions={requiresFlags:['trust']};
    const {nodes}=roundtrip({chapters:[c]}).chapters[0];
    assert.equal(visible(nodes,1,new Set()),2);
    assert.equal(visible(nodes,1,new Set(['trust'])),1);
  });
}
