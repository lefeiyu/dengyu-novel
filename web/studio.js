const $ = id => document.getElementById(id)
const pretty = obj => JSON.stringify(obj,null,2)
let book
function notice(s){$('status').textContent=s}
function guard(fn){
  return async event=>{try{await fn(event)}catch(e){notice(e.message)}}
}
const imageURL = s=> /^data:image\/(png|jpeg|webp);base64,[a-z0-9+/=]+$/i.test(s)?s:''
function portrait(n){
  const short=n.speaker==='林澈', hair=short?'#202337':'#472c42'
  const svg=`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 500">
  <path fill="${hair}" d="M74 110Q65 10 150 10T226 110L${short?'212 160H88':'250 330H50'}Z"/>
  <path fill="#f3c6a9" d="M130 140h40v65h-40z"/><ellipse cx="150" cy="103" rx="64" ry="72" fill="#ffdbc0"/>
  <path fill="${hair}" d="M80 116Q62 5 150 16Q232 6 220 130L170 53Q154 90 95 100L130 62Z"/>
  <path fill="none" stroke="#543846" stroke-width="5" stroke-linecap="round" d="M119 109v6m62-6v6M140 143q10 ${n.face.includes('笑')?14:0} 20 0"/>
  <path fill="${short?'#33445f':'#963f56'}" d="M10 500L28 246Q28 200 125 182L150 211L175 182Q272 200 272 246L290 500Z"/>
  <path fill="#e2ab71" d="M95 189L150 238L205 189L175 180L150 207L125 180Z"/></svg>`
  return 'data:image/svg+xml,'+encodeURIComponent(svg)
}
function paint(n){
  const bg=imageURL(book.assets['景/'+n.scene])
  $('stage').style.backgroundImage=bg?'url('+bg+')':''
  $('portrait').hidden=!n.speaker
  $('portrait').src=imageURL(book.assets[n.speaker+'/'+n.face])||imageURL(book.assets[n.speaker+'/*'])||portrait(n)
  $('tag').textContent=book.title+'　/　'+n.scene
  $('progress').textContent='#'+n.original+'　'+Object.keys(n.flags).join(' · ')
  $('node').value=n.original
  selectNode()
}
function selectNode(){
  const n=book.nodes.find(x=>x.id===+$('node').value)
  $('edit').value=pretty(n)
  $('source').textContent=(n.invented?'改编依据':'原文')+' L'+n.line+'　'+book.source[n.line-1]
  $('assets').replaceChildren()
  const keys=['景/'+n.scene]
  if(n.speaker)keys.push(n.speaker+'/*',n.speaker+'/'+n.face)
  for(const key of keys){
    const label=document.createElement('label'), file=document.createElement('input')
    label.className='upload'
    label.textContent=key.replace('/*',' / 默认立绘')
    file.type='file'; file.accept='image/png,image/jpeg,image/webp'
    file.onchange=()=>{
      const reader=new FileReader()
      reader.onload=()=>{
        if(!imageURL(reader.result))return notice('图片格式无效')
        book.assets[key]=reader.result
        $('json').value=pretty(book)
        renderNode([...nodesById.values()].find(x=>x.original===n.id).id)
      }
      reader.readAsDataURL(file.files[0])
    }
    label.append(file);$('assets').append(label)
  }
}
async function run(data,focus=0){
  notice('正在生成与检查…')
  const real=$('real').checked
  const response=await fetch('/run',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...data,real})})
  const result=await response.json()
  if(!response.ok)throw Error(result.detail)
  book=result.book
  $('json').value=pretty(book)
  $('node').replaceChildren(...book.nodes.map(n=>new Option('#'+n.id+'　'+(n.speaker||'旁白')+' · '+n.text.slice(0,13),n.id)))
  buildIndex(result.tree)
  renderNode(result.tree.find(n=>n.original===focus)?.id??0)
  notice(book.mode+'生成 · '+book.nodes.length+' 个节点 · '+(real?'模型复核':'规则初筛')+'\n'+(result.warnings.join('\n')||'未发现冲突，仍需人工审核。'))
}
$('node').onchange=()=>renderNode([...nodesById.values()].find(n=>n.original===+$('node').value).id)
$('apply').onclick=guard(()=>{
  const edited=JSON.parse($('edit').value)
  return run({book:{...book,nodes:book.nodes.map(n=>n.id===+$('node').value?edited:n)}},edited.id)
})
$('remove').onclick=guard(()=>{
  const id=+$('node').value
  if(!id)throw Error('入口不可删除')
  const copy=structuredClone(book), target=copy.nodes.find(n=>n.id===id)
  copy.nodes=copy.nodes.filter(n=>n.id!==id)
  for(const n of copy.nodes){
    if(target.choices.length===1 && n.choices.some(c=>c.nextId===id)){
      const next=target.choices[0]
      if(next.requires.length||next.setFlags.length||next.clearFlags.length)throw Error('请在完整 JSON 中调整条件跳转')
      for(const c of n.choices)if(c.nextId===id)c.nextId=next.nextId
    }else n.choices=n.choices.filter(c=>c.nextId!==id)
  }
  // Prune incoming options only when every reachable instance loses its last exit.
  for(const n of copy.nodes){
    n.choices=n.choices.filter(c=>{
      const dest=copy.nodes.find(x=>x.id===c.nextId)
      if(!dest.choices.length)return true
      const instances=Array.from(nodesById.values()).filter(x=>x.original===n.id &&
        c.requires.every(k=>x.flags[k]))
      return instances.some(x=>{
        const flags={...x.flags}
        for(const k of c.clearFlags)delete flags[k]
        for(const k of c.setFlags)flags[k]=true
        return dest.choices.some(edge=>edge.requires.every(k=>flags[k]))
      })
    })
  }
  return run({book:copy})
})
$('check').onclick=guard(()=>run({book:JSON.parse($('json').value)}))
$('generate').onclick=guard(()=>run({text:$('input').value}))
$('project').onchange=guard(async e=>run({book:JSON.parse(await e.target.files[0].text())}))
$('txt').onchange=guard(async e=>{$('input').value=await e.target.files[0].text()})
$('reset').onclick=()=>renderNode(0)
$('save').onclick=guard(()=>{localStorage.setItem('isle',JSON.stringify({nodes:book.nodes,currentId}));notice('已保存当前进度')})
$('restore').onclick=guard(()=>{
  const slot=JSON.parse(localStorage.getItem('isle'))
  if(!slot||pretty(slot.nodes)!==pretty(book.nodes))throw Error('没有匹配此剧本的存档')
  renderNode(slot.currentId);notice('已恢复进度')
})
$('export').onclick=()=>{
  const a=document.createElement('a')
  a.href=URL.createObjectURL(new Blob([pretty(book)],{type:'application/json'}))
  a.download=book.title+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)
}
guard(async()=>{
  const {model}=await (await fetch('/mode')).json()
  if(model){$('model').textContent='发送文本至 '+model;$('real').disabled=false}
  $('input').value=await (await fetch('/example.txt')).text()
  await run({text:$('input').value})
})()
