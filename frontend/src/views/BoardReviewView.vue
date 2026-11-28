<template>
  <section class="page" data-module="board_review">
    <header class="page-head">
      <div>
        <h2>展板素材签收</h2>
        <p class="page-desc">
          从影像档案按图组核对公开用途：现场拍摄与外借图授权分别核对，仅校内展示、已收回许可、
          禁用期或凭证缺失的影像不得进入对外展板；发布资料消费签收，并把允许使用的影像与应替换插槽一起交付制作员。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn" type="button" data-testid="reload-board-review" @click="reload">刷新数据</button>
      </div>
    </header>

    <p v-if="errorMessage" class="error-text" data-testid="board-error">{{ errorMessage }}</p>
    <p v-if="noticeMessage" class="notice-text" data-testid="board-notice">{{ noticeMessage }}</p>

    <!-- 一、影像档案公开许可 -->
    <h3 class="section-title">一、影像档案公开许可核对</h3>
    <table class="data-table">
      <thead>
        <tr>
          <th>影像ID</th><th>拍摄对象</th><th>影像类型</th><th>授权来源</th>
          <th>公开许可</th><th>禁用截止</th><th>授权凭证</th><th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="photo in photos" :key="photo.id" :data-testid="`photo-row-${photo.id}`">
          <td>{{ photo.id }}</td>
          <td>{{ photo.拍摄对象 }}</td>
          <td>{{ photo.影像类型 }}</td>
          <td>{{ photo.授权来源 }}</td>
          <td>
            <span :class="permissionClass(photo.公开许可, photo.禁用期中)">{{ photo.公开许可 }}</span>
            <em v-if="photo.禁用期中" class="tag tag-danger">禁用期</em>
          </td>
          <td>{{ photo.禁用截止日期 || '—' }}</td>
          <td>
            <template v-if="photo.授权来源 === '现场拍摄'">拍摄授权书：{{ photo.拍摄授权书 || '未归档' }}</template>
            <template v-else-if="photo.授权来源 === '外借图'">外借授权协议：{{ photo.外借授权协议 || '未归档' }}</template>
            <template v-else>—</template>
          </td>
          <td class="row-actions">
            <button class="link" type="button" :data-testid="`history-${photo.id}`" @click="openHistory(photo.id)">
              批准记录({{ photo.许可历史条数 }})
            </button>
            <button
              class="link"
              type="button"
              :data-testid="`revoke-${photo.id}`"
              :disabled="photo.公开许可 === '已收回'"
              @click="onRevoke(photo.id)"
            >
              收回许可
            </button>
            <button class="link" type="button" :data-testid="`disable-${photo.id}`" @click="onDisable(photo.id)">
              登记禁用期
            </button>
          </td>
        </tr>
      </tbody>
    </table>

    <!-- 二、按图组发起展板素材签收 -->
    <h3 class="section-title">二、按图组批量送审（展板素材签收）</h3>
    <form class="signoff-form" @submit.prevent="onSignoff">
      <label class="create-field signoff-board">
        <span>展板名称</span>
        <input v-model="boardName" data-testid="signoff-board-name" placeholder="如：本期展板" required />
      </label>
      <table class="data-table">
        <thead>
          <tr><th>插槽</th><th>影像ID</th><th>操作</th></tr>
        </thead>
        <tbody>
          <tr v-for="(row, index) in signoffRows" :key="index">
            <td><input v-model="row.slot" :data-testid="`signoff-slot-${index}`" placeholder="如：图一" /></td>
            <td><input v-model.number="row.photoId" type="number" :data-testid="`signoff-photo-${index}`" required /></td>
            <td>
              <button class="link" type="button" :disabled="signoffRows.length === 1" @click="removeSignoffRow(index)">
                移除
              </button>
            </td>
          </tr>
        </tbody>
      </table>
      <div class="page-actions">
        <button class="btn" type="button" data-testid="add-signoff-row" @click="addSignoffRow">增加插槽</button>
        <button class="btn ghost" type="button" data-testid="fill-demo-group" @click="fillDemoGroup">
          填入演示图组（19、20）
        </button>
        <button class="btn primary" type="submit" data-testid="submit-signoff">发起签收核对</button>
      </div>
    </form>

    <div v-if="lastSignoff" class="result-card" data-testid="last-signoff">
      <h4>
        最近回执：{{ lastSignoff.展板名称 }}（批次 #{{ lastSignoff.batch_id }}，
        {{ lastSignoff.新建批次 ? '新建批次' : '并入未消费批次' }}
        <template v-if="lastSignoff.合并插槽.length">；合并插槽：{{ lastSignoff.合并插槽.join('、') }}</template>）
      </h4>
      <table class="data-table">
        <thead>
          <tr><th>插槽</th><th>影像</th><th>授权来源</th><th>许可快照</th><th>凭证</th><th>核对结论</th><th>原因</th></tr>
        </thead>
        <tbody>
          <tr v-for="line in lastSignoff.回执" :key="line.signoff_id">
            <td>{{ line.插槽 }}</td>
            <td>#{{ line.影像id }} {{ line.拍摄对象 }}</td>
            <td>{{ line.授权来源 }}</td>
            <td>{{ line.许可快照 }}</td>
            <td>{{ line.凭证 || '—' }}</td>
            <td :class="line.核对结论 === '通过' ? 'pass-text' : 'fail-text'">{{ line.核对结论 }}</td>
            <td>{{ line.不通过原因 || '—' }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- 三、签收批次与发布操作 -->
    <h3 class="section-title">三、签收批次与宣教发布</h3>
    <table class="data-table">
      <thead>
        <tr>
          <th>批次</th><th>展板</th><th>状态</th><th>插槽核对（通过/不通过）</th><th>合并请求</th><th>发布操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="batch in batches" :key="batch.id" :data-testid="`batch-row-${batch.id}`">
          <td>#{{ batch.id }}</td>
          <td>{{ batch.展板名称 }}</td>
          <td>{{ batch.状态 }}</td>
          <td>
            <span v-for="line in batch.回执" :key="line.signoff_id" class="slot-chip">
              {{ line.插槽 }}→#{{ line.影像id }}
              <em :class="line.核对结论 === '通过' ? 'pass-text' : 'fail-text'">{{ line.核对结论 }}</em>
            </span>
          </td>
          <td>{{ batch.合并请求数 }}</td>
          <td class="row-actions">
            <button
              class="btn primary"
              type="button"
              :data-testid="`release-partial-${batch.id}`"
              :disabled="batch.状态 === '已消费'"
              @click="onRelease(batch.id, 'partial')"
            >
              发布获准部分
            </button>
            <button
              class="btn"
              type="button"
              :data-testid="`release-hold-${batch.id}`"
              :disabled="batch.状态 === '已消费'"
              @click="onRelease(batch.id, 'hold')"
            >
              挂起排版等换图
            </button>
          </td>
        </tr>
        <tr v-if="!batches.length">
          <td colspan="6" class="empty-state">暂无签收批次</td>
        </tr>
      </tbody>
    </table>

    <!-- 四、发布结果：允许使用的影像 + 应替换插槽 + 换图确认 -->
    <h3 class="section-title">四、宣教发布结果与换图确认</h3>
    <article v-for="release in releases" :key="release.id" class="result-card" :data-testid="`release-card-${release.id}`">
      <header class="release-head">
        <div>
          <h4>发布记录 #{{ release.id }}：{{ release.展板名称 }}（{{ release.资料名称 }}）</h4>
          <p class="page-desc">
            状态：<strong>{{ release.状态 }}</strong>｜模式：{{ release.模式 === 'hold' ? '挂起排版' : '发布获准部分' }}
            ｜签收批次：#{{ release.签收批次id }}｜时间：{{ release.创建时间 }}
          </p>
        </div>
        <button
          class="btn primary"
          type="button"
          :data-testid="`confirm-release-${release.id}`"
          :disabled="release.状态 === '已发布' || hasPendingSlot(release)"
          @click="onConfirm(release.id)"
        >
          替换图确认后下发
        </button>
      </header>

      <h5>本次允许使用的实际影像（{{ release.允许使用.length }}）</h5>
      <table class="data-table">
        <thead>
          <tr><th>插槽</th><th>影像</th><th>授权来源</th><th>公开许可</th><th>对应签收</th></tr>
        </thead>
        <tbody>
          <tr v-for="item in release.允许使用" :key="`${release.id}-${item.插槽}`">
            <td>{{ item.插槽 }}</td>
            <td>#{{ item.影像id }} {{ item.拍摄对象 }}</td>
            <td>{{ item.授权来源 }}</td>
            <td>{{ item.公开许可 }}</td>
            <td>签收 #{{ item.signoff_id }}</td>
          </tr>
          <tr v-if="!release.允许使用.length"><td colspan="5" class="empty-state">本次无获准影像，排版挂起等待换图</td></tr>
        </tbody>
      </table>

      <h5>应替换的插槽（{{ release.应替换插槽.length }}）</h5>
      <table class="data-table">
        <thead>
          <tr><th>插槽</th><th>原影像</th><th>不通过原因</th><th>状态</th><th>替换影像</th><th>换图</th></tr>
        </thead>
        <tbody>
          <tr v-for="slot in release.应替换插槽" :key="`${release.id}-${slot.插槽}`">
            <td>{{ slot.插槽 }}</td>
            <td>#{{ slot.原影像id }} {{ slot.拍摄对象 }}</td>
            <td>{{ slot.不通过原因 }}</td>
            <td>{{ slot.状态 }}</td>
            <td>{{ slot.替换影像id === null ? '—' : `#${slot.替换影像id}` }}</td>
            <td>
              <div class="swap-box">
                <input
                  v-model="swapInputs[swapKey(release.id, slot.插槽)]"
                  type="number"
                  :data-testid="`swap-input-${release.id}-${slot.插槽}`"
                  placeholder="新影像ID"
                  :disabled="slot.状态 === '已替换'"
                />
                <button
                  class="btn"
                  type="button"
                  :data-testid="`swap-btn-${release.id}-${slot.插槽}`"
                  :disabled="slot.状态 === '已替换'"
                  @click="onSwap(release.id, slot.插槽)"
                >
                  核对并换图
                </button>
              </div>
            </td>
          </tr>
          <tr v-if="!release.应替换插槽.length"><td colspan="6" class="empty-state">全部插槽核对通过，无替换项</td></tr>
        </tbody>
      </table>
    </article>
    <p v-if="!releases.length" class="empty-state">暂无发布记录</p>

    <!-- 五、历史展板回查 -->
    <h3 class="section-title">五、已下发展板历史许可回查（快照不被换图覆盖）</h3>
    <form class="filter-bar" @submit.prevent="onTimeline">
      <label class="filter-item">
        <span>展板名称</span>
        <input v-model="timelineName" data-testid="timeline-board-name" placeholder="如：上一期展板" />
      </label>
      <button class="btn primary" type="submit" data-testid="timeline-query">回查签收与许可</button>
    </form>
    <div v-if="timeline" class="result-card" data-testid="timeline-result">
      <h4>{{ timeline.展板名称 }} 的签收批次与发布快照</h4>
      <div v-for="record in timeline.发布记录" :key="record.id" class="snapshot-box">
        <p>
          发布记录 #{{ record.id }}｜状态：{{ record.状态 }}｜快照时间：{{ record.发布快照.快照时间 }}
        </p>
        <table class="data-table">
          <thead><tr><th>插槽</th><th>快照影像</th><th>快照许可</th><th>授权来源</th></tr></thead>
          <tbody>
            <tr v-for="item in record.发布快照.允许使用" :key="`${record.id}-${item.插槽}`">
              <td>{{ item.插槽 }}</td>
              <td>#{{ item.影像id }} {{ item.拍摄对象 }}</td>
              <td>{{ item.公开许可 }}</td>
              <td>{{ item.授权来源 }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- 许可历史弹窗 -->
    <div v-if="historyData" class="modal-backdrop" data-testid="history-modal" @click.self="historyData = null">
      <div class="modal">
        <h3>影像 #{{ historyData.photo_id }} 原图批准记录（只追加）</h3>
        <p class="page-desc">当前公开许可：{{ historyData.当前公开许可 }}｜{{ historyData.拍摄对象 }}</p>
        <table class="data-table">
          <thead><tr><th>时间</th><th>变更类型</th><th>许可</th><th>授权来源</th><th>凭证</th></tr></thead>
          <tbody>
            <tr v-for="(entry, idx) in historyData.许可历史" :key="idx">
              <td>{{ entry.时间 }}</td>
              <td>{{ entry.变更类型 }}</td>
              <td>{{ entry.许可 }}</td>
              <td>{{ entry.授权来源 }}</td>
              <td>{{ entry.凭证 }}</td>
            </tr>
          </tbody>
        </table>
        <div class="page-actions">
          <button class="btn primary" type="button" data-testid="close-history" @click="historyData = null">关闭</button>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

import {
  confirmBoardRelease,
  createSignoff,
  getBoardTimeline,
  getLicenseHistory,
  listBoardPhotos,
  listReleases,
  listSignoffs,
  releaseBoard,
  revokePhotoPermission,
  setPhotoDisabledPeriod,
  swapReleaseSlot,
} from '@/api/board-review'
import type {
  BoardPhoto,
  BoardTimeline,
  LicenseHistoryEntry,
  ReleaseRecord,
  SignoffBatch,
  SignoffResult,
} from '@/api/board-review'

type SignoffRow = { slot: string; photoId: number | null }

const photos = ref<BoardPhoto[]>([])
const batches = ref<SignoffBatch[]>([])
const releases = ref<ReleaseRecord[]>([])
const errorMessage = ref('')
const noticeMessage = ref('')
const boardName = ref('本期展板')
const signoffRows = ref<SignoffRow[]>([
  { slot: '图一', photoId: null },
  { slot: '图二', photoId: null },
])
const lastSignoff = ref<SignoffResult | null>(null)
const swapInputs = ref<Record<string, string>>({})
const timelineName = ref('上一期展板')
const timeline = ref<BoardTimeline | null>(null)
const historyData = ref<{
  photo_id: number
  拍摄对象: string
  当前公开许可: string
  许可历史: LicenseHistoryEntry[]
} | null>(null)

function swapKey(releaseId: number, slot: string): string {
  return `${releaseId}::${slot}`
}

function hasPendingSlot(release: ReleaseRecord): boolean {
  return release.应替换插槽.some((slot) => slot.状态 !== '已替换')
}

function permissionClass(permission: string, disabled: boolean): string {
  if (disabled || permission === '已收回') return 'tag tag-danger'
  if (permission === '仅校内展示') return 'tag tag-warn'
  return 'tag tag-ok'
}

function addSignoffRow(): void {
  signoffRows.value.push({ slot: `图${['一', '二', '三', '四', '五', '六'][signoffRows.value.length] ?? signoffRows.value.length + 1}`, photoId: null })
}

function removeSignoffRow(index: number): void {
  signoffRows.value.splice(index, 1)
}

function fillDemoGroup(): void {
  boardName.value = '本期展板'
  signoffRows.value = [
    { slot: '图一', photoId: 19 },
    { slot: '图二', photoId: 20 },
  ]
}

async function reload(): Promise<void> {
  errorMessage.value = ''
  try {
    const [photoList, batchList, releaseList] = await Promise.all([
      listBoardPhotos(),
      listSignoffs(),
      listReleases(),
    ])
    photos.value = photoList
    batches.value = batchList
    releases.value = releaseList
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '展板流程数据读取失败'
  }
}

async function onSignoff(): Promise<void> {
  errorMessage.value = ''
  noticeMessage.value = ''
  const items = signoffRows.value
    .filter((row) => row.photoId !== null)
    .map((row) => ({ photo_id: Number(row.photoId), slot: row.slot.trim() }))
  if (!items.length) {
    errorMessage.value = '请至少填写一个送审影像ID'
    return
  }
  try {
    lastSignoff.value = await createSignoff(boardName.value.trim(), items)
    noticeMessage.value = `签收核对完成：通过 ${lastSignoff.value.回执.filter((line) => line.核对结论 === '通过').length} 张，不通过 ${lastSignoff.value.回执.filter((line) => line.核对结论 !== '通过').length} 张`
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '签收失败'
  }
}

async function onRevoke(photoId: number): Promise<void> {
  errorMessage.value = ''
  const reason = window.prompt(`收回影像 #${photoId} 的公开许可，请填写原因`, '排版期授权调整')
  if (reason === null) return
  try {
    await revokePhotoPermission(photoId, reason)
    noticeMessage.value = `影像 #${photoId} 公开许可已收回，历史批准记录保留`
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '收回许可失败'
  }
}

async function onDisable(photoId: number): Promise<void> {
  errorMessage.value = ''
  const until = window.prompt(`登记影像 #${photoId} 的禁用截止日期（YYYY-MM-DD）`, '2026-12-31')
  if (!until) return
  try {
    await setPhotoDisabledPeriod(photoId, until, '展板流程登记')
    noticeMessage.value = `影像 #${photoId} 已登记禁用期至 ${until}`
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '禁用期登记失败'
  }
}

async function onRelease(batchId: number, mode: 'partial' | 'hold'): Promise<void> {
  errorMessage.value = ''
  noticeMessage.value = ''
  try {
    const result = await releaseBoard(batchId, mode, '')
    const record = result.发布结果
    noticeMessage.value =
      mode === 'hold'
        ? `排版已挂起：${record.允许使用.length} 张获准、${record.应替换插槽.length} 个插槽待替换`
        : `已交付制作员：${record.允许使用.length} 张获准影像、${record.应替换插槽.length} 个应替换插槽`
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '发布失败'
  }
}

async function onSwap(releaseId: number, slot: string): Promise<void> {
  errorMessage.value = ''
  const raw = swapInputs.value[swapKey(releaseId, slot)]
  const newPhotoId = Number(raw)
  if (!Number.isInteger(newPhotoId) || newPhotoId <= 0) {
    errorMessage.value = '请填写合法的替换影像ID'
    return
  }
  try {
    await swapReleaseSlot(releaseId, slot, newPhotoId)
    noticeMessage.value = `插槽 ${slot} 已换上图 #${newPhotoId}，历史许可未被覆盖`
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '换图失败'
  }
}

async function onConfirm(releaseId: number): Promise<void> {
  errorMessage.value = ''
  try {
    const result = await confirmBoardRelease(releaseId)
    noticeMessage.value = `发布记录 #${result.发布结果.id} 已完成下发，共 ${result.发布结果.确认后影像清单?.length ?? 0} 张影像`
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '确认下发失败'
  }
}

async function onTimeline(): Promise<void> {
  errorMessage.value = ''
  try {
    timeline.value = await getBoardTimeline(timelineName.value.trim())
  } catch (error) {
    timeline.value = null
    errorMessage.value = error instanceof Error ? error.message : '展板回查失败'
  }
}

async function openHistory(photoId: number): Promise<void> {
  errorMessage.value = ''
  try {
    historyData.value = await getLicenseHistory(photoId)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '批准记录读取失败'
  }
}

onMounted(reload)
</script>

<style scoped>
.section-title {
  margin: 20px 0 8px;
  font-size: 15px;
}
.result-card {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 12px;
  margin: 10px 0;
}
.release-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
}
.signoff-form {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 12px;
}
.signoff-board {
  max-width: 320px;
}
.slot-chip {
  display: inline-block;
  margin: 2px 6px 2px 0;
  font-size: 12px;
}
.swap-box {
  display: flex;
  gap: 6px;
  align-items: center;
}
.swap-box input {
  width: 90px;
}
.tag {
  padding: 1px 6px;
  border-radius: 10px;
  font-style: normal;
  font-size: 12px;
}
.tag-ok {
  background: #dcfae6;
  color: #067647;
}
.tag-warn {
  background: #fef0c7;
  color: #b54708;
}
.tag-danger {
  background: #fee4e2;
  color: #b42318;
}
.pass-text {
  color: #067647;
  font-style: normal;
}
.fail-text {
  color: #b42318;
  font-style: normal;
}
.notice-text {
  color: #067647;
  font-size: 13px;
}
.snapshot-box {
  border-top: 1px dashed var(--border);
  padding-top: 8px;
  margin-top: 8px;
}
h5 {
  margin: 10px 0 6px;
}
</style>
