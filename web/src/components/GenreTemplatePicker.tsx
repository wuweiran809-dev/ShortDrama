export type Tpl = { name: string; genre: string; idea: string }
export const TEMPLATES: Tpl[] = [
  { name: '重生复仇逆袭', genre: '都市爽剧/重生逆袭', idea: '豪门弃女含冤重生回到悲剧前夜，凭前世记忆手撕渣男与心机贱妹，夺回家产、商战打脸全场，登顶人生赢家' },
  { name: '霸总先婚后爱', genre: '都市言情/霸总甜宠', idea: '落魄千金被迫顶替妹妹嫁给冷面总裁，从契约婚姻到层层误会再到双向救赎，先婚后爱甜中带虐' },
  { name: '战神赘婿归来', genre: '都市热血/赘婿逆袭', idea: '隐忍多年的赘婿其实是叱咤风云的战神，岳家欺辱、对手挑衅之下身份层层曝光，王者归来震慑全场' },
  { name: '古风虐恋家国', genre: '古装言情/虐恋', idea: '乱世之中将军与敌国公主身不由己地相爱，家国大义与儿女情长激烈碰撞，权谋、误会与牺牲交织' },
  { name: '悬疑豪门翻盘', genre: '悬疑/复仇逆袭', idea: '看似普通的女孩卷入豪门连环阴谋，亲人之死另有真相，她步步为营揭开惊天秘密、绝地翻盘' },
]
export function GenreTemplatePicker({ onPick }: { onPick: (t: Tpl) => void }) {
  return <div className="flex flex-wrap gap-2">{TEMPLATES.map(t => (
    <button key={t.name} onClick={() => onPick(t)} className="text-sm px-3 py-1.5 rounded-lg border border-line text-sub hover:text-ink hover:border-brand/50">{t.name}</button>
  ))}</div>
}
