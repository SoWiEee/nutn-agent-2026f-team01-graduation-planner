import { enableTracing } from "../executionTrace";
import { ref } from "vue";
import { defineStore } from "pinia";

const storageKey = "nutn-developer-display";

export type GeminiFeature = "agent" | "courseQa" | "advisor";

export const useDisplayModeStore = defineStore("display-mode", () => {
  const developerMode = ref(false);
  // Gemini consent stays in memory only, so every reload starts with Gemini off.
  const geminiMain = ref(false);
  const geminiOverrides = ref<Record<GeminiFeature, boolean>>({
    agent: false,
    courseQa: false,
    advisor: false,
  });

  try {
    developerMode.value = sessionStorage.getItem(storageKey) === "true";
  } catch {
    // The user view remains available when storage is blocked.
  }

  enableTracing(developerMode.value);
  function resetOverrides() {
    const value = geminiMain.value;
    geminiOverrides.value = { agent: value, courseQa: value, advisor: value };
  }

  function toggle() {
    developerMode.value = !developerMode.value;
    enableTracing(developerMode.value);
    // Per-feature switches only exist in Dev; each Dev session starts from the main switch.
    resetOverrides();
    try {
      sessionStorage.setItem(storageKey, String(developerMode.value));
    } catch {
      // Keep the selected view for this page even when storage is blocked.
    }
  }

  // User mode has one consent: the main switch. Dev can then switch single features to compare them.
  function geminiFor(feature: GeminiFeature) {
    return developerMode.value ? geminiOverrides.value[feature] : geminiMain.value;
  }

  function setGemini(feature: GeminiFeature, enabled: boolean) {
    // The chat hands its questions to the other features, so its switch moves all of them.
    if (developerMode.value && feature === "agent")
      geminiOverrides.value = { agent: enabled, courseQa: enabled, advisor: enabled };
    else if (developerMode.value)
      geminiOverrides.value = { ...geminiOverrides.value, [feature]: enabled };
    else geminiMain.value = enabled;
  }

  return { developerMode, geminiMain, geminiOverrides, toggle, geminiFor, setGemini };
});
