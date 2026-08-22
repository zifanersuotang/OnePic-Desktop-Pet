# 一图桌宠（OnePic Desktop Pet）

上传一张角色图片，让 Agent 帮助生成、配置并优化一个可以在 Windows 桌面上跑动、
休息、互动和自拍的桌面宠物。仓库另含一个原生 Android 悬浮桌宠端，用于复用已经
审批的精灵运行包。

当前 `v0.21.0` 是面向持续生产的 OnePic 桌宠框架版本，包含升级基础款、进阶动作、
可选混合 Live2D、Windows/Android 运行端、只读 Agent 制作控制面、活动区域控制、
发布审计与配套制作 skill。
仓库保留一套公开演示角色动作，私有客户素材继续隔离在 `user_assets/`。

## 当前功能

- 透明无边框窗口、桌面置顶和多显示器 DPI 适配；
- 站立、跑动、坐下、入睡、醒来、拖拽和自拍连续动画；
- 自适应头部摸头反馈：短促惊讶 → 害羞/开心 → 平滑待机，带节流和无重复分支；
- 默认制作升级基础款：38 帧基础配方 + 新宠物默认 2 张摸头过渡帧；只有用户
  明确提出 Live2D、Cubism 或混合版时才启用下述可选路线；
- `pet_workspace.py agent-status` 从当前文件、审批与 QA 证据派生阶段、阻塞和唯一
  安全下一步；每次行动后重新观察，用户视觉门禁仍不可自动越过；
- 可选混合 Live2D 待机：先探测 Cubism 参数是否真的绑定；可用参数或已授权
  分层 WebGL 驱动眨眼、头身呼吸和手臂轻摆，其余动作继续使用 38 帧基础 +
  0–2 摸头过渡帧，并在失败时自动回退精灵；
- 跑动结束后随机站立、坐下或自拍；
- 默认 5 分钟无互动后坐下、10 分钟后入睡；
- 右键尺寸调整、暂停跑动、隐藏和退出；可选活动区域只约束自主走动和追鼠标，
  手动拖动仍可越出该区域，开关与矩形坐标保存在用户本机；
- 智能陪伴中心：按宠物隔离的角色/委托人档案、历史、可选记忆、
  三项原创预设指令、本地数据导出与删除；
- 可选 OpenAI-compatible 实时聊天，默认关闭且不上传图片；API Key
  只使用 Windows DPAPI 存储并绑定宠物/服务来源；历史默认不发送，
  取消或退出会立即中止网络请求，模型回复只能触发已批准动作白名单；
- 纯本地番茄钟、正/倒计时、整点报时、范围随机数和首击安全扫雷；
- 可选角色休息提醒：微休息、长休息、喝水、久坐、自定义计划和复用既有
  `PomodoroState` 的 25/5/15 番茄循环；支持预告、完成、稍后、跳过、独立暂停、
  勿扰时段、全屏/离开重排，以及贴近角色的真实操作卡；
- 用户可在本地放入自己的自拍成片，不提交到 Git；
- 原图登记后自动作为自拍成片，保持原始像素尺寸；
- 标准角色形象和走路 GIF 必须分别得到用户确认；
- 表情符号由程序独立绘制，换角色后仍可显示闪光、爱心、惊叹号、疑问号、怒气、Zzz 和汗滴；
- PyInstaller Windows 打包脚本；
- Android 8+ 悬浮桌宠：拖拽、正面/侧面走路、轻点互动、专注动作、台词气泡和
  常驻通知停止入口；新增默认关闭的 BYOK AI 文字聊天、按宠物隔离的人设/记忆/历史、
  Android Keystore 密钥和模型动作白名单；Android 素材装配严格排除原始自拍、
  候选、备份和绝对路径。

## 最快体验

未来正式 Release 会提供可直接运行的 Windows 版本，不需要安装 Python。当前本地候选版请先执行：

```powershell
.\scripts\check_environment.ps1
.\scripts\setup_environment.ps1
.\scripts\run.ps1
```

环境脚本只在项目内创建 `.venv` 并安装依赖，不会自动安装 Python、Git，不会修改系统环境变量，也不会申请管理员权限。缺少 Python 3.12 时会停止并给出提示。

运行后右键角色选择“活动区域”。该能力由所有基础版和进阶版宠物共享，默认关闭；
首次开启会在当前位置周围生成不超过 `800×500` 的默认矩形，也可以用
`X, Y, 宽, 高` 精确设置。区域只约束自主走动和追鼠标，拖动仍只受屏幕防丢失边界保护。

## Android 悬浮桌宠

Android 端位于 [`android/`](android/README.md)，使用原生 Java 和系统
`TYPE_APPLICATION_OVERLAY`，不依赖 Python 运行时。先把已批准宠物的运行素材
脱敏装配到被 Git 忽略的 Android assets：

```powershell
.\scripts\prepare_android_pet.ps1 -PetId gugugaga2
```

构建需要用户自行准备 JDK 17、Android SDK 36、Build Tools 36.0.0 和 Gradle
9.5；项目不会自动安装系统软件。环境完整后可运行：

```powershell
.\scripts\build_android.ps1 -PetId gugugaga2 -Configuration Debug
```

智能陪伴模块支持用户自备 OpenAI-compatible HTTPS 服务和 API Key。云聊天默认关闭，
打开页面不会联网；角色图片、动画帧和其他 App 数据不会进入请求。代码、Lint 与 APK
验证可统一运行 `scripts/test_android.ps1`，完整配置、限制和真机验收说明见 Android
文档。

正式 Release 签名只从 `ONEPIC_ANDROID_*` 环境变量读取密钥路径、别名和密码，
不会把签名秘密写入仓库。完整权限、安装、隐私和真机验收说明见 Android 文档。

## 从一张图片开始

完成环境安装后，先登记最初上传的图片：

```powershell
.\scripts\start_onepic.ps1 -SourceImage "图片的完整路径"
```

该命令会在 `user_assets/source/` 保留原始文件副本，并生成同分辨率的 `user_assets/selfie.png`。原图、自拍图和流程状态全部被 Git 忽略。

## 连续制作多个桌宠

新角色建议使用独立工作区，避免不同人物的动作和候选图互相覆盖：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\new_pet.ps1 `
  -PetId "new-pet" `
  -DisplayName "新桌宠" `
  -Source "图片或视频完整路径"
```

此命令默认写入 `rendering_mode: sprite`。只有明确制作混合 Live2D 版本时才
增加 `-RenderingMode hybrid-live2d`；未提 Live2D 的普通建宠请求不会加载、
生成或打包任何 Live2D 资源。

素材确认后可用 `scripts/build_pet.ps1 -PetId new-pet -Activate` 统一生成
38 帧基础配方与 0–2 张摸头过渡帧（新宠物默认两张、共 40 帧）、透明动作
合集、预览和 QA 报告。完整流程见
[`docs/可复用桌宠制作流程.md`](docs/可复用桌宠制作流程.md)。

同一份已批准运行素材还可以生成 Windows 与 Android 两端。Android 的宠物名称、
永久包名和版本号已参数化；新宠物不会覆盖已安装的咕咕嘎嘎2。统一构建入口与签名
密钥复用方式见
[`docs/跨平台桌宠框架.md`](docs/跨平台桌宠框架.md)。

接下来先选择生成风格：`preserve_original`（保留原画风，默认）、`light_chibi`（轻度 Q 版）或 `full_chibi`（完整 Q 版）。Agent 只能先生成一张标准角色形象，登记人物特色并交给用户确认：

```powershell
.\.venv\Scripts\python.exe .\tools\onepic_workflow.py character-candidate `
  --image "标准角色候选图路径" `
  --style preserve_original `
  --feature "有辨识度的脸型和眼型" `
  --feature "原图中的发型、服装和标志性配饰"
```

随后必须打开确认窗口。只有用户亲自查看候选图并点击“符合，这就是我要的角色”后，动作门禁才会通过：

```powershell
.\.venv\Scripts\python.exe .\tools\onepic_workflow.py approve-character
```

生成动作后先重新观察；按 `decision.command` 生成走路 GIF，再把报告引用的当前
GIF 与八帧证据交给用户查看：

```powershell
.\.venv\Scripts\python.exe .\tools\pet_workspace.py agent-status new-pet
```

只有用户对这一次证据明确通过或否决后，才原样执行快照中的完整
`decision.approval_command` / `rejection_command`，或用 `required_inputs` 安全渲染
对应 `rejection_command_template`，随后再次运行 `agent-status`；不要直接执行模板
或手写省略证据哈希的审批命令。`static` 与
`vehicle-seated` 项目没有八相位走路时，状态机会先给出
`interaction-review --mode ... --preview ...`，提交替代互动预览后采用相同的
展示、批准/否决和重新观察闭环；对应 CAS 命令同时绑定预览哈希与 mode。
`full-body`、`animal` 必须完成八相位走路，不能用互动替代；若走路与互动都已
批准，验证与发布最小 workflow 以走路为准，互动只在允许模式且没有批准走路时
后备。没有完成角色与走路/替代互动确认，程序不会加载私有角色，个人版本打包
也会被阻止。

更换角色后可以生成八种表情符号联系表进行视觉检查：

```powershell
.\.venv\Scripts\python.exe .\tools\render_emotion_preview.py
```

## 自定义自拍照片

把照片命名为下列任意一种形式：

```text
user_assets/selfie.png
user_assets/selfie.jpg
user_assets/selfie.jpeg
```

通常不需要手动复制：`start_onepic.ps1` 会自动把最初上传的原图转换为全分辨率 `selfie.png`。`user_assets/` 中的图片默认被 Git 忽略。没有提供原图时，自拍动作仍会播放，但不会用生成动画末帧冒充原照片。

## 测试与打包

```powershell
.\scripts\test.ps1
.\scripts\build.ps1
```

默认打包生成不含任何 `user_assets/` 的公开演示版本。只有角色和走路/替代互动均
确认、runtime/QA/输入指纹一致，且用户查看当前 build 的 GIF、联系表、QA 与真实
窗口后明确通过，才能原样执行 `agent-status` 返回的
`decision.approval_command` 并进入 `ready_to_release`。否决通常返回带
`{user_feedback}` 的 `decision.rejection_command_template`：只填
`required_inputs` 指定的原始反馈并安全转义，不能把模板当命令直接执行。无占位符的
`command` / `approval_command` / `rejection_command` / `recovery_command` 才能原样
执行；所有动作后都再次观察。
构建失败时先检查隔离的 `failed-builds/` 和报告；只有确认是可重试的瞬态失败后，
才用 `required_inputs.diagnostic_reason` 渲染 `recovery_command_template`，不要盲目
重试或回滚。

仅修改 `pet-config.json` 的 `sharing` 授权不会废止已验收 runtime；应用源码、
打包资源、配方、配置的运行字段或已批准素材变化会改变构建输入，必须重新构建和
验收。状态进入 `ready_to_release` 后，才能一键构建完整目录分享包：

```powershell
.\scripts\release_pet.ps1 -PetId new-pet -Mode share-no-selfie
```

发布准备报告采用 schema v2：每次生成随机 `preparation_id` 和 `prepared_at`，并绑定
QA、包内活动指针、最小 workflow 与可选自拍 SHA-256。finalize 会重新检查当前
workflow、QA、runtime 验收和 `share-with-approved-selfie` 授权，再按哈希核对成品
自拍与 package-preparation；任何变化都要求重新准备。

finalize 还必须读取 schema v1、`status=passed` 的六份 JSON 证据：UnitOnly 测试、
源码启动、成品启动、互动菜单、源码双击聊天、成品双击聊天。除测试外五份报告都
必须匹配当前 `build_id` 与 `runtime_manifest_sha256`；Hybrid 报告也绑定当前
pet/runtime。两份成品证据还必须绑定
最终 `OnePicDesktopPet.exe` 的 SHA-256、完整 one-dir `distribution_sha256`、pet-id
和本次 `preparation_id`；烟测后替换 `_internal` 任一文件都会失败，退出码或
passed 开关不能代替证据文件。隐私扫描只对 `_internal/PySide6` 的随附 vendor 源
目录名作窄豁免，`_internal/user_assets` 中的 source/candidate/drafts/backups/
failed-builds/staging 一律拒绝。

烟测隔离并在结束后恢复设置、用户目录、宠物定位、陪伴、演示与测试环境变量；此外
明确恢复 `ONEPIC_TESTS_PASSED`、`ONEPIC_INCLUDE_USER_ASSETS`、
`ONEPIC_PACKAGE_USER_ROOT` 和 `ONEPIC_INCLUDE_SELFIE_ASSET`。

打包结果位于：

```text
dist/releases/<pet-id>-<run-id>/OnePicDesktopPet-<pet-id>-<mode>.zip
```

混合 Live2D 的分层、Cubism 导出、alpha 烟测与回退规则见
[`docs/咕咕嘎嘎-Live2D可行性评估.md`](docs/咕咕嘎嘎-Live2D可行性评估.md)。

智能陪伴的模块边界、参考功能对照、数据范围与安全策略见
[`docs/智能陪伴桌宠框架.md`](docs/智能陪伴桌宠框架.md)。

普通桌宠内置休息提醒的 manifest 字段、菜单、隐私默认值、番茄复用边界和
Windows QA 说明见
[`docs/普通桌宠休息提醒集成说明.md`](docs/普通桌宠休息提醒集成说明.md)。

## 一图制作流程

Agent 应先检查环境，再建立项目、处理原图、生成动作、检查多头多腿和裁切问题、接入行为状态机、运行测试，最后在用户验收后打包。详细流程见：

- [Agent 执行入口](agent-guide/AGENT_GUIDE.md)
- [一图桌宠执行说明书](agent-guide/一图桌宠执行说明书.md)
- [素材规范](docs/素材规范.md)
- [角色与走路验收清单](docs/角色与走路验收清单.md)
- [隐私说明](docs/隐私说明.md)
- [GitHub 发布清单](docs/发布清单.md)

## 当前公开状态

源码已发布到 [Taylor154/OnePic-Desktop-Pet](https://github.com/Taylor154/OnePic-Desktop-Pet)，GitHub Actions 测试已经通过。[v0.1.0 Release](https://github.com/Taylor154/OnePic-Desktop-Pet/releases/tag/v0.1.0) 已提供 Windows ZIP，并已完成公开下载、SHA-256 核对、解压和独立启动验证。

## 授权

- 程序代码和项目文档：MIT License；
- `assets/` 中的公开演示美术素材：CC BY-NC 4.0；
- `user_assets/`：不属于公开仓库内容，除非素材所有者另行明确授权。

详细范围和署名方式见 [素材授权说明](ASSETS_LICENSE.md)。
