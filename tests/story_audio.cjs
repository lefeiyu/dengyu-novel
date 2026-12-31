const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm');
class FakeAudio {
  constructor(url){this.url=url;this.paused=true;this.currentTime=0;this.volume=1;this.loop=false;this.ended=false;}
  play(){this.paused=false;return Promise.resolve();}
  pause(){this.paused=true;}
  load(){}
  removeAttribute(name){if(name==='src')this.url='';}
}
const context=vm.createContext({
  Audio:FakeAudio,console,performance,
  localStorage:{getItem:()=>null,setItem:()=>{}},
  window:{addEventListener:()=>{},removeEventListener:()=>{}},
  document:{addEventListener:()=>{},removeEventListener:()=>{},hidden:false},
  requestAnimationFrame:()=>1,cancelAnimationFrame:()=>{},save:()=>{},
  SceneNodes:{shown:()=>true},
});
vm.runInContext(fs.readFileSync('frontend/shared/playback.js','utf8'),context);
vm.runInContext(fs.readFileSync('frontend/reader/assets/audio.js','utf8'),context);
const AudioController=vm.runInContext('StoryAudio',context);
const fixture=()=>({nodes:[0,1,2].map(timelineCol=>({id:String(timelineCol),type:'dialogue',timelineCol})),
  bgmTracks:[{id:'music',action:'play',startIndex:0,duration:2,url:'music.wav',volume:.7,loop:true,fadeMs:0}],
  sfxTracks:[{id:'effect',startIndex:0,duration:1,url:'effect.wav',volume:.8}]});

test('music and effects stop outside their ranges and never restart on the same beat',()=>{
  const controller=new AudioController(),ch=fixture(),record={};
  controller.enter(ch,0,record,true,null);
  const music=controller.music;
  assert.ok(music&&!music.el.paused);
  assert.equal(controller.active.size,2);
  controller.enter(ch,0,record,false,null);
  assert.equal(controller.active.size,2);
  controller.enter(ch,1,record,false,null);
  assert.equal(controller.music,music);
  assert.equal(controller.active.size,1);
  controller.enter(ch,2,record,false,null);
  assert.equal(controller.music,null);
  assert.equal(controller.active.size,0);
});

test('jumping into a range starts only active audio and restores only the current clip',()=>{
  const controller=new AudioController(),ch=fixture();
  controller.enter(ch,2,{},true,null);
  assert.equal(controller.active.size,0);
  controller.enter(ch,1,{},true,null);
  assert.ok(controller.music);
  assert.equal(controller.active.size,1);
  const saved={audio:{track:0,seconds:12}};
  controller.enter(ch,0,{},true,saved);
  assert.equal(controller.music.el.currentTime,12);
  controller.enter(ch,2,{},true,saved);
  assert.equal(controller.active.size,0);
});

test('flow continuations keep the same voice instead of restarting at block boundaries',()=>{
  const controller=new AudioController(),ch=fixture();
  ch.bgmTracks=[
    {id:'a',clipId:'stable',action:'play',startIndex:0,duration:1,url:'music.wav',volume:.7,loop:true,fadeMs:0},
    {id:'b',clipId:'stable',action:'play',startIndex:1,duration:1,url:'music.wav',volume:.7,loop:true,fadeMs:0,flowContinuation:true},
  ];
  controller.enter(ch,0,{},true,null);
  const music=controller.music;
  controller.enter(ch,1,{},false,null);
  assert.equal(controller.music,music);
  assert.equal(controller.music.track,1);
  controller.enter(ch,2,{},false,null);
  assert.equal(controller.active.size,0);
});
