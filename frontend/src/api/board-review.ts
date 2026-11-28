import { request } from './client'

/** 展板素材签收与宣教发布链路的前端数据层，对应后端 /api/board-review。 */

export type BoardPhoto = {
  id: number
  拍摄对象: string
  影像类型: string
  授权来源: string
  公开许可: string
  拍摄授权书: string
  外借授权协议: string
  禁用截止日期: string
  禁用期中: boolean
  许可历史条数: number
}

export type SignoffLine = {
  signoff_id: number
  插槽: string
  影像id: number
  拍摄对象: string
  授权来源: string
  许可快照: string
  凭证: string
  核对结论: string
  不通过原因: string
  核对时间: string
  发布范围: string
  已消费: boolean
  消费发布id: number | null
}

export type SignoffBatch = {
  id: number
  展板名称: string
  发起人: string
  发布范围: string
  创建时间: string
  状态: string
  送审图组: { 插槽: string; 影像id: number }[]
  回执: SignoffLine[]
  合并请求数: number
}

export type AllowedImage = {
  插槽: string
  影像id: number
  拍摄对象: string
  授权来源: string
  公开许可: string
  signoff_id: number
  核对时间: string
}

export type ReplacementSlot = {
  插槽: string
  原影像id: number
  拍摄对象: string
  不通过原因: string
  当前许可: string
  signoff_id: number
  状态: string
  替换影像id: number | null
}

export type ReleaseRecord = {
  id: number
  展板名称: string
  资料名称: string
  发布范围: string
  模式: string
  制作员: string
  签收批次id: number
  创建时间: string
  允许使用: AllowedImage[]
  应替换插槽: ReplacementSlot[]
  换图记录: { 插槽: string; 原影像id: number; 新影像id: number; 拍摄对象: string; 操作人: string; 时间: string }[]
  发布快照: {
    签收批次id: number
    允许使用: AllowedImage[]
    应替换插槽: ReplacementSlot[]
    快照时间: string
  }
  状态: string
  确认时间?: string
  确认后影像清单?: AllowedImage[]
}

export type LicenseHistoryEntry = {
  许可: string
  授权来源: string
  变更类型: string
  凭证: string
  时间: string
  原许可?: string
}

export type SignoffResult = {
  ok: boolean
  新建批次: boolean
  batch_id: number
  展板名称: string
  本次核对: SignoffLine[]
  合并插槽: string[]
  批次状态: string
  回执: SignoffLine[]
}

async function send<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await request(path, init)
  const body = await response.json().catch(() => ({}))
  if (!response.ok) {
    const detail = (body as { detail?: string }).detail ?? '操作未成功'
    throw new Error(detail)
  }
  return body as T
}

export async function listBoardPhotos(): Promise<BoardPhoto[]> {
  const body = await send<{ items: BoardPhoto[] }>('/api/board-review/photos')
  return body.items
}

export async function getLicenseHistory(photoId: number): Promise<{
  photo_id: number
  拍摄对象: string
  当前公开许可: string
  许可历史: LicenseHistoryEntry[]
}> {
  return send(`/api/board-review/photos/${photoId}/license-history`)
}

export async function revokePhotoPermission(photoId: number, reason: string): Promise<unknown> {
  return send(`/api/board-review/photos/${photoId}/revoke`, {
    method: 'POST',
    body: JSON.stringify({ reason }),
  })
}

export async function setPhotoDisabledPeriod(
  photoId: number,
  until: string,
  reason: string,
): Promise<unknown> {
  return send(`/api/board-review/photos/${photoId}/disabled-period`, {
    method: 'POST',
    body: JSON.stringify({ until, reason }),
  })
}

export async function createSignoff(
  boardName: string,
  items: { photo_id: number; slot: string }[],
): Promise<SignoffResult> {
  return send('/api/board-review/signoffs', {
    method: 'POST',
    body: JSON.stringify({ board_name: boardName, items }),
  })
}

export async function listSignoffs(): Promise<SignoffBatch[]> {
  const body = await send<{ items: SignoffBatch[] }>('/api/board-review/signoffs')
  return body.items
}

export async function releaseBoard(
  batchId: number,
  mode: 'partial' | 'hold',
  materialName: string,
): Promise<{ ok: boolean; 发布结果: ReleaseRecord }> {
  return send(`/api/board-review/signoffs/${batchId}/release`, {
    method: 'POST',
    body: JSON.stringify({ mode, material_name: materialName }),
  })
}

export async function listReleases(): Promise<ReleaseRecord[]> {
  const body = await send<{ items: ReleaseRecord[] }>('/api/board-review/releases')
  return body.items
}

export async function swapReleaseSlot(
  releaseId: number,
  slot: string,
  newPhotoId: number,
): Promise<{ ok: boolean; 发布结果: ReleaseRecord }> {
  return send(`/api/board-review/releases/${releaseId}/swap-slot`, {
    method: 'POST',
    body: JSON.stringify({ slot, new_photo_id: newPhotoId }),
  })
}

export async function confirmBoardRelease(
  releaseId: number,
): Promise<{ ok: boolean; 发布结果: ReleaseRecord }> {
  return send(`/api/board-review/releases/${releaseId}/confirm`, { method: 'POST' })
}

export type BoardTimeline = {
  展板名称: string
  签收批次: SignoffBatch[]
  发布记录: ReleaseRecord[]
}

export async function getBoardTimeline(boardName: string): Promise<BoardTimeline> {
  return send(`/api/board-review/boards/${encodeURIComponent(boardName)}/timeline`)
}
