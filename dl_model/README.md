# dl_model

沿用手部模型的包骨架：`datasets` → `model/scripts` → `model/structure` →
`checkpoints`，训练、评估、推理各就各位。原骨架里的模型是数字分类，这一版把
同一条流水线整体同构替换成 YOLOv8n 单类手部检测，目录和入口不变。

## 结构

```text
checkpoints/
  yolo_hand.pt          YOLOv8n 单类手部检测权重

model/structure/
  hand_detector.py      检测器结构，输出 RawHand

model/scripts/
  data_loader.py        data.yaml 解析 + 图像/标签配对 + BatchGenerator
  train.py              Trainer：train / test / save / load_checkpoint

datasets/
  online_datasets.py    入口（导入兼容 + CLI 转发）
  scripts/              数据操作脚本
    cli.py              argparse 入口
    paths.py            共享路径
    common.py           manifest / 采样 / 硬链接工具
    commands/           download / prepare / build / preview
    sources/            HaGRID / IPN / AMI / LFW+COCO 适配器
      exporters/        旧 DevTools 导出脚本（已重命名复用）
  hand_boxes_clear/     数据集目录与页面
```

手势语义（跟踪、tap/hold）不在 `dl_model`。`HandDetector` 只负责出检测框；
`app/game/input/gesture/tracking.py` 和 `motion.py` 负责把框变成输入事件。
这样 `dl_model` 与原仓库一样，只有模型、数据、训练三块。

## 训练

```powershell
# 可选：查看/下载原始数据集
python -m dl_model.datasets.online_datasets download --list
python -m dl_model.datasets.online_datasets download hagrid-sample --yes

# 将原始 HaGRID 物化到 data/train/hagrid + manifests
python -m dl_model.datasets.online_datasets prepare hagrid-sample \
  --hagrid <hagrid-sample-root> --force

# 从 manifests 构建 YOLO 数据集；已有输出时加 --force
python -m dl_model.datasets.online_datasets build --force

# 导出带框预览图
python -m dl_model.datasets.online_datasets preview --count 8

# 训练 + 验证
python -m dl_model.model.scripts.train

# 只验证
python -m dl_model.model.scripts.train --mode testonly
```

`download` 只负责下载和解压原始数据，`prepare` 负责把原始数据物化到
`data/train/<source>/` 并追加 manifest 行；`build` 只读 manifests，默认不联网。
`prepare` 还支持 `ipn`、`ami`、`negatives`，以及按顺序执行全部的 `all`。

`train.py` 与 `data_loader.py` 的职责和原骨架一致：
`data_loader.load_dataset()` 解析数据，`Trainer.train()` 训练，
`Trainer.test()` 在同一份 `data.yaml` 的 val 划分上验证，
`Trainer.save()` 把 `best.pt` 复制到 `checkpoints/yolo_hand.pt`。

## 推理流程

`dl_model` 只负责模型这一段；跟踪和运动判定在 app 的 gesture 输入包：

```text
camera frame
  -> dl_model.model.structure.HandDetector   YOLOv8n 单类 hand 检测
  -> app.game.input.gesture.tracking        平滑、补帧、丢掉孤立假框
  -> app.game.input.gesture.motion          向下速度 -> tap；手保持低位 -> hold
```

`HandDetector` 是 `nn.Module`，可以像原模型一样直接调用：

```python
detector = HandDetector("dl_model/checkpoints/yolo_hand.pt")
hands = detector(image)        # 或 detector.detect(image)
```

默认阈值：

```text
YOLO 置信度 0.05
向下速度 0.30 屏高/秒 -> tap，同时像按键一样激活 hold
手保持在起始高度以下且没有快速上抬 -> 持续 hold
快速上抬（0.30 屏高/秒）或慢速抬回起始高度 -> release
```

## 评估

```powershell
# DevTools/ is local-only and gitignored
python DevTools/evaluate_yolo.py --imgsz 640 --conf 0.05
```

输出 IoU 0.3/0.5 的 TP/FP/FN、F1、整帧全对数，以及空场景假框数。

## 数据

见 `datasets/hand_boxes_clear/README.md`。测试录像和空场景只用于评估，不参与训练。
