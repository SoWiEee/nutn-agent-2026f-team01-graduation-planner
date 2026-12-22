<script setup lang="ts">
import { formatDate } from "../formatDate";
import { Button } from "@ui-sdk/vue/button";
import { computed, onMounted, ref } from "vue";
import { getSources } from "../api";
import type { SourcesResponse } from "../types";
import UiDisclosure from "./UiDisclosure.vue";

const sources = ref<SourcesResponse | null>(null);
const loading = ref(true);
const error = ref("");
const publicTerms = computed(() => [
  ...new Set(sources.value?.public_sources.map((item) => item.term) ?? []),
]);

// Both wordings say "this term only"; anything else is a real exception worth showing.
function isStandardScope(scope: string, term: string) {
  const [year, semester] = term.split("-");
  const prefix = `${year} 學年度第 ${semester} 學期；`;
  return [
    `${prefix}不可推論其他學期的課程內容或開課狀態`,
    `${prefix}只代表該學期課綱與開課資料`,
  ].includes(scope);
}
const sharedPublicStatus = computed(() => {
  const statuses = new Set(sources.value?.public_sources.map((item) => item.status) ?? []);
  return statuses.size === 1 ? [...statuses][0] : null;
});
const publicAllUnverified = computed(
  () =>
    !!sources.value?.public_sources.length &&
    sources.value.public_sources.every((item) => !item.verified_at),
);

function displayTime(value: string | null | undefined) {
  if (!value) return "未提供";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : formatDate(value);
}

function recordSourceLabel(source: SourcesResponse["private_record"]["source"]) {
  return source === "iSTU_student_page" ? "iSTU 即時清單" : "使用者匯入的 iSTU 清單或 JSON";
}

async function load() {
  loading.value = true;
  error.value = "";
  try {
    sources.value = await getSources();
  } catch {
    sources.value = null;
    error.value = "目前無法讀取資料來源。請確認服務正在執行後重試。";
  } finally {
    loading.value = false;
  }
}

function courseSourceTitle(value: string) {
  return value.replace(/^NUTN\s*資訊工程學系\s*\d{3}\s*學年度第\s*[12]\s*學期\s*/, "");
}

function sourceUrl(value: string) {
  try {
    const url = new URL(value);
    return url.protocol === "https:" || url.protocol === "http:" ? url.href : undefined;
  } catch {
    return undefined;
  }
}

function statusLabel(status: string) {
  return (
    (
      {
        partial_verified: "部分已核對",
        active_for_fixture: "已收錄課綱摘要",
        verified: "已核對",
        exact_title_credit: "精確課名與學分對照",
        missing: "尚缺資料",
        unverified: "尚未核對",
        unmapped: "尚未對應",
      } as Record<string, string>
    )[status] || status
  );
}

onMounted(load);
</script>

<template>
  <div class="sources-panel">
    <p class="sr-only">查看資料出處、適用範圍與尚待核對的項目。</p>
    <p v-if="loading" role="status">
      <span data-slot="spinner" data-size="sm" aria-hidden="true"
        ><span data-slot="spinner-ring"></span></span
      >正在載入資料來源…
    </p>
    <div
      v-else-if="error"
      role="alert"
      data-slot="alert"
      data-variant="destructive"
      class="sources-error"
    >
      <p>{{ error }}</p>
      <Button data-variant="secondary" type="button" @click="load">重新載入</Button>
    </div>
    <template v-else-if="sources">
      <nav class="sources-index" aria-label="來源分類">
        <a href="#sources-public-heading">官方課綱</a>
        <a href="#sources-rules-heading">畢業規則</a>
        <a href="#sources-offering-heading">開課資料</a>
        <a href="#sources-mapping-heading">課程代碼</a>
        <a href="#sources-private-heading">本機紀錄</a>
      </nav>
      <section aria-labelledby="sources-public-heading">
        <h2 id="sources-public-heading">官方課綱來源</h2>
        <p v-if="publicTerms.length === 1">
          國立臺南大學資訊工程學系 · 已收錄課綱皆屬
          {{ publicTerms[0] }}；僅說明該學期的課程，不能推論其他學期開課或正式學分採認。
          <template v-if="sharedPublicStatus || publicAllUnverified">
            <br /><span class="sources-shared-status">{{
              [
                sharedPublicStatus && statusLabel(sharedPublicStatus),
                publicAllUnverified && "皆尚未核對",
              ]
                .filter(Boolean)
                .join(" · ")
            }}</span>
          </template>
        </p>
        <p v-else>各來源的學期列於下方；課綱僅說明所列學期，不能推論其他學期開課或正式學分採認。</p>
        <p v-if="!sources.public_sources.length">目前沒有已收錄的公開課綱來源。</p>
        <ul v-else class="sources-list syllabus-columns">
          <li v-for="item in sources.public_sources" :key="item.source_id">
            <div class="sources-row-title">
              <a
                v-if="sourceUrl(item.url)"
                :href="sourceUrl(item.url)"
                target="_blank"
                rel="noopener noreferrer"
              >
                {{ courseSourceTitle(item.title) }}<span class="sr-only">（另開分頁）</span>
              </a>
              <strong v-else>{{ courseSourceTitle(item.title) }}</strong>
              <span v-if="!sharedPublicStatus">{{ statusLabel(item.status) }}</span>
            </div>
            <p v-if="publicTerms.length > 1">課綱學期 {{ item.term }}</p>
            <p v-if="!isStandardScope(item.scope, item.term)">特殊適用範圍：{{ item.scope }}</p>
            <p v-if="!publicAllUnverified">核對日期：{{ item.verified_at || "尚未核對" }}</p>
          </li>
        </ul>
      </section>

      <section aria-labelledby="sources-rules-heading">
        <h2 id="sources-rules-heading">畢業規則</h2>
        <p>
          {{
            sources.graduation_rules.cohort == null
              ? "適用入學年度未確認"
              : `適用 ${sources.graduation_rules.cohort} 學年度入學`
          }}
          · {{ statusLabel(sources.graduation_rules.status) }} · 核對日期：{{
            sources.graduation_rules.verified_at || "尚未核對"
          }}
        </p>
        <ul class="sources-list">
          <li v-for="rule in sources.graduation_rules.sources" :key="rule.url">
            <a
              v-if="sourceUrl(rule.url)"
              :href="sourceUrl(rule.url)"
              target="_blank"
              rel="noopener noreferrer"
            >
              {{ rule.title }}<span class="sr-only">（另開分頁）</span>
            </a>
            <strong v-else>{{ rule.title }}</strong>
            <p>{{ rule.version }}</p>
          </li>
        </ul>
        <div v-if="sources.graduation_rules.missing.length" class="sources-gaps">
          <h3>仍需核對</h3>
          <ul>
            <li v-for="gap in sources.graduation_rules.missing" :key="gap">{{ gap }}</li>
          </ul>
        </div>
      </section>

      <section aria-labelledby="sources-offering-heading">
        <h2 id="sources-offering-heading">開課資料</h2>
        <dl class="sources-status-list">
          <div>
            <dt>歷年開課紀錄</dt>
            <dd>
              {{ statusLabel(sources.offering_history.status) }} · 涵蓋學期：{{
                sources.offering_history.covered_terms?.join("、") || "尚無"
              }}
            </dd>
          </div>
          <div>
            <dt>預定學期開課</dt>
            <dd>
              {{ sources.planned_term_offerings.term || "學期未定" }} ·
              {{ statusLabel(sources.planned_term_offerings.status) }}
            </dd>
          </div>
        </dl>
        <p>
          <a
            v-if="
              sources.offering_history.official_source_url &&
              sourceUrl(sources.offering_history.official_source_url)
            "
            :href="sourceUrl(sources.offering_history.official_source_url)"
            target="_blank"
            rel="noopener noreferrer"
            >公開開課清單來源</a
          >
          · 預定開課不等於正式開課；缺少公告時不預測未來課表。
        </p>
      </section>

      <section aria-labelledby="sources-mapping-heading">
        <h2 id="sources-mapping-heading">課程代碼對照</h2>
        <p>已列出的對照要求課名與學分都符合 112 課程表；未對照項目及正式學分採認仍需系所確認。</p>
        <p v-if="!sources.course_mapping.length">目前沒有課程代碼對照。</p>
        <UiDisclosure v-else class="sources-disclosure">
          <template #summary
            >查看課程代碼對照明細 · {{ sources.course_mapping.length }} 筆</template
          >
          <div class="sources-table-scroll" tabindex="0" role="region" aria-label="課程代碼對照表">
            <table>
              <thead>
                <tr>
                  <th scope="col">課程</th>
                  <th scope="col">課綱學期</th>
                  <th scope="col">開課代碼</th>
                  <th scope="col">課程表代碼</th>
                  <th scope="col">對照狀態</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="item in sources.course_mapping" :key="`${item.course_id}-${item.term}`">
                  <th scope="row">{{ item.title }}</th>
                  <td>{{ item.term }}</td>
                  <td>{{ item.offering_code }}</td>
                  <td>
                    {{
                      item.curriculum_code
                        ? `${item.curriculum_code} ${item.curriculum_title || ""}`
                        : "尚未確認"
                    }}
                  </td>
                  <td>{{ statusLabel(item.status) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </UiDisclosure>
      </section>

      <section aria-labelledby="sources-private-heading">
        <h2 id="sources-private-heading">個人修課紀錄</h2>
        <p v-if="sources.private_record.status === 'not_imported'">
          尚未匯入個人修課紀錄；目前無法核對個人學分。
        </p>
        <p v-else-if="sources.private_record.status === 'invalid'">
          個人修課紀錄狀態無效，請重新確認資料來源；目前無法核對個人學分。
        </p>
        <p v-else>
          本機摘要顯示已匯入 {{ sources.private_record.record_count }} 筆，其中
          {{ sources.private_record.mapped_count }} 筆課名與學分精確對照、{{
            sources.private_record.unmatched_count
          }}
          筆尚未對照，{{ sources.private_record.pending_status_count }} 筆沒有通過狀態；
          {{ sources.private_record.reported_passed_count }} 筆由使用者標示通過。匯入時間
          {{ displayTime(sources.private_record.imported_at) }}。這不代表官方學分採認或畢業資格。
        </p>
        <p v-if="sources.private_record.status === 'imported'">
          資料來源：{{
            recordSourceLabel(sources.private_record.source)
          }}。修課明細只留在本機；本頁僅顯示筆數摘要。
        </p>
        <p>
          更新紀錄請至<RouterLink to="/graduation">畢業進度</RouterLink>：可由本機服務連接
          iSTU（使用這台電腦設定的憑證，並由本人輸入驗證碼），或匯入 JSON，先預覽再確認取代。
        </p>
      </section>

      <section aria-labelledby="sources-gemini-heading">
        <h2 id="sources-gemini-heading">開啟 Gemini 時送出的資料</h2>
        <p>
          本機規則判斷不了去處時，本次與前一則需求、正在看的課名會送至 Google Cloud
          判斷。課程問答送出問題與該課公開課綱；方向探索送出短期對話（閒置 15
          分鐘到期）、已批准興趣與公開課綱候選，並以已保存興趣和最多六則近期對話判讀記憶提案。調整計畫時送出本次需求；接續探索時，另經逐次同意才送出所選筆記的目標、優先條件、行動與回顧。
        </p>
        <p>
          只有候選課程與系上專業選修的修課狀態（已通過、修課中或待確認）會給 Gemini
          參考；成績、其他修課紀錄與計畫裡的課程不送模型；在對話裡請顧問保存計畫時，會送計畫名稱、學期數與課程數。學號、姓名、電話與
          email 會先遮蔽。記憶變更、保存計畫與課程比較都要你按下確認。
        </p>
      </section>
    </template>
  </div>
</template>

<style scoped>
.sources-disclosure :deep(.ui-disclosure-trigger) {
  min-height: 44px;
  padding-block: 10px;
  cursor: pointer;
}
.sources-disclosure :deep(.ui-disclosure-trigger):focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 3px;
}
.sources-panel {
  max-width: 1040px;
}
.sources-intro {
  max-width: 72ch;
  margin-bottom: 30px;
}
/* Jump links, drawn like the courses page's quiet segment row: no underline, ink on hover. */
.sources-index {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-bottom: 16px;
}
.sources-index a {
  display: inline-flex;
  align-items: center;
  min-height: 32px;
  padding: 4px 12px;
  border-radius: var(--radius-sm);
  color: var(--muted);
  font-size: var(--text-sm);
  font-weight: 500;
  text-decoration: none;
}
@media (hover: hover) and (pointer: fine) {
  .sources-index a:hover {
    color: var(--ink);
    background: var(--surface-subtle);
  }
}
.sources-panel section {
  padding: 24px 0;
  border-top: 1px solid var(--rule);
}
.sources-panel h2 {
  font-size: var(--text-xl);
  line-height: var(--leading-tight);
  letter-spacing: -0.02em;
  margin-bottom: 8px;
}
.sources-panel h3 {
  font-size: var(--text-md);
  margin-bottom: 8px;
}
.sources-panel section > p,
.sources-list p,
.sources-gaps,
.sources-status-list dd {
  color: var(--muted);
  font-size: var(--text-sm);
}
.sources-list {
  padding: 0;
  margin: 16px 0 0;
  list-style: none;
}
.sources-list li {
  padding: 14px 0;
  border-top: 1px solid var(--rule);
  overflow-wrap: anywhere;
}
.sources-list p {
  margin-top: 4px;
}
.sources-row-title {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 6px 16px;
}
.sources-row-title > span {
  color: var(--muted);
  font-size: var(--text-xs);
}
.sources-gaps {
  margin-top: 20px;
}
.sources-gaps ul {
  padding-left: 24px;
  margin: 0;
}
.sources-gaps li + li {
  margin-top: 6px;
}
.sources-status-list {
  margin: 16px 0;
}
.sources-status-list > div {
  padding: 10px 0;
  border-top: 1px solid var(--rule);
}
.sources-status-list dt {
  font-weight: 700;
}
.sources-status-list dd {
  margin: 2px 0 0;
}
.sources-table-scroll {
  overflow-x: auto;
  margin-top: 16px;
}
.sources-panel table {
  width: 100%;
  border-collapse: collapse;
  text-align: left;
  font-size: var(--text-sm);
}
.sources-panel th,
.sources-panel td {
  padding: 10px 12px;
  border-bottom: 1px solid var(--rule);
  white-space: nowrap;
}
.sources-panel th:first-child,
.sources-panel td:first-child {
  padding-left: 0;
}
.sources-panel thead {
  color: var(--muted);
}
.sources-error [data-variant="secondary"] {
  margin-top: 12px;
}
@media (max-width: 680px) {
  .sources-panel section {
    padding: 24px 0;
  }
}

.sources-index a:focus-visible,
.sources-panel a:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 3px;
}
.sources-panel section > p {
  line-height: var(--leading-body);
}
.sources-shared-status {
  display: inline-block;
  margin-top: 6px;
}
.sources-table-scroll {
  border-top: 1px solid var(--rule);
}
.sources-list.syllabus-columns {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 280px), 1fr));
  column-gap: 32px;
  row-gap: 0;
}
@media (min-width: 1100px) {
  .sources-list.syllabus-columns {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
.syllabus-columns > li {
  min-width: 0;
  break-inside: avoid;
}
</style>
