# QA 与发布清单

检查：

- `review/transparent-actions/`；
- `review/action-source-gate.json` 包含八个 passed 动作，每个来自 2–3
  个候选，五项肢体/动作质检全为 true，且角色与输出哈希尚未过期；
- `all-actions-contact-sheet.jpg` 和 `.png`；
- `walk-runtime-preview.gif`；
- `sit-sleep-wake-preview.gif`；
- `touch-feedback-preview.gif`；
- `assets-qa.json` 为 passed；基础款新宠物为 40 帧，标准进阶示例为 65 帧，
  追加侧面走路后为 73 帧，实际总数必须与所选模块精确相符；
- 走路朝向、步幅、起伏、非整体平移和首尾接缝；
- 摸头为惊讶→害羞/开心→过渡→idle，头部命中不覆盖身体；新宠物为 40
  帧，旧宠物 38–40 帧回退均须通过；
- 进阶扩展逐批检查 GIF、联系表、逐帧哈希、身份一致性、相位、循环和触发抢占；
  未确认候选不得进入运行清单，旧版本不得覆盖；
- 六帧微表情必须保持身体、姿势、镜头、比例、服装和配饰不变，只改变眼眉嘴与
  适量腮红；六种语义齐全且整包哈希已确认；
- 侧面走路必须先有已确认侧身模型，再检查八相位的左右落脚、下压、迈步、抬升、
  基线、体宽和循环；正面走路必须保留且默认启用，菜单切换、按宠物持久化及
  安全镜像均需通过；
- 互动台词检查动作映射、防重复、冷却、屏幕边缘定位、按宠物自定义和恢复默认；
  台词不得读取键盘内容，不得依赖网络，用户覆盖不得进入分享包；真实气泡预览与
  当前规范化配置哈希必须已获用户确认；
- 活动区域默认关闭且分享包中 `movement_region` 为 null；开启后自主走动与
  追鼠标不能越界，手动拖出矩形和松手均不跳回，关闭后恢复当前屏幕范围；检查
  本机重启持久化、多屏求交和完全离屏配置的安全回退；
- 用户未明确要求八向视线时，运行清单不得出现 `directional_mouse_follow`；
  若明确选配，检查九帧身体稳定、双瞳平行无斗鸡眼、中心死区、切换延迟，以及
  只在 idle 生效；
- 全部隔离测试通过，源码与打包程序烟测退出码为 0。
- 混合 Live2D 项目必须有 `live2d-runtime-smoke.png`，烟测报告为 ready，且
  `nontransparent_pixels > 0`；错误、透明空帧或超时都必须保留精灵回退并阻止
  将 Live2D 标记为通过；
- 混合包只含所选模型引用文件，不含 PSD、CMO3、旧 MOC 导出或 authoring 目录。

未点名模块必须保持默认关闭：基础模板中的 `extension_animations` 为空、
`dialogue_system.enabled=false`、`directional_mouse_follow.enabled=false`。
进阶版请求本身不能推断启用侧面走路、互动台词、八向视线或 Live2D。

发布模式：

- `private-local` 可含自拍；
- `share-with-approved-selfie` 需要匹配的自拍许可哈希；
- `share-no-selfie` 不含自拍。

release report 必须显示隐私扫描、逐文件 CRC/SHA、ZIP CRC 和归档 SHA 均通过。
ZIP 顶层是完整 `OnePicDesktopPet/` 目录，不能只交付 EXE。
