const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs'), vm = require('node:vm');
const context = vm.createContext({ console, structuredClone, crypto: require('crypto').webcrypto });
for (const p of ['shared/playback', 'shared/media', 'shared/nodes', 'creator/studio-assets/story-flow', 'creator/studio-assets/lanes'])
  vm.runInContext(fs.readFileSync('frontend/' + p + '.js', 'utf8'), context);
const [Flow, Lanes] = vm.runInContext('[StoryFlow, TimelineLanes]', context);

test('laneCount never shrinks back to 2 after addLane and outer-chapter additions are never dropped', () => {
  const ch = { id: 'c1', title: '轨道测试', laneCount: 2,
    nodes: [{ id: 'n0', type: 'dialogue', speaker: 'A', text: '第一句', timelineCol: 0 }, { id: 'n1', type: 'dialogue', speaker: 'B', text: '第二句', timelineCol: 1 }],
    backgroundTracks: [{ id: 'bg1', assetId: 's1', startIndex: 0, duration: 2, lane: 1 }],
    characterTracks: [{ id: 'c1t', assetId: 'a1', startIndex: 0, duration: 2, slot: 'left' }, { id: 'c2t', assetId: 'a2', startIndex: 0, duration: 2, slot: 'right' }],
    cgTracks: [{ id: 'cg1', assetId: 'cg1', startIndex: 1, duration: 1 }],
    bgmTracks: [{ id: 'bgm1', url: '/a.mp3', startIndex: 0, duration: 2 }],
    sfxTracks: [] };
  Flow.unpack(ch);
  // 用户在导图层（外层章节）点了新建轨道并直接加了一条背景/人物，且写了 cg
  ch.laneCount = 6;
  ch.backgroundTracks ||= []; ch.characterTracks ||= []; // 模拟 ensureChapterTracks 在外层建数组
  ch.backgroundTracks.push({ id: 'outer_bg', assetId: 's2', startIndex: 2, duration: 2 });
  ch.characterTracks.push({ id: 'outer_c', assetId: 'a2', startIndex: 1, duration: 1 });

  const packed = Flow.compile(ch);
  assert(packed.laneCount >= 6, 'laneCount should keep >=6, got ' + packed.laneCount);
  assert(packed.backgroundTracks.some(t => t.id === 'outer_bg'), 'outer-added background lost');
  assert(packed.characterTracks.some(t => t.id === 'outer_c'), 'outer-added character lost');
  assert.equal(packed.backgroundTracks.length, 2);
  assert.equal(packed.characterTracks.length, 3);
  assert.equal(packed.cgTracks.length, 1);
  assert.equal(packed.bgmTracks.length, 1);

  // 再来一次 pack/unpack 往返（模拟重新进入编辑器），轨道数和 laneCount 都不掉
  ch.flow && Flow.unpack(ch); // already unpacked -> no-op
  const round = Flow.compile(ch);
  const ch2 = structuredClone(round);
  Flow.unpack(ch2);
  const round2 = Flow.compile(ch2);
  assert(round2.laneCount >= 6, 'roundtrip laneCount shrank');
  assert.equal(round2.backgroundTracks.length, 2);
  assert.equal(round2.characterTracks.length, 3);
  assert.equal(round2.cgTracks.length, 1);
});

test('TimelineLanes.drop and place never displace existing background/character/audio tracks', () => {
  const ch = { laneCount: 4, nodes: [{ id: 'n', type: 'dialogue', text: 'hi', timelineCol: 0 }],
    backgroundTracks: [{ id: 'bg', startIndex: 0, duration: 10, lane: 1 }],
    characterTracks: [{ id: 'ca', startIndex: 0, duration: 10, lane: 2 }],
    bgmTracks: [{ id: 'music', startIndex: 0, duration: 10, lane: 3 }], sfxTracks: [] };
  const newcomer = { id: 'cb', startIndex: 0, duration: 5, lane: 1 }; // 故意放到背景所在轨道
  ch.characterTracks.push(newcomer);
  Lanes.drop(ch, newcomer, 'character');
  assert.equal(ch.backgroundTracks[0].lane, 1, 'background lane must not move');
  assert.equal(ch.characterTracks[0].lane, 2, 'existing character lane must not move');
  assert.notEqual(newcomer.lane, 1, 'new character on occupied background lane must move to another free lane');
  assert.notEqual(newcomer.lane, 2);
  assert.notEqual(newcomer.lane, 3);
  assert(ch.laneCount >= newcomer.lane + 1, 'laneCount grows to cover new track');

  // CG 轨道在 all=true 下出现在轨道片段列表中
  ch.cgTracks = [{ id: 'cgA', startIndex: 1, duration: 2, lane: 5 }];
  const allKinds = Lanes.clips(ch, true).map(x => x.kind);
  assert(allKinds.includes('cg'), 'cg tracks must be listable on timeline tracks');
});