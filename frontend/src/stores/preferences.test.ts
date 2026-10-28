import { createPinia, setActivePinia } from "pinia";
import { expect, test, vi } from "vite-plus/test";

const api = vi.hoisted(() => ({
  getPreferences: vi.fn(),
  savePreferences: vi.fn(),
  clearPreferences: vi.fn(),
}));

vi.mock("../api", () => api);

import { clearPreferences, getPreferences, savePreferences } from "../api";
import { usePreferencesStore } from "./preferences";

const current = {
  version: 4,
  entry_year: 112,
  interest: "Agent 核准的 3D 圖學興趣",
  max_credits: 18,
  term_count: 4,
  start_term: "115-1",
};

test("saving planning defaults sends no interest and keeps the returned Agent memory", async () => {
  const planning = {
    entry_year: 112,
    max_credits: 15,
    term_count: 5,
    start_term: "115-2",
  };
  vi.mocked(getPreferences).mockResolvedValue(current);
  vi.mocked(savePreferences).mockResolvedValue({ ...current, ...planning, version: 5 });
  setActivePinia(createPinia());

  const store = usePreferencesStore();
  await store.load();
  await store.save(planning);

  expect(savePreferences).toHaveBeenCalledWith(planning, 4);
  expect(store.preferences).toEqual({ ...current, ...planning, version: 5 });
  expect(clearPreferences).not.toHaveBeenCalled();
});

test("clearing planning defaults keeps the Agent-managed interest returned by the server", async () => {
  vi.mocked(getPreferences).mockResolvedValue(current);
  vi.mocked(clearPreferences).mockResolvedValue({
    ...current,
    entry_year: 112,
    max_credits: 18,
    term_count: 4,
    start_term: null,
    version: 5,
  });
  setActivePinia(createPinia());

  const store = usePreferencesStore();
  await store.load();
  await store.clear();

  expect(clearPreferences).toHaveBeenCalledWith(4);
  expect(store.preferences).toMatchObject({ version: 5, interest: current.interest });
});
