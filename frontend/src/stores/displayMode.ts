import { ref } from "vue";
import { defineStore } from "pinia";

const storageKey = "nutn-developer-display";

export const useDisplayModeStore = defineStore("display-mode", () => {
  const developerMode = ref(false);

  try {
    developerMode.value = sessionStorage.getItem(storageKey) === "true";
  } catch {
    // The user view remains available when storage is blocked.
  }

  function toggle() {
    developerMode.value = !developerMode.value;
    try {
      sessionStorage.setItem(storageKey, String(developerMode.value));
    } catch {
      // Keep the selected view for this page even when storage is blocked.
    }
  }

  return { developerMode, toggle };
});
