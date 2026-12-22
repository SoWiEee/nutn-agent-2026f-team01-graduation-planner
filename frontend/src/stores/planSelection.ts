import { computed, ref } from "vue";

export const MAX_PLAN_COURSES = 23;
export const MAX_GOAL_LENGTH = 500;

// Session-only choices and cross-page handoff; a saved plan persists its own selected catalog IDs.
// State is private; consumers read the computed views and change it only through the operations.
const courseIds = ref<string[]>([]);
/** A message that states, corrects or withdraws a preference; the chat offers to save it. */
export const STATED_PREFERENCE = /偏好|喜歡|有興趣|感興趣|沒興趣|不感興趣|撤回|興趣(?:改|換|更新)/;
/** A message that only asks to remember or correct a preference; the answer is the proposal itself. */
export function asksToRemember(text: string) {
  if (
    /\bremember\b.{0,20}\b(?:i|my)\b.{0,20}\b(?:like|love|enjoy|prefer|interest\w*)\b/i.test(text)
  )
    return true;
  return (
    !/推薦|有哪些課|有什麼課|排課|排進/.test(text) &&
    /(?:記住|記得|記一下|記下來|別忘了).{0,20}(?:喜歡|興趣|偏好)|(?:喜歡|興趣|偏好).{0,30}(?:記住|記得|記一下|記下來)|(?:興趣|偏好).{0,4}(?:改成|改為|換成|更新)|怎麼只記/.test(
      text,
    )
  );
}
/** Counts preference changes decided in chat, so the advisor page re-reads its list. */
export const chatMemoryChanges = ref(0);
export const advisorGoalDraft = ref("");
const goal = ref<string | null>(null);
const handoffMessageState = ref("");
const handoffPageState = ref<string | null>(null);
const comparisonIds = ref<string[]>([]);
const revision = ref(0);

export const selectedPlanCourses = computed(() => courseIds.value);
export const explorationGoal = computed(() => goal.value);
export const agentHandoffMessage = computed(() => handoffMessageState.value);
export const agentHandoffPage = computed(() => handoffPageState.value);
export const agentComparisonCourseIds = computed(() => comparisonIds.value);
export const studentDataRevision = computed(() => revision.value);

const normalizeGoal = (value: string) => value.trim().slice(0, MAX_GOAL_LENGTH);
const capIds = (ids: Iterable<string>) => [...new Set(ids)].slice(0, MAX_PLAN_COURSES);

export function queuePlanCourse(id: string) {
  if (!courseIds.value.includes(id) && courseIds.value.length < MAX_PLAN_COURSES)
    courseIds.value = [...courseIds.value, id];
}
export function queuePlanCourses(ids: string[], value: string) {
  courseIds.value = capIds([...courseIds.value, ...ids]);
  goal.value = normalizeGoal(value);
}
export function removePlanCourse(id: string) {
  courseIds.value = courseIds.value.filter((value) => value !== id);
}
export function clearPlanSelection() {
  courseIds.value = [];
  goal.value = null;
}
export function loadStudyTaskSelection(ids: string[], value: string | null) {
  courseIds.value = capIds(ids);
  goal.value = value === null ? null : normalizeGoal(value);
}
export function setExplorationGoal(value: string | null) {
  goal.value = value === null ? null : normalizeGoal(value);
}
export function setAgentHandoff(message: string, page: string) {
  handoffMessageState.value = message;
  handoffPageState.value = page;
}
export function clearAgentHandoffMessage() {
  handoffMessageState.value = "";
}
export function clearAgentHandoff() {
  comparisonIds.value = [];
  handoffMessageState.value = "";
  handoffPageState.value = null;
}
export function setAgentComparisonCourseIds(ids: string[]) {
  comparisonIds.value = [...ids];
}
export function bumpStudentDataRevision() {
  revision.value += 1;
}
