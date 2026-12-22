// The DESIGN.md rules that a machine can check. Judgment calls stay in DESIGN.md.
import { expect, test } from "vite-plus/test";
import pkg from "../../package.json";
import { stylesheets as css } from "./cssSources";

const read = (globbed: Record<string, string>) => Object.entries(globbed);
const vue = read(
  import.meta.glob<string>("../**/*.vue", { query: "?raw", import: "default", eager: true }),
);
const tokens = css.find(([file]) => file.endsWith("tokens.css"))![1];
const uispace = css.find(([file]) => file.endsWith("uispace.css"))![1];
const styleOf = (text: string) =>
  [...text.matchAll(/<style[^>]*>([\s\S]*?)<\/style>/g)].map((m) => m[1]).join("\n");
const allStyles = [...css, ...vue.map(([file, text]) => [file, styleOf(text)] as const)];
const rules = (text: string) =>
  [...text.matchAll(/([^{}]+)\{([^{}]*)\}/g)].map((m) => ({ selector: m[1].trim(), body: m[2] }));

test("icons come from icons.ts; only the Gemini mark draws its own path", () => {
  expect(vue.length).toBeGreaterThan(15);
  const gemini = "M12 2.5c.8 5.2";
  const inline = vue.flatMap(([file, text]) =>
    [...text.matchAll(/<path\s+d="([^"]*)"/g)]
      .filter((m) => !m[1].startsWith(gemini) && !file.endsWith("GeminiModeSwitch.vue"))
      .map(() => file),
  );
  expect(inline).toEqual([]);
  const strokes = vue.filter(([, text]) => /stroke-width/.test(styleOf(text))).map(([f]) => f);
  expect(strokes).toEqual([]);
});

// A Button either names its variant or carries its own class (icon, send, chip controls).
test("every plain ui-sdk Button names its variant", () => {
  const missing = vue.flatMap(([file, text]) =>
    [...text.matchAll(/<Button\b[^>]*>/g)]
      .filter((m) => !/data-variant=/.test(m[0]))
      .filter((m) => !/\sclass="(?!secondary")[^"]+"/.test(m[0]))
      .map((m) => `${file}: ${m[0].replace(/\s+/g, " ").slice(0, 80)}`),
  );
  expect(missing).toEqual([]);
});

test("the highlighter sits only behind the page title", () => {
  const uses = allStyles.flatMap(([file, text]) =>
    rules(text)
      .filter((r) => r.body.includes("var(--notebook-marker)"))
      .map((r) => `${file}: ${r.selector}`),
  );
  expect(uses.length).toBeGreaterThan(0);
  expect(uses.filter((use) => !use.endsWith(".page-identity h1::after"))).toEqual([]);
});

test("dialogs and menus keep only uispace's entrance", () => {
  const overlay = /dialog|menu|data-slot="(dialog|menu|popover|select)/i;
  const animated = allStyles.flatMap(([file, text]) =>
    rules(text)
      .filter((r) => overlay.test(r.selector) && /(^|;)\s*animation(-name)?\s*:/.test(r.body))
      .map((r) => `${file}: ${r.selector}`),
  );
  expect(animated).toEqual([]);
});

test("uispace is pinned and only the used files are imported", () => {
  expect(pkg.dependencies["@uispace/theme"]).toMatch(/^\d+\.\d+\.\d+$/);
  const imports = [...uispace.matchAll(/@import\s+"@uispace\/theme\/([a-z]+)\.css"/g)].map(
    (m) => m[1],
  );
  expect(imports).toEqual(["tokens", "controls", "surfaces", "extras", "ui", "motion", "focus"]);
});

test("ui-sdk is the only component library", () => {
  expect(Object.keys(pkg.dependencies).sort()).toEqual([
    "@ui-sdk/core",
    "@ui-sdk/vue",
    "@uispace/theme",
    "pinia",
    "vue",
    "vue-router",
  ]);
});

function palette(selector: string) {
  const block = rules(tokens).find((r) => r.selector === selector)!.body;
  return Object.fromEntries(
    [...block.matchAll(/(--[a-z-]+):\s*(#[0-9a-f]{6})\s*;/gi)].map((m) => [m[1], m[2]]),
  );
}
function luminance(hex: string) {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
const contrast = (a: string, b: string) => {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
};

test("text and action colours meet WCAG AA in both themes", () => {
  const light = palette(":root");
  const themes = { light, dark: { ...light, ...palette(':root[data-theme="dark"]') } };
  const pairs = [
    ["--ink", "--paper"],
    ["--ink", "--surface"],
    ["--muted", "--paper"],
    ["--muted", "--surface"],
    ["--accent", "--paper"],
    ["--accent", "--surface"],
    ["--action-ink", "--action"],
    ["--success", "--surface"],
    ["--warning", "--surface"],
    ["--query-error", "--surface"],
  ];
  const failing = Object.entries(themes).flatMap(([name, t]) =>
    pairs
      .filter(([fg, bg]) => contrast(t[fg], t[bg]) < 4.5)
      .map(([fg, bg]) => `${name} ${fg} on ${bg}: ${contrast(t[fg], t[bg]).toFixed(2)}`),
  );
  expect(failing).toEqual([]);
});

// The app's CSP is style-src 'self': HTML the app writes (print pages, exports) must link a stylesheet.
test("generated HTML carries no inline styles, which the CSP would block", () => {
  const scripts = Object.entries(
    import.meta.glob<string>(["../**/*.ts", "!../**/*.test.ts", "!../**/*.d.ts"], {
      query: "?raw",
      import: "default",
      eager: true,
    }),
  );
  expect(scripts.length).toBeGreaterThan(10);
  const inline = scripts.filter(([, text]) => /<style[\s>]|\sstyle=["']/i.test(text));
  expect(inline.map(([file]) => file)).toEqual([]);
});

// Buttons get their look from data-variant in app.css; components add only layout.
// Ratchet: these counts may only fall, and a new component starts at zero.
const BUTTON_RESTYLE_BASELINE: Record<string, number> = {
  "../components/CourseComparison.vue": 6,
  "../components/GraduationGaps.vue": 2,
  "../components/IStuImportPanel.vue": 1,
  "../components/PlanComparison.vue": 1,
  "../components/PlanningAssistant.vue": 2,
  "../components/RecordManager.vue": 4,
  "../components/SemesterPlanner.vue": 4,
  "../components/SharedAgentBar.vue": 5,
  "../components/StudyTaskBoard.vue": 1,
  "../components/UserPreferences.vue": 1,
};
test("components do not restyle buttons beyond today's count", () => {
  const look =
    /^\s*(background|border(?!-collapse)|border-radius|color|box-shadow|font-weight)\s*:/m;
  const counts = Object.fromEntries(
    vue
      .map(([file, text]) => {
        const classes = new Set(
          [...text.matchAll(/<(?:Button|MenuTrigger)\b[^>]*>/g)].flatMap(
            (m) => /\sclass="([^"]+)"/.exec(m[0])?.[1].split(/\s+/) ?? [],
          ),
        );
        const hits = rules(styleOf(text)).filter(
          ({ selector, body }) =>
            look.test(body) &&
            ((/button/.test(selector) && !selector.includes("[data-variant")) ||
              [...classes].some((c) => new RegExp(`\\.${c}(?![\\w-])`).test(selector))),
        ).length;
        return [file, hits] as const;
      })
      .filter(([, hits]) => hits > 0),
  );
  const grown = Object.entries(counts).filter(([f, n]) => n > (BUTTON_RESTYLE_BASELINE[f] ?? 0));
  expect(grown).toEqual([]);
});
