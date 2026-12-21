import { expect, test } from "vite-plus/test";

import { stylesheets } from "./cssSources";

const components = import.meta.glob<string>("../**/*.vue", {
  query: "?raw",
  import: "default",
  eager: true,
});

const styles = [
  // tokens.css and the generated font faces are where the font and colour literals live.
  ...stylesheets.filter(([file]) => file !== "./tokens.css" && file !== "./ui-font-faces.css"),
  ...Object.entries(components).map(([file, text]) => [
    file,
    [...text.matchAll(/<style[^>]*>([\s\S]*?)<\/style>/g)].map((m) => m[1]).join("\n"),
  ]),
];

const radiusPart = /^(var\(--radius-[a-z-]+\)|0|50%|inherit|[0-4]px)$/;

test("colours in stylesheets come from tokens.css", () => {
  expect(styles.length).toBeGreaterThan(20);
  const hex = styles.flatMap(([file, css]) =>
    [...css.matchAll(/:[^;{}]*#[0-9a-fA-F]{3,8}\b[^;{}]*;/g)].map((m) => `${file}: ${m[0]}`),
  );
  expect(hex).toEqual([]);
});

test("border radii use the --radius-* tokens", () => {
  const literal = styles.flatMap(([file, css]) =>
    [...css.matchAll(/border(?:-[a-z]+)*-radius:\s*([^;]+);/g)]
      .filter((m) => !m[1].split(/[\s/]+/).every((part) => radiusPart.test(part)))
      .map((m) => `${file}: ${m[0]}`),
  );
  expect(literal).toEqual([]);
});

test("font families come from the --font-* tokens", () => {
  const literal = styles.flatMap(([file, css]) =>
    [...css.matchAll(/font-family:\s*([^;]+);/g)]
      .filter((m) => !/^(var\(--font-[a-z-]+\)|inherit)$/.test(m[1].trim()))
      .map((m) => `${file}: ${m[0]}`),
  );
  expect(literal).toEqual([]);
});
