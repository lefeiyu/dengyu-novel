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
  function timelines(story) {
    return story.chapters.flatMap(c=>c.flow?c.flow.blocks.map(b=>b.timeline):[c]);
  }
  function prepare(story) {
    for(const c of timelines(story)) {
      if(c.id==null||c.id==='') c.id=uid();
      for(const key in kinds) for(const t of c[key]||[]) if(t.id==null||t.id==='') t.id=uid();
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
  // Column vectors. Stage centre is (0,0), one unit is 1% of a design axis.
  function mul([a,b,c,d,x,y],[e,f,g,h,u,v]) {
    return [a*e+c*f,b*e+d*f,a*g+c*h,b*g+d*h,a*u+c*v+x,b*u+d*v+y];
  }
  function inverse(m) {
    const [a,b,c,d,x,y]=m, det=a*d-b*c;
    if(!m.every(Number.isFinite)||Math.abs(det)<1e-9) throw Error('变换不可逆，请检查缩放');
    return [d/det,-b/det,-c/det,a/det,(c*y-d*x)/det,(b*x-a*y)/det];
  }
  function local(t) {
    const r=t.angle*Math.PI/180, a=Math.cos(r), b=Math.sin(r);
    const x=t.scaleX*(t.flipX?-1:1), y=t.scaleY*(t.flipY?-1:1);
    return [a*x,b*x,a*t.shear-b*y,b*t.shear+a*y,t.x-50,t.y-50];
  }
  // QR keeps the shear introduced by reparenting under nonuniform scale.
  function decompose(m) {
    inverse(m);
    const [a,b,c,d,x,y]=m, sx=Math.hypot(a,b), sy=(a*d-b*c)/sx;
    return {x:x+50,y:y+50,angle:Math.atan2(b,a)*180/Math.PI,scaleX:sx,
      scaleY:Math.abs(sy),flipX:false,flipY:sy<0,shear:(a*c+b*d)/sx};
  }
  class Graph {
    constructor(story) {
      this.story=story;
      this.nodes=new Map();
      this.links=new Map();
      this.refs=new WeakMap();
      for(const n of story.sceneNodes||[]) this.nodes.set(n.nodeId,n);
      for(const c of timelines(story)) {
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
    get(id) {
      const n=this.nodes.get(id);
      if(!n) throw Error('对象不存在');
      return n;
    }
    children(id) { return [...this.nodes.values()].filter(n=>n.parentId===id); }
    ancestors(n) {
      const chain=[], seen=new Set();
      while(n) {
        if(seen.has(n.nodeId)) throw Error('不能循环绑定');
        seen.add(n.nodeId);
        chain.push(n);
        n=n.parentId==null?null:this.get(n.parentId);
      }
      return chain;
    }
    validate() {
      for(const n of this.nodes.values()) {
        this.ancestors(n);
        inverse(local(n.transform));
        if(n.parentId!=null && !this.canBind(n,this.get(n.parentId))) throw Error('父级范围不匹配');
      }
    }
    owner(n) {
      if(n.scope==='Global') return null;
      return timelines(this.story).find(c=>n.scope==='Chapter'?c.id===n.scopeId:
        c.nodes?.some(t=>t.id===n.scopeId && (!n.sceneChapter || c.id===n.sceneChapter)));
    }
    covers(n,c,scene) {
      return n.scope==='Global'||(this.owner(n)?.id===c.id && (n.scope!=='Scene'||scene?.id===n.scopeId));
    }
    state(n,c,scene) {
      const chain=this.ancestors(n);
      return {visible:chain.every(a=>a.visible && this.covers(a,c,scene)),
        opacity:chain.reduce((v,a)=>v*a.opacity/100,1),
        matrix:this.world(n),zIndex:n.zIndex+chain.slice(1).reduce((z,a)=>z+(a.type==='Group'?a.zIndex:0),0)};
    }
    changeScope(n,scope,c,scene) {
      if(!['Global','Chapter','Scene'].includes(scope)) throw Error('未知范围');
      if(scope==='Scene' && !scene?.id) throw Error('请选择有剧情的分镜');
      if(scope!=='Global' && this.links.get(n.nodeId)?.some(link=>link.c.id!==c.id))
        throw Error('已有跨章片段，请先移除其他章节的片段');
      n.scope=scope;
      n.scopeId=scope==='Scene'?scene.id:scope==='Chapter'?c.id:this.story.sceneId;
      if(scope==='Scene') n.sceneChapter=c.id;
      else delete n.sceneChapter;
    }
    canBind(n,p) {
      if(this.ancestors(p).includes(n)) return false;
      return p.scope==='Global'||(n.scope!=='Global' && this.owner(n)?.id===this.owner(p)?.id &&
        (p.scope==='Chapter'||(n.scope==='Scene'&&n.scopeId===p.scopeId)));
    }
    addClip(n,c,start,place) {
      const source=this.links.get(n.nodeId)?.[0];
      if(!source||source.key==='nodes') throw Error('请选择素材对象');
      if(n.scope!=='Global' && this.owner(n)?.id!==c.id) throw Error('跨章使用需设为全局');
      const links=this.links.get(n.nodeId);
      if(links.some(l=>l.c===c && +l.t.startIndex<=start && start<+l.t.startIndex+Number(l.t.duration||1)))
        throw Error('本幕已有该对象');
      const ref={...structuredClone(source.t),id:uid(),sceneNodeId:n.nodeId,startIndex:start,duration:1};
      (c[source.key]??=[]).push(ref);
      links.push({c,key:source.key,t:ref});
      place(c,ref);
      return ref;
    }
    world(n) {
      return this.ancestors(n).reverse().reduce((m,a)=>mul(m,local(a.transform)),[1,0,0,1,0,0]);
    }
    rebase(n,p) {
      if(p && !this.canBind(n,p)) throw Error('无法绑定到自己、子级或其他作用域');
      const world=this.world(n);
      const next=decompose(p?mul(inverse(this.world(p)),world):world);
      if(n.properties.baseWidth && (Math.abs(next.x-50)>250 || Math.abs(next.y-50)>250 ||
         [next.scaleX*n.properties.baseWidth,next.scaleY*n.properties.baseHeight].some(v=>v<.01||v>500)))
        throw Error('变换超出图片面板的可编辑范围，请先调整父级缩放');
      return next;
    }
    bind(n,p) {
      n.transform=this.rebase(n,p);
      n.parentId=p?.nodeId??null;
    }
    group(items) {
      if(!items.length) throw Error('请先选择对象');
      const first=items[0];
      if(items.some(n=>n.scope!==first.scope||n.scopeId!==first.scopeId))
        throw Error('请选择作用域相同的对象');
      const group={...first,nodeId:uid(),type:'Group',name:'新组合',parentId:null,
        transform:identity(),assetId:null,properties:{},visible:true,opacity:100,zIndex:0};
      const roots=items.filter(n=>!this.ancestors(n).slice(1).some(a=>items.includes(a)));
      for(const n of roots) {
        const m=this.world(n);
        group.transform.x+=m[4]/roots.length;
        group.transform.y+=m[5]/roots.length;
      }
      this.nodes.set(group.nodeId,group);
      for(const n of roots) this.bind(n,group);
      return group;
    }
    remove(n) {
      const links=this.links.get(n.nodeId)||[];
      if(links.some(l=>l.key==='nodes')) throw Error('请从时间轴删除剧情，以保留分支连接');
      const children=this.children(n.nodeId);
      const parent=n.parentId?this.get(n.parentId):null;
      // Compute all detached transforms first. If one fails, none are applied.
      const changes=children.map(child=>this.rebase(child,parent));
      children.forEach((child,i)=>{
        child.parentId=parent?.nodeId??null;
        child.transform=changes[i];
        this.project(child);
      });
      for(const {c,key,t} of links) c[key].splice(c[key].indexOf(t),1);
      this.links.delete(n.nodeId);
      this.nodes.delete(n.nodeId);
    }
    duplicate(root,place) {
      const copies=[];
      const copy=(n,parentId)=>{
        const clone={...structuredClone(n),nodeId:uid(),parentId,name:n.name+' 副本'};
        copies.push([n,clone]);
        for(const child of this.children(n.nodeId)) copy(child,clone.nodeId);
        return clone;
      };
      const result=copy(root,root.parentId);
      const storyIds=new Map();
      for(const [n,clone] of copies) {
        this.nodes.set(clone.nodeId,clone);
        const links=[];
        for(const {c,key,t} of this.links.get(n.nodeId)||[]) {
          const ref={...structuredClone(t),id:uid(),sceneNodeId:clone.nodeId};
          if(key==='nodes') {
            storyIds.set(t.id,ref.id);
            for(const choice of ref.choices||[]) choice.id=uid();
          }
          c[key].push(ref);
          links.push({c,key,t:ref});
          place(c,ref);
        }
        this.links.set(clone.nodeId,links);
      }
      for(const [,clone] of copies) for(const {key,t} of this.links.get(clone.nodeId)) {
        if(key!=='nodes') continue;
        if(storyIds.has(t.nextId)) t.nextId=storyIds.get(t.nextId);
        for(const choice of t.choices||[]) if(storyIds.has(choice.targetId)) choice.targetId=storyIds.get(choice.targetId);
      }
      return result;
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
  // Keep the flat editor/legacy projections usable without making them a
  // second parent store. Only the clip edited since the last render wins.
  const snapshots=new WeakMap();
  function sync(story) {
    prepare(story);
    const g=new Graph(story);
    if(!story.sceneNodes) return g;
    for(const n of [...g.nodes.values()]) {
      const links=g.links.get(n.nodeId)||[];
      if(!links.length && n.type!=='Group') {
        // A legacy delete may remove the last clip of a transformed parent.
        // Retain a transform-only group if a child cannot be safely detached.
        try { g.remove(n); }
        catch(error) {
          n.type='Group';
          n.assetId=null;
          n.properties={};
          if(typeof toast==='function') toast(error.message+'，已保留组合');
        }
        continue;
      }
      if(n.scope==='Scene' && !g.owner(n)) {
        n.visible=false;
        n.scope='Chapter';
        n.scopeId=n.sceneChapter;
        delete n.sceneChapter;
      }
      const changes=links.filter(({t})=>snapshots.has(t));
      for(const {key,t} of changes) {
        if(key!=='imageTracks') continue;
        const prev=snapshots.get(t);
        if(imageFields.some(k=>prev[k]!==t[k])) {
          g.readImage(n,t);
          for(const {t:other} of links) {
            other.locked=t.locked;
            other.underCast=t.underCast;
          }
          g.project(n);
          break;
        }
      }
      if(links.length && links[0].key!=='imageTracks' && links[0].key!=='nodes') {
        const edited=changes.find(({t})=>snapshots.get(t).assetId!==t.assetId);
        if(edited) {
          n.assetId=edited.t.assetId;
          for(const {t} of links) t.assetId=n.assetId;
        }
      }
      for(const {key,t} of links) {
        t.sceneNodeId=n.nodeId;
        if(key!=='nodes') snapshots.set(t,{...t});
        if(key==='nodes') {
          n.type=describe(links[0].c,key,t).type;
          n.assetId=t.videoId??null;
        }
      }
    }
    story.sceneNodes=[...g.nodes.values()];
    return g;
  }
  function active(c,tracks,beat,scene) {
    return activeTracks(tracks||[],beat).filter(t=>shown(c,t,scene));
  }
  function style(el,c,t,scene,base='') {
    if(!el) return;
    const state=resolve(c,t,scene);
    if(!state) return;
    const [a,b,d,e,x,y]=state.matrix;
    el.style.opacity=state.visible?(state.opacity===1?'':state.opacity):0;
    const stage=el.closest('.stage,.ts-stage,.player-stage');
    const dx=stage?x*stage.clientWidth/100:0, dy=stage?y*stage.clientHeight/100:0;
    el.style.transform=base+' matrix('+[a,b,d,e,dx,dy]+')';
  }
  function init(story) {
    if(story?.sceneNodes) return new Graph(story);
  }
  function resolve(c,t,scene) {
    const g=graphs.get(c), n=g?.refs.get(t)||g?.nodes.get(t?.sceneNodeId);
    if(n) return g.state(n,c,scene);
  }
  function shown(c,t,scene) { return resolve(c,t,scene)?.visible!==false; }
  return {sync,active,style,init,resolve,shown,mul,inverse,local,decompose,Graph,prepare,identity,uid,kinds,graphs,imageFields};
})();
if(typeof module!=='undefined') module.exports=SceneNodes;
