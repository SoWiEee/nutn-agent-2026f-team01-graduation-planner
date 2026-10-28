import { ref } from "vue";
import { defineStore } from "pinia";
import { clearPreferences, getPreferences, savePreferences } from "../api";
import type { PlanningPreferences, UserPreferences } from "../types";

export const usePreferencesStore = defineStore("preferences", () => {
  const preferences = ref<UserPreferences | null>(null);
  const loading = ref(false);
  const error = ref("");

  async function load() {
    loading.value = true;
    error.value = "";
    try {
      preferences.value = await getPreferences();
    } catch (cause) {
      error.value = cause instanceof Error ? cause.message : "無法載入偏好設定。";
      throw cause;
    } finally {
      loading.value = false;
    }
  }

  async function save(values: PlanningPreferences) {
    if (!preferences.value) return;
    loading.value = true;
    error.value = "";
    try {
      preferences.value = await savePreferences(values, preferences.value.version);
    } catch (cause) {
      error.value = cause instanceof Error ? cause.message : "偏好設定未保存。";
      throw cause;
    } finally {
      loading.value = false;
    }
  }

  async function clear() {
    if (!preferences.value) return;
    loading.value = true;
    error.value = "";
    try {
      preferences.value = await clearPreferences(preferences.value.version);
    } catch (cause) {
      error.value = cause instanceof Error ? cause.message : "偏好設定未清除。";
      throw cause;
    } finally {
      loading.value = false;
    }
  }

  return { preferences, loading, error, load, save, clear };
});
