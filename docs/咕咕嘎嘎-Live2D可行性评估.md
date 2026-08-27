# 咕咕嘎嘎 Live2D 可行性评估

评估日期：2026-07-24

## 2026-07-25 视觉增强复核

参数端点探针证明首版 MOC3 中 14 个标准参数均未绑定关键形状：每个参数从最小
值切到最大值，像素差异都是 0。因此首版只能做整体位移、缩放与旋转，用户觉得
与咕咕嘎嘎差异不明显是正确的。

新版咕嘎没有重画角色，改用现有六个合法分层在同一 WebGL 宿主内提供可见眨眼、
头部轻摆、身体局部呼吸、左右手臂反向摆动和胸饰跟随。强制睁眼/闭眼实测变化
54,758 像素，1.2 秒运动前后变化 123,096 像素；报告后端明确为
`layered-webgl`。眼球和头发没有独立图层，配置中保持关闭，不虚报能力。

Cubism MOC 仍随运行时保留；后续在 Editor 中补好 ArtMesh/Deformer 关键形状
后，可移除 `layer_manifest_file` 并切回 `cubism-parameters`，40 帧动作和
精灵回退无需改动。

## 实施更新：已完成“咕嘎”混合版

初始评估之后，已在独立宠物工作区 `user_assets/pets/guga/` 完成原型和正式发布；
没有覆盖 `gugu-gaga`，也没有重新生成 AI 图片。当前实现是：

- Cubism Editor 5.3 制作并保存分层 PSD、`.cmo3` 和审计导出；
- 正式运行模型按 SDK 5.0 兼容目标导出，使用本地官方 Cubism Web Core；
- PySide6 继续管理透明窗口、菜单、拖拽、双击、头部命中和自动状态机；
- 无痕 `QWebEngineProfile` + 仅绑定 `127.0.0.1` 的只读 HTTP 宿主加载模型；
- 待机使用 `easy-live2d 0.4.4` + PixiJS 8.18.1 做连续呼吸与轻摆；
- walk、sit、sleep、drag、selfie、摸头和表情继续使用确定性透明帧；
- Live2D 未就绪或加载失败时保持 PNG 待机，不隐藏最后可用精灵；
- staging 只复制所选 `model3.json` 实际引用的 MOC、纹理和显示信息，不复制
  历史导出；缺少 `Groups`/`HitAreas` 时在 staging 中补空数组；
- 视觉烟测等待首个 WebGL 合成帧，并要求截图含非透明像素；咕嘎实测为
  52,999 个非透明像素。

可复用烟测：

```powershell
$env:PYTHONPATH = "src"
.\.venv\Scripts\python.exe .\tools\smoke_live2d_view.py `
  --runtime-root .\user_assets\pets\<pet-id> `
  --model live2d-runtime\<model>.model3.json `
  --screenshot .\user_assets\pets\<pet-id>\review\live2d-runtime-smoke.png
```

受限自动化沙箱可能需要在沙箱外启动 Qt WebEngine；正式程序不应关闭 Chromium
沙箱。发布仍必须走 `scripts/release_pet.ps1`，由源码/EXE 烟测、隐私扫描与
CRC/SHA 共同决定是否交付。

本机检测结果：已安装 Live2D Cubism 5.3.03，Editor 路径为
`D:\Live2D Cubism 5.3\CubismEditor5.exe`。当前混合方案使用 Web SDK 路线，
不要求安装 CMake 或 Visual C++；Editor 自带内部 DLL 仍不能当作 Native SDK。

## 结论

Live2D 会显著改善咕咕嘎嘎的眨眼、呼吸、视线跟随、轻微转头、头发、企鹅帽、
翅膀和胸前链环的连续摆动，但不会自动改善大幅度走路、坐下、睡觉和拖拽。

建议采用混合渲染：

- idle、curious、happy、shy 和摸头反馈可选用 Live2D；
- walk、sit、sleep、drag 和 selfie 保留确定性透明帧；
- 继续复用现有状态机、头部命中、门禁、隐私和发布框架；
- Live2D 不替代当前 38 帧基础 + 2 张摸头过渡的可靠回退。

## 当前素材限制

现有咕咕嘎嘎素材是合并后的 RGBA PNG。高质量 Live2D 模型通常需要分层 PSD；
导入后的每个图层成为 ArtMesh，再通过 Warp/Rotation Deformer、参数和物理系统
驱动。当前图片至少需要拆分并补画以下被遮挡区域：

- 左右眼、眼皮、瞳孔、高光、眉毛和嘴；
- 前后刘海、两侧头发和发夹；
- 企鹅帽、黄色鸟喙、脸、头部和颈部；
- 身体白肚皮、左右翅膀、左右脚；
- 胸前皮带、红色扣件和各个银色链环。

直接对一张扁平 PNG 做网格变形会拉伸毛绒纹理、眼睛和金属链，效果很可能
不如当前逐动作图片。官方自动 Deformer 对二头身等高度风格化角色精度会下降，
所以咕咕嘎嘎仍需要人工校正。

## 与当前方案比较

| 项目 | 40 帧方案 | Live2D | 建议 |
|---|---|---|---|
| 眨眼、呼吸 | 有限离散帧 | 连续自然 | Live2D |
| 视线/转头 | 需要额外图片 | 参数连续驱动 | Live2D |
| 毛发、帽子、链环 | 少量预绘 | 可用物理摆动 | Live2D |
| 走路落脚 | 八相位确定 | 需要复杂全身绑定 | 保留帧动画 |
| 坐下/睡觉/拖拽 | 已有可靠动作 | 大变形易穿帮 | 保留帧动画 |
| 摸头反馈 | 40 帧方案已支持 | 可增加细微表情 | 先帧动画，后续可混合 |
| 制作门槛 | 低 | 分层、网格、参数、物理 | 帧动画更可复用 |
| PySide6 集成 | 已完成 | 无官方 Python SDK | 混合、可插拔 |

## Windows 集成路线

优先级建议：

1. `sprite` 渲染器继续作为默认和回退；
2. 新增可选 `live2d` 渲染器接口，状态机只传动作和参数；
3. 用 Cubism SDK for Native 构建小型 C++/OpenGL 或 DirectX 11 渲染组件；
4. 透明窗口、鼠标穿透、拖拽和菜单仍由现有 PySide6 外壳管理；
5. `.moc3`、`model3.json`、纹理、motion、expression、physics 文件进入同一
   staging、隐私扫描、哈希门禁和事务发布流程。

不建议用 Unity 重写桌宠；包体和集成面过大。Qt WebEngine + Cubism SDK for Web
可作为原型，但会显著增加运行时体积和透明窗口合成复杂度。原生 SDK 是正式方案，
但需要 Visual Studio C++、CMake 和 Live2D SDK。

## 工具与许可

- Cubism Editor 提供 42 天 PRO 试用，之后可使用受限 FREE 版；
- FREE 版限制包括最多一张 2048 px 纹理、100 个 ArtMesh、30 个动作参数和
  50 个 Deformer；简化后的咕咕嘎嘎模型可能可以容纳，但需要实际分层后确认；
- Windows Native SDK 官方支持 OpenGL、DirectX 11 和 Vulkan；
- 官方 Windows OpenGL 示例需要 Visual Studio 2017 或更高版本、CMake、
  GLFW 和 GLEW；
- SDK 开发可先免费验证，但正式发布需根据个人、企业规模、收入和是否属于
  Expandable Application 复核 Live2D Publication License；这与 Editor 的
  FREE/PRO 授权是不同层面的规则。

## 新项目决策门槛

只有同时满足以下条件才建议为下一只宠物启用 Live2D：

1. 能取得或制作合法可用的分层 PSD；
2. 用户主要追求连续面部、头部和物理反馈，而不是只改善走路；
3. 使用本机已有 Cubism Editor；Web 混合方案不要求 Native SDK/C++；
4. 发布前完成 Live2D 许可复核；
5. 原型必须保留当前帧动画回退，不能阻断现有桌宠生产线。

官方资料：

- <https://docs.live2d.com/en/cubism-editor-manual/concept-of-artmesh/>
- <https://docs.live2d.com/en/cubism-editor-manual/deformer/>
- <https://docs.live2d.com/en/cubism-editor-manual/physical-operation-setting/>
- <https://docs.live2d.com/en/cubism-editor-manual/auto-generation-of-deformer/>
- <https://docs.live2d.com/en/cubism-sdk-manual/platform/>
- <https://docs.live2d.com/en/cubism-sdk-tutorials/sample-build-opengl/>
- <https://www.live2d.com/en/cubism/comparison/>
- <https://www.live2d.com/en/sdk/license/>
