<script setup>
import { ref, onMounted } from 'vue'
const chats = ref([]),
  chat = ref(null),
  messages = ref([]),
  report = ref(null),
  evidence = ref(null)
const query = ref(''),
  day = ref(''),
  page = ref(1),
  error = ref(''),
  loading = ref(false)
const groups = { decision: '决定', action: '待办', discussion: '讨论' }
let revision = 0,
  evidenceRevision = 0
async function api(path, args = {}) {
  const r = await fetch('api/' + path + '?' + new URLSearchParams(args))
  if (!r.ok) throw new Error('读取失败，请重新打开本地工作台。')
  return r.json()
}
async function load() {
  const current = ++revision
  ++evidenceRevision
  error.value = ''
  evidence.value = null
  loading.value = true
  try {
    const id = chat.value?.id
    if (!id) return
    const [rows, summary] = await Promise.all([
      api('messages', { chat: id, q: query.value, page: page.value }),
      api('report', { chat: id, day: day.value }),
    ])
    if (current === revision) {
      messages.value = rows
      report.value = summary
    }
  } catch (e) {
    if (current === revision) error.value = e.message
  } finally {
    if (current === revision) loading.value = false
  }
}
function select(c) {
  chat.value = c
  page.value = 1
  query.value = ''
  day.value = ''
  messages.value = []
  report.value = null
  load()
}
function turnPage(delta) {
  page.value += delta
  load()
}
function search() {
  page.value = 1
  load()
}
async function cite(id) {
  const seq = ++evidenceRevision
  try {
    const result = await api('evidence', { id })
    if (seq === evidenceRevision) evidence.value = result
  } catch (e) {
    if (seq === evidenceRevision) error.value = e.message
  }
}
function time(ts) {
  return (
    new Date(ts * 1000).toISOString().replace('T', ' ').slice(0, 16) + ' UTC'
  )
}
onMounted(async () => {
  try {
    chats.value = await api('chats')
    if (chats.value.length) select(chats.value[0])
  } catch (e) {
    error.value = e.message
  }
})
</script>
<template>
  <header><strong>WeChat MCP</strong><span>消息工作台</span></header>
  <p v-if="error" role="alert">{{ error }}</p>
  <main>
    <nav>
      <h2>会话</h2>
      <button
        v-for="c in chats"
        :key="c.id"
        :aria-current="chat?.id === c.id"
        @click="select(c)"
      >
        <b>{{ c.name }}</b
        ><small>{{ c.messages }} 条消息</small>
      </button>
    </nav>
    <section>
      <h1>{{ chat?.name || '导入会话' }}</h1>
      <p v-if="!chats.length">
        在终端运行 <code>wechat-mcp demo</code> 加载样例，然后刷新此页。
      </p>
      <template v-if="chat"
        ><form @submit.prevent="search">
          <input
            v-model="query"
            aria-label="搜索消息"
            placeholder="搜索本会话"
          /><button>搜索</button>
        </form>
        <p v-if="loading">正在读取…</p>
        <p v-else-if="!messages.length">这一页没有匹配的消息。</p>
        <article v-for="m in messages" :key="m.id">
          <b>{{ m.author }}</b
          ><time>{{ time(m.ts) }}</time>
          <p>{{ m.body || '〔附件消息〕' }}</p>
        </article>
        <footer>
          <button
            :disabled="page === 1 || loading"
            @click="turnPage(-1)"
          >
            上一页</button
          ><span>第 {{ page }} 页</span
          ><button
            :disabled="messages.length !== 50 || loading"
            @click="turnPage(1)"
          >
            下一页
          </button>
        </footer></template
      >
    </section>
    <aside v-if="chat">
      <h2>会话摘要</h2>
      <label
        >日期（UTC）<input type="date" v-model="day" @change="load"
      /></label>
      <template v-if="report"
        ><small>取最近 {{ report.sampled }} 条匹配记录</small>
        <div v-for="(label, key) in groups" :key="key">
          <template v-if="report.items[key]?.length"
            ><h3>{{ label }}</h3>
            <button
              class="cite"
              v-for="entry in report.items[key]"
              :key="entry.id"
              @click="cite(entry.id)"
            >
              {{ entry.excerpt || '〔附件消息〕' }} <span>查看原文 ↗</span>
            </button></template
          >
        </div></template
      >
    </aside>
  </main>
  <dialog v-if="evidence" open aria-label="消息原文">
    <button class="close" @click="evidence = null">关闭</button>
    <h2>消息原文</h2>
    <b>{{ evidence.author }}</b
    ><time>{{ time(evidence.ts) }}</time>
    <p>{{ evidence.body }}</p>
    <code>{{ evidence.source }}</code>
  </dialog>
</template>
