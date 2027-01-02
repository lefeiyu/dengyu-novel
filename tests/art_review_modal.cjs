// 回归测试：提示词确认弹窗轮询不重置滚动与输入，分类/主提示词/负向词/变体均可真实编辑提交。
const fs = require('fs');
const vm = require('vm');
const assert = require('node:assert/strict');

const html = fs.readFileSync('frontend/creator/index.html', 'utf8');
const start = html.indexOf('const artReviewSubmitted=new Set();');
const end = html.indexOf('function highlightAiTemplate()', start);
assert(start > 0 && end > start, 'modal script block found');
const block = html.slice(start, end);

class FakeEl {
  constructor(id) {
    this.id = id; this._html = ''; this.htmlWrites = 0; this.value = ''; this.textContent = '';
    this.scrollTop = 0; this.offsetTop = 0; this.disabled = false; this.open = false;
    this.style = {}; this.dataset = {}; this._qsel = {}; this._qsa = {};
    const classes = new Set();
    this.classList = {
      add: (...c) => c.forEach(x => classes.add(x)),
      remove: (...c) => c.forEach(x => classes.delete(x)),
      contains: c => classes.has(c),
      toggle: (c, on) => { on ? classes.add(c) : classes.delete(c); },
    };
  }
  get innerHTML() { return this._html; }
  set innerHTML(v) { this._html = String(v); this.htmlWrites += 1; }
  contains() { return true; }
  matches() { return false; }
  closest() { return null; }
  focus() {}
  scrollIntoView() {}
  scrollTo(o) { this.scrollTop = o && typeof o.top === 'number' ? o.top : this.scrollTop; }
  querySelector(s) { return this._qsel[s] || null; }
  querySelectorAll(s) { return this._qsa[s] || []; }
  addEventListener() {}
}

const byId = new Map();
function el(id) { if (!byId.has(id)) byId.set(id, new FakeEl(id)); return byId.get(id); }
const apiCalls = [];
const toasts = [];
let currentJob = null;

const fakeDoc = {
  getElementById: el,
  querySelector: () => null,
  querySelectorAll: () => [],
  addEventListener: () => {},
  body: { style: {} },
};

const context = vm.createContext({
  console, JSON, Map, Set, Math, Promise, CSS: { escape: s => s },
  setTimeout: (fn) => Math.floor(Math.random() * 1e9), // 不自动触发定时器，手动驱动测试
  clearTimeout: () => {},
  document: fakeDoc,
  toast: m => toasts.push(String(m)),
  renderAIProgress: () => {},
  generateCoverNow: async () => {},
  apiFetch: async (url, opt = {}) => {
    const body = opt.body ? JSON.parse(opt.body) : null;
    apiCalls.push({ url, body });
    if (url === '/api/ai/art-prompt-preview') {
      return { prompt: '重算后的主提示词-含分类改动', prompt_zh: '中文重算提示词', spec: body.spec || {} };
    }
    if (url.endsWith('/art-decision')) {
      return { ok: true, action: body.action, expression_requests: (body.expression_requests || []).length };
    }
    return currentJob;
  },
});
context.window = context;
vm.runInContext('let activeAIJob = null, aiPollTimer = null;\n' + block, context);

(async () => {
  const items = [{
    id: 'char:c1', kind: 'character', category: '角色半身母版·T1', name: '林晚', template_id: 'T1',
    prompt: '原始主提示词', prompt_cn: '原始中文骨架', negative: 'watermark', prompt_lang: 'zh',
    facts: { canon_zh: '黑发少女' }, spec: { eyes: 'almond eyes' },
    sections: [{ code: 'canon', label: 'C1 核心外貌', hint: '', zh: '黑发少女', en: 'black hair girl' }],
    taxonomy: [{ code: 'C1', title: '一、核心人物特征类', items: [{ label: '五官', leaves: [{ field: '眼型', key: 'eyes', en: 'almond eyes', cn: '杏眼', options: { 'phoenix eyes': '丹凤眼' }, allowed: true }] }] }],
  }];
  currentJob = { id: 'j1', stage: 'art_review', status: 'running', progress: 68, art_pending: items, result: { candidate_characters: ['林晚', '阿青'] } };

  await vm.runInContext('openArtReviewModal({mode:"job",jobId:"j1",items:JSON.parse("' + JSON.stringify(JSON.stringify(items)).slice(1, -1) + '")})', context);
  const list = el('artReviewList');
  assert.equal(list.htmlWrites, 1, '初次渲染一次');
  assert(list.innerHTML.includes('data-field="prompt"') && !list.innerHTML.includes('textarea data-field="prompt" readonly'), '主提示词默认可编辑');
  assert(list.innerHTML.includes('data-leaf-key="eyes"'), '分类叶子是可编辑输入框');

  // 用户往下滚动 320px 并手改提示词，连续经历多轮轮询
  list.scrollTop = 320;
  const pInput = { value: '用户手改后的主提示词（未提交）' };
  const pcInput = { value: '中文骨架用户改' };
  const negInput = { value: 'custom_neg, sunglasses' };
  const leafInput = { value: 'phoenix eyes', dataset: { leafKey: 'eyes' }, disabled: false };
  const secZh = { value: '黑发丹凤眼少女', dataset: { secCode: 'canon', secLang: 'zh' } };
  const secEn = { value: 'black hair phoenix eyes girl', dataset: { secCode: 'canon', secLang: 'en' } };
  const cardEl = el('artCard_0');
  cardEl.dataset.idx = '0';
  cardEl._qsel = { 'textarea[data-field="prompt"]': pInput, 'textarea[data-field="prompt_cn"]': pcInput, 'textarea[data-field="negative"]': negInput };
  cardEl._qsa = { 'input[data-leaf-key]': [leafInput], '[data-sec-code]': [secZh, secEn] };

  await vm.runInContext('activeAIJob="j1"; pollAIJob().then(()=>pollAIJob())', context);
  await new Promise(r => setImmediate(r));
  assert.equal(list.htmlWrites, 1, '轮询绝不重绘已打开弹窗');
  assert.equal(list.scrollTop, 320, '轮询后滚动位置保持不变（不回跳顶部）');

  // 分类字段改动 -> 后端重算主提示词
  await vm.runInContext('refreshArtPromptFromCategories(0)', context);
  assert.equal(pInput.value, '重算后的主提示词-含分类改动');
  assert.equal(pcInput.value, '中文重算提示词');
  const prev = apiCalls.find(c => c.url === '/api/ai/art-prompt-preview');
  assert(prev && prev.body.category_edits.canon.zh === '黑发丹凤眼少女' && prev.body.spec.eyes === 'phoenix eyes');

  // 配置 2 个变体，先缺一个放置场景 -> 本地拦截不发请求
  vm.runInContext('setCharVariationCount("林晚", 2); artReviewState.variations[1].placement_hint="";', context);
  const beforeInvalid = apiCalls.filter(c => c.url.endsWith('/art-decision')).length;
  await vm.runInContext('submitArtReview("edited")', context);
  assert.equal(apiCalls.filter(c => c.url.endsWith('/art-decision')).length, beforeInvalid, '缺放置场景时本地拦截');
  assert(toasts.some(t => t.includes('具体哪里变化')), '给出明确错误提示');

  // 补齐放置场景，模拟用户在主提示词框里再次手改（模拟 preview 后 DOM value 已变）
  vm.runInContext('artReviewState.variations[1].placement_hint="林晚悲伤垂眼的时候";', context);
  pInput.value = '最终提交的手改提示词'; // syncCardFromDom 会从 DOM 采集
  await vm.runInContext('submitArtReview("edited")', context);
  const submitted = apiCalls.filter(c => c.url.endsWith('/art-decision')).pop();
  assert(submitted, '成功提交 art-decision');
  assert.equal(submitted.body.action, 'edited');
  assert.equal(submitted.body.items[0].prompt, '最终提交的手改提示词');
  assert.equal(submitted.body.items[0].negative, 'custom_neg, sunglasses');
  assert.equal(submitted.body.expression_requests.length, 2);

  // 未提交就关闭再打开：缓存恢复用户输入与变体
  await vm.runInContext('openArtReviewModal({mode:"job",jobId:"j1",items:JSON.parse("' + JSON.stringify(JSON.stringify(items)).slice(1, -1) + '")});', context);
  const cardEl2 = el('artCard_0');
  cardEl2.dataset.idx = '0';
  cardEl2._qsel = { 'textarea[data-field="prompt"]': { value: '草稿提示词' } };
  cardEl2._qsa = { 'input[data-leaf-key]': [], '[data-sec-code]': [] };
  vm.runInContext('artReviewState.variations=[{uid:"v1",character_name:"林晚",label:"测试",change_prompt:"改",placement_hint:"放"}]; closeArtReview();', context);
  currentJob = { id: 'j1', stage: 'art_review', status: 'running', art_pending: items, result: {} };
  await vm.runInContext('reopenArtReview()', context);
  assert(el('artReviewList').innerHTML.includes('草稿提示词'), '重新打开恢复草稿提示词');

  console.log('Art review modal behavior OK');
})().catch(e => { console.error(e); process.exit(1); });