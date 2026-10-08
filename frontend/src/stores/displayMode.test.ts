import { createPinia, setActivePinia } from "pinia";
import { expect, test, vi } from "vite-plus/test";
import { useDisplayModeStore } from "./displayMode";

test("user view is the default and the toggle persists only in session storage", () => {
  const values = new Map<string, string>();
  const storage = {
    getItem: vi.fn((key: string) => values.get(key) ?? null),
    setItem: vi.fn((key: string, value: string) => values.set(key, value)),
  };
  const request = vi.fn();
  vi.stubGlobal("sessionStorage", storage);
  vi.stubGlobal("fetch", request);
  try {
    setActivePinia(createPinia());
    const mode = useDisplayModeStore();
    expect(mode.developerMode).toBe(false);
    mode.toggle();
    expect(mode.developerMode).toBe(true);
    expect(storage.setItem).toHaveBeenCalledWith("nutn-developer-display", "true");
    setActivePinia(createPinia());
    expect(useDisplayModeStore().developerMode).toBe(true);
    mode.toggle();
    expect(mode.developerMode).toBe(false);
    expect(storage.setItem).toHaveBeenLastCalledWith("nutn-developer-display", "false");
    expect(request).not.toHaveBeenCalled();
  } finally {
    vi.unstubAllGlobals();
  }
});

test("blocked session storage does not prevent switching views", () => {
  vi.stubGlobal("sessionStorage", {
    getItem: () => {
      throw new Error("blocked");
    },
    setItem: () => {
      throw new Error("blocked");
    },
  });
  try {
    setActivePinia(createPinia());
    const mode = useDisplayModeStore();
    expect(mode.developerMode).toBe(false);
    expect(() => mode.toggle()).not.toThrow();
    expect(mode.developerMode).toBe(true);
  } finally {
    vi.unstubAllGlobals();
  }
});
