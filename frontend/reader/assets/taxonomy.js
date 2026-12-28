// The groups define filterable genres. Shortcuts affect display order only.
const genreGroups = {
  情感: ["言情", "校园", "青春", "婚恋", "家庭", "治愈", "成长"],
  现实: ["都市", "职场", "商战", "娱乐圈", "年代", "体育", "美食", "日常"],
  古代: ["古风", "历史", "宫廷", "权谋", "宅斗", "武侠", "仙侠"],
  幻想: ["奇幻", "玄幻", "魔法", "神话", "东方幻想", "西方幻想"],
  科幻: ["科幻", "未来世界", "星际", "机甲", "赛博朋克"],
  悬疑: ["悬疑", "推理", "探案", "犯罪", "心理", "恐怖", "灵异"],
  冒险: ["冒险", "末世", "生存", "灾难", "无限流", "游戏世界"],
  轻松: ["喜剧", "轻小说", "萌宠", "田园"],
};

const genreShortcuts = {
  全部: ["悬疑", "历史", "奇幻", "言情", "都市", "科幻", "古风", "冒险"],
  男频: ["玄幻", "武侠", "历史", "科幻", "悬疑", "都市", "冒险", "仙侠"],
  女频: ["言情", "古风", "历史", "校园", "奇幻", "悬疑", "都市", "治愈"],
};

// Keep exact old labels selectable where published; never infer synonyms.
const legacyGenres = ["恋爱", "幻想"];

// Metadata vocabulary only. No tag is assigned or interpreted as a capability.
const tagGroups = {
  世界观: ["穿越", "重生", "穿书", "系统", "异世界", "架空世界", "平行时空", "时间循环", "经营", "基建", "种田", "克苏鲁"],
  情感关系: ["甜宠", "虐恋", "暗恋", "双向奔赴", "先婚后爱", "青梅竹马", "欢喜冤家", "破镜重圆", "日久生情", "宿敌", "救赎", "群像"],
  剧情特点: ["复仇", "逆袭", "成长", "智斗", "反转", "烧脑", "身份反转", "黑化", "失忆", "真假身份", "强强", "无CP"],
  互动玩法: ["多结局", "多角色攻略", "分支剧情", "阵营选择", "解谜推理", "生存挑战", "角色扮演", "自由探索", "经营养成", "隐藏剧情"],
};

const standardGenres = new Set(Object.values(genreGroups).flat());
function tagKind(tag) {
  if (Object.hasOwn(genreShortcuts, tag) && tag !== "全部") return "频道";
  // Flat legacy tags have no explicit type. Prefer genre for shared names.
  if (standardGenres.has(tag) || legacyGenres.includes(tag)) return "题材";
  return Object.keys(tagGroups).find((key) => tagGroups[key].includes(tag)) || "作品标签";
}
