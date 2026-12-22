<script setup lang="ts">
import {
  Menu,
  MenuCheckboxItem,
  MenuContent,
  MenuItem,
  MenuItemIndicator,
  MenuTrigger,
} from "@ui-sdk/vue/menu";
import { icons } from "../icons";
import UiTooltip from "./UiTooltip.vue";

defineProps<{ developerMode: boolean }>();

const emit = defineEmits<{ sources: []; toggleDeveloperMode: [] }>();
</script>

<template>
  <Menu
    @action="
      (value) => {
        if (value === 'sources') emit('sources');
      }
    "
  >
    <UiTooltip
      v-slot="{ trigger }"
      type="label"
      :text="developerMode ? '設定（Dev 已開啟）' : '設定'"
    >
      <MenuTrigger v-bind="trigger" class="settings-trigger" type="button" data-variant="icon">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons.settings" /></svg>
        <span class="sr-only">設定<template v-if="developerMode">，Dev 已開啟</template></span>
        <span v-if="developerMode" class="settings-dev-on" aria-hidden="true"></span>
      </MenuTrigger>
    </UiTooltip>
    <MenuContent class="settings-menu" align="end" :side-offset="6">
      <MenuItem value="sources">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons.database" /></svg>
        <span>資料來源</span>
      </MenuItem>
      <MenuCheckboxItem
        value="developer-mode"
        :checked="developerMode"
        :close-on-select="false"
        @checked-change="emit('toggleDeveloperMode')"
      >
        <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons.terminal" /></svg>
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

.settings-menu :is([data-slot="menu-item"], [data-slot="menu-checkbox-item"]):not(#v) {
  display: grid;
  grid-template-columns: 20px minmax(0, 1fr) 20px;
  align-items: center;
  gap: 12px;
  padding: 8px 12px;
  border-radius: var(--radius-sm);
  cursor: pointer;
}

/* The row's mark sits at the start, so the check takes the empty end column. */
.settings-menu [data-slot="menu-item-indicator"]:not(#v) {
  position: static;
  grid-column: 3;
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
