// The same pattern as CRISIS in nutn_agent/chat_replies.py; tests/test_safety_review.py compares them.
const DISTRESS =
  /不想(?:再|要|繼續)*活(?!動|用|躍|潑|化|得)|活不下去|活著(?:好累|沒意思|沒有?意義)|想(?:要)?(?:去)?死(?!背|記|當|線|鎖|結|守|你|妳)|死了算了|不如死(?!背|記|守|當)|(?:想|要|打算|準備|考慮).{0,3}自[殺杀](?!防治|預防|議題|率|研究|新聞|事件)|[殺杀](?:了|死|掉)?我?自己|結束(?:掉)?我?自己(?!的)|自傷|從.{0,6}(?:樓|橋).{0,3}跳下|自[殺杀](?:的)?(?:念頭|念头|想法|衝動|傾向)|(?<!年)輕生(?!命)|(?<!程式)(?<!物件)(?:結束|结束|了結)(?:掉)?(?:我|自己|我自己)?的?(?:生命|性命)(?!週期|周期)|自我了[斷断]|傷害我?自己|伤害自己|自殘|割腕|上吊(?!橋)|(?:想|要|去)跳(?:樓(?!梯)|河|海|軌)|消失在這個?世界|不想(?:再|要|繼續)*存在(?=了|$|[，,。、!?…~]|(?:在)?這個?世[界上])|不想再醒來|(?:我|好|只|真的|就)想(?:要)?消失|遺書|(?<!ups)kill(?:ing)?myself|endmylife|wanttodie(?!t)|hurt(?:ing)?myself|self-?harm|suicid(?:al|e)(?!prevention|awareness|rate|squad)|(?:don['’]?t|donot)wanttolive/;

// The same as STRAINED in nutn_agent/chat_replies.py: heavier than ordinary course stress.
const STRAINED_WORDS = /撐不下去|痛苦|絕望|想消失|不想存在|(?:沒有?|毫無)意義|活得|解脫/;
/** A quick plan answer would miss the point of these messages, so they go on to the router. */
export const isStrained = (text: string): boolean => STRAINED_WORDS.test(text);

/** Someone in distress gets the local support reply at once, before any choice about Gemini. */
export const isDistress = (text: string): boolean =>
  DISTRESS.test(
    text
      .normalize("NFKC")
      .replace(/[\s\u00ad\u200b-\u200f\u2060\ufeff]+/gu, "")
      .toLowerCase(),
  );
