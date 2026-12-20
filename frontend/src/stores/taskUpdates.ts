import { shallowRef } from "vue";
import type { StudyTask } from "../types";
// Relay only confirmed writes between the two panes. Never restore an old event on mount.
export const taskUpdate = shallowRef<{
  source: "chat" | "board";
  id: string;
  task: StudyTask | null;
}>();
