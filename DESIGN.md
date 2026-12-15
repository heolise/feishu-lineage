# DESIGN.md — 飞书数据血缘插件（Web UI）

本文件是前端视觉的唯一事实来源（source of truth）。
写任何 CSS / 组件前先读本文件；不要引入本文件之外的字体、字号、颜色、间距、圆角、阴影。
（格式参考 google-labs-code/design.md：给 coding agent 的持久化设计规范。）

---

## 1. 产品与风格定位

- **产品类型**：数据工具 / 表格血缘分析面板（桌面 Web 优先，内部效率工具）。
- **用户**：需要看懂字段来源、公式依赖、写入影响的数据/业务同学。
- **气质**：冷静、精确、可读、信息优先。工具外壳退后，数据与状态在前。
- **视觉方向**：冷灰中性色（slate）+ 单一深青主色（`#0f4c5c`）；紫色只代表跨表/血缘连线；语义色只代表状态。
- **主题范围**：当前仅浅色主题。深色模式未设计，不在范围内；如要做，必须另写一套完整 token，不要反相硬套。

### 设计原则

1. **一套中性色**：页面不再混用暖纸色和冷灰（旧代码里两套并存，是“不统一”的最大来源）。
2. **一个主色**：每屏只有一个高强调操作；主色只给主按钮、选中态、链接、focus。
3. **数据优先**：装饰、渐变、阴影不抢数据；分组先用间距，其次用分隔线，最后才用卡片。
4. **token 化**：禁止在组件里写裸值（hex、字号、圆角、阴影）。新需求先找现有 token，找不到再加，并在本文件登记。
5. **可读性下限**：中文正文 ≥ 14px，辅助文字 ≥ 12px，11px 只用于英文/数字 mono 元信息与徽标。

---

## 2. 颜色 token

实现位置：`web/src/styles.css` 的 `:root`。

### 2.1 中性色（slate）

| Token | 值 | 用途 |
|---|---|---|
| `--color-bg` | `#ffffff` | 页面背景 |
| `--color-card` | `#ffffff` | 卡片 / 面板背景 |
| `--color-surface` | `#f8fafc` | 次级面板、表格斑马、提示条背景 |
| `--color-surface-2` | `#f1f5f9` | hover 背景、表头、代码块底色 |
| `--color-ink` | `#0f172a` | 主文字、标题、正文 |
| `--color-ink-2` | `#334155` | 次级正文、label、表头文字 |
| `--color-muted` | `#64748b` | 辅助说明、meta、占位图标（白底 4.76:1） |
| `--color-placeholder` | `#6b7789` | 输入框 placeholder（白底 4.54:1） |
| `--color-line-soft` | `#f1f5f9` | 表格行线、最弱分隔 |
| `--color-line` | `#e2e8f0` | 卡片/面板边框、分隔线 |
| `--color-line-strong` | `#cbd5e1` | 输入框边框、按钮描边、强分隔 |
| `--color-on-dark` | `#e2e8f0` | 深色代码块内文字 |
| `--color-dark-border` | `#1e293b` | 深色代码块边框 |

### 2.2 主色与强调色

| Token | 值 | 用途 |
|---|---|---|
| `--color-accent` | `#0f4c5c` | 主按钮、选中边框、链接、focus（白底 9.51:1） |
| `--color-accent-hover` | `#0b3b48` | 主按钮 hover、链接 hover |
| `--color-accent-soft` | `#e7f0f0` | 选中背景、ghost hover 背景、拖放高亮 |
| `--color-accent-disabled` | `#9db2b6` | 禁用主按钮背景 |
| `--color-violet` | `#7e22ce` | 跨表/血缘连线、跨表 token 文字 |
| `--color-violet-soft` | `#faf5ff` | 跨表 chip 背景 |
| `--color-violet-border` | `#e9d5ff` | 跨表 chip 边框 |

### 2.3 语义色（只用于状态；必须同时带文字或图标，不得只靠颜色）

| Token | 值 | 用途 |
|---|---|---|
| `--color-success` | `#047857` | 成功文字、成功图标（白底 5.48:1） |
| `--color-success-soft` | `#ecfdf5` | 成功徽标背景 |
| `--color-success-border` | `#b8ded1` | 成功提示条边框 |
| `--color-warning` | `#b45309` | 警告文字、警告图标（白底 5.02:1） |
| `--color-warning-ink` | `#92400e` | 警告软底上的文字（6.68:1） |
| `--color-warning-soft` | `#fff7ed` | 警告徽标/提示条背景 |
| `--color-warning-border` | `#f2d08d` | 警告提示条边框 |
| `--color-danger` | `#b91c1c` | 错误图标、错误边框、危险操作（白底 6.47:1） |
| `--color-danger-ink` | `#991b1b` | 错误软底上的文字（7.6:1） |
| `--color-danger-soft` | `#fef2f2` | 错误提示条/徽标背景 |
| `--color-danger-border` | `#fecaca` | 错误提示条/锁定目标边框 |
| `--color-info` | `#1d4ed8` | 信息类标签（公式类型） |
| `--color-info-soft` | `#eff6ff` | 信息类标签背景 |

### 2.4 数据分类色（只能表达列/表身份，禁止用作状态色）

| Token | 值 | 用途 |
|---|---|---|
| `--color-data-source` | `#15803d` | 列角色：源数据 |
| `--color-data-formula` | `#1d4ed8` | 列角色：公式 |
| `--color-data-mixed` | `#b45309` | 列角色：混合 |
| `--color-data-empty` | `#94a3b8` | 列角色：空列 |

数据分类色由 `web/src/theme.ts` 统一导出，CSS 中不得再写死这些 hex：

```ts
ROLE_COLOR = { source: '#15803d', formula: '#1d4ed8', mixed: '#b45309', empty: '#94a3b8' }
SHEET_COLORS = ['#0f766e', '#9a3412', '#4338ca', '#4d7c0f', '#be185d', '#0369a1']
```

> 注意：`mixed` 与警告色同值（`#b45309`），`source` 与旧版成功文字同值（`#15803d`）。使用时靠位置和组件形态区分：角色色只出现在列/表标识上，状态色只出现在状态徽标/提示条上。

### 2.5 对比度规则

- 正文 / 辅助文字对背景 ≥ 4.5:1（已在上表校验）。
- 大号文字（≥24px 或 ≥18.66px bold）≥ 3:1。
- 禁止：白字放 `--color-accent-disabled` 上表达信息（2.22:1，仅作为禁用态，且需配合 `disabled` 属性）。
- `--color-muted` 不要放在 `--color-surface-2` 上做小字（`#64748b` on `#f1f5f9` 仅约 4.0:1）；需要时改用 `--color-ink-2`。

---

## 3. 字体与排版

### 3.1 字体族

```css
--font-body: 'Aptos', 'Segoe UI', system-ui, 'PingFang SC', 'Microsoft YaHei', 'Noto Sans SC', sans-serif;
--font-display: 'Bahnschrift', 'DIN Alternate', 'Avenir Next Condensed', 'Arial Narrow', 'Aptos', 'Segoe UI', 'PingFang SC', 'Microsoft YaHei', sans-serif;
--font-mono: 'Cascadia Code', 'SFMono-Regular', Consolas, 'Liberation Mono', monospace;
```

规则：
- **中文一律走 `--font-body`**。`--font-display` 没有中文字形，中文标题会回退到 body；它只能用来表达拉丁字符/数字的工业感。
- `--font-display` 仅用于 ≥ 20px 的标题或数字，**禁止用于 < 20px 的标签/名称**。
- `--font-mono` 用于编号、公式、列字母、计数、坐标类元信息，不用于中文句子。
- `body` 保持 `font-variant-numeric: tabular-nums`（数据列对齐需要）。

### 3.2 字号阶梯（7 档，禁止新增）

| Token | 值 | 用途 |
|---|---|---|
| `--text-xs` | `11px` | 英文/数字 mono kicker、徽标、极小 meta（禁止中文句子） |
| `--text-sm` | `12px` | label、表头、hint、辅助 meta、徽标（允许中文） |
| `--text-base` | `14px` | **默认正文/控件字号**：正文、按钮、输入框、表格、chip、token |
| `--text-lg` | `16px` | 小节标题（h3）、强调正文 |
| `--text-xl` | `20px` | 面板标题（h2） |
| `--text-2xl` | `24px` | 空状态大标题、移动端 h1 |
| `--text-3xl` | `36px` | 页面 h1 |

规则：
- 禁止半像素字号（8.5 / 9.5 / 10.5 / 11.5 / 12.5 / 13.5）。
- 相邻元素不允许使用仅差 1px 的不同字号层级（例如 13 和 14 混用层级）——“13px 小正文 + 14px 正文”只能按角色二选一：正文用 14，辅助用 12。
- `button / input / select / textarea` 必须显式继承 `--text-base`（14px），不要依赖 body 默认 16px。

### 3.3 字重（只留 4 档）

| Token | 值 | 用途 |
|---|---|---|
| `--weight-regular` | `400` | 正文 |
| `--weight-medium` | `500` | 次级强调、导航 |
| `--weight-semibold` | `600` | label、按钮、表头、强调 |
| `--weight-bold` | `700` | 标题、关键数值 |

禁止 `650` 等非标准字重（在回退字体上会被吸附到不同字重）。

### 3.4 行高（5 档）

| Token | 值 | 用途 |
|---|---|---|
| `--leading-tight` | `1.1` | 页面 h1 大标题 |
| `--leading-snug` | `1.35` | 单行标题、控件文字 |
| `--leading-normal` | `1.5` | 默认正文 |
| `--leading-relaxed` | `1.7` | 多行说明、规则解释、长文案 |
| `--leading-loose` | `1.9` | 内联 token 编辑器（仅此一处） |

---

## 4. 间距

基准 4px 网格；紧凑控件内部允许 2px 步进（6 / 10）。

| Token | 值 | 用途 |
|---|---|---|
| `--space-0-5` | `2px` | 徽标内边距、极紧贴 |
| `--space-1` | `4px` | 图标与短文字、紧凑内边距 |
| `--space-1-5` | `6px` | chip 内 gap、控件内间距 |
| `--space-2` | `8px` | 默认小间距、列表 gap |
| `--space-2-5` | `10px` | 输入/按钮内边距、表单行 gap |
| `--space-3` | `12px` | 段落间、表单列间 |
| `--space-4` | `16px` | 小节内间距、卡片内边距 |
| `--space-5` | `20px` | 面板内边距（panel 四周） |
| `--space-6` | `24px` | 模块间、区块间距 |
| `--space-7` | `32px` | 页面上下边距、大区块 |
| `--space-8` | `48px` | 页面底部留白 |

规则：
- 布局层只用 4 的倍数（4 / 8 / 12 / 16 / 20 / 24 / 32 / 48）；组件内部才用 2 / 6 / 10。
- 禁止 5 / 7 / 9 / 11 / 13 / 14 / 18 / 19 / 22 / 34 / 52 这类游离值。
- 页面边距：桌面 `32px 24px 48px`；≤700px：`20px 12px 32px`。

---

## 5. 圆角

| Token | 值 | 用途 |
|---|---|---|
| `--radius-xs` | `4px` | 小方块、圆点、缩略图、关闭按钮 |
| `--radius-sm` | `8px` | chip、小卡片、菜单项、缩略图容器 |
| `--radius-md` | `10px` | 按钮、输入框、下拉、文本域 |
| `--radius-lg` | `12px` | 嵌套卡片、代码块、输出框 |
| `--radius-xl` | `16px` | 面板、提示条、弹窗 |
| `--radius-pill` | `999px` | 胶囊徽标、状态 pill、stage-pill |
| `--radius-circle` | `50%` | 圆形按钮、圆点 |

禁止 3 / 5 / 7 / 9 / 14 / 20 等游离圆角。

---

## 6. 阴影与聚焦环

```css
--shadow-sm: 0 1px 2px rgba(15, 23, 42, 0.04);
--shadow-md: 0 6px 18px rgba(15, 23, 42, 0.04);
--shadow-lg: 0 12px 30px rgba(15, 23, 42, 0.06);
--shadow-xl: 0 24px 60px rgba(15, 23, 42, 0.2);
--ring: 0 0 0 3px rgba(15, 76, 92, 0.14);
--ring-selected: 0 0 0 2px rgba(15, 76, 92, 0.18);
```

| Token | 用在 |
|---|---|
| `--shadow-sm` | chip、小标签 |
| `--shadow-md` | 提示条、次级卡片 |
| `--shadow-lg` | 主面板（`.panel`）、composer |
| `--shadow-xl` | 弹窗 / 抽屉（write-history） |
| `--ring` | 输入框 focus、可聚焦控件 |
| `--ring-selected` | 选中 chip / 血缘目标高亮 |

不得再造新的 `box-shadow` 值；focus 一律用 `--ring`。

---

## 7. 动效

```css
--duration-fast: 150ms;
--duration-base: 200ms;
--duration-enter: 450ms;
--ease-out: cubic-bezier(0.2, 0.8, 0.2, 1);
```

- hover / focus / 颜色过渡：`150ms ease`。
- 内容出现（rise）：`450ms var(--ease-out)`，错峰间隔 ≤ 50ms。
- 只动 `opacity` / `transform`；禁止动画 width / height / top / left。
- 必须保留 `prefers-reduced-motion: reduce` 全局关闭（现有实现正确，勿删）。

---

## 8. 层级与布局

```css
--z-base: 0;
--z-sticky: 10;      /* 表头 sticky */
--z-popover: 20;     /* 附件菜单等浮层 */
--z-modal: 50;       /* 弹窗遮罩 */
```

- 页面最大宽度 `1540px`；桌面两栏：侧栏 `306px` + 主栏，列间距 `24px`；≤1100px 单栏。
- 断点只用 `1100px` / `900px` / `700px`（旧的 760px 归并到 700px）。
- 面板内边距统一 `20px 24px`（标题区与内容区对齐同一左边界）。

---

## 9. 组件约定

### 按钮 `.btn`
- 字号 `--text-base`（14px），字重 `600`，圆角 `--radius-md`，内边距 `10px 16px`，`line-height: 1.2`。
- 主按钮 `.btn.primary`：`--color-accent` 背景，hover `--color-accent-hover`，disabled `--color-accent-disabled`。
- 次按钮 `.btn.ghost`：`1px solid --color-line-strong`，文字 `--color-accent`，hover 背景 `--color-accent-soft`。
- 小按钮 `.btn-sm`：`12px`，内边距 `6px 10px`。
- 每屏最多一个主按钮。

### 输入框 / 下拉 / 文本域
- 字号 14px，圆角 `--radius-md`，边框 `--color-line-strong`，背景 `--color-card`，内边距 `9px 12px`。
- placeholder 用 `--color-placeholder`。
- focus：边框 `--color-accent` + `--ring`。
- label：`12px`，`600`，`--color-ink-2`，与输入框间距 `6px`。

### 面板 / 卡片
- 面板：`--color-card` 背景，`1px solid --color-line`，`--radius-xl`，`--shadow-lg`。
- 嵌套卡片：`--radius-lg`，`--shadow-sm` 或无阴影。
- 页面底色与卡片同为白色，**靠边框 + 阴影区分层级**，不要再加渐变背景（`.data-source` 的渐变删除，改用 `--color-surface` 纯色）。

### 徽标 / chip / 标签
- 字号：徽标 `11px`，chip `12px`；字重 `600`。
- 状态徽标：`--color-*-soft` 背景 + `--color-*-ink` 文字 + 可选圆点/图标。
- 圆角：状态/计数用 `--radius-pill`；可点击 chip 用 `--radius-sm`。
- 列角色徽标使用 `--color-data-*`，不得与状态徽标混用同一视觉形态。

### 表格
- 字号 `12px`（紧凑预览表）或 `14px`（主数据表，二选一按页面定），数字 `tabular-nums`。
- 表头：背景 `--color-surface-2`，文字 `--color-ink-2`，`600`，sticky 层级 `--z-sticky`。
- 行线 `--color-line-soft`，单元格内边距 `8px 10px`。

### 图标
- 只用一套线性 SVG 图标（Lucide / Heroicons），尺寸 `16px` / `20px`，描边 1.5–2px。
- 禁止 emoji 当图标。方向箭头 `→` 等文本符号可用。
- 纯图标按钮必须有 `aria-label` 和可见 focus 态。

### 深色块（公式框 `.formula-box`）
- 背景 `--color-ink`，边框 `--color-dark-border`，文字 `--color-on-dark`，圆角 `--radius-lg`，阴影 `--shadow-md`。

---

## 10. 禁止事项（Anti-patterns）

- ❌ 在组件里写裸 hex / rgba；只允许引用 token（数据分类色除外，由 `theme.ts` 提供）。
- ❌ 新增 `:root` 之外的 CSS 变量体系；不要在组件里造 `--local-*` 颜色。
- ❌ 暖色与冷色中性混用（如 `#f1ece1` 与 `#f1f5f9` 同屏）。
- ❌ 半像素字号、< 11px 文字、非标准字重（650）、游离圆角/间距/阴影。
- ❌ 无来由的渐变、发光、装饰线、装饰卡片。
- ❌ 一屏多个同权重主按钮；危险操作与主操作同色相邻。
- ❌ 用颜色单独表达状态（必须配文字或图标）。
- ❌ 用 `--font-display` 排中文小字。
- ❌ 删除 `prefers-reduced-motion` 处理。

---

## 11. 现状 → token 迁移映射

一次性机械替换用。旧值只应存在于迁移 commit 之前。

### 11.1 CSS 旧变量 → 新 token（过渡别名）

先在新 `:root` 末尾加别名，保证未改到的旧规则仍工作：

```css
--paper: var(--color-bg);
--card: var(--color-card);
--ink: var(--color-ink);
--muted: var(--color-muted);
--line: var(--color-line);
--line-strong: var(--color-line-strong);
--accent: var(--color-accent);
--accent-soft: var(--color-accent-soft);
--violet: var(--color-violet);
--danger: var(--color-danger-ink);
--shadow: var(--shadow-lg);
```

### 11.2 字号

| 旧值 | 新 token |
|---|---|
| 8 / 8.5 / 9 / 9.5 / 10 / 10.5 | `--text-xs` (11px) |
| 11 / 11.5 | `--text-sm` (12px) |
| 12 | `--text-sm` (12px)（次要信息/label）；正文语境用 `--text-base` |
| 12.5 / 13 / 13.5 | `--text-base` (14px) |
| 14 / 15 | `--text-lg` (16px) |
| 18 / 19 / 20 | `--text-xl` (20px) |
| 24 / 27 | `--text-2xl` (24px) |
| 36 | `--text-3xl` (36px) |

附加：`font-weight: 650` → `600`。

### 11.3 颜色

| 旧 hex | 新 token |
|---|---|
| `#ffffff` / `#fff` | `--color-card`（页面底色用 `--color-bg`） |
| `#f8fafc` / `#fbfcfd` / `#f7f9fb` | `--color-surface` |
| `#f1f5f9` / `#eef2f7` / `#f2ecdf` | `--color-surface-2` |
| `#f1ece1` | `--color-line-soft` |
| `#e7eaee` | `--color-line` |
| `#d9dee5` / `#c9bfae` | `--color-line-strong` |
| `#1c1917` | `--color-ink` |
| `#44403c` / `#57534e` / `#334155` / `#475569` | `--color-ink-2` |
| `#6b7280` / `#64748b` | `--color-muted` |
| `#9aa3af` | `--color-placeholder` |
| `#94a3b8` / `#a89c88` | `--color-muted`（装饰线用 `--color-line-strong`） |
| `#f6f0e4` / `#faf7f0` | `--color-on-dark`（亮底上的深色字用 `--color-card`） |
| `#2b2521` | `--color-dark-border` |
| `#0f4c5c` | `--color-accent` |
| `#0b3b48` | `--color-accent-hover` |
| `#e7f0f0` / `#f3f8f8` / `#f3f8fc` | `--color-accent-soft` |
| `#9db2b6` | `--color-accent-disabled` |
| `#7e22ce` | `--color-violet` |
| `#faf5ff` / `#f3e8ff` | `--color-violet-soft` |
| `#e9d5ff` | `--color-violet-border` |
| `#047857` / `#15803d`（CSS 中）/ `#0f766e`（新鲜度点） | `--color-success` |
| `#ecfdf5` / `#f0fbf7` | `--color-success-soft` |
| `#b8ded1` | `--color-success-border` |
| `#b45309` / `#d97706`（CSS 中） | `--color-warning` |
| `#92400e` | `--color-warning-ink` |
| `#fff7ed` / `#fffbeb` / `#fff3e0` / `#fef3c7` / `#fffaf3` | `--color-warning-soft` |
| `#f2d08d` | `--color-warning-border` |
| `#b91c1c` | `--color-danger` |
| `#9b1c1c` / `#8a1c1c` | `--color-danger-ink` |
| `#fef2f2` / `#fff5f5` / `#fff7f7` | `--color-danger-soft` |
| `#fecaca` / `#efb9b9` / `#e7b8b8` | `--color-danger-border` |
| `#1d4ed8` / `#4338ca`（CSS 中） | `--color-info` |
| `#e3f2fd` / `#eef2ff` | `--color-info-soft` |

`web/src/theme.ts` 的 `ROLE_COLOR` / `SHEET_COLORS` 保留为数据分类色，只改 `empty: '#a8a29e'` → `'#94a3b8'`；`RecipeLineage.tsx:48` 的 `#94a3b8` 改为引用 `ROLE_COLOR.empty` 或 `--color-muted`。

### 11.4 圆角

| 旧值 | 新 token |
|---|---|
| 0–5px | `--radius-xs` (4px) |
| 6 / 7 / 8 / 9 | `--radius-sm` (8px) |
| 10 | `--radius-md` (10px) |
| 12 | `--radius-lg` (12px) |
| 14 / 16 / 20 | `--radius-xl` (16px) |
| 999px | `--radius-pill` |
| 50% | `--radius-circle` |

### 11.5 间距 / 阴影

- gap / padding 旧值归并：`5→4或6`、`7→8`、`9→8或10`、`11→12`、`13→12`、`14→16`、`18→16或20`、`19→20`、`22→24`、`34→32`、`52→48`。
- 12 套 `box-shadow` → 按用途选 `--shadow-sm/md/lg/xl`、`--ring`、`--ring-selected`（见 §6）。

---

## 12. 给 Agent 的执行规则

1. 改 UI 前先读本文件；不要重新设计一套风格。
2. 只使用本文件定义的 token；需要新值时，先在 `web/src/styles.css` 的 `:root` 增加 token 并同步更新本文件，再使用。
3. 改一个页面后，检查：是否引入裸色值、是否出现 token 外字号/圆角/间距、是否仍有两套中性色混用。
4. 保留用户指定的品牌色 `#0f4c5c` 与现有信息架构；不擅自换字体族或组件库。
5. 无法验证的交互状态（hover/focus/键盘）不要声称已验证。
