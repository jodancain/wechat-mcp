<script setup>
import { ref, onMounted } from 'vue'
import ContentLibrary from './ContentLibrary.vue'
import SyncStatus from './SyncStatus.vue'
const streamRevision = ref(0)
async function refreshLive() {
  streamRevision.value++
  if (library.value || loading.value || listing.value || evidence.value) return
  const previous = chat.value?.id
  await listChats(chatPage.value,activeFilter.value)
  if (previous && previous===chat.value?.id && page.value===1) load()
}
const library = ref(false)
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
const chatFilter = ref(''), activeFilter = ref(''), chatPage = ref(1)
const moreChats = ref(false), moreMessages = ref(false), listing = ref(false)
let listRevision = 0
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
      api('messages', { chat: id, q: query.value, page: page.value, paged: 1 }),
      api('report', { chat: id, day: day.value }),
    ])
    if (current === revision) {
      messages.value = rows.items
      moreMessages.value = rows.has_more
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
  moreMessages.value = false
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
async function listChats(targetPage, filter) {
  const current = ++listRevision
  listing.value = true
  error.value = ''
  try {
    const result = await api('chats', { q: filter, page: targetPage, paged: 1 })
    if (current !== listRevision) return
    chats.value = result.items
    moreChats.value = result.has_more
    activeFilter.value = filter
    chatPage.value = targetPage
    if (!chats.value.some(c => c.id === chat.value?.id)) select(chats.value[0] || null)
  } catch (e) {
    if (current === listRevision) error.value = e.message
  } finally {
    if (current === listRevision) listing.value = false
  }
}
onMounted(() => listChats(1, ''))
</script>
<template>
  <header><strong>WeChat MCP</strong>
    <button :aria-pressed="!library" @click="library=false">会话</button>
    <button :aria-pressed="library" @click="library=true; evidence=null; ++evidenceRevision">内容库</button>
    <SyncStatus @refresh="refreshLive" />
  </header>
  <ContentLibrary v-if="library" :revision="streamRevision" />
  <template v-else>
  <p v-if="error" role="alert">{{ error }}</p>
  <main>
    <nav>
      <h2>会话</h2>
      <form @submit.prevent="listChats(1, chatFilter.trim())">
        <input v-model="chatFilter" aria-label="查找会话" placeholder="会话名或 ID" />
        <button>查找</button>
      </form>
      <button
        v-for="c in chats"
        :key="c.id"
        :aria-current="chat?.id === c.id"
        @click="select(c)"
      >
        <b>{{ c.name }}</b
        ><small>{{ c.messages }} 条消息</small>
      </button>
      <footer v-if="chatPage > 1 || moreChats" aria-label="会话翻页">
        <button :disabled="chatPage === 1 || listing" @click="listChats(chatPage - 1, activeFilter)">上一组会话</button>
        <button :disabled="!moreChats || listing" @click="listChats(chatPage + 1, activeFilter)">下一组会话</button>
      </footer>
    </nav>
    <section>
      <h1>{{ chat?.name || (activeFilter ? '未找到会话' : '导入会话') }}</h1>
      <p v-if="!listing && !chats.length && activeFilter">试试其他会话名或 ID，或清空查找条件。</p>
      <p v-else-if="!listing && !chats.length">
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
            :disabled="!moreMessages || loading"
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
</template>
