<script setup lang="ts">
import {
  Menu,
  MenuCheckboxItem,
  MenuContent,
  MenuItemIndicator,
  MenuTrigger,
} from "@ui-sdk/vue/menu";
import { icons } from "../icons";

defineProps<{ developerMode: boolean }>();

const emit = defineEmits<{ toggleDeveloperMode: [] }>();
</script>

<template>
  <Menu>
    <MenuTrigger
      class="settings-trigger"
      type="button"
      data-variant="icon"
      :title="developerMode ? '設定（Dev 已開啟）' : '設定'"
    >
      <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons.settings" /></svg>
      <span class="sr-only">設定<template v-if="developerMode">，Dev 已開啟</template></span>
      <span v-if="developerMode" class="settings-dev-on" aria-hidden="true"></span>
    </MenuTrigger>
    <MenuContent class="settings-menu" align="end" :side-offset="6">
      <MenuCheckboxItem
        value="developer-mode"
        :checked="developerMode"
        :close-on-select="false"
        @checked-change="emit('toggleDeveloperMode')"
      >
        <span>
          Dev 開發模式
          <small>顯示本次操作與工具紀錄</small>
        </span>
        <MenuItemIndicator>
          <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons.check" /></svg>
        </MenuItemIndicator>
      </MenuCheckboxItem>
    </MenuContent>
  </Menu>
</template>

<style>
.settings-trigger {
  position: relative;
}

/* Dev mode shows as a small status dot on the gear. */
.settings-dev-on {
  position: absolute;
  top: 7px;
  right: 7px;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--success);
}

/* Shape, shadow and motion come from uispace's menu styles; only size and spacing here. */
.settings-menu {
  min-width: 240px;
  padding: 4px;
}

.settings-menu [data-slot="menu-checkbox-item"] {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 8px 12px;
  border-radius: var(--radius-sm);
  cursor: pointer;
}

.settings-menu small {
  display: block;
  color: var(--muted);
  font-size: var(--text-xs);
}

.settings-menu [data-highlighted] {
  background: var(--accent-soft);
}
</style>
