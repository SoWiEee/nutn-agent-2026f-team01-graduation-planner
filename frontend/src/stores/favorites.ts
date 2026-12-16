import { ref } from "vue";

const key = "graduation-planner.favorite-courses.v1";
const ids = ref<string[]>([]);
let initialized = false;

function read(): string[] {
  try {
    const parsed: unknown = JSON.parse(window.localStorage.getItem(key) ?? "[]");
    return Array.isArray(parsed)
      ? [...new Set(parsed.filter((id): id is string => typeof id === "string" && !!id))]
      : [];
  } catch {
    return [];
  }
}

export function useFavoritesStore() {
  if (!initialized && typeof window !== "undefined") {
    initialized = true;
    ids.value = read();
    window.addEventListener("storage", (event) => {
      if (event.key === key || event.key === null) ids.value = read();
    });
  }
  function has(id: string) {
    return ids.value.includes(id);
  }
  function toggle(id: string) {
    if (!id) return;
    ids.value = has(id) ? ids.value.filter((item) => item !== id) : [...ids.value, id];
    try {
      window.localStorage.setItem(key, JSON.stringify(ids.value));
    } catch {
      // Keep the current session usable when browser storage is unavailable.
    }
  }
  return { ids, has, toggle };
}
