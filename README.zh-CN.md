# TrackRhythm

[English](README.md) | 简体中文

> 本文件是 [README.md](README.md) 的中文版本，章节与英文版保持并行。若两者存在差异，以代码和英文版为准。

TrackRhythm 是一款类似 Muse Dash 的双轨道节奏游戏，围绕同一个**服务端权威核心**，提供两个**完全并行的输入方向**：

- **Keyboard Game（键盘模式）** —— 已实现，可直接游玩。
- **Gesture Sensing Game（手势感应模式）** —— 已实现浏览器摄像头采集、手框/轨迹渲染和向下运动 tap/hold 检测。

两个方向是平等的，不存在“主模式”和“附属模式”的关系。它们共享相同的谱面、判定、计分、Hold 逻辑、快照和渲染，区别只在于把原始输入转换成 `tap` / `hold` 事件的 `InputSource` 适配器。

|                | Keyboard Game           | Gesture Sensing Game     |
| -------------- | ----------------------- | ------------------------ |
| 状态           | 已实现（M0）            | 已实现（摄像头）         |
| 入口           | `?mode=keyboard`      | `?mode=gesture`        |
| 服务端适配器   | `KeyboardSource`      | `GestureSource`        |
| 浏览器采集     | `keydown` / `keyup` | `getUserMedia` JPEG 帧 |
| 传输消息       | `key`                 | `frame`                |
| 是否需要摄像头 | 否                      | 是                       |
| 游戏核心       | 共用                    | 共用                     |

目前两个方向都可玩。`?mode=gesture` 会采集摄像头帧，在右下角显示摄像头画面、手框和轨迹，并把手的向下运动转换成 `tap` / `hold` 事件。

制谱功能位于独立的 **ChartMaker** 应用中，拥有自己的后端和端口。详见 [ChartMaker（独立应用）](#chartmaker独立应用)。

## 快速开始

环境要求：Python 3.10+ 和现代浏览器。手势模式还需要摄像头，并且页面必须处于安全上下文（`localhost` 视为安全）。

```bash
python -m pip install -r requirements.txt
python start.py
```

`start.py` 是推荐的跨平台入口；它会检查依赖，缺失时打印完整的 `pip install` 命令。Windows 上也可以直接双击 `start.bat`，它会转发到 `start.py`，启动失败时也会提示安装依赖。如需指定 Python 环境，直接用该解释器运行，例如 `C:\path\to\python.exe start.py`。

打开游戏：

[http://127.0.0.1:18473/](http://127.0.0.1:18473/)

**不需要**在启动前选择操作模式。选择界面和游戏内 Settings（Esc 暂停菜单）都可以在键盘模式与手势模式之间切换，而且更推荐直接在游戏内切换。

携带参数 `?mode=` 的地址仅作为直接打开某个模式的快捷方式：

| 模式         | 快捷地址                                                                      |
| ------------ | ----------------------------------------------------------------------------- |
| 键盘模式     | [http://127.0.0.1:18473/?mode=keyboard](http://127.0.0.1:18473/?mode=keyboard) |
| 手势感应模式 | [http://127.0.0.1:18473/?mode=gesture](http://127.0.0.1:18473/?mode=gesture)   |

手势模式需要允许摄像头权限并点击 Start；右下角会显示跟踪到的手部的摄像头画面。

常用启动参数：

```bash
python start.py --port 9000        # 修改端口
python start.py --no-reload        # 关闭自动重载
python start.py --no-browser       # 不自动打开浏览器
```

ChartMaker 是可选的独立进程：

```bash
python start.py chartmaker
```

打开 [http://127.0.0.1:18474](http://127.0.0.1:18474)。Windows 上 `ChartMaker\start.bat` 是等价的快捷方式。制谱细节见 [ChartMaker（独立应用）](#chartmaker独立应用)，局域网访问见 [部署方式](#部署方式)。

## 模型流水线

模型包保留仓库原有的四段结构，只把内容从数字分类同构替换成手部检测：

| 阶段        | 文件                                                                                   | 职责                                     |
| ----------- | -------------------------------------------------------------------------------------- | ---------------------------------------- |
| 数据        | `dl_model/datasets/online_datasets.py`                                               | 下载 / 物化 / 构建 / 预览数据集          |
| 加载        | `dl_model/model/scripts/data_loader.py`                                              | 解析 `data.yaml`，图像与标签配对，分批 |
| 模型        | `dl_model/model/structure/hand_detector.py`                                          | YOLOv8n 检测器 → `RawHand`            |
| 训练 / 评估 | `dl_model/model/scripts/train.py`、`DevTools/evaluate_yolo.py`（本地工具，已忽略） | 训练 + 验证；IoU 指标                    |

`Trainer` 保留原来的 `train` / `test` / `save` / `load_checkpoint`，
`data_loader` 保留 `BatchGenerator`。`HandDetector` 是 `nn.Module`，
调用方式和原模型一致：`detector(image)` 返回手部框。

手部跟踪和 tap/hold 语义属于输入层（`app/game/input/gesture/`），不在 `dl_model` 里。

```powershell
python -m dl_model.datasets.online_datasets download --list                 # 原始数据集来源
python -m dl_model.datasets.online_datasets prepare hagrid-sample --hagrid <hagrid-root> # 物化到 data/train
python -m dl_model.datasets.online_datasets build                           # 从 manifests 构建
python -m dl_model.model.scripts.train                                      # 训练 + 验证
python -m dl_model.model.scripts.train --mode testonly                      # 只验证
```

## 共享核心（Shared Core）

两个方向遵循同一条原则：**浏览器是瘦客户端，Python 是权威方**。谱面时钟、判定、Hold 状态、计分和快照全部由 Python 负责；浏览器只负责播放音频、采集原始输入、发送时间戳，并绘制最新快照。

这是一种 MVP 变体（Model - Presenter - SerializationView - RenderingView）。它保留 MVP 的核心结构与优势——权威 Model、负责编排输入和状态更新的 Presenter、被动 View——同时把 View 移到浏览器，并通过显式 JSON 消息契约与后端连接。这更符合现代前后端分离和 API-first 开发实践，并使前后端松耦合、可独立替换。

对应到代码：

- **Model** —— `app/game/model.py` 与 `app/game/domain/`：权威的谱面时钟、判定、计分和 Hold 状态。
- **Presenter** —— `app/game/presenter.py`：把 `InputSource` 事件应用到 Model，并向序列化层请求下一份 payload。
- **SerializationView** —— `app/game/view.py`（`GameView`）：把 Model 状态转换成显式的 `init` / `snapshot` / `vision` JSON 契约。
- **RenderingView** —— `app/static/js/view/` 以及 `app/static/js/client/session.js` 中的浏览器渲染循环：只负责音频播放、原始输入采集和 Canvas/DOM 绘制。

```text
浏览器（瘦客户端）
  AudioContext 时钟       ──────► audioMs（附加在输入 / sync 上）
  keydown / keyup         ──────► key {code, down, audioMs}
  getUserMedia            ──────► frame {JPEG, audioMs}
  sync 定时器（50 ms）    ──────► sync {audioMs}
  Canvas 渲染器           ◄────── snapshot / vision
  requestAnimationFrame   ──────► 绘制循环

        │  WebSocket 传输层（app/transport）
        ↓  浏览器 → Python：key / frame / sync
        │
        ↑  Python → 浏览器：snapshot / vision
        │

Python（权威方）
  GameSession
    └─ GamePresenter
         ├─ InputSource.handle(message) → InputResult
         │    ├─ KeyboardSource：key → tap / hold
         │    └─ GestureSource：frame → tap / hold + vision
         ├─ GameModel（谱面 / 判定 / 计分 / Hold）
         └─ GameView → snapshot / vision
```

切换输入源只需替换适配器，不需要重写游戏：

```python
presenter = GamePresenter(chart, KeyboardSource(), chart_name)   # 键盘
presenter = GamePresenter(chart, GestureSource(), chart_name)    # 摄像头
```

组件装配关系只有一个显式选择点：

```text
浏览器（瘦客户端）
  │  /ws/game?mode=keyboard|gesture
  │  key / 二进制帧 / sync
  ▼
app/transport/ws.py
  │  source = create_input_source(mode)
  │            ↑
  │     app/game/input/registry.py
  ▼
GameSession
  │  注入输入源
  ▼
GamePresenter
  ├─ InputSource（KeyboardSource | GestureSource）
  │    └─ handle(message) → InputResult(events, visual)
  ├─ GameModel（谱面 / 判定 / 计分 / Hold）
  └─ GameView ──► snapshot / vision ──► 浏览器
```

`ws.py` 创建输入源；`GameSession` 通过构造函数把它注入 `GamePresenter`；`GamePresenter` 创建模型和视图。Presenter、Model、View 以及浏览器渲染层都没有键盘/体感分支。新增一种输入方向只需要一个 `InputSource` 实现，并在 `registry.py` 注册。

- `app/game/domain/` 是纯领域逻辑：不依赖 FastAPI、WebSocket 或 PyTorch。
- `app/transport/` 负责 WebSocket 与二进制帧传输；`app/game/session.py` 把消息翻译成 Presenter 动作。
- `GamePresenter` 负责编排 `InputSource` → `GameModel` → `GameView`，不解析传输层消息类型。
- 每个 `InputSource` 使用同一套生命周期：`prepare() → handle(message) → InputResult → reset()`。`InputResult` 同时携带 `events` 和可选的 `visual` 诊断数据，因此 Presenter 只有一条输入路径，不再对 `frame` 做特殊分支。
- `keyboard/` 与 `gesture/` 是对称的包。`app/game/input/registry.py` 用 `module:class` 懒加载 `?mode=`，键盘会话不会导入 PIL、torch 或手势检测器。
- 浏览器不参与判定和计分，也不需要知道音乐谱文件存放在哪里。
- WebSocket 抖动只会影响反馈延迟，不影响判定精度，因为浏览器发送的是输入发生瞬间的音频时间戳。

---

## Direction 1 — Keyboard Game（键盘模式）

### 状态

已实现（M0）。使用 `F` / `J` 即可游玩。该方向是共享核心的参考实现，也是手势方向需要对齐的模板。

### 启动

按[快速开始](#快速开始)安装并启动一次服务端，然后打开 [http://127.0.0.1:18473/?mode=keyboard](http://127.0.0.1:18473/?mode=keyboard)。

### 操作

| 操作            | 按键                                |
| --------------- | ----------------------------------- |
| 上轨道（蓝色）  | `F`                               |
| 下轨道（红色）  | `J`                               |
| 暂停 / 继续     | `Esc` 或 `P`                    |
| 调试面板        | `D`                               |
| 旋转封面        | 底部按钮、鼠标滚轮、`←` / `→` |
| 开始游戏        | 中央播放按钮，或点击当前封面        |
| 重新开始 / 退出 | 暂停界面或结算界面                  |

长按 `F` / `J` 可以完成 Hold 音符。如果 Hold 开始时对应轨道已经处于按住状态，Hold 会自动开始，因此快速连点后接 Hold 时不需要重新按下。两个 Hold 可以分别位于不同轨道并重叠；Hold 激活期间，另一条轨道仍可点击，但正在 Hold 的轨道不能再次点击。

标签页被隐藏或音频输出中断时，游戏会自动暂停。重新开始时会出现 3 秒倒计时，然后从 0 ms 同步启动音频和谱面。

### 客户端

- `app/static/index.html` —— 唱片封面选择、游戏画布、暂停 / 重开 / 结算界面。
- `app/static/js/app/main.js` —— 组合根：模块装配和游戏会话流程。
- `app/static/js/client/session.js` —— 薄客户端会话中枢：状态、服务端消息、音符镜像、同步/渲染循环、摄像头适配。
- `app/static/js/view/camera.js` —— 摄像头视图：布局、状态、手框 / 轨迹叠加。
- `app/static/js/infra/camera/capture.js` —— `getUserMedia`、帧采样和 JPEG 编码。
- `app/static/js/view/dom.js` —— 缓存的 DOM 元素引用。
- `app/static/js/tracks.js` —— 内置曲目列表。
- `app/static/js/view/hud.js` —— 分数 / 连击 / 准确率、判定弹字、暂停 / 结算界面。
- `app/static/js/view/covers.js` —— 封面扇旋转与选择。
- `app/static/js/view/countdown.js` —— 重开倒计时。
- `app/static/js/view/debug.js` —— 调试面板。
- `app/static/js/audio/track.js` —— 音频上下文与音轨加载 / 缓存。
- `app/static/js/input/keyboard.js` —— 原始 `keydown` / `keyup` 采集，不负责把按键映射到轨道。
- `app/static/js/net/client.js` —— `/ws/game` 的 WebSocket 客户端。
- `app/static/js/audio/clock.js` —— 基于 `AudioContext` 的主时钟。
- `app/static/js/audio/synth.js` —— 内置合成 click / bass 音轨和音乐谱渲染器。
- `app/static/js/view/stage.js` —— 纸张风格的轨道 / 音符 / Hold 渲染器。

浏览器每 50 ms 发送一次 `sync`。渲染使用 `requestAnimationFrame` 做插值，但不会推进游戏逻辑。

### 服务端

- `app/transport/ws.py` —— `/ws/game` 传输层和 Socket 生命周期。
- `app/transport/binary_frame.py` —— 二进制帧头 / JPEG 负载解码。
- `app/transport/message_pump.py` —— 控制消息保序 + 摄像头帧只保留最新一帧。
- `app/game/session.py` —— 传输消息 → Presenter 动作；谱面重载生命周期。
- `app/game/chart_catalog.py` —— 谱面路径解析与服务端谱面加载。
- `app/game/presenter.py` —— 输入 → 模型 → 视图的编排（MVP Presenter）。
- `app/game/model.py` —— 权威 tick、判定、计分、暂停、重开和结束状态（MVP Model）。
- `app/game/view.py` —— 从普通视图数据序列化 snapshot / vision JSON（MVP View）。
- `app/game/domain/chart.py` —— 谱面加载、grid / anchored 时间模型、tick ↔ `audioMs`。
- `app/game/domain/judge.py` —— Tap / Hold / Miss 判定。
- `app/game/domain/score.py` —— 连击和准确率。
- `app/game/input/base.py` —— 统一的 `InputEvent` / `InputResult` / `InputCapabilities` / `InputSource` 契约。
- `app/game/input/registry.py` —— 懒加载的 `?mode=` → `InputSource` 工厂；唯一的方向注册点。
- `app/game/input/keyboard/source.py` —— 方向 1：原始按键消息 → `tap` / `hold` 事件。
- `app/game/input/gesture/source.py` —— 方向 2：摄像头帧 → 跟踪手部 → `tap` / `hold` + 视觉诊断数据。

按键映射位于服务端，不在浏览器。浏览器只发送 `{ code: "KeyF", down: true }`；`KeyboardSource` 负责判断它对应上轨道，并发出 tap 和 Hold 激活事件。

### 消息流

```json
// client -> server
{ "type": "start",   "audioMs": 0 }
{ "type": "sync",    "audioMs": 1250 }
{ "type": "key",     "code": "KeyF", "down": true, "audioMs": 1240 }
{ "type": "pause",   "audioMs": 3000 }
{ "type": "resume",  "audioMs": 3000 }
{ "type": "restart", "audioMs": 0 }
{ "type": "load",    "chart": "charts/canon-in-c.json" }

// server -> client
{ "type": "init",     "mode": "keyboard", "chart": { "...": "..." } }
{ "type": "snapshot", "audioMs": 1250, "tick": 25, "score": 100, "combo": 1, "...": "..." }
{ "type": "error",    "message": "..." }
```

- `init` 携带可游玩音符，以及服务端加载好的 `music` 音乐谱；真实录音仍然通过 HTTP `audio` URL 加载。
- `snapshot` 携带分数、连击、准确率、音符状态、判定事件、暂停 / 结束标志和调试计数。
- `load` 会重建 presenter 并返回新的 `init`，浏览器不需要直接获取谱面内部结构。

### 时间与判定

```text
AudioContext.currentTime      — 浏览器中的音频主时钟
Judge tick（20 Hz / 50 ms）   — Python 中的谱面时间、判定、Hold 状态
Render（requestAnimationFrame）— 只负责插值和绘制
```

默认参数（`app/game/domain/constants.py`）：

```text
TICK_HZ          = 20
CHECK_OFFSET     = 0 ticks
EP / Perfect / Great = 0 / ±1 / ±2 ticks
FINALIZE_DELAY   = 2 ticks
HOLD_GRACE       = 2 ticks
MIN_NOTE_SPACING = 5 ticks（同一轨道 250 ms）
MAX_CATCHUP      = 10 ticks
```

对应判定窗口：

```text
Extremely Perfect  ±25 ms
Perfect            25–75 ms
Great              75–125 ms
Miss               > 125 ms
```

同一轨道上音符的最小间距为 5 ticks，因此 120 BPM 的 1/8 音符是最快的受支持模式。150 BPM 的 1/8 音符会与判定窗口重叠。

### 测试

```bash
python -m pytest tests -v
```

覆盖内容包括：EP / Perfect / Great / Miss、一个事件只消耗一个音符、双轨同时按下、Miss 延迟结算、Hold 完成与提前松开、anchored 时间映射、最小间距与 Hold 重叠校验、全部已提交谱面、计分 / 连击 / 准确率，以及键盘输入源 → 会话流程。

### 限制

- 键盘模式没有摄像头；手势模式使用 `?mode=gesture`。
- 判定精度受 20 Hz 限制，无法做到 25 ms 以下的细分。
- 暂未提供输入延迟校准或偏移设置。

---

## Direction 2 — Gesture Sensing Game（手势感应模式）

### 状态

**已实现。** 浏览器采集摄像头帧并通过 `/ws/game` 发送；`GestureSource` 运行 YOLOv8n 手部检测、跟踪和向下运动检测。右下角卡片显示实时摄像头画面、跟踪后的手框和位移踪迹。

冻结测试集上的冷启动结果：

```text
IoU 0.3：52/54
IoU 0.5：51/54
空场景 321：0 帧误报
留出 201：0 帧误报
```

浏览器以最高约 60 fps 上传 640 px **二进制 JPEG 帧**（用 `requestVideoFrameCallback` 跟随摄像头实际帧节奏）；参考 RTX 4060 Ti 上 YOLOv8n 推理约 12 ms。检测器默认在 CUDA 上使用 640 px、在 CPU 上使用 448 px 输入。

### 启动

按[快速开始](#快速开始)启动服务端，然后打开 [http://127.0.0.1:18473/?mode=gesture](http://127.0.0.1:18473/?mode=gesture)，允许摄像头，点击 Start。默认左手映射 `up`，右手映射 `down`。可在选择界面右上角齿轮，或 ESC 暂停菜单的 Settings 中切换模式；选择界面左上角的示意会跟随当前模式（F/J 按键或手势）。

### 操作

- 手向下挥一下再抬回：**tap**；
- 向下移动后把手保持在起始高度以下：**hold**；
- 快速上抬会立即释放 Hold，即使手没有完全回到原来的高度——所以连续 Tap 不需要把手抬回原位；慢慢抬回起始高度也会释放；
- 每次向下运动都会像按键一样先激活 Hold；快挥后手一反弹就释放，只有手持续保持在低位才会真正维持 Hold 音符。
- 每次识别到 tap/hold 都会闪烁对应轨道；摄像头上方的状态栏会显示 `Upper`（蓝色）和 `Lower`（橙红色）的 `Tapping` / `Holding`。
- 只有通过跟踪的框会绘制，并进入位移踪迹。

### 客户端

`app/static/js/infra/camera/capture.js` 用 `getUserMedia` 采集并发送二进制 JPEG 帧。它会请求 60 fps 摄像头模式，并通过 `requestVideoFrameCallback` 在每来一帧视频时发送一次；在 URL 后加 `?fps=30` 可降低采集目标帧率。`app/static/js/view/camera.js` 在右下角视频上叠加手框/轨迹。`app/static/js/client/session.js` 连接采集与视图，`app/static/js/app/main.js` 负责摄像头与开始、暂停、结束的生命周期。

### 服务端

`GestureSource` 解码二进制帧，运行 `dl_model/model/structure/hand_detector.py` 中的 YOLO 检测器，把纵向运动交给 `MotionDetector`，并返回与键盘相同的 `InputResult`：`events` 加可选的 `visual` 诊断数据。`GamePresenter` 保持 Model-Presenter-View 分工：把输入事件应用到 `GameModel`，再由 `GameView` 序列化 snapshot 或 vision 消息。

手势运动参数位于 `MotionConfig`（`app/game/input/gesture/motion.py`）：`down_enter` 是触发手势的向下速度，`hold_release_travel` 是手抬回起始高度多近才通过“慢速回位”释放，`up_release` 是无论高度如何都能结束 Hold 的快速上抬速度，`release_ms` 是慢速回位释放的防抖时间，`tap_refractory_ms` 限制连续 tap 的最小间隔。

### 消息流

上行：一个二进制 WebSocket 帧

```text
uint32 little-endian 头长度
JSON 头：{"audioMs": 1234, "timeMs": 5678}
JPEG 字节
```

旧 JSON `{"type": "frame", "image": "data:image/jpeg;base64,..."}` 仍然兼容。

下行：

```json
{"type": "vision", "vision": {"hands": [], "trails": {"left": [], "right": []}}, "snapshot": null}
```

只有该帧产生游戏事件时，`snapshot` 才非空。

### 时间与判定

tap/hold 事件使用 `audioMs` 判定；`timeMs` 只用于计算运动速度。浏览器在绘制视频帧时记录时间戳，并从音频时钟中减去 JPEG 编码/发送延迟，因此判定使用的是该帧发生的时刻，而不是 WebSocket 发送时刻。向下起手会同时发出 tap（用于命中 Tap 或 Hold 头）和 hold 激活，与键盘 keydown 一致；手保持在起始高度以下会持续 Hold，抬手则释放。跟踪器和运动检测器的平滑系数都由 `dt` 推导，因此在 30 fps 与 60 fps 之间切换时墙钟响应保持一致，同时 60 fps 下抖动更小。

### 测试

53 个测试通过，包括二进制帧解码、WebSocket frame/vision 冒烟测试、会话分派、输入源同构、跟踪与连续 tap/hold rearm 测试，以及帧率无关的平滑测试。

### 限制

单路摄像头在硬件支持时通常可达约 60 fps（可用 `?fps=30` 降低目标）；CPU 推理或弱光下实际帧率会更低。没有按用户校准。参考权重在 IoU 0.5 下仍有 3/54 帧漏检，快速运动模糊仍可能导致漏检。需要摄像头权限和 localhost/HTTPS 环境。

---

## 共享参考（Shared Reference）

以下内容由两个方向共用。

### 技术栈

| 层次       | 技术                                                   | 用途                                                     |
| ---------- | ------------------------------------------------------ | -------------------------------------------------------- |
| 语言       | Python 3.10+                                           | 服务端权威游戏核心、API、工具脚本                        |
| Web 框架   | FastAPI 0.115 / Uvicorn 0.32                           | HTTP 路由、静态资源托管、WebSocket 端点                  |
| 实时通信   | WebSocket（`websockets` 16）                         | `/ws/game`：输入消息上行，快照下行                     |
| 机器学习   | PyTorch 2.11 + TorchVision、Pillow、NumPy、Ultralytics | YOLOv8n 手部检测 + 跟踪（query localizer 作为 fallback） |
| 前端       | 原生 JavaScript ES Modules                             | 无框架、无打包器、无构建步骤                             |
| ChartMaker | 独立 FastAPI/Uvicorn 应用 + 原生 JS                    | 可选的、运行在 18474 端口的独立谱面编辑器                |
| 渲染       | HTML5 Canvas 2D                                        | 轨道、音符、Hold 和特效                                  |
| 音频       | Web Audio API                                          | 音频主时钟、合成音轨、播放                               |
| 数据       | JSON 谱面与音乐谱、PyTorch `.pt` 权重                | 谱面时间/音符、音乐谱、模型参数                          |
| 测试       | Python `unittest`                                    | 判定、谱面、计分、输入流程                               |

项目没有数据库，不依赖 Node.js / npm，也没有前端打包器。浏览器通过 FastAPI 直接加载 `app/static`。

### 环境依赖

- **Python 3.10+**。代码使用了 `X | Y` 类型注解；参考环境为 Windows 上的 Python 3.13.5。
- **Python 依赖**：

```bash
pip install fastapi uvicorn websockets
# 可选：手部中心检测训练/推理（dl_model）
pip install torch torchvision pillow numpy tqdm ultralytics opencv-python
```

- **模型权重**：`dl_model/checkpoints/yolo_hand.pt`（默认体感检测器），以及 `localizer.pt`、`gate.pt`、`points.json` 作为 query fallback。训练是可选的，零设置推理不会要求玩家校准。
- **浏览器**：支持 Canvas、Web Audio、ES Modules 和 WebSocket 的现代浏览器。
- **GPU（可选）**：PyTorch 会在可用时自动使用 CUDA；游戏和测试都可以在 CPU 上运行。
- **ChartMaker**：只需要 FastAPI 和 Uvicorn。使用 `pip install -r ChartMaker/requirements.txt` 安装，不需要 PyTorch。
- **根目录依赖**：`requirements.txt` 列出了游戏的 Python 包。`start.py` 是启动配置和依赖检查的唯一来源；`start.bat` 只是 Windows 包装脚本。ChartMaker 使用更小的 `ChartMaker/requirements.txt`。

参考环境（未固定版本）：

```text
fastapi 0.115.0    uvicorn 0.32.0     websockets 16.0
torch 2.11.0       torchvision 0.26.0 pillow 11.1.0
numpy 2.3.4        tqdm 4.67.1
```

### 项目配置

配置全部位于代码或脚本中，没有 `.env` 文件。

`start.py`（文件顶部的常量）：

| 变量                  | 默认值        | 含义                   |
| --------------------- | ------------- | ---------------------- |
| `GAME_HOST`         | `127.0.0.1` | 监听地址               |
| `GAME_PORT`         | `18473`     | 监听端口               |
| `GAME_RELOAD`       | `True`      | 代码变更时自动重载     |
| `GAME_OPEN_BROWSER` | `True`      | 启动后自动打开游戏页面 |

解释器就是运行 `start.py` 的那个 Python。命令行参数 `--host`、`--port`、`--reload` / `--no-reload`、`--browser` / `--no-browser` 会覆盖这些默认值。ChartMaker 使用对应的 `CHARTMAKER_*` 常量。

除 `start.py` 的启动常量外，运行时配置集中在三个小文件里：`app/config.py` 放全局路径、数据根目录、HTTP 路由常量以及手势检测器的环境变量覆盖；`app/game/input/gesture/config.py`（已退役）曾放旧占位参数；游戏判定参数在 `app/game/domain/constants.py`。

| 配置项                        | 位置                         | 默认值            | 含义                                           |
| ----------------------------- | ---------------------------- | ----------------- | ---------------------------------------------- |
| `API_PREFIX`                | `app/config.py`            | `/api`          | HTTP API 前缀                                  |
| `STATIC_DIR`                | `app/config.py`            | `app/static`    | 浏览器客户端根目录                             |
| `STATIC_MOUNT_NAME`         | `app/config.py`            | `static`        | 静态挂载名                                     |
| `ROOT`                      | `app/config.py`            | 仓库根目录        | 数据查找的基准路径                             |
| `ROUTE_HEALTH`              | `app/config.py`            | `/health`       | 健康检查路由                                   |
| `TRACKS_DIR`                | `app/config.py`            | `tracks/`       | 服务端谱面和音乐谱根目录                       |
| `CHART_DIR`                 | `app/config.py`            | `tracks/charts` | 可游玩谱面目录                                 |
| `GESTURE_IMGSZ`             | `app/config.py` / 环境变量 | `0`（自动）     | 检测器输入尺寸；自动为 CUDA 640、CPU 448       |
| `GESTURE_CONFIDENCE`        | `app/config.py` / 环境变量 | `0.05`          | 检测置信度阈值                                 |
| `GESTURE_DOWN_ENTER`        | `app/config.py` / 环境变量 | `0.30`          | 触发手势的向下速度                             |
| `GESTURE_RELEASE_TRAVEL`    | `app/config.py` / 环境变量 | `0.02`          | 手抬回起始高度多近时释放 Hold                  |
| `GESTURE_UP_RELEASE`        | `app/config.py` / 环境变量 | `0.30`          | 快速上抬释放 Hold 的速度（不需要回到起始高度） |
| `GESTURE_TAP_REFRACTORY_MS` | `app/config.py` / 环境变量 | `200`           | 同一只手两次手势起手的最小间隔                 |

`GESTURE_IMGSZ`、`GESTURE_CONFIDENCE` 和运动阈值可通过环境变量覆盖，例如 `GESTURE_IMGSZ=416` 会强制使用更快、更低分辨率的检测输入，`GESTURE_DOWN_ENTER=0.22` 会让 tap 更容易触发，`GESTURE_UP_RELEASE=0.20` 会让上抬更早释放 Hold。

`app/game/domain/constants.py`：

| 配置项                     | 默认值 | 含义                       |
| -------------------------- | ------ | -------------------------- |
| `TICK_HZ`                | `20` | 判定 tick 频率             |
| `EP_TICKS`               | `0`  | Extremely Perfect 窗口     |
| `PERFECT_TICKS`          | `1`  | Perfect 窗口               |
| `GREAT_TICKS`            | `2`  | Great 窗口                 |
| `FINALIZE_DELAY_TICKS`   | `2`  | 未命中音符转为 Miss 的延迟 |
| `HOLD_GRACE_TICKS`       | `2`  | Hold 松开宽限              |
| `MAX_CATCHUP_TICKS`      | `10` | 单次同步最多推进的 tick 数 |
| `MIN_NOTE_SPACING_TICKS` | `5`  | 同一轨道的最小音符间距     |

每张谱面的配置位于各自的 JSON 中（`timing.mode`、`bpm`、`beats_per_bar`、`tick_hz`、`intro_ms` / `anchors`）。浏览器 URL 参数：`mode`（`keyboard` 或 `gesture`）、`chart`（`charts/...`）和 `fps`（摄像头采集目标帧率，默认 `60`）。

### 部署方式

目前支持的部署方式是使用 `start.py`（或 Windows 的 `start.bat` 包装脚本）启动的**本地单进程**：

```bash
python start.py
```

```bat
start.bat
```

等价的手动命令：

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 18473 --reload
```

打开 [http://127.0.0.1:18473](http://127.0.0.1:18473)。FastAPI 在 `/api` 下提供 API，在 `/ws/game` 提供 WebSocket，并从 `/` 以 HTML 模式托管浏览器客户端（`app/static`）。

部署说明：

- `start.py` 会在启动前检查解释器和核心依赖导入；`start.bat` 只负责转发，并在失败时再次提示依赖安装命令。
- 如需局域网访问，可将 `HOST` 设为 `0.0.0.0`，并在防火墙中放行端口。不要将开发服务器直接暴露到公网。
- 非开发环境应关闭 `--reload`。
- 每个 WebSocket 在内存中拥有自己的 `GamePresenter` / `GameModel`，没有共享数据库或外部会话存储。
- 项目当前不包含 Dockerfile、CI 工作流或生产进程管理器。
- ChartMaker 是可选的第二个进程：`python start.py chartmaker`（或 `ChartMaker\start.bat`），默认运行在 `127.0.0.1:18474`。它与游戏共享 `tracks/` 和 `app/static/audio/`，但不要求游戏进程正在运行。
- 未来的摄像头方向需要安全上下文（`https://` 或 `localhost`）才能使用 `getUserMedia`。

### ChartMaker（独立应用）

ChartMaker 是 `ChartMaker/` 下的**可选独立应用**，拥有自己的 FastAPI 后端和独立端口。游戏服务不托管它。

```bash
python start.py chartmaker
```

Windows 上，`ChartMaker\start.bat` 会转发到同一条命令。

等价的手动命令：

```bash
pip install -r ChartMaker/requirements.txt
python -m uvicorn ChartMaker.server:app --host 127.0.0.1 --port 18474 --reload
```

打开 [http://127.0.0.1:18474](http://127.0.0.1:18474)。它只依赖 `fastapi` 和 `uvicorn`，不会加载 PyTorch。

功能：

- 采用编辑器优先布局：File/Edit/Music/View 菜单、可折叠侧边栏，以及大面积的轨道/运输控制区域。
- 谱面的新建/打开/保存/导入/导出统一放在 File 菜单；音乐源选择放在 Music 菜单；侧边栏保留 Track、Timing、Calibrate、Notes 和 Export 面板。
- Track 面板顶部提供紧凑的 **Selected** 摘要，显示 Chart 和 Music 来源。
- 一张谱面只使用一种音乐源：真实 `audio`（`audio/*.ogg`，浏览器解码）**或** 合成 `music` / `music_file` 音乐谱（音色/音符事件 JSON，由 Web Audio 渲染）。两者是二选一，而不是同时存在。Selected 摘要会显示选中的路径和类型（`audio` 或 `score`）。
- 列出 `tracks/charts/` 中的谱面，并按名称打开。
- 直接保存到 `tracks/charts/`，文件名规则与游戏一致。
- 可将真实音频上传到 `app/static/audio/`，或将合成音乐谱 JSON 上传到 `tracks/music/`，并立即用于试听。
- 当谱面设置了 `audio` 时播放真实录音；当谱面使用 `music_file` 或内联 `music` 时，ChartMaker 会使用与游戏相同的 Web Audio 合成器在浏览器中生成音乐；两者都没有时回退到内置示例音轨。
- 当 BPM、每小节拍数或时长变化时，会在播放时重新生成合成预览，确保试听与当前网格设置一致。
- 设置标题、BPM、每小节拍数、前奏偏移、时长，以及音乐源（真实音频或合成音乐谱）；可用音频和音乐谱路径会作为 datalist 建议。
- 支持 1/1、1/2、1/4、1/8 吸附；点击轨道放置 tap，使用 Hold 工具在轨道上拖动设置长度。
- 支持选中、删除、撤销、视图滚动/缩放、播放、可拖动播放条、轨道下方同步波形，以及 JSON 导入/导出。
- 内置真实音乐校准卡片：Tap BPM、±1/±10 ms 节拍偏移微调、A/B 循环区间，以及波形点击/拖动定位。
- 支持编辑 `grid` 和 `anchored` 两种时间模型。`anchored` 谱面提供可编辑的小节/音频锚点表，并支持从播放头添加锚点和按小节填充。
- 服务端使用游戏自身的 `app.game.domain.chart.build_chart` 校验：5 ticks 最小间距、Hold 长度与重叠、Hold 内 tap 冲突、`tick_hz = 20` 以及音乐文件解析。非法保存返回 HTTP 422。
- 后端以原子写入方式保存谱面；下载 JSON 仍可作为离线备份。

ChartMaker 同时支持 **grid** 和 **anchored** 谱面。真实录音存在速度漂移或需要逐小节对齐时使用 anchored；游戏内的 Anchor Tool 仍保留为专门的时间轴/打拍辅助工具。

该应用复用游戏的数据目录：

```text
tracks/charts/           谱面 JSON，由 ChartMaker 读写
tracks/music/            合成音乐谱，作为 music_file 建议来源
app/static/audio/        上传/试听的真实录音
```

不使用数据库，也不维护独立的数据副本。

请保持 ChartMaker 绑定在 `127.0.0.1`；它的保存和上传接口会直接写入仓库文件。

### 谱面格式

#### grid：固定 BPM

```json
{
  "title": "Demo",
  "audio": null,
  "duration_ms": 64000,
  "timing": {
    "mode": "grid",
    "bpm": 120,
    "beats_per_bar": 4,
    "tick_hz": 20,
    "intro_ms": 0
  },
  "notes": [
    { "id": 1, "beat": 4.0, "lane": "down", "type": "tap" },
    { "id": 2, "beat": 4.5, "lane": "up", "type": "tap" },
    { "id": 3, "beat": 6.0, "lane": "down", "type": "hold", "end_beat": 8.0 }
  ]
}
```

`audio: null` 表示使用内置合成 click / bass 音轨。设置 `"audio": "audio/xxx.ogg"` 可使用真实音频文件。`audio` 与 `music` / `music_file` 是二选一关系，同一张谱面只使用其中一种；ChartMaker 会强制执行这一规则。

#### anchored：真实录音

```json
{
  "timing": {
    "mode": "anchored",
    "bpm": 120,
    "beats_per_bar": 4,
    "tick_hz": 20,
    "anchors": [
      { "bar": 0, "audio_ms": 500 },
      { "bar": 1, "audio_ms": 2503 },
      { "bar": 2, "audio_ms": 4501 }
    ]
  }
}
```

`bpm` 只是制谱用的名义网格；`anchors` 描述每个小节真实的音频起点。可通过 ChartMaker 的 anchored 时间面板生成/编辑，或使用 [http://127.0.0.1:18473/tools/anchors.html](http://127.0.0.1:18473/tools/anchors.html) 的锚点工具。

#### 音乐谱

谱面可以指向独立的合成音乐谱，谱面中只保留路径：

```json
{
  "music_file": "music/canon-in-c.json"
}
```

服务端加载谱面时，会相对于 `tracks/` 解析 `music_file`，校验为 `MusicScore`，并通过 WebSocket 的 `init` 负载内联发送。因此正常游戏过程中浏览器不需要知道或请求音乐谱路径。每个声部是一组 `[startBeat, durationBeats, noteName]` 事件：

```json
{
  "bpm": 100,
  "parts": [
    { "timbre": "bass",  "gain": 0.30, "notes": [[0, 1.9, "F2"], [2, 1.9, "F2"]] },
    { "timbre": "pluck", "gain": 0.10, "notes": [[0, 0.45, "A3"], [0.5, 0.45, "C4"]] },
    { "timbre": "bell",  "gain": 0.22, "notes": [[8, 0.95, "E5"], [9, 0.95, "D5"]] }
  ]
}
```

可用音色为 `bass`、`pluck`、`bell`、`pad` 和 `piano`。`piano` 使用带每谐波衰减的加性合成、轻微非谐性、失谐基频、高音区的低八度琴体共振以及温和低通，因此无需采样资源也能比单纯的 sine / bell 混合更温暖。谱面仍可直接内嵌 `music` 对象以保持兼容，但内置歌曲使用 `music_file`，以便独立编辑或替换谱面与配乐。

真实录音不同：`audio` 保持为 HTTP URL（`audio/xxx.ogg`），由浏览器解码，因为音频文件不应通过 WebSocket 游戏通道传输。音乐谱数据足够小，可以内联发送；音频则不行。

#### 校验规则

服务端会拒绝：

- 同一轨道上间距小于 5 ticks 的音符；
- Hold 区间内同一轨道的 tap 音符；
- 同一轨道上重叠的 Hold；
- 非法的 lane / type / beat；
- `tick_hz` 不是 20。

不同轨道的两个 Hold 可以重叠（双轨 Hold）。

#### 内置曲目

```text
tracks/charts/
  canon-in-c.json     60 秒，100 BPM，Canon in C（双押 + 单点桥段）
  canon-in-d.json     60 秒，100 BPM，Canon in D（原调，更多双押）
  la-campanella.json  92 秒，120 BPM，升 G 小调 La Campanella
  rush-eb.json        72 秒，120 BPM，RUSH E♭（逐步升级的降 E 小调致敬曲）
  updraft.json        66 秒，120 BPM，Updraft（密度波，音区逐步上升）

tracks/music/
  以上曲目对应的合成音乐谱
```

直接打开谱面：

```text
http://127.0.0.1:18473/?chart=charts/canon-in-c.json
http://127.0.0.1:18473/?chart=charts/canon-in-d.json
http://127.0.0.1:18473/?chart=charts/la-campanella.json
http://127.0.0.1:18473/?chart=charts/rush-eb.json
http://127.0.0.1:18473/?chart=charts/updraft.json
```

### 项目结构

```text
start.py                     跨平台启动器（配置的唯一来源）
start.bat                    start.py 的 Windows 包装脚本
requirements.txt             根目录 Python 依赖

app/
  main.py                    FastAPI 组合根
  config.py                  全局路径 + HTTP 路由常量
  api.py                     /health HTTP 适配器
  transport/
    ws.py                    /ws/game WebSocket 传输
    binary_frame.py          二进制帧头 / 负载解码
    message_pump.py          控制消息保序 + 摄像头帧合并
  game/
    model.py                 权威游戏状态（MVP Model）
    view.py                  快照 / vision JSON（MVP View）
    presenter.py             输入 → 模型 → 视图（MVP Presenter）
    session.py               传输消息 → Presenter 动作
    chart_catalog.py         谱面路径解析 / 加载
    domain/
      constants.py           tick / 判定参数
      chart.py               谱面加载、grid/anchored、tick ↔ audioMs
      music.py               MusicScore 模型、音乐谱加载与校验
      judge.py               Tap / Hold / Miss 判定
      score.py               连击 / 准确率
    input/
      base.py                InputEvent / InputResult / InputCapabilities / InputSource
      registry.py            懒加载的 ?mode= → module:class 工厂
      keyboard/              方向 1
        source.py            KeyboardSource：按键消息 → tap / hold
      gesture/               方向 2
        source.py            GestureSource：帧 → 事件 + 视觉诊断
        tracking.py          手部跟踪：平滑、补帧、active 判定
        motion.py            向下运动 → tap / hold / release
  static/
    index.html               封面选择 + 游戏 + 暂停/结算
    style.css
    tools/anchors.html       锚点工具页面
    js/
      app/main.js            组合根：模块装配 + 游戏会话流程
      client/session.js      薄客户端会话：状态、消息、循环、摄像头
      view/                  笨渲染 DOM / canvas 视图层
      infra/camera/capture.js getUserMedia + JPEG 帧采样
      audio/clock.js         音频主时钟
      audio/track.js         音频上下文 + 音轨加载/缓存
      audio/synth.js         内置示例音轨 + 谱面音乐渲染器
      net/client.js          WebSocket 客户端
      input/keyboard.js      原始按键采集
      tracks.js              内置曲目列表
      config.js              渲染用 tick 常量
      tools/anchors.js       锚点工具逻辑

tracks/
  charts/                    可游玩谱面 JSON（仅服务端）
  music/                     合成音乐谱 JSON（仅服务端）

tests/
  Python 单元测试（46）

ChartMaker/
  server.py                  独立 FastAPI 后端
  requirements.txt           ChartMaker 专用依赖
  start.bat                  `python start.py chartmaker` 的 Windows 包装脚本
  static/
    index.html               谱面编辑器界面
    style.css
    app.js                   编辑器逻辑 + 后端 API 调用
    clock.js                 音频主时钟
    synth.js                 为 music_file / 示例音轨生成试听音频

dl_model/
  checkpoints/
    yolo_hand.pt             YOLOv8n 单类手部检测
  model/structure/
    hand_detector.py         检测器结构，输出 RawHand
  model/scripts/
    data_loader.py           data.yaml 解析 + 图像/标签配对 + BatchGenerator
    train.py                 Trainer：train / test / save / load_checkpoint
  datasets/
    online_datasets.py       数据集 CLI / 导入入口（薄层）
    scripts/                 下载 / 物化 / 构建 / 预览命令 + 来源适配器
    hand_boxes_clear/        数据集目录与图示

DevTools/                    仅本地使用（已 gitignore）的采集 / 标注 / 评估脚本
  README.md                  采集 / 标注 / 评估 / 演示流程
  capture.py                 分屏摄像头采集
  annotate_hands.py          手部框人工标注
  evaluate_yolo.py           检测器评估
  demo.py                    运动演示渲染
```

### 开发说明

- 修改判定、时间模型或谱面校验之前，先运行测试套件。
- 谱面文件位于服务端；浏览器只会收到校验后的展示数据。
- `GestureSource` 会把摄像头帧处理成跟踪后的手部状态和向下运动 tap/hold 事件；浏览器通过同一个 WebSocket 发送 `frame` 消息。
- 开发期间静态资源带有 `Cache-Control: no-store`，确保 ES Modules 立即重新加载。

### 路线图

Keyboard Game 是参考实现。Gesture Sensing Game 共享同一个核心：

1. 浏览器摄像头采集 + 右下角画面。**已完成。**
2. 通过同一个 WebSocket 发送帧，并携带采集时的 `audioMs`。**已完成。**
3. `GestureSource` 帧解码 + 手部检测。**已完成。**
4. 前端渲染跟踪后的手框和轨迹。**已完成。**
5. 向下运动 → tap / hold；`GameModel` 和 `GameView` 不变。**已完成。**
6. 剩余：按用户校准、延迟偏移、更多姿态鲁棒性。

## 生成式 AI 使用声明（Acknowledgement of AI Usage）

本项目在 DeepSeek-V4.1-Flash-1017（LLM）与 Opencode（agent）的辅助下完成，并基于我另一个公开仓库（Bamder/pytorch-inference-example）构建。

Model - Presenter - SerializationView - RenderingView 架构由我本人设计。

为更明确地区分，AI 仅作为实现与文档辅助工具，而不是架构作者。游戏规则、输入抽象、计分/Hold 模型和最终集成等核心设计决策由我本人完成。

模型训练、数据集查找与格式适配使用了 AI 工具辅助；模型训练的主要框架基于我手写的 example 仓库（`Bamder/pytorch-inference-example`）。

本 README 由 AI 起草，并在我指导下修改完成。
