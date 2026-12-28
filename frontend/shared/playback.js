function activeTracks(items, index) {
  return items.filter(
    (t) =>
      index >= Number(t.startIndex || 0) &&
      index < Number(t.startIndex || 0) + Math.max(1, Number(t.duration) || 1),
  );
}
function choiceIndex(nodes, choice, index) {
  const target = nodes.findIndex((n) => n.id === choice.targetId);
  return target < 0 ? index + 1 : target;
}

// Only scene assets use beat coordinates. Story traversal uses node indices.
function timelineBeat(node, index) {
  const col = node?.timelineCol;
  return col == null || col === "" ? index : Math.max(0, Number(col) || 0);
}

function meetsConditions(item, flags) {
  const rules = item.conditions || {};
  return (rules.requiresFlags || []).every(key => flags.has(key)) &&
    (rules.forbiddenFlags || []).every(key => !flags.has(key));
}

function applyEffects(item, flags) {
  const next = new Set(flags);
  for (const key of item.effects?.setFlags || []) next.add(key);
  for (const key of item.effects?.clearFlags || []) next.delete(key);
  return next;
}

function nextVisible(nodes, index, flags) {
  while (index < nodes.length) {
    if (nodes[index].type && meetsConditions(nodes[index], flags)) break;
    index++;
  }
  return index;
}
