# Design System

## Direction

白天客服运营中心中的专注工作台：真白主画布、近黑侧栏、冷灰分隔，仅用少量深紫表示当前选择和主操作。视觉基准为 `docs/design/agent-flow-dashboard-concept.png`。

## Color

Restrained product palette，CSS 全部使用 OKLCH：

- `--bg: oklch(1 0 0)`：真白主画布。
- `--surface: oklch(0.975 0.004 290)`：工具栏和列表选区底色。
- `--sidebar: oklch(0.145 0.014 260)`：近黑导航。
- `--ink: oklch(0.22 0.018 270)`：正文。
- `--muted: oklch(0.51 0.018 270)`：辅助文本。
- `--line: oklch(0.91 0.008 270)`：分隔线。
- `--primary: oklch(0.42 0.16 290)`：深紫主操作与选中状态。
- `--primary-soft: oklch(0.94 0.035 290)`：浅紫选区。
- `--info: oklch(0.69 0.14 220)`、`--success: oklch(0.66 0.14 145)`、`--warning: oklch(0.75 0.15 75)`、`--danger: oklch(0.59 0.20 25)`。

## Typography

统一产品字体栈：`Inter, SF Pro Display, PingFang SC, Microsoft YaHei, system-ui, sans-serif`。正文 14px/1.55，表格和工具栏 12–13px，页面标题 22px/1.25、600，区域标题 15px/1.35、600。数据使用 `font-variant-numeric: tabular-nums`。

## Layout

- 桌面：220px 侧栏 + 64px 顶栏；主工作台采用 310px 会话列表、弹性聊天区、360px Trace 面板。
- 底部监控带与 QA 表格横向展开，不使用同尺寸卡片网格。
- 1200px 以下收起会话列表；900px 以下侧栏缩为图标栏，Trace 进入抽屉；640px 以下使用底部导航和单列内容。

## Components

- 导航：统一 20px 线性图标、44px 行高、8px 圆角；选中态使用深色表面和紫色文字。
- 按钮：主按钮深紫白字，次按钮白底细边；都有 hover、focus-visible、active、disabled、loading。
- 列表/表格：依赖分隔线和行选中底色，不包多层卡片。
- 消息：用户消息浅紫，Agent 消息冷灰；Agent 头像和知识引用明确区分。
- Trace：单条垂直时间线，语义点 + 步骤名 + 结果 + 耗时；错误同时使用图标与文字。
- 加载使用骨架屏；空状态解释下一步；错误保留 request ID。

## Motion

150–220ms ease-out 状态过渡，仅用于侧栏折叠、抽屉、选中和发送反馈；`prefers-reduced-motion` 下禁用位移和连续动画。
