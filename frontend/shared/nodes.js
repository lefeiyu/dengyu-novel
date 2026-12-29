// Runtime adapter over StoryForge clips. Old stories acquire persistent graph
// metadata only on an explicit edit. The track owns timing, never parentage.
const SceneNodes = (() => {
  const kinds = {nodes:'Dialogue', imageTracks:'Sprite2D', backgroundTracks:'Sprite2D',
    characterTracks:'Character', cgTracks:'Sprite2D', effectTracks:'Node',
    bgmTracks:'AudioPlayer', sfxTracks:'AudioPlayer'};
  const uid=()=>globalThis.crypto?.randomUUID?.() || 'sn-'+Date.now()+'-'+Math.random().toString(36).slice(2);
  const graphs=new WeakMap();
  const identity=()=>({x:50,y:50,scaleX:1,scaleY:1,angle:0,flipX:false,flipY:false,shear:0});
  const imageFields=['x','y','width','height','angle','flipX','flipY','opacity','zIndex','hidden','locked','underCast','assetId'];
  function prepare(story) {
    for(const c of story.chapters) {
      c.id ||= uid();
      for(const key in kinds) for(const t of c[key]||[]) t.id ||= uid();
    }
  }
  function describe(c,key,t) {
    const type=t.videoId||t.videoUrl?'VideoPlayer':key!=='nodes'?kinds[key]:
      t.type==='choice'?'Choice':['dialogue','narration'].includes(t.type)?'Dialogue':'Text';
    const nodeId=t.sceneNodeId || JSON.stringify([c.id,key,t.id]);
    return {nodeId,type,name:String(t.name||t.title||t.speaker||t.text||type).slice(0,80),
      scope:'Chapter',scopeId:c.id,parentId:null,visible:!t.hidden,opacity:t.opacity??100,
      zIndex:t.zIndex??1,assetId:t.videoId??t.assetId??t.fileName??null,
      transform:identity(),properties:{}};
  }
  class Graph {
    constructor(story) {
      this.story=story;
      this.nodes=new Map();
      this.links=new Map();
      this.refs=new WeakMap();
      for(const n of story.sceneNodes||[]) this.nodes.set(n.nodeId,n);
      for(const c of story.chapters) {
        graphs.set(c,this);
        for(const key in kinds) for(const t of c[key]||[]) {
          const d=describe(c,key,t);
          let n=this.nodes.get(d.nodeId);
          if(!n) {
            n=d;
            if(key==='imageTracks') {
              n.properties.baseWidth=t.width??30;
              n.properties.baseHeight=t.height??30;
              this.readImage(n,t);
            }
            this.nodes.set(n.nodeId,n);
          }
          if(!this.links.has(n.nodeId)) this.links.set(n.nodeId,[]);
          this.links.get(n.nodeId).push({c,key,t});
          this.refs.set(t,n);
        }
      }
    }
    readImage(n,t) {
      const {baseWidth,baseHeight}=n.properties;
      Object.assign(n.transform,{x:t.x??50,y:t.y??50,angle:t.angle||0,
        flipX:!!t.flipX,flipY:!!t.flipY,scaleX:(t.width??30)/baseWidth,scaleY:(t.height??30)/baseHeight});
      Object.assign(n,{visible:!t.hidden,opacity:t.opacity??100,zIndex:t.zIndex??1,assetId:t.assetId});
    }
    project(n) {
      const m=n.transform;
      for(const {t,key} of this.links.get(n.nodeId)||[]) {
        if(key!=='imageTracks') continue;
        Object.assign(t,{x:m.x,y:m.y,width:n.properties.baseWidth*m.scaleX,
          height:n.properties.baseHeight*m.scaleY,flipX:m.flipX,flipY:m.flipY,angle:m.angle,
          opacity:n.opacity,zIndex:n.zIndex,hidden:!n.visible,assetId:n.assetId});
      }
    }
    // All node commands pass this boundary. Failed operations mutate only a draft.
    static edit(story,command) {
      const draft=structuredClone(story);
      prepare(draft);
      draft.sceneId ||= uid();
      const g=new Graph(draft);
      const result=command(g);
      g.validate();
      draft.sceneNodes=[...g.nodes.values()];
      for(const n of draft.sceneNodes) {
        for(const {t} of g.links.get(n.nodeId)||[]) t.sceneNodeId=n.nodeId;
        g.project(n);
      }
      draft.manualEdits=true;
      return {draft,result};
    }
  }
  return {Graph,prepare,identity,uid,kinds,graphs,imageFields};
})();
if(typeof module!=='undefined') module.exports=SceneNodes;
