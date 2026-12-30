<script setup>
import { onMounted, ref, watch } from 'vue'
const props = defineProps({revision:Number})

const categories = { '': '全部内容', moments: '朋友圈', article: '公众号', mini_program: '小程序', channels: '视频号', video: '微信视频' }
const coverage = { card: '仅卡片', shared_text: '分享文本', article_body: '文章正文', image_ocr: '图片识别', visible_page: '可见区域', video_sample: '视频抽样', video_pending:'已索引 · 待分析' }
const filter = ref(''), query = ref(''), day = ref(''), author = ref('')
const items = ref([]), active = ref(null), page = ref(1), more = ref(false)
const loading = ref(false), error = ref(''), frame = ref(0)
const clipboardNote = ref('')
const excerpt = row => (row.title && row.excerpt.startsWith(row.title)
  ? row.excerpt.slice(row.title.length).trimStart() : row.excerpt).slice(0,90)
let revision = 0, detail = 0
async function copySource() {
  const current = detail
  try {
    await navigator.clipboard.writeText(active.value.source)
    if (current === detail) clipboardNote.value = '已复制'
  } catch {
    if (current === detail) clipboardNote.value = '请手动复制下方引用'
  }
}
const when = t => new Date(t * 1000).toISOString().slice(0,16).replace('T',' ') + ' UTC'
async function get(route,args) {
  const res=await fetch('api/'+route+'?'+new URLSearchParams(args))
  if(!res.ok) throw new Error('内容读取失败，请刷新页面重试。')
  return res.json()
}
async function openItem(row) {
  const current=++detail
  clipboardNote.value=''
  active.value=null
  frame.value=0
  try {
    const data=await get('item',{id:row.id})
    if (current===detail) active.value=data
  } catch (e) {
    if(current===detail) error.value=e.message
  }
}
async function load(kind=filter.value, number=1) {
  filter.value=kind
  const id=++revision
  ++detail
  error.value=''
  active.value=null
  items.value=[]
  more.value=false
  loading.value=true
  try {
    const data=await get('content',{kind,q:query.value,author:author.value,day:day.value,page:number})
    if (id!==revision) return
    items.value=data.items
    more.value=data.has_more
    page.value=number
    if (data.items.length) await openItem(data.items[0])
  } catch (e) {
    if(id===revision) error.value=e.message
  } finally {
    if(id===revision) loading.value=false
  }
}
watch(()=>props.revision, async ()=>{
  if (loading.value || page.value!==1) return
  const current=revision
  try {
    const next=await get('content',{kind:filter.value,q:query.value,author:author.value,day:day.value,page:1})
    if (current!==revision) return
    items.value=next.items
    more.value=next.has_more
    if (!active.value && next.items.length) await openItem(next.items[0])
    else if (active.value?.coverage==='video_pending') await openItem(active.value)
  } catch(e) { if (current===revision) error.value=e.message }
})
onMounted(()=>load())
</script>
<template>
  <main class="library">
    <nav aria-label="来源分类">
      <h2>内容库</h2>
      <button v-for="(label,key) in categories" :key="key" :aria-current="filter===key" @click="load(key)">{{label}}</button>
    </nav>
    <section class="results">
      <form @submit.prevent="load()">
        <input v-model="query" aria-label="搜索内容" placeholder="正文、字幕、转写或评论" />
        <button>检索</button>
      </form>
      <div class="filters">
        <label>作者<input v-model="author" placeholder="所有作者" @change="load()" /></label>
        <label>日期（UTC）<input type="date" v-model="day" @change="load()" /></label>
      </div>
      <p v-if="error" role="alert">{{error}}</p>
      <p v-else-if="loading">正在读取…</p>
      <p v-else-if="!items.length">没有匹配内容。可先导入分享卡片、文章、截图或本地视频。</p>
      <button class="result" v-for="row in items" :key="row.id" :aria-current="active?.id===row.id" @click="openItem(row)">
        <small>{{categories[row.category]}} · {{coverage[row.coverage]}}</small>
        <b>{{row.title || row.author}}</b>
        <span v-if="excerpt(row)">{{excerpt(row)}}</span>
        <small>{{when(row.ts)}}</small>
      </button>
      <footer v-if="page>1 || more">
        <button :disabled="loading || page===1" @click="load(filter,page-1)">上一页</button>
        第 {{page}} 页
        <button :disabled="loading || !more" @click="load(filter,page+1)">下一页</button>
      </footer>
    </section>
    <aside v-if="active" class="source">
      <small>{{categories[active.category]}} · {{coverage[active.coverage]}}</small>
      <h1>{{active.title || active.author}}</h1>
      <time>{{active.author}} · {{active.time_basis==='file_modified'?'文件修改于 ':active.time_basis==='imported'?'导入于 ':''}}{{when(active.ts)}}</time>
      <p v-if="active.notice" class="notice">{{active.notice}}</p>
      <p v-if="active.description">{{active.description}}</p>
      <p v-if="active.url"><a :href="active.url" rel="noreferrer noopener" target="_blank">打开原链接 ↗</a></p>
      <p v-if="active.app_id">AppID · {{active.app_id}}</p>
      <p v-if="active.page">页面 · {{active.page}}</p>
      <p v-if="active.feed_id">视频号作品 · {{active.feed_id}}</p>
      <template v-if="active.frames?.length">
        <img :src="'api/frame?id='+active.id+'&position='+frame" alt="视频抽帧" />
        <div class="timeline">
          <button v-for="(sample,n) in active.frames" :key="n" :aria-current="n===frame" @click="frame=n">{{sample.second.toFixed(1)}}s</button>
        </div>
        <p>{{active.frames[frame].text || '当前帧未识别到文字。'}}</p>
      </template>
      <small v-for="warning in active.warnings" :key="warning">{{warning}}</small>
      <template v-if="active.segments?.length">
        <h3>音轨转写</h3>
        <div class="segment" v-for="(part,n) in active.segments" :key="n">
          <small>{{part.start.toFixed(1)}}s</small><span>{{part.text}}</span>
        </div>
      </template>
      <p v-else-if="active.text && !active.frames?.length">{{active.text}}</p>
      <p v-if="active.likes?.length">赞 · {{active.likes.join('、')}}</p>
      <p v-for="(comment,n) in active.comments" :key="'c'+n">评论 · {{comment}}</p>
      <p v-for="(media,n) in active.media" :key="'m'+n">媒体 · {{media}}</p>
      <div class="reference">
        <button @click="copySource">复制引用</button>
        <small role="status">{{clipboardNote}}</small>
        <code>{{active.source}}</code>
      </div>
    </aside>
  </main>
</template>
<style scoped>
.library { grid-template-columns: minmax(145px,.65fr) minmax(310px,1.4fr) minmax(330px,2.3fr); }
.library > * { min-width:0; overflow-wrap:anywhere; }
.result { width:100%; text-align:left; display:grid; gap:5px; margin:10px 0; padding:14px; overflow-wrap:anywhere; }
.result span { font-size:14px; }
.filters { display:grid; grid-template-columns:1fr 1.15fr; gap:10px; margin-top:12px; }
.filters input,.filters label { min-width:0; width:100%; }
.source h1 { margin:8px 0; font-size:24px; }
.source p { white-space:pre-wrap; }
.reference { margin-top:24px; border-top:1px solid #dbe4df; padding-top:16px; }
.reference small {margin-left:10px;}
.reference code { display:block; margin-top:10px; color:#52685e; word-break:break-all; font-size:12px; user-select:all; }
.source img { display:block; width:100%; border-radius:8px; margin:16px 0 10px; }
.timeline {display:flex; flex-wrap:wrap; gap:5px;}
.timeline button {font-size:12px;padding:4px 7px;}
.segment {display:grid; grid-template-columns:60px 1fr; padding:6px 0; border-bottom:1px solid #dbe4df;}
.notice {color:#52685e;font-size:14px;}
a {color:#195b40;}
@media (max-width:850px) {
  .library {grid-template-columns:minmax(0,1fr);}
  .library nav {display:flex;flex-wrap:wrap;gap:6px;}
  .library nav button {width:auto;margin:0;padding:6px 9px;}
  .library h2 {width:100%;margin-bottom:4px;}
  .results {max-height:44vh;overflow:auto;}
}
</style>
