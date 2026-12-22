import { expect, it } from "vite-plus/test";
import { asksToRemember } from "./planSelection";

it("sends only remember-or-correct requests to the memory proposal", () => {
  for (const text of [
    "可以幫我記住我喜歡畫畫嗎",
    "我的興趣改成畫畫跟做遊戲",
    "remember that I like security",
  ])
    expect(asksToRemember(text)).toBe(true);
  for (const text of [
    "我喜歡遊戲，推薦有什麼課",
    "你記得我上次問什麼嗎",
    "remember the milk",
    "依我的興趣推薦",
  ])
    expect(asksToRemember(text)).toBe(false);
});
