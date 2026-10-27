import { ref } from "vue";
import { defineStore } from "pinia";
import { clearPreferences, getPreferences, savePreferences } from "../api";
import type { UserPreferences } from "../types";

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

  async function save(values: Omit<UserPreferences, "version">) {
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

  async function saveInterest(interest: string) {
    await load();
    const current = preferences.value;
    if (!current) return;
    await save({
      entry_year: current.entry_year,
      interest,
      max_credits: current.max_credits,
      term_count: current.term_count,
      start_term: current.start_term,
    });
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

  return { preferences, loading, error, load, save, saveInterest, clear };
});
