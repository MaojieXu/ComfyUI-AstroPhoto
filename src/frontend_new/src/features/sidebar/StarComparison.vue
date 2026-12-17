<script setup lang="ts">
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import {
  Button,
  SplitterGroup,
  SplitterPanel,
  SplitterResizeHandle,
  ZoomPane,
} from '@/shared/ui'

const { t } = useI18n()
const revision = ref(0)
const stars = Array.from({ length: 58 }, (_, i) => ({
  x: (i * 73 + i * i * 7) % 137, y: (i * 59 + 7) % 113,
  r: i % 13 === 0 ? 2 : 0.4 + (i % 4) / 5,
}))
</script>

<template>
  <SettingGroup :title="t('compare')">
    <SplitterGroup :key="revision" direction="horizontal" class="comparison">
      <template v-for="side in ['before', 'after']" :key="side">
        <SplitterResizeHandle
          v-if="side === 'after'"
          class="handle"
          :aria-label="t('compare')"
        />
        <SplitterPanel :min-size="20" :default-size="50" class="frame">
          <ZoomPane v-slot="{ style }" class="zoom" @wheel.prevent.stop>
            <svg
              :style="style"
              viewBox="0 0 137 113"
              :aria-label="t(side)"
              role="img"
            >
              <circle
                v-for="(star, index) in stars"
                :key="index"
                :cx="star.x"
                :cy="star.y"
                :r="star.r * (side === 'before' ? 1.5 : 1)"
                :opacity="side === 'before' ? 0.5 : 0.95"
              />
            </svg>
          </ZoomPane>
          <span>{{ t(side) }}</span>
        </SplitterPanel>
      </template>
    </SplitterGroup>
    <div class="ap-line">
      <small>{{ t('compareHint') }}</small>
      <Button size="sm" @click="revision++">{{ t('reset') }}</Button>
    </div>
  </SettingGroup>
</template>

<style scoped>
.comparison {
  height: 10rem;
  border-radius: 0.5rem;
  background: var(--secondary);
}
.frame { position: relative; }
.zoom {
  overflow: hidden;
  height: 100%;
  cursor: grab;
  touch-action: none;
}
.zoom:active { cursor: grabbing; }
svg { width: 100%; height: 100%; fill: var(--foreground); }
.handle {
  width: 0.5rem;
  cursor: col-resize;
  background: var(--border);
}
.frame span {
  position: absolute;
  top: 0.5rem;
  left: 0.5rem;
  padding: 0.25rem;
  background: var(--background);
  font-size: var(--text-xs);
  pointer-events: none;
}
</style>
