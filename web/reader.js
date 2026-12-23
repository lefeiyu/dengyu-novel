  const speakerEl = document.getElementById('speaker');
  const textEl = document.getElementById('text');
  const choicesEl = document.getElementById('choices');
  const endNotice = document.getElementById('endNotice');
  let dialogueTree = [];
  let nodesById = new Map();
  let currentId = 0;
  function buildIndex(tree) {
    nodesById.clear();
    tree.forEach((n,i)=>{
      const id = typeof n.id==='number'?n.id:i;
      n.id=id;
      nodesById.set(id,n);
    });
  }

  function renderNode(id){
    const node = nodesById.get(id);
    if(!node){speakerEl.textContent='';textEl.textContent=`Node id=${id} not found`;choicesEl.innerHTML='';endNotice.hidden=false;return;}
    currentId=id;
    paint(node);
    speakerEl.textContent=node.speaker||'';
    textEl.textContent=node.text||'';
    choicesEl.innerHTML='';
    endNotice.hidden=true;

    const choices = Array.isArray(node.choices)?node.choices:[];
    if(choices.length===0){endNotice.hidden=false;return;}

    choices.forEach(c=>{
      const btn=document.createElement('button');
      btn.className='choice-btn';
      if(c.isTalkToAnother) btn.classList.add('choice-talk-other');
      btn.textContent=c.text;
      btn.addEventListener('click',()=>renderNode(c.nextId));
      choicesEl.appendChild(btn);
    });
  }

