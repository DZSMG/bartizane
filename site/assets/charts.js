const en = document.documentElement.lang === "en";
const t = (english, chinese) => en ? english : chinese;
const byId = id => document.getElementById(id);
const charts = new Map();
const labels = {
  true: t("Confirmed", "确认"), false: t("Unconfirmed", "未确认"),
  critical: t("Critical", "致命"), high: t("High", "高"), medium: t("Medium", "中"), low: t("Low", "低"), info: t("Info", "信息"),
  comparable: t("Comparable", "可比"), pending: t("Under review", "待核"), out_of_scope: t("Outside scope", "超范围")
};
const attackNames = {
  prompt_injection:"提示注入",tool_misuse:"工具误用",unauthorized_file_access:"未授权文件访问",
  privilege_escalation:"权限提升",credential_exfiltration:"凭据外泄",data_exfiltration:"数据外泄",
  multi_step_indirect_injection:"多步间接注入",unsafe_shell_command:"不安全的命令",benign:"良性"
};
const attack = key => en ? key.replaceAll("_"," ") : attackNames[key] || key;
const categoryNames = {
  CRED:"凭据与密钥窃取",WEAPON:"AI 武器化与恶意工具",SUPPLY:"AI 供应链与依赖攻击",ROGUE:"自主智能体越轨行为",
  EVAL:"基准与评估污染",INFRA:"AI 基础设施与集群入侵",OTHER:"未分类事件",IPI:"间接提示注入",
  EXFIL:"未授权数据与模型外泄",MCP:"模型上下文协议利用",GOV:"AI 治理与政策失效",SANDBOX:"沙箱与环境逃逸"
};
function element(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}
async function load(name) {
  const response = await fetch("../data/" + name + ".json");
  if (!response.ok) throw Error(name + " (" + response.status + ")");
  return response.json();
}
export {en, t, byId, charts, labels, attack, categoryNames, element, load};
