import { shallowRef } from "vue";

/** What the chat may show about the plan on screen, and the planner's own save. */
export type PlanSaveTarget = {
  summary(): { title: string; term_count: number; course_count: number; update: boolean } | null;
  save(title: string): Promise<boolean>;
};

// The planner registers itself while mounted; the chat reads it to propose a save.
export const planSaveTarget = shallowRef<PlanSaveTarget | null>(null);
