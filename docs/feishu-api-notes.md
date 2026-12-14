# 飞书表格 API 笔记

记录本项目踩过的坑，避免以后重新试错。

## 1. 认证

用 **user 身份**读表格，bot 通常没有文档权限：

```bash
lark-cli auth status
lark-cli auth login --domain sheets
```

- 旧 token 的 refresh token 过期后，`auth status` 会显示 `user` 不可用。
- 本次授权 scope 包含 `sheets:spreadsheet:read`、`sheets:spreadsheet.meta:read` 等。

## 2. 读取

### 元数据

```bash
lark-cli sheets +info --url "https://xxx.feishu.cn/sheets/TOKEN" --as user
```

返回里有 `data.sheets.sheets[]`（每张 sheet 的 `sheet_id`、`title`、`grid_properties.row_count/column_count`）和 `data.spreadsheet.spreadsheet.title`。

### 值和公式

```bash
lark-cli sheets +read \
  --spreadsheet-token TOKEN \
  --sheet-id SHEET_ID \
  --range "A1:T200" \
  --value-render-option Formula \
  --as user
```

- `Formula`：公式单元格返回公式文本（如 `=C2*D2`），非公式返回计算值。
- `UnformattedValue`：返回计算值（如 `130`）。
- 本项目同时读两遍，按单元格合并成 `{"v": value, "f": formula}`。
- 跨表引用、数组公式的计算结果在部分 API 版本里不被返回；血缘分析只依赖公式文本，所以不受影响。
- `--range` 用 `A1:B2` 或 `SHEET_ID!A1:B2`；带 `--sheet-id` 时用前者即可。

## 3. 写公式（重点）

**普通字符串 `"=C2*D2"` 会被当成文本写入，不会变成公式。**

必须用类型对象：

```json
[
  [{"type": "formula", "text": "=C2*D2"}]
]
```

示例：

```bash
lark-cli sheets +write \
  --spreadsheet-token TOKEN \
  --sheet-id SHEET_ID \
  --range "E2:E2" \
  --as user \
  --values '[[{"type":"formula","text":"=C2*D2"}]]'
```

- 读回验证：`Formula` 返回 `=C2*D2`，`UnformattedValue` 返回 `130`。
- 其他类型：`string`、`number`、`url`、`mention`、`multipleValue` 等。
- 这是本项目写测试数据时必须遵守的规则。

## 4. 跨表与跨文件引用

### 跨 sheet（同一文件）

公式里用 `'sheet标题'!列`：

```text
=SUMIF('订单'!B:B, A2, '订单'!F:F)
```

- sheet 名含空格/特殊字符时用单引号。
- `+read` 的 `Formula` 模式能拿到公式文本。

### 跨文件 `IMPORTRANGE`

```text
=IMPORTRANGE("https://xxx.feishu.cn/sheets/OTHER_TOKEN", "'Sheet1'!A1:C3")
```

- 需要源表有下载/复制权限。
- 官方限制：引用链最多 5 层、单表最多 100 条引用；不能在一个 IMPORTRANGE 里嵌套另一个。
- 本项目 MVP **只画外部边，不递归读取源文件**。
- 外部引用节点用紫色表示。

## 5. 动态引用

以下函数无法静态解析，血缘分析只能标注“无法追踪”：

- `INDIRECT("订单!C2")`
- `OFFSET(...)`
- 其他运行时拼地址的写法

在配方流水线里会单独放在“未解析依赖”行，带 `⚠`。

## 6. 其他限制

- 读取上限：默认 5000 行 × 200 列（`python -m feishu_lineage.fetch --max-rows/--max-cols`）。
- 表头识别：默认取第一行“有多个文本单元格”的行；多行表头/合并单元格可能识别错，可用 `--header-row` 覆盖。
- 主键：MVP 不做主键判定。
- 写回：只允许写入新列/空列；需经 UI 预览、用户确认后只写目标范围，并支持回读校验与撤销。
- 速率：脚本每次调用之间默认 sleep 0.3s；大表建议分批读。

## 7. 参考

- [读取单个范围](https://open.feishu.cn/document/server-docs/docs/sheets-v3/data-operation/reading-a-single-range)
- [读取多个范围](https://open.feishu.cn/document/server-docs/docs/sheets-v3/data-operation/reading-multiple-ranges.md)
- [公式字符串展示方式变更](http://open.feishu.cn/document/platform-notices/breaking-change/display-method-of-cell-reference-formula-string)
- [IMPORTRANGE 函数](https://www.feishu.cn/hc/zh-CN/articles/031622260249-%E4%BD%BF%E7%94%A8%E8%A1%A8%E6%A0%BC-importrange-%E5%87%BD%E6%95%B0)
- [在表格中跨表引用数据](https://www.feishu.cn/hc/zh-CN/articles/796499086024-%E5%9C%A8%E8%A1%A8%E6%A0%BC%E4%B8%AD%E8%B7%A8%E8%A1%A8%E5%BC%95%E7%94%A8%E6%95%B0%E6%8D%AE)
