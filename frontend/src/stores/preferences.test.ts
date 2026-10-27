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

test("saving an interest memory preserves planning preferences and uses the latest version", async () => {
  const current = {
    version: 4,
    entry_year: 112,
    interest: "舊興趣",
    max_credits: 18,
    term_count: 4,
    start_term: "115-1",
  };
  vi.mocked(getPreferences).mockResolvedValue(current);
  vi.mocked(savePreferences).mockImplementation(async (values, version) => ({
    ...values,
    version: version + 1,
  }));
  setActivePinia(createPinia());

  const store = usePreferencesStore();
  await store.saveInterest("OpenGL 與 3D 圖形");

  expect(savePreferences).toHaveBeenCalledWith(
    {
      entry_year: 112,
      interest: "OpenGL 與 3D 圖形",
      max_credits: 18,
      term_count: 4,
      start_term: "115-1",
    },
    4,
  );
  expect(store.preferences).toEqual({ ...current, version: 5, interest: "OpenGL 與 3D 圖形" });
  expect(clearPreferences).not.toHaveBeenCalled();
});
