<template>
  <el-icon :size="size" :color="color">
    <component :is="iconComponent" />
  </el-icon>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import {
  Document,
  DocumentCopy,
  DocumentChecked,
  Tools,
  View,
  Picture,
  Filter,
  MagicStick,
  Search,
  Message,
  ChatDotRound,
  Calendar,
  Grid,
  UserFilled,
  ArrowDown,
  Star,
  Pointer,
  Plus,
} from '@element-plus/icons-vue'

const props = defineProps<{
  name?: string
  size?: number
  color?: string
}>()

const iconMap: Record<string, any> = {
  Document,
  DocumentCopy,
  DocumentChecked,
  Tools,
  View,
  Picture,
  Filter,
  MagicStick,
  Search,
  Message,
  ChatDotRound,
  Calendar,
  Grid,
  UserFilled,
  ArrowDown,
  Star,
  Pointer,
  Plus,
}

const iconComponent = computed(() => {
  if (!props.name) return Tools
  return iconMap[props.name] || Tools
})
</script>
