<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'

const emit = defineEmits(['refresh'])
const data = ref(null), error = ref(false), expanded = ref(false)
const names = { archive: '聊天归档', inbox: '导出与分享', inbox_media: '媒体收件箱', videos: '视频目录', analysis: '视频分析', analysis_2: '视频分析 2', analysis_3: '视频分析 3', foreground: '前台页面' }
const labels = { ok: '正常', error: '检查失败', partial: '部分失败', unverified: '未匹配', idle: '等待前台', layout_changed: '窗口大小已变', observed: '已读取', unchanged: '内容未变', filtered: '已过滤' }
const time = t => t ? new Date(t * 1000).toLocaleString('zh-CN', {hour12:false}) : '暂无'
let timer, signature, mounted = true
async function poll() {
  try {
    const res = await fetch('api/sync')
    if (!res.ok) throw new Error('sync')
    const next = await res.json()
    if (!mounted) return
    const current = JSON.stringify([next.counts, next.chat_records, next.visible_excerpts, next.pending_videos])
    data.value = next
    error.value = false
    if (signature && current !== signature) emit('refresh')
    signature = current
  } catch {
    error.value = true
  } finally {
    if (mounted) timer = setTimeout(poll, 6000)
  }
}
onMounted(poll)
onBeforeUnmount(() => { mounted = false; clearTimeout(timer) })
</script>
<template>
  <button class="toggle" :aria-expanded="expanded" aria-label="同步状态" @click="expanded=!expanded">
    <i :class="{ live: data?.running && !error }" />{{error ? '连接中断' : data?.running ? '同步中' : '同步'}}
  </button>
  <aside v-if="expanded" class="panel" aria-label="本机同步">
    <button class="close" @click="expanded=false">关闭</button>
    <h2>本机同步</h2>
    <p v-if="error" role="alert">无法读取进程状态。</p>
    <template v-else-if="data">
      <p>{{ data.running ? '进程在线 · 检查间隔 ' + data.interval + ' 秒' : '同步进程未运行' }}</p>
      <small>上次心跳 {{ time(data.heartbeat) }}</small>
      <dl>
        <dt>归档最新消息</dt><dd>{{time(data.lanes.archive?.latest)}}</dd>
        <dt>当前库聊天记录</dt><dd>{{data.chat_records}}</dd>
        <dt>聊天页面摘录</dt><dd>{{data.visible_excerpts}}</dd>
        <dt>待分析视频</dt><dd>{{data.pending_videos}}</dd>
      </dl>
      <div class="lane" v-for="(row,key) in data.lanes" :key="key">
        <b>{{names[key] || key}}</b><span>{{labels[row.state] || row.state}}</span>
        <small>{{time(row.checked)}} · 本次运行处理 {{row.total_added}} 条</small>
      </div>
      <p class="hint">心跳只表示进程在线。页面摘录按识别时间记录，文件时间不能证明消息发送时间。</p>
    </template>
  </aside>
</template>
<style scoped>
.toggle {white-space:nowrap;}
.toggle i {display:inline-block;width:7px;height:7px;border-radius:50%;background:#aebbb6;margin-right:5px;}
.toggle i.live {background:#64e9a4;}
.panel {position:fixed;z-index:5;right:12px;top:68px;width:min(365px,calc(100vw - 24px));max-height:calc(100dvh - 80px);overflow:auto;color:#1a312c;background:white;box-shadow:0 12px 40px #11392e35;border:1px solid #c8d8cf;border-radius:12px;padding:20px;}
.panel button {color:#185940;border:1px solid #a4bfb2;}
.panel h2 {font-size:19px;}
.panel p {font-size:14px;margin:6px 0;}
.panel small,.hint {color:#52685e;}
.lane,dl {display:grid;grid-template-columns:1fr auto;gap:5px;font-size:14px;}
.lane {padding:9px 0;border-top:1px solid #dae6e1;}
.lane span {color:#246143;text-align:right;}
.lane small {grid-column:span 2;}
dd {text-align:right;margin:0;}
</style>
