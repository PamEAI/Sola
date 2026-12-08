# SOLA 设计系统 (DESIGN.md)

## 1. 色彩系统

### 1.1 背景层级 (Neutrals)

背景使用四层递进系统，从画布到悬停高亮：

| Token | 值 | 用途 |
|---|---|---|
| `--bg-0` | `#f0f4f8` | 主画布（视口背景，带 20px 点阵网格） |
| `--bg-1` | `#ffffff` | 侧边栏、消息卡片、浮动面板、输入框 |
| `--bg-2` | `#f8fafc` | 文件附件卡片、芯片、树节点悬停 |
| `--bg-3` | `#f1f5f9` | 深度思考面板、代码块、用户消息底色 |
| `--bg-hover` | `#e0f7f4` | 全局悬停状态背景（青绿色 5% 透明度） |

### 1.2 边框层级

| Token | 值 | 用途 |
|---|---|---|
| `--border-0` | `#e5e7eb` | 默认分割线、面板边框、卡片边框 |
| `--border-1` | `#d1d5db` | 输入框边框、次要边框 |
| `--border-2` | `#9ca3af` | 浮动面板强调边框 |
| `--border-focus` | `#00bfa5` | 焦点边框（青绿色） |

### 1.3 品牌强调色 (Accent — 青绿色)

| Token | 值 | 用途 |
|---|---|---|
| `--teal` | `#00bfa5` | 主强调色：选中、激活、焦点、按钮、链接 |
| `--teal-dim` | `#00838f` | 悬停状态的暗化青绿、渐变终点 |
| `--teal-glow` | `rgba(0,191,165,0.12)` | 辉光效果 |
| `--teal-soft` | `rgba(0,191,165,0.06)` | 软背景（选中行、激活面板、历史选中项） |

### 1.4 语义色 (Semantic)

| Token | 值 | 用途 |
|---|---|---|
| `--green` | `#22c55e` | 成功、在线、XLS 文件标签 |
| `--green-dim` | `#16a34a` | 绿色按钮渐变终点 |
| `--red` | `#ef4444` | 错误、删除、PDF 文件标签 |
| `--orange` | `#f97316` | 警告、灯光面板激活 |
| `--purple` | `#8b5cf6` | AI 标签页标识、关键字高亮 |
| `--blue` | `#3b82f6` | DOC 文件标签、Z 轴 Gizmo、函数名高亮 |
| `--yellow` | `#eab308` | 辅助语义色、提示徽章 |
| `--pink` | `#ec4899` | 辅助语义色 |

### 1.5 文字层级

| Token | 值 | 用途 |
|---|---|---|
| `--t1` | `#111827` | 正文主色（最高对比度，标题、正文） |
| `--t2` | `#374151` | 次要文字、树节点名称、按钮文字 |
| `--t3` | `#6b7280` | 辅助文字、标签、占位符、时间戳 |
| `--t4` | `#9ca3af` | 低对比度文字、键盘快捷提示、文件大小 |
| `--t5` | `#d1d5db` | 最低对比度（禁用态、代码行号） |

### 1.6 Diff 色

| Token | 值 | 用途 |
|---|---|---|
| `--diff-add` | `rgba(34,197,94,0.10)` | 新增行背景 |
| `--diff-add-line` | `rgba(34,197,94,0.20)` | 新增行强调背景 |
| `--diff-del` | `rgba(239,68,68,0.10)` | 删除行背景 |
| `--diff-del-line` | `rgba(239,68,68,0.20)` | 删除行强调背景 |

### 1.7 渐变预设

| 渐变 | 用途 |
|---|---|
| `linear-gradient(135deg, var(--teal), #00838f)` | 主 CTA 按钮（发送）、Logo 图标、AI 头像 |
| `linear-gradient(135deg, #6366f1, #8b5cf6)` | 用户头像、管理员头像 |
| `linear-gradient(135deg, var(--green-dim), #15803d)` | 确认/应用按钮 |
| `linear-gradient(135deg, var(--teal-soft), rgba(59,130,246,0.03))` | AI 精修上下文徽章 |

---

## 2. 排版系统

### 2.1 字体栈

| Token | 值 | 用途 |
|---|---|---|
| `--f-display` | `'Noto Sans SC', 'PingFang SC', 'Microsoft YaHei', sans-serif` | 标题：Logo、面板标题 |
| `--f-body` | `'Noto Sans SC', 'PingFang SC', 'Microsoft YaHei', sans-serif` | 正文：全局 UI 文字 |
| `--f-mono` | `'DM Mono', 'SF Mono', 'Consolas', monospace` | 等宽：代码、数值、状态栏、时间戳 |

**Google Fonts 加载**:
```html
<link href="https://fonts.googleapis.com/css2?family=DM+Mono:wght@300;400;500&family=Noto+Sans+SC:wght@300;400;500;700&display=swap" rel="stylesheet">
```

### 2.2 字阶

| 层级 | 字号 | 字重 | 用途 |
|---|---|---|---|
| Display (Logo) | 14px | 600 | 应用 Logo 文字、顶部栏标题 |
| Panel 标题 | 13px | 600 | 面板标题、侧边栏分区标题 |
| 正文 | 13px | 400 | 全局基础字号、消息正文 |
| 次级 | 12px | 400-500 | 菜单项、树节点、文件标签 |
| UI 标签 | 11.5px | 400-500 | 按钮、属性标签、徽章 |
| 小号 | 11px | 400 | 属性值、消息正文 (mono)、文件大小 |
| 微号 | 10.5px | 400 | 副标题、芯片、时间戳 |
| Caption | 10px | 400-500 | Section 标题 (uppercase)、状态栏 (mono) |
| Micro | 9.5px | 400-500 | 消息标签 (uppercase)、Diff 行号 |
| Nano | 7.5-9px | 400-500 | 键盘快捷键、Tab 子标签、文件类型缩写 |

### 2.3 字距 (letter-spacing)

| 上下文 | 值 |
|---|---|
| Display (Logo, 14px) | `-0.01em` |
| ALL CAPS (section 标签) | `0.04em ~ 0.05em` |
| 状态栏计数器 | `0.12em ~ 0.15em` |
| 导航提示 | `0.15em` |
| Diff 统计行号 | `0.03em` |

---

## 3. 间距与圆角

### 3.1 圆角

| Token | 值 | 用途 |
|---|---|---|
| `--r-sm` | `5px` | 按钮、输入框、树节点、文件类型标签 |
| `--r-md` | `8px` | 卡片、面板、消息气泡、下拉菜单、文件卡片 |
| `--r-lg` | `12px` | 浮动面板、大模态框 |
| `--r-xl` | `16px` | 用户头像、AI 头像 |
| `--r-full` | `9999px` | 状态徽章、圆形按钮、全圆芯片 |

### 3.2 阴影与辉光

| Token | 值 | 用途 |
|---|---|---|
| `--shadow-sm` | `0 1px 2px rgba(0,0,0,0.05)` | 轻微抬升：按钮、输入框 |
| `--shadow` | `0 1px 3px rgba(0,0,0,0.08), 0 1px 2px rgba(0,0,0,0.04)` | 卡片、消息气泡、文件附件 |
| `--shadow-md` | `0 4px 6px rgba(0,0,0,0.07), 0 2px 4px rgba(0,0,0,0.05)` | 下拉菜单、浮动面板 |
| `--shadow-lg` | `0 10px 15px rgba(0,0,0,0.08), 0 4px 6px rgba(0,0,0,0.04)` | 模态框、Toast |
| `--glow` | `0 0 12px rgba(0,191,165,0.15)` | 选中对象辉光、发送按钮悬停 |

### 3.3 间距常量

| 间距 | 使用场景 |
|---|---|
| `2px` | 工具栏按钮间距、视图切换组内边距 |
| `3-4px` | 树节点缩进、小间距、文件卡片内部间距 |
| `5-6px` | 面板内边距、元素间隔、操作按钮间距、输入框内边距 |
| `8px` | 属性行间距、搜索框内边距、消息气泡内边距 |
| `10px` | 面板主体内边距、视口信息、卡片 padding |
| `12px` | 顶部/底部栏内边距、侧边栏 header padding |
| `14px` | 面板 header/body 内边距、大卡片 padding |
| `16px` | 主内容区横向 padding、模态框内边距 |

---

## 4. 组件规范

### 4.1 按钮 (Buttons)

**工具栏按钮** (`.tool-btn`):
- 尺寸: 30×28px, 圆角 r-sm
- 默认: 透明背景, t3 色
- 悬停: bg-hover, t2 色
- 激活: teal-soft 背景, teal 色, teal 15% 透明边框
- 键盘快捷键提示: 绝对定位右下角, 8px, t4 色, mono 字体

**顶部栏按钮** (`.tb-btn`):
- 内边距: 5px 11px, 圆角 r-sm
- 默认: 透明背景, border-0 边框, t2 色
- 悬停: bg-hover, t1 色, teal-dim 边框
- 版本按钮 (`.tb-btn.run`): teal→#00838f 渐变, 白色字, font-weight 500
- CTA 悬停: brightness(1.08) + teal glow

**AI 操作按钮** (`.aact`):
- 内边距: 5px 10px, 圆角 r-sm
- 默认: bg-3, border-0, t2 色
- 悬停: bg-hover, t1 色, teal-dim 边框
- 确认变体 (`.aact.ok`): green-dim→#15803d 渐变, 白色字, 辉光悬停

**发送按钮** (`.send-btn`):
- 尺寸: 32×32px, 圆角 r-md
- 背景: teal, 白色图标
- 悬停: #00838f, shadow glow
- 禁用: opacity 0.5, cursor: not-allowed

**浮动面板按钮** (`.fbtn`):
- flex:1 等分, 圆角 r-sm
- 默认: bg-1, border-0, t2 色
- AI 变体 (`.fbtn.ai`): teal-soft 背景, teal 边框, teal 色

### 4.2 输入框 (Inputs)

**搜索输入** (`.lp-search input`):
- 背景 bg-1, border-0, 圆角 r-sm, t1 色
- 左侧搜索图标绝对定位 28px 左内边距
- 焦点: 边框变为 teal
- 占位符: t4 色

**属性输入** (`.pi`):
- 背景 bg-1, border-0, 圆角 r-sm, t1 色
- mono 字体, 文字居中(text-align:center)
- 焦点: 边框变为 teal
- 禁用态: opacity 0.5-0.6

**AI 输入区** (`.ai-inp-w`):
- 背景 bg-1, border-0, 圆角 r-md, shadow-sm
- 聚焦: border-color teal + 2px teal 辉光 box-shadow
- textarea: 透明背景, t1 色, 18-72px 自适应高度
- 附件图标: 左侧回形针, t3 色, 悬停 t2

### 4.3 开关 (Toggle `.tog`)

- 尺寸: 36×20px
- 轨道: bg-3, border-0, 圆角 10px
- 滑块: 14×14px 圆形, t3 色, 左 2px 定位
- 激活: 轨道变 teal-soft + teal 25% 边框, 滑块变 teal + 右移 16px
- 过渡: all .2s, transform .2s

### 4.4 滑块 (Slider)

- 轨道: 4px 高, bg-3, 圆角 2px
- 滑块按钮: 12×12px 圆形, teal 色, 2px bg-1 边框
- 数值显示: mono 字体, 11px, t2 色, 最小宽 30px 右对齐

### 4.5 颜色选择器 (`.pc`)

- 色块: 22×22px, 4px 圆角, border-0, hover scale(1.1)
- 十六进制值: mono 11px, t2 色

### 4.6 下拉菜单 (Dropdown `.dd`)

- 定位: 绝对定位, top:100%, left:0
- 背景: bg-1, border-0, r-md, shadow-md
- 最小宽: 170px, z-index: 300
- 内边距: 4px 0
- 菜单项: 6px 14px, 12px, t2 色
- 悬停: bg-hover, t1 色
- 分隔线: 1px border-0, 3px 上下边距
- 快捷键提示: 右侧对齐, 10px, t4 色

### 4.7 树节点 (`.tn`)

- 内边距: 5px 10px 5px 0
- 默认: t2 色名, t4 色箭头
- 悬停: bg-hover
- 选中: teal-soft, 名称变 teal
- 箭头展开: rotate(90deg), transition .15s
- 操作按钮(.tn-acts): 默认隐藏, 悬停显示 flex, 18×18px, 3px 圆角
- 子节点缩进: 通过 style padding-left (14px/30px)

### 4.8 标签页 (Tabs)

**左侧面板标签** (`.lp-tab`):
- 高度: 34px, flex:1, 底部 2px 透明边框
- 默认: t3 色
- 悬停: t2 色
- 激活: teal 色 + teal 底部边框

**右侧面板导航** (`.rp-nav-btn`):
- 宽度: 48px, 垂直排列, 图标+文字标签
- 图标: 15px, 标签: 7.5px
- 激活: teal-soft + teal 色
- AI 标签: purple 色 + purple 10% 激活背景

### 4.9 属性表单段 (`.ps`)

- 段间距: 14px margin-bottom
- 段标题: 10px uppercase, letter-spacing .05em, t4 色, border-bottom 分割
- 内边距: 8px bottom, 4px top
- 图标前缀: 11px

### 4.10 消息气泡 (Chat Message `.msg`)

- 基础: 10px padding, r-md, 13px, line-height 1.6, fadeInUp 动画
- 系统/AI 消息 (`.msg.ai`): bg-1, border-0, shadow, t1 色, 左对齐, 标签 purple
- 用户消息 (`.msg.usr`): bg-3, border-0, shadow, t1 色, 右对齐, 标签 teal-dim
- 深度思考卡片 (`.msg.think`): bg-1, border-0, r-md, shadow-sm
  - 头部: flex space-between, teal 图标 + "深度思考中" 文字
  - 状态标签: teal 背景 10% + teal 文字, r-sm, 10px
  - 内容区: bg-3, 11px, t3 色, 行高 1.65, 截断省略号

### 4.11 文件附件卡片 (`.file-card`)

- flex 行, 8px 间距, 内边距 8px 10px
- 背景: bg-2, 边框: border-0, 圆角: r-md
- 文件类型标签: 28×28px 圆角 r-sm, 彩色背景
  - PDF: red 50 背景 + red 500 文字
  - XLS: green 50 背景 + green 600 文字
  - DOC: blue 50 背景 + blue 500 文字
- 文件名: 11px, t1 色, 最大宽度 120px 截断
- 文件大小: 10px, t4 色, mono 字体
- 进度条: 容器 4px 高, bg-3 背景, 圆角 2px
  - 填充: blue 400, 圆角 2px, 过渡 width .3s
- 删除按钮: 绝对定位 -top-1.5 -right-1.5, 16×16px 圆形, bg-4 背景, 白色字, 悬停 bg-5

### 4.12 芯片 (Chips `.ac`)

- 内边距: 3px 9px, 圆角 99px (全圆)
- 默认: bg-2, border-0, t3 色, 10.5px
- 悬停: teal-soft + teal 15% 边框 + teal 色

### 4.13 类目标签 (`.tg-label`)

- 字号: 10px, uppercase, letter-spacing .05em
- 颜色: t4, font-weight 500
- 内边距: 6px 14px 3px

### 4.14 工具卡片 (`.tool-card`)

- 3 列网格, 6px 间距, 14px 段间距
- 内边距: 10px 6px, bg-1, border-0, r-md, shadow-sm
- 垂直排列, 图标 22px, 标签 10.5px, t3 色
- 悬停: bg-hover, border-1, t2 色, translateY(-1px)

### 4.15 视口覆盖层

**视口工具栏** (`.vp-tb`):
- 绝对定位: top:10px, left:10px, z-index:50
- 背景: rgba(255,255,255,.92) + backdrop-filter:blur(12px)
- 边框: border-0, r-md, 4px padding
- 按钮: 28×26px, 透明, t3 色, 悬停 bg-hover + t2, 激活 teal-soft + teal

**视口信息** (`.vp-info`):
- 绝对定位: top:10px, right:10px
- mono 10px, t4 色, 半透明白底 + backdrop-filter:blur(8px)

**视口网格** (`.vp-grid`):
- 背景图: radial-gradient(#d1d5db 1px, transparent 1px)
- 背景尺寸: 20px 20px
- opacity: 1 (浅色主题下作为纹理)

**视口提示** (`.vp-hint`):
- 绝对定位: bottom:10px, 居中
- 半透明白底 + backdrop-filter:blur(8px), 圆角 99px
- 10px, t3 色

### 4.16 3D 对象 (`.obj`)

- 绝对定位, cursor:pointer
- 本体(.body): 4px 圆角, 2px 透明边框
- 阴影(.sh): 底部椭圆径向渐变
- 悬停: 边框变为 rgba(0,191,165,.25)
- 选中: 边框变为 teal + glowPulse 动画(2.5s)
- 变暗(.dimmed): opacity .3
- 标签(.lbl): 对象上方, 半透明白底 + blur, 5px 圆角, 默认隐藏
- 标签显示: .obj.selected .lbl / .obj:hover .lbl

### 4.17 Gizmo 轴

- X 轴: 36×2px, red, 水平向右
- Y 轴: 2×36px, green, 垂直向上
- Z 轴: 28×2px, blue, rotate(-25deg) 斜向左
- 选中对象时显示

### 4.18 Toast (`.toast`)

- 绝对定位: top:58px, 居中, z-index:500
- 背景: bg-1, border-0, r-md, shadow-lg
- 内边距: 7px 16px, 11.5px, t1 色
- 显示: flex, toastIn 动画 (.3s)
- 成功变体: green 25% 边框 + green 图标

### 4.19 浮动属性面板 (`.fp`)

- 绝对定位: bottom:14px, right:14px, z-index:60
- 宽度: 260px, bg-1, border-2, r-lg, shadow-md
- 动画: slideUp .25s
- 头部: 渐变背景, border-bottom, teal 色标题
- 内容: max-height 200px, 可滚动
- 属性行: flex space-between, 11px, 底部分割线
- 键: t3, min-width 48px
- 值: t1, mono 10.5px, 右对齐

### 4.20 材料图层项 (`.ml-item`)

- flex 行, 8px 间距, 8px 10px 内边距
- bg-1, border-0, r-sm
- 悬停: border-1
- 激活: border teal + teal-soft 背景
- 色球: 28×28px, 4px 圆角
- 操作按钮: 22×22px, 3px 圆角, 悬停 bg-hover + t2

### 4.21 灯光列表项 (`.li`)

- flex 行, 8px 间距, 7px 10px 内边距
- bg-1, border-0, r-sm, 4px 下边距
- 激活: border orange
- 图标: 24×24px, 14px 字号

### 4.22 修改器项 (`.mi`)

- 8px 10px 内边距, bg-1, border-0, r-sm
- 头部: flex space-between, cursor:pointer
- 名称: 11.5px, t1, font-weight 500
- 开关: 10px, green (开启) / t4 (关闭)
- 展开: .mi.expanded .mi-body { display:block }

---

## 5. 交互状态

### 5.1 悬停 (Hover)

| 元素 | 悬停效果 |
|---|---|
| 按钮 | bg-hover + 颜色升至 t1/t2 |
| 输入框 | border-1 (或保持不变) |
| 树节点 | bg-hover |
| 菜单项 | bg-hover + t1 色 |
| 工具卡片 | bg-hover + border-1 + translateY(-1px) |
| 3D 对象 | body border → rgba(0,191,165,.25) |
| 芯片 | teal-soft + teal 边框 + teal 色 |
| 头像 | border-color → teal |
| 文件卡片 | shadow 加深 + border-1 |
| 发送按钮 | #00838f + glow |

### 5.2 焦点 (Focus)

| 元素 | 焦点效果 |
|---|---|
| 搜索输入 | border-color → teal |
| 属性输入 | border-color → teal |
| AI 输入区 | border-color teal + box-shadow 2px teal 8% |
| 选中文本 | bg rgba(0,191,165,.18) + #111827 |

### 5.3 激活/选中 (Active/Selected)

| 元素 | 激活效果 |
|---|---|
| 工具栏按钮 | teal-soft + teal 色 + teal 15% 边框 |
| 视图切换按钮 | teal 背景 + 白色字 |
| 标签页 | teal 色 + teal 底部边框 (左) / teal-soft + teal (右) |
| 树节点 | teal-soft + teal 名称色 |
| 3D 对象 | teal 边框 + glowPulse 动画 |
| 材料/灯光/修改器 | border teal/orange + 对应 soft 背景 |
| 历史对话项 | teal-soft + teal 文字 |

### 5.4 禁用 (Disabled)

| 元素 | 禁用效果 |
|---|---|
| 属性输入 | opacity .5-.6 |
| 导航按钮 | opacity .3, cursor:default |
| 发送按钮 | opacity .5, cursor:not-allowed |

---

## 6. 动画

| 动画名 | 效果 | 时长 | 缓动 |
|---|---|---|---|
| `fadeInUp` | opacity 0→1 + translateY(10px→0) | .3s | ease |
| `fadeIn` | opacity 0→1 | .3s | ease |
| `slideRight` | opacity 0→1 + translateX(16px→0) | .35s | ease |
| `slideLeft` | opacity 0→1 + translateX(-16px→0) | .35s | ease |
| `slideUp` | opacity 0→1 + translateY(16px→0) | .25s | ease |
| `glowPulse` | box-shadow 4px ↔ 12px teal | 2.5s | infinite |
| `toastIn` | opacity 0→1 + translateY(-12px→0) + scale(.97→1) | .3s | ease |
| `float` | translateY(0 ↔ -3px) | 3s | ease-in-out infinite |
| `spin` | rotate(0deg → 360deg) | 1s | linear infinite |
| `progress` | width 0% → target% | .3s | ease-out |

### 过渡 (Transitions)

大部分可交互元素使用 `transition: all .15s`。

| 特殊过渡 |
|---|
| Toggle 开关: `all .2s` + `transform .2s` |
| 树箭头: `transform .15s` |
| 按钮: `all .15s` |
| 消息气泡: `animation: fadeInUp .3s` |
| 文件进度条: `width .3s ease-out` |
| 深度思考展开: `max-height .3s ease` |

---

## 7. 滚动条

```css
::-webkit-scrollbar        { width: 5px; height: 5px; }
::-webkit-scrollbar-track  { background: transparent; }
::-webkit-scrollbar-thumb  { background: var(--border-1); border-radius: 3px; }
::-webkit-scrollbar-thumb:hover { background: var(--t3); }
```

---

## 8. CSS 变量完整清单

```css
:root {
  /* === 背景 === */
  --bg-0:      #f0f4f8;
  --bg-1:      #ffffff;
  --bg-2:      #f8fafc;
  --bg-3:      #f1f5f9;
  --bg-hover:  #e0f7f4;

  /* === 边框 === */
  --border-0:       #e5e7eb;
  --border-1:       #d1d5db;
  --border-2:       #9ca3af;
  --border-focus:   #00bfa5;

  /* === 品牌色 (Teal) === */
  --teal:       #00bfa5;
  --teal-dim:   #00838f;
  --teal-glow:  rgba(0,191,165,0.12);
  --teal-soft:  rgba(0,191,165,0.06);

  /* === 语义色 === */
  --green:      #22c55e;
  --green-dim:  #16a34a;
  --red:        #ef4444;
  --orange:     #f97316;
  --purple:     #8b5cf6;
  --blue:       #3b82f6;
  --yellow:     #eab308;
  --pink:       #ec4899;

  /* === 文字 === */
  --t1:  #111827;   /* 正文主色 */
  --t2:  #374151;   /* 次要文字 */
  --t3:  #6b7280;   /* 辅助文字 */
  --t4:  #9ca3af;   /* 低对比度 */
  --t5:  #d1d5db;   /* 最低对比度 */

  /* === Diff === */
  --diff-add:       rgba(34,197,94,0.10);
  --diff-add-line:  rgba(34,197,94,0.20);
  --diff-del:       rgba(239,68,68,0.10);
  --diff-del-line:  rgba(239,68,68,0.20);

  /* === 排版 === */
  --f-display:  'Noto Sans SC', 'PingFang SC', 'Microsoft YaHei', sans-serif;
  --f-body:     'Noto Sans SC', 'PingFang SC', 'Microsoft YaHei', sans-serif;
  --f-mono:     'DM Mono', 'SF Mono', 'Consolas', monospace;

  /* === 圆角 === */
  --r-sm:   5px;
  --r-md:   8px;
  --r-lg:   12px;
  --r-xl:   16px;
  --r-full: 9999px;

  /* === 阴影/辉光 === */
  --shadow-sm:  0 1px 2px rgba(0,0,0,0.05);
  --shadow:     0 1px 3px rgba(0,0,0,0.08), 0 1px 2px rgba(0,0,0,0.04);
  --shadow-md:  0 4px 6px rgba(0,0,0,0.07), 0 2px 4px rgba(0,0,0,0.05);
  --shadow-lg:  0 10px 15px rgba(0,0,0,0.08), 0 4px 6px rgba(0,0,0,0.04);
  --glow:       0 0 12px rgba(0,191,165,0.15);
}
```

---

## 9. 设计原则

1. **浅灰 SaaS 主题**: 浅灰蓝背景 (#f0f4f8) 配合 20px 点阵网格纹理，营造专业、清爽的审计办公氛围。
2. **青绿单点强调**: 单一青绿色 (#00bfa5) 作为全局强调色，仅在激活、焦点、选中、主按钮时使用，保持界面克制。
3. **卡片层级分明**: 白色卡片 (bg-1) 浮于浅灰画布之上，通过细微阴影 (shadow) 区分层级，避免过度装饰。
4. **审计业务导向**: 消息气泡、深度思考卡片、文件附件等组件均围绕审计报告阅读、政策分析、文件解析场景设计。
5. **文件可视化**: PDF/XLS/DOC 文件卡片通过彩色标签（红/绿/蓝）直观区分类型，支持进度条与删除操作。
6. **渐进式披露**: 深度思考过程默认折叠展示，分析结果按「总体评价→主要成效→存在问题→审计建议」结构化输出。
7. **选中即对话**: 选中历史对话或上传文件后，AI 面板自动绑定上下文，保持会话连续性。
8. **中文排版优化**: 使用 Noto Sans SC / PingFang SC 字体栈，13px 基础字号，1.6 行高，确保长文本审计报告的可读性。
