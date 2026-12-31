const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm');
const context=vm.createContext({structuredClone});
for(const path of ['shared/playback','creator/studio-assets/lanes'])
  vm.runInContext(fs.readFileSync('frontend/'+path+'.js','utf8'),context);
const [lanes,active,key]=vm.runInContext('[TimelineLanes,activeTracks,audioClipKey]',context);

test('dialogue and video occupy independent lanes without changing playback timing',()=>{
  const chapter={nodes:[{id:'line',type:'dialogue',text:'hello',videoId:'movie',timelineCol:1,lane:0}],
    backgroundTracks:[{id:'train',startIndex:0,duration:3,lane:0}]};
  lanes.repair(chapter);
  const clips=lanes.clips(chapter);
  assert.deepEqual(Array.from(clips,x=>x.kind),['node','video','background']);
  assert.notEqual(chapter.nodes[0].lane,chapter.nodes[0].videoLane);
  assert.equal(clips[0].start,1);
  assert.equal(clips[1].start,1);
  const dialogueLane=chapter.nodes[0].lane;
  chapter.nodes[0].videoLane=3;
  lanes.drop(chapter,chapter.nodes[0],'video');
  assert.equal(chapter.nodes[0].lane,dialogueLane);
  assert.equal(chapter.nodes[0].timelineCol,1);
  lanes.compact(chapter);
  assert.notEqual(chapter.nodes[0].lane,chapter.nodes[0].videoLane);
});

test('audio ranges are half-open and legacy clips default to one beat',()=>{
  const ranged=[{id:'music',startIndex:1,duration:2}];
  assert.deepEqual([0,1,2,3].map(i=>active(ranged,i).length),[0,1,1,0]);
  const legacy=[{id:'old',startIndex:1}];
  assert.deepEqual([0,1,2].map(i=>active(legacy,i).length),[0,1,0]);
  assert.equal(key({clipId:'stable'}),key({clipId:'stable',flowContinuation:true}));
});
