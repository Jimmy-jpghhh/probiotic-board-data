# 共享增量池 inbox/

本目录是「益生菌情报看板」在豆包（Doubao）与 WorkBuddy 之间的**唯一共享增量数据源**。

## 规则（所有写入方必须遵守）

1. **只新增、不修改、不删除**：每次写入都新建一个独立 `.json` 文件，绝不修改或覆盖别人的文件。
2. **文件名**：`YYYY-MM-DD_HHMMSS-<来源>-<5~6位随机字母数字>.json`，例如 `2026-12-30_113000-wb-a8f3k2.json`。
3. **文件内容**：UTF-8 JSON 对象，格式如下：

```json
{
  "note": "本次情报简述",
  "source_tool": "WorkBuddy",
  "created_at": "2026-12-30T11:30:00+08:00",
  "entries": [
    {
      "id": "可选稳定英文短横线ID，不传会自动生成",
      "title": "一句话标题（≤32字）",
      "summary": "核心结论 60-120 字",
      "category": "市场大盘 / 功效细分 / 品牌竞品 / 产品形态 / 菌株技术 / 法规标准 / 渠道营销（七选一）",
      "brand": "品牌或机构",
      "date": "2026-12-30（只写确定精度：YYYY-MM-DD / YYYY-MM / YYYY）",
      "evidence": "官方文件 / 第三方调研 / 共识/综述 / 行业报告口径 / 行业媒体整理 / 企业/品牌口径 / 待核实（七选一）",
      "highlights": [{"k": "指标", "v": "数值"}],
      "tags": ["关键词1", "关键词2"],
      "source_url": "https://真实原文链接（必填，无真实链接宁可不写）",
      "source_name": "出处名称",
      "dr_note": "可选：对每日博士或内容营销的启发",
      "image": "可选：image_pool.json 里的长期托管 URL"
    }
  ]
}
```

可选字段：批次也可带 `trends: [{"id":"t1","entry_ids":["..."]}]` 或 `tracks: [{"id":"gut","entry_ids":["..."]}]` 来把新条目挂进已有趋势/赛道气泡图。

## 网页如何读取

- 看板网页通过 `https://api.github.com/repos/Jimmy-jpghhh/probiotic-board-data/contents/inbox` 读取目录，再逐个读取 `.json` 文件的 base64 `content` 字段（**不走 raw.githubusercontent.com**，因为国内部分网络访问 raw 域名会 SSL 断开）。
- 浏览器按文件 `sha` 缓存在 localStorage，已下载过的批次不会重复下载；与网页内嵌底稿按 `id`、规范化标题、同源链接合并去重。
- 更新频率：浏览器正常每 2 分钟查一次 `inbox/` 目录（未认证 API 限额 60 次/小时，40 次以内很安全）；用户点「立即同步」会立即拉取。

## 根目录文件说明

- `probiotic_inbox_push.py`：零依赖 Python 脚本（可本地去重后推送批次文件）。
- `dedupe_index.json`：底稿 63 条情报的 id / 规范化标题 / 来源链接索引，供脚本去重。底稿扩容后由维护方同步刷新。
- `image_pool.json`：25 张平台长期托管产品图 URL（配中文 label），可直接用于 `image` 字段。
- `WorkBuddy_使用说明.md`：WorkBuddy 接入指南。
