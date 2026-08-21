# 固定流程与命令

## 初始化

```powershell
.\scripts\check_environment.ps1
# 仅当 .venv 不存在时执行：
.\scripts\setup_environment.ps1
.\scripts\new_pet.ps1 `
  -PetId "<id>" -DisplayName "<name>" `
  -Source "<absolute-path>" -Mode full-body `
  -RenderingMode sprite `
  -RecommendedDisplayHeight 220
```

`sprite` 是无条件默认路线：38 帧基础配方 + 新宠物两张摸头过渡帧。用户没有
明确提出 Live2D、Cubism 或混合版时，不得改模式或创建 Live2D 资源。只有
明确要求时才把初始化参数改为 `-RenderingMode hybrid-live2d`；仍必须先完成
同一套精灵角色、动作、摸头与走路门禁。

真人/实拍图片会登记为原始照片气泡；视频另传原视频代表帧。虚构角色或只有旧生成
素材、没有原始照片时，将 `pet-config.json` 的 `selfie_required` 设为 `false`，
不得创建占位自拍。`workflow.json` 必须位于当前宠物工作区。

活动区域由 Windows 引擎自动提供，不要写进工作区配置或审批。保持共享默认
`movement_region_enabled=false`、`movement_region=null`；发布前检查未携带
制作者坐标。用户运行后可从右键菜单自行设置，仅约束自主走动与追鼠标。

## 角色门禁

```powershell
.\.venv\Scripts\python.exe .\tools\onepic_workflow.py `
  --pet-id <id> character-candidate `
  --image "user_assets/pets/<id>/candidate/approved.png" `
  --style preserve_original --feature "<identity>"
.\.venv\Scripts\python.exe .\tools\onepic_workflow.py `
  --pet-id <id> approve-character
```

第二条命令只能在用户已查看候选时执行。

## 走路或替代互动门禁

走路顺序：右接触、右下压、左迈步、左抬升、左接触、左下压、右迈步、右抬升。

```powershell
.\.venv\Scripts\python.exe .\tools\pet_workspace.py walk-review <id>
.\.venv\Scripts\python.exe .\tools\onepic_workflow.py `
  --pet-id <id> approve-walk --yes
```

静止、载具或鼠标跟随项目用 `approve-interaction`，但必须先展示预览。

## 进阶模块门禁

只有用户明确选择进阶版、扩展动作或具体能力后才追加。常规多帧动作和六帧
微表情包均按“版本目录 → GIF/联系表/哈希报告 → 用户直接确认 → 配置启用”执行。
微表情固定为平静、狐疑、惊讶、害羞、沉思、开心，身体与镜头必须完全一致。

侧面走路采用两个连续门禁：

1. 生成一张向右侧身模型并单独确认；
2. 以该模型为身份锚点生成八相位侧走 GIF、联系表和帧束哈希，再单独确认。

侧走只能作为可切换变体，必须保留正面走路并将正面设为默认。配置中使用
`walk_variant=true`、`walk_variant_default=false` 和
`replaces_forward_walk=false`。

纯本地互动台词不新增图片，但启用前必须展示真实气泡预览，把规范化后的台词、
概率、冷却和动作映射计算为语义配置哈希并取得用户确认。自定义台词只按宠物保存在
本机。八向视线仍是独立点名选配，不能随上述模块自动启用。

## 装配、激活、发布

```powershell
.\.venv\Scripts\python.exe .\tools\pet_workspace.py touch-transitions <id>
.\scripts\build_pet.ps1 -PetId <id> -Activate
.\scripts\release_pet.ps1 -PetId <id> -Mode share-no-selfie
```

`touch-transitions` 在角色门禁通过后确定性复用已验收反应帧；新宠物仍应默认提供
两张专用过渡图，旧宠物可安全降级为运行时混合。

构建按 staging → QA → 隔离测试 → 原子激活执行。发布按源码烟测 → EXE →
打包后烟测 → 隐私 → CRC/SHA → 完整目录 ZIP 执行。

仅在用户明确选择 `hybrid-live2d` 时，先在未激活 workspace 上运行
`tools/smoke_live2d_view.py` 并检查 alpha 截图，再进入同一事务发布；详见
`live2d-hybrid.md`。

## 迁移

```powershell
.\.venv\Scripts\python.exe .\tools\onepic_workflow.py migrate-legacy <id>
.\.venv\Scripts\python.exe .\tools\pet_workspace.py migrate-existing <id>
```

第二条只接受有候选、八帧、passed QA、38 帧 runtime 和人工 walk GIF 的历史项目。
