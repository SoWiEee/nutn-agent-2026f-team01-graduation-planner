<script setup lang="ts">
import { computed, ref } from "vue";
import type { Course } from "../types";

defineProps<{
  page: "overview" | "graduation" | "advisor";
  courses: Course[];
  loading: boolean;
  error: string;
}>();

const emit = defineEmits<{
  navigate: [page: "courses" | "graduation" | "plan" | "advisor"];
  retry: [];
}>();

const entranceYear = ref("");
const graduationNotes = ref("");
const graduationPreview = ref<{ year: string; notes: string } | null>(null);
const validYear = computed(() => /^[0-9]{3}$/.test(entranceYear.value));

function previewGraduation() {
  if (!validYear.value || graduationNotes.value.length > 1000) return;
  graduationPreview.value = { year: entranceYear.value, notes: graduationNotes.value };
}

const topics = [
  { value: "interest", label: "興趣" },
  { value: "skills", label: "想培養的能力" },
  { value: "coursecomparison", label: "課程比較" },
] as const;
type Topic = (typeof topics)[number]["value"];
const topic = ref<Topic | "">("");
const explorationText = ref("");
const explorationSummary = ref<{ topic: string; text: string } | null>(null);
const canSummarize = computed(() => Boolean(topic.value && explorationText.value.trim()));

function summarizeExploration() {
  if (!canSummarize.value || explorationText.value.length > 500) return;
  explorationSummary.value = {
    topic: topics.find((item) => item.value === topic.value)?.label || "",
    text: explorationText.value,
  };
}
</script>

<template>
  <div class="planning-preview" :class="`preview-${page}`">
    <template v-if="page === 'overview'">
      <section aria-labelledby="overview-guide-heading">
        <h2 id="overview-guide-heading">從課程開始，逐步整理規劃</h2>
        <p class="intro">
          查詢已收錄課程，保存修課草稿。<br />畢業核對與方向探索目前提供準備介面。
        </p>
        <ol class="guide-list">
          <li>
            <a href="#courses" @click.prevent="emit('navigate', 'courses')">探索課程</a>
            <p>查看已收錄課綱並提問，回答附有來源。</p>
            <span class="guide-state">可使用</span>
          </li>
          <li>
            <a href="#plan" @click.prevent="emit('navigate', 'plan')">整理修課計畫</a>
            <p>為計算機圖學記下學期與備註，保存規劃草稿。</p>
            <span class="guide-state">可使用</span>
          </li>
          <li>
            <a href="#graduation" @click.prevent="emit('navigate', 'graduation')">準備畢業核對</a>
            <p>記下入學年度與待確認事項，留待對照正式資料。</p>
            <span class="guide-state">準備介面</span>
          </li>
          <li>
            <a href="#advisor" @click.prevent="emit('navigate', 'advisor')">整理探索方向</a>
            <p>整理興趣與目標，再到課程探索自行比較。</p>
            <span class="guide-state">準備介面</span>
          </li>
        </ol>
      </section>
      <section class="overview-status" aria-labelledby="overview-status-heading">
        <h2 id="overview-status-heading">目前資料範圍</h2>
        <p v-if="loading" role="status">正在載入課程資料…</p>
        <div v-else-if="error" role="alert">
          <p>課程資料載入失敗：{{ error }}</p>
          <button class="secondary-button" type="button" @click="emit('retry')">
            重新載入課程
          </button>
        </div>
        <p v-else>
          目前收錄
          {{ courses.length }} 門課的課綱資料，可用於課程問答；這些資料不含個人已修學分或畢業規則。
        </p>
      </section>
    </template>

    <template v-else-if="page === 'graduation'">
      <section aria-labelledby="graduation-heading">
        <h2 id="graduation-heading">畢業進度核對準備</h2>
        <p class="intro">
          尚缺適用入學年度的官方畢業規則與個人已修紀錄，目前無法計算學分或判定畢業資格。你可以先記下待確認資訊。
        </p>
        <dl class="metric-strip" aria-label="學分核對狀態">
          <div>
            <dt>總學分</dt>
            <dd>待核對</dd>
          </div>
          <div>
            <dt>必修</dt>
            <dd>待核對</dd>
          </div>
          <div>
            <dt>選修</dt>
            <dd>待核對</dd>
          </div>
          <div>
            <dt>自由選修</dt>
            <dd>待核對</dd>
          </div>
        </dl>
      </section>

      <section class="split-section" aria-labelledby="graduation-input-heading">
        <div>
          <h3 id="graduation-input-heading">先記下待核對資料</h3>
          <p>輸入只在目前頁面暫存；重新整理後會清除，不會送出。</p>
          <form class="preview-form" @submit.prevent="previewGraduation">
            <label for="entrance-year">入學年度（民國年，3 位數字）</label>
            <input
              id="entrance-year"
              v-model="entranceYear"
              type="text"
              inputmode="numeric"
              autocomplete="off"
              pattern="[0-9]{3}"
              maxlength="3"
              required
              :aria-invalid="entranceYear.length > 0 && !validYear"
              :aria-describedby="entranceYear && !validYear ? 'entrance-year-hint' : undefined"
              placeholder="例如 115"
            />
            <p v-if="entranceYear && !validYear" id="entrance-year-hint" class="field-hint">
              請輸入 3 位數字的民國入學年度。
            </p>
            <label for="graduation-notes">待確認事項（選填）</label>
            <textarea
              id="graduation-notes"
              v-model="graduationNotes"
              maxlength="1000"
              rows="4"
              aria-describedby="graduation-notes-hint"
              placeholder="寫下想向系辦或課綱確認的問題"
            ></textarea>
            <p id="graduation-notes-hint" class="field-hint">
              {{ graduationNotes.length }} / 1000 字
            </p>
            <button class="primary-button" type="submit" :disabled="!validYear">
              預覽待核對摘要
            </button>
          </form>
        </div>
        <div class="preview-result" aria-live="polite">
          <h3>待核對摘要</h3>
          <div v-if="graduationPreview" class="preview-complete">
            <p><strong>入學年度：</strong>{{ graduationPreview.year }}</p>
            <p v-if="graduationPreview.notes">
              <strong>你的備註：</strong><span class="verbatim">{{ graduationPreview.notes }}</span>
            </p>
            <p>這是輸入內容的預覽，尚未核對畢業資格。</p>
          </div>
          <p v-else>填寫入學年度後，可預覽待核對資訊。</p>
        </div>
      </section>

      <section class="readiness" aria-labelledby="readiness-heading">
        <h3 id="readiness-heading">完成核對還需要</h3>
        <ul>
          <li><strong>官方畢業規則</strong><span>尚未匯入適用入學年度的規則與學分門檻。</span></li>
          <li>
            <strong>個人已修紀錄</strong><span>尚未連接成績或修課紀錄；無登入與個人資料讀取。</span>
          </li>
          <li>
            <strong>可追溯來源</strong
            ><span>目前課綱資料僅支援已收錄課程的問答，不能作為畢業資格核定依據。</span>
          </li>
        </ul>
        <p class="scope-note">若要確認正式要求，請以適用年度的校系公告及個人正式紀錄為準。</p>
      </section>
    </template>

    <template v-else>
      <section aria-labelledby="advisor-heading">
        <h2 id="advisor-heading">整理你的探索條件</h2>
        <p class="intro">
          選擇主題、記下想法，再到課程探索查看課綱。此頁只整理你的輸入，不提供 AI 回答或方向推薦。
        </p>
        <form class="preview-form advisor-form" @submit.prevent="summarizeExploration">
          <fieldset>
            <legend>想從哪個主題開始？</legend>
            <div class="topic-options">
              <label v-for="item in topics" :key="item.value">
                <input
                  v-model="topic"
                  type="radio"
                  name="exploration-topic"
                  :value="item.value"
                  required
                />
                <span>{{ item.label }}</span>
              </label>
            </div>
          </fieldset>
          <label for="exploration-text">你的想法</label>
          <textarea
            id="exploration-text"
            v-model="explorationText"
            maxlength="500"
            rows="5"
            required
            aria-describedby="exploration-hint"
            placeholder="例如：想比較兩門課的內容與評量方式"
          ></textarea>
          <p id="exploration-hint" class="field-hint">
            {{ explorationText.length }} / 500 字 · 僅在本頁暫存，重新整理後清除
          </p>
          <button class="primary-button" type="submit" :disabled="!canSummarize">
            整理探索條件
          </button>
        </form>
      </section>

      <section class="advisor-result" aria-labelledby="advisor-result-heading" aria-live="polite">
        <h3 id="advisor-result-heading">探索條件預覽</h3>
        <div v-if="explorationSummary" class="preview-complete">
          <p><strong>主題：</strong>{{ explorationSummary.topic }}</p>
          <p>
            <strong>你寫下的內容：</strong
            ><span class="verbatim">{{ explorationSummary.text }}</span>
          </p>
          <p>帶著這些條件查看課程資料，自行比較是否符合目標。</p>
          <a href="#courses" @click.prevent="emit('navigate', 'courses')">前往課程探索</a>
        </div>
        <p v-else>選擇主題並寫下想法後，這裡會原樣整理你的輸入。</p>
      </section>
    </template>
  </div>
</template>

<style scoped>
.planning-preview {
  color: var(--ink);
  font-family: var(--font-body);
  font-size: 16px;
  max-width: none;
}

.planning-preview section + section {
  margin-top: 36px;
}
.planning-preview h2,
.planning-preview h3 {
  font-family: var(--font-title);
  line-height: 1.35;
  margin: 0 0 12px;
  color: var(--ink);
}
.planning-preview h2 {
  font-size: 20px;
}
.planning-preview h3 {
  font-size: 18px;
}
.planning-preview p {
  max-width: 72ch;
  margin: 0;
  line-height: 1.7;
}
.planning-preview p + p {
  margin-top: 12px;
}
.planning-preview .intro {
  color: var(--muted);
  margin-bottom: 24px;
}
.planning-preview a {
  color: var(--accent);
  text-underline-offset: 3px;
}
.planning-preview a:hover {
  text-decoration-thickness: 2px;
}
.planning-preview :is(a, button, input, textarea):focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 3px;
}
.planning-preview button {
  font: inherit;
  cursor: pointer;
  transition:
    background-color var(--dur-fast) var(--ease-out),
    border-color var(--dur-fast) var(--ease-out);
}
.planning-preview .primary-button:not(:disabled):hover {
  background: var(--accent);
  border-color: var(--accent);
}
.planning-preview button:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}
.planning-preview .primary-button,
.planning-preview .secondary-button {
  border-radius: 4px;
  padding: 10px 16px;
}
.planning-preview .primary-button {
  margin-left: 0;
  border: 1px solid var(--action);
  background: var(--action);
  color: var(--action-ink);
}
.planning-preview .secondary-button {
  border: 1px solid var(--rule);
  background: var(--surface);
  color: var(--ink);
  margin-top: 12px;
}

.guide-list {
  padding: 0;
  margin: 0;
  list-style: none;
  counter-reset: guide;
  border-top: 1px solid var(--rule);
}
.guide-list li {
  display: grid;
  grid-template-columns: 1.5rem minmax(0, 1fr) auto;
  gap: 4px 16px;
  padding: 20px 0;
  border-bottom: 1px solid var(--rule);
  counter-increment: guide;
}
.guide-list li::before {
  content: counter(guide) ".";
  grid-row: 1 / 3;
  color: var(--muted);
  font-variant-numeric: tabular-nums;
}
.guide-list a {
  grid-column: 2;
  font-weight: 700;
}
.guide-list p {
  grid-column: 2;
  color: var(--muted);
  font-size: 14px;
  line-height: 1.6;
}
.guide-state {
  grid-column: 3;
  grid-row: 1 / 3;
  align-self: center;
  color: var(--muted);
  font-size: 14px;
  white-space: nowrap;
}
.overview-status {
  border-top: 1px solid var(--rule);
  padding-top: 24px;
}

.metric-strip {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  margin: 0;
  border: 1px solid var(--rule);
  border-radius: 8px;
  background: var(--surface);
}
.metric-strip div {
  padding: 15px 18px;
}
.metric-strip div + div {
  border-left: 1px solid var(--rule);
}
.metric-strip dt {
  color: var(--muted);
  font-size: 14px;
}
.metric-strip dd {
  margin: 5px 0 0;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}
.split-section {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 32px;
}
.preview-form {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 9px;
}
.preview-form label,
.preview-form legend {
  font-weight: 700;
}
.preview-form input[type="text"],
.preview-form textarea {
  box-sizing: border-box;
  width: 100%;
  border: 1px solid var(--rule);
  border-radius: 4px;
  background: var(--surface);
  color: var(--ink);
  padding: 10px 12px;
  font: inherit;
}
.preview-form input[type="text"] {
  max-width: 16rem;
}
.preview-form textarea {
  resize: vertical;
  min-height: 104px;
}
.preview-form input::placeholder,
.preview-form textarea::placeholder {
  color: var(--muted);
}
.preview-form .field-hint {
  margin: -3px 0 12px;
  color: var(--muted);
  font-size: 14px;
}
.preview-form [aria-invalid="true"] {
  border-color: var(--accent);
}
.preview-result {
  border-left: 1px solid var(--rule);
  padding-left: 24px;
  align-self: start;
}
.preview-result p + p,
.advisor-result p + p {
  margin-top: 12px;
}
.preview-complete {
  animation: preview-confirm var(--dur-fast) var(--ease-out);
}
@keyframes preview-confirm {
  from {
    opacity: 0.65;
  }
}
.verbatim {
  display: block;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  margin-top: 5px;
}
.readiness ul {
  list-style: none;
  padding: 0;
  margin: 0;
  border-top: 1px solid var(--rule);
}
.readiness li {
  display: grid;
  grid-template-columns: 11rem minmax(0, 1fr);
  gap: 16px;
  padding: 14px 0;
  border-bottom: 1px solid var(--rule);
}
.readiness li span,
.scope-note {
  color: var(--muted);
}
.readiness .scope-note {
  margin-top: 16px;
}
.advisor-form {
  max-width: 72ch;
}
.advisor-form fieldset {
  border: 0;
  padding: 0;
  margin: 0 0 8px;
  min-width: 0;
}
.advisor-form legend {
  margin-bottom: 10px;
}
.topic-options {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 20px;
}
.topic-options label {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  font-weight: 400;
  cursor: pointer;
}
.topic-options input {
  accent-color: var(--accent);
}
.advisor-result {
  border-top: 1px solid var(--rule);
  padding-top: 24px;
}
.advisor-result a {
  display: inline-block;
  margin-top: 18px;
  font-weight: 700;
}
@media (min-width: 961px) {
  .preview-overview {
    max-width: 840px;
    margin: 96px auto 0;
    padding: 32px;
    background: var(--surface);
    border: 1px solid var(--rule);
    border-radius: 12px;
  }
  .preview-overview h2 {
    text-align: center;
  }
  .preview-overview .intro {
    margin: 0 auto 24px;
    text-align: center;
  }
  .preview-overview .overview-status {
    padding-top: 20px;
    margin-top: 24px;
  }
  .preview-overview .overview-status h2 {
    text-align: left;
    font-size: 18px;
    margin-bottom: 8px;
  }
  .preview-overview .overview-status p {
    font-size: 14px;
    color: var(--muted);
  }
  .preview-graduation .split-section {
    max-width: 960px;
    margin: 56px auto 0;
    padding: 28px;
    background: var(--surface);
    border: 1px solid var(--rule);
    border-radius: 12px;
  }
  .preview-graduation .readiness {
    max-width: 960px;
    margin: 28px auto 0;
  }
  .preview-advisor {
    margin-top: 72px;
  }
  .preview-advisor > section:first-child > h2 {
    padding: 14px 18px;
    background: var(--surface);
    border: 1px solid var(--rule);
    border-radius: 8px;
  }
  .preview-advisor .advisor-form {
    max-width: none;
    padding: 24px;
    background: var(--surface);
    border: 1px solid var(--rule);
    border-radius: 8px;
  }
}

@media (max-width: 700px) {
  .planning-preview section + section {
    margin-top: 28px;
  }
  .metric-strip {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .metric-strip div:nth-child(3) {
    border-left: 0;
    border-top: 1px solid var(--rule);
  }
  .metric-strip div:nth-child(4) {
    border-top: 1px solid var(--rule);
  }
  .split-section {
    grid-template-columns: 1fr;
    gap: 20px;
  }
  .preview-result {
    border-left: 0;
    border-top: 1px solid var(--rule);
    padding: 20px 0 0;
  }
  .readiness li {
    grid-template-columns: 1fr;
    gap: 2px;
  }
}

@media (max-width: 420px) {
  .guide-list li {
    grid-template-columns: 1.5rem minmax(0, 1fr);
  }
  .guide-state {
    grid-column: 2;
    grid-row: auto;
  }
}
@media (prefers-reduced-motion: reduce) {
  .preview-complete {
    animation: none;
  }
}
</style>
