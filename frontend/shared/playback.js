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
