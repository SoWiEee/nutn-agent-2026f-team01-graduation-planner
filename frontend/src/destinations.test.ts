import { expect, it } from "vite-plus/test";
import { destinations, type Arrival, type Intent } from "./destinations";

const nothing: Arrival = { course: false, compared: 0, comparable: false, answered: false };

it.each<[Intent, Partial<Arrival>, string, string]>([
  ["course_question", { course: true, selected: "計算機圖學" }, "正在依課綱回答", "帶入課程問題欄"],
  ["course_question", { selected: "計算機圖學" }, "確認要用「計算機圖學」", "帶入課程問題欄"],
  ["course_question", {}, "請選擇一門課", "帶入課程問題欄"],
  ["course_compare", { compared: 2, comparable: true }, "比較結果在下方", "按「建立課程比較」"],
  ["course_compare", { compared: 5 }, "請確認比較清單", "按「建立課程比較」"],
  ["course_compare", {}, "請選擇要比較的課程", "請選擇要比較的課程"],
  ["semester_plan", {}, "正在查詢", "帶入規劃欄"],
  ["interest_exploration", { found: 0 }, "還沒有列出課程", "帶入探索欄"],
  ["interest_exploration", { found: 2 }, "列在下方", "帶入探索欄"],
  ["interest_exploration", {}, "列在下方", "帶入探索欄"],
  ["graduation_progress", {}, "本機修課紀錄", "本機修課紀錄"],
])("%s with %o says what happens next", (intent, known, user, dev) => {
  const { next } = destinations[intent];
  expect(next.user({ ...nothing, ...known })).toContain(user);
  expect(next.dev({ ...nothing, ...known })).toContain(dev);
});

it("keeps the phone chat open only when the result is written there", () => {
  const inChat = (known: Partial<Arrival>) =>
    (Object.keys(destinations) as Intent[]).filter((intent) =>
      destinations[intent].resultInChat({ ...nothing, ...known }),
    );
  expect(inChat({})).toEqual(["graduation_progress"]);
  expect(inChat({ course: true, answered: true })).toEqual([
    "course_question",
    "graduation_progress",
    "interest_exploration",
  ]);
});
