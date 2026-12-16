// @vitest-environment happy-dom
import { afterEach, expect, test } from "vite-plus/test";
import { useFavoritesStore } from "./favorites";

afterEach(() => {
  const favorites = useFavoritesStore();
  for (const id of favorites.ids.value) favorites.toggle(id);
  window.localStorage.clear();
});

test("favorites persist and synchronize browser storage changes", () => {
  const favorites = useFavoritesStore();
  favorites.toggle("a");
  favorites.toggle("b");
  expect(favorites.has("a")).toBe(true);
  const key = "graduation-planner.favorite-courses.v1";
  expect(JSON.parse(window.localStorage.getItem(key)!)).toEqual(["a", "b"]);
  window.localStorage.setItem(key, JSON.stringify(["b"]));
  window.dispatchEvent(new StorageEvent("storage", { key }));
  expect(favorites.ids.value).toEqual(["b"]);
  favorites.toggle("b");
  expect(favorites.ids.value).toEqual([]);
});
