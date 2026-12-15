# 启元星计划暨首届创作者大赛（赛程一）官方提交表单文案

> 申报入口：`https://dev.primebot.com/contest/1`  
> 官方作品页：`https://dev.primebot.com/contest/work/724`  
> 截止时间：`2026-12-19 23:59 (UTC+8)` · 公众投票截止：`2026-12-20 23:59 (UTC+8)`

---

## 一、基础填报字段（严格卡字数上限）

- **作品名称（15 字，上限 23 字）**：
  `临门一巡：双高度全屋安全复核官`

- **作品简介（46 字，上限 48 字）**：
  `出门怕忘关火关窗？T1 Pro轮足看灶台、四足钻桌底，停稳拍原图对比基线，异常只核对不乱碰。`

- **参赛方向**：`安全看护`
- **适配机型**：`两者兼容`（T1 Pro 为双形态主力，Q1 探索版兼容高台点位并在 58 cm 书桌沿诚实转人工）
- **硬件改造成本**：`¥0`（纯软件调用官方公开 SDK 接口，无外设改装）
- **在线体验链接（免登录）**：`https://lastcheck.thecode.blog`
- **开源代码仓链接**：`https://github.com/ByKite/lastcheck-primebot`
- **B 站演示视频链接**：`https://www.bilibili.com/video/BV1EVCQzqEKG`
- **封面图（1600×690）**：`workspace/submission/assets/cover_1600x690.png`
- **附件上传（2 份）**：
  1. `workspace/submission/临门一巡LastCheck_专家评审与工程落地白皮书.pdf`（6 页，3.3 MB）
  2. `workspace/submission/临门一巡LastCheck_开源工程与验证包.zip`（MIT 开源工程与 20 组 1080p 基准验证包）

---

## 二、字段一：`作品说明文档`（对应表单 `work_field_作品说明文档`，10 张图文/动图穿插）

```text
一、锁门后回头犯嘀咕，现有方案差在哪？

出门进电梯后突然怀疑燃气灶没关、阳台窗锁没扣、书桌底插排红灯还亮着，或者卫生间地漏在渗水，几乎每个家庭都遇到过。

客厅装固定监控拍不清灶台旋钮刻度、窗锁锁舌和书桌底角落，全屋常开摄像头也会带来隐私压力。另一方面，让家用机器人直接去拧燃气阀或拔 220V 插头风险极高，误触反而容易引发次生事故。

「临门一巡（LastCheck）」把这件事收口得干净克制：离家或睡前按一次指令，机器人零改装绕屋复核 4 处高/低混合点位。每到一点先刹停沉降，拍下 1080p 原图并在本地与首日安全基线比对，回传带对照图、红框和三态结论的复核回执。发现异常只闪灯、播报并通知主人，绝不触碰危险物理开关。

[插图 1：assets/dual_height_patrol.jpg — 日光公寓全屋双高度剖面：T1 Pro 100 cm 轮足平视厨房灶台与 46 cm 四足钻入 58 cm 书桌底]

二、与常见居家核查方式对比

对比项｜临门一巡 LastCheck｜固定监控摄像头｜单高度双足巡检｜机械臂关阀/拔插头
新增硬件成本｜¥0（纯软件）｜¥300–¥1,000 + 布线｜¥0｜高改装成本与维护费
高台灶台/窗锁｜T1 1.00 m 轮足平视｜远距俯拍易糊｜支持｜支持
58 cm 书桌底｜T1 46 cm 四足开颈灯钻入｜死角完全拍不到｜机身过高进不去｜机身过高或易剐蹭
隐私与安全边界｜按需单帧本地比对，只提醒不乱碰｜全天常开录像｜依赖具体实现｜带电/明火误触风险高
机型生态兼容｜T1 Pro + Q1 双机完整适配｜独立设备｜单机｜非标改装

三、单次 60 秒双高度巡检怎么完成

1. 高台平视：1.00 m 轮足停稳拍灶台与窗锁
复核厨房燃气灶（0.96 m）和阳台推拉窗（1.02 m）时，T1 Pro 通过 BIPED_LOCOMOTION_WBC (300) 调整站姿高度，在安全距离平视对准旋钮与锁舌。到点先制动归零，等 IMU 角速度连续低于 0.05 rad/s 满 400 ms 再抓拍原图，消除行走抖动，本地红框标出偏转旋钮或未落锁舌。

[插图 2：assets/sim_kitchen_diff.jpg — T1 Pro 1.00 m 轮足停稳抓拍厨房灶台，红框标出旋钮偏转与火焰差异]

2. 低姿钻入：46 cm 四足开颈灯探 58 cm 书桌底
常见书桌下沿净空约 58 cm。T1 Pro 执行 BIPED_TO_QUADRUPED (20) 降身为 46 cm 四足（保留 12 cm 净空裕度），同步打开 SetNeckLight 颈灯钻入桌底拍清插排红灯，核对完成后退回桌沿外再切回轮足起身，避免碰头。卫生间地漏（0.44 m）同样以四足斜角补光复核地面渗水反光。

[插动图 1：assets/gif1_dual_height_patrol.gif — 动态演示：100 cm 轮足检出灶台隐患，随后变身 46 cm 四足开颈灯钻入 58 cm 书桌底识别红灯插排]
[插图 3：assets/sim_desk_crawl.jpg — 58 cm 书桌底特写：T1 Pro 46 cm 四足配 SetNeckLight 85% 停稳抓拍插排红灯]

四、Q1 探索版诚实兼容与三态责任边界

面对 58 cm 低矮桌底，不具备四足变身能力的 Q1 探索版不硬闯、也不盲猜。Q1 以 88 cm 静步双足（BIPED_QUIET_WALK = 1011）完成厨房灶台和阳台窗锁核查；行至书桌沿检测到净空不足，直接止步并输出 NEEDS_HUMAN_CHECK（零抓拍、不把盲区误报成安全）。

系统所有点位统一收口为三态回执：VERIFIED_SAFE（已核对安全）、ANOMALY_FLAGGED（附安全基线与实拍红框对照，闪灯语音并远程提醒）、NEEDS_HUMAN_CHECK（遮挡、过暗或低净空交回人工），全程不碰明火与强电开关。

[插动图 2：assets/gif2_q1_honest_stop_receipt.gif — 动态演示：Q1 探索版在 58 cm 书桌沿诚实止步转人工、展开工程抽屉查看协议流与四格复核回执单]
[插图 4：assets/sim_q1_stop.jpg — Q1 探索版 88 cm 桌沿止步与 NEEDS_HUMAN_CHECK 提示]
[插图 5：assets/sim_receipt.jpg — 离家安全复核回执单：四点安全基线与抓拍对照及零危险操作声明]

五、免登录 3D 交互复核台与工程架构

直接打开 https://lastcheck.thecode.blog（无需注册登录），可以切换 T1 Pro / Q1 两种机型，点击任意点位切换正常、隐患或遮挡状态，点击“开始临门一巡”观看轮足与四足切换、IMU 0.40 s 沉降条、红框对照卡、实时速度/高度波形和 aimdk_msgs 仿真调用流。

完整 MIT 开源代码与测试套件已公开在 https://github.com/ByKite/lastcheck-primebot，附件同时提供 6 页专家评审白皮书 PDF 与离线工程验证包 ZIP。

[插图 6：assets/sim_overview.jpg — 免登录 3D 交互复核台日光公寓全景与四点状态总览]
[插图 7：assets/sim_drawer.jpg — 工程抽屉：1.00 m 与 0.46 m 身高曲线、避开 0.20 m/s 死区的速度方波与 aimdk_msgs 协议流]
[插图 8：assets/fig1_architecture_safety_fsm.png — 双机型物理覆盖标尺、四阶段巡检流水线与五重硬安全熔断架构]
[插图 9：assets/fig2_benchmark_20cases_chart.png — 20 组 1080p 本地视觉基准实测报告（52/52 单测、20/20 判定、0/8 异常误判安全）]

六、成本、隐私与赛程一/二边界

全方案新增硬件费用 0 元；全部影像在端侧单帧解算，不上传云端视频流；实机通道默认关闭相机，须确认安全基线存在并通过取景区无人预检后才允许抓拍。赛程一已完成离线原型、OpenCV 基准、自动化单测和 3D 交互仿真台，真机物理联调与昼夜实拍安排在赛程二完成。
```

---

## 三、字段二：`计划用到哪些机器人（Q1/T1）能力`（对应表单 `work_field_计划用到哪些机器人（Q1/T1）能力`，控 2000 字内）

```text
一、官方 aimdk_msgs 接口与双机型约束（BOM ¥0）

工程契约对齐 QyroTech/qyro-t1-sdk 与 qyro-q1-sdk，全部通过离线 ROS2/MCP 自动化测试：
1. 输入源仲裁（SetMcInputSource）：注册专属源 lastcheck_patrol（优先级 35），支持同进程与跨进程 INPUTACTION_MODIFY (1002) 安全复用，严禁占用 rc、pnc、interaction、vr、app_proxy、coreon_fusion 六个内置源。
2. 形态与运动（SetMcAction & /aima/mc/locomotion/velocity）：T1 Pro 用 BIPED_LOCOMOTION_WBC (300) 调 1.00 m 站姿平视高点，遇 58 cm 书桌调用 BIPED_TO_QUADRUPED (20) 切 46 cm 四足（101/102）并退至桌沿外再执行 QUADRUPED_TO_BIPED (10) 起身；Q1 用静步双足 BIPED_QUIET_WALK (1011)（201 站姿，level 恒 0.0）并在 58 cm 桌沿止步转人工。巡航限速 0.26–0.55 m/s 跨越 0.20 m/s 死区，pitch_velocity 恒 0.0，配 1000 ms 看门狗。
3. 停稳沉降与单帧抓拍：到点零速维持满 400 ms 且 IMU（T1 /aima/hal/imu/torso/state，Q1 /aima/hal/imu/state）角速度 |ω| < 0.05 rad/s 才触发 1 fps CaptureJpegImage（T1 用 head_stereo_left，Q1 用 head_monocular_centra），曝光期晃动即弃帧；实机默认关闭相机，须校验基线存在并通过取景区无人预检。
4. 补光、提醒与五重熔断：T1 低姿调用 SetNeckLight 补光（Q1 自动跳过）；发现异常经 LedStripCommand 与 PlayTts 提示并输出回执，绝不碰开关。ToF < 0.45 m、倾角 > 12°、BMS 电量 < 15%、断流超时或急停，立即零速并切 DAMPING_DEFAULT (2)，如实回传阻尼确认结果。

二、赛程一离线验证数据（bash scripts/verify_all.sh 一键复现）

1. 自动化套件与 MCP：52/52 项 pytest 全部通过（覆盖输入源复用、T1 落点态 101/201、实机隐私门控与阻尼拒绝诚实回执）；JSON-RPC 2.0 stdio MCP 4 个工具（start_lastcheck_patrol、inspect_single_checkpoint、get_patrol_receipt、emergency_stop）全通；前端 3/3 单测与三端构建通过。
2. 20 组 1080p 本地 OpenCV 基准（19 组模拟拍摄 + 1 组离线回放，含视角抖动、±25 光照变化、遮挡、暗场与低净空）：掩膜背景 ORB+RANSAC 与 LK 光流配准（有效内点 613–926），精确判定 20/20，异常召回 8/8，异常误判安全（False-Safe）0/8，转人工召回 6/6，端侧 CPU 解码至判定均值 33.77 ms / 中位 36.86 ms，单帧平均 381.9 KB。
3. 代表样本：Case #07（T1 Pro 灶台）727 内点、34.4 ms、检出红框 [949, 431, 79, 113]；Case #16/#18/#20 暗场 7.4–9.0 ms 前置拒帧；Case #19（Q1 书桌底）capture_requested=false 零抓拍直转人工。

三、诚实边界与赛程二 W1–W4 真机联调计划

赛程一均为离线原型、合成基准与浏览器 3D 仿真，不含真机实拍。赛程二（12 月 29 日起）：
- W1：切换 --transport ros2 接入实体 rclpy 通道，映射原厂里程计与测距至 /lastcheck/odom、/lastcheck/tof，验证输入源仲裁与五重急停阻尼；
- W2：完成 T1 Pro 1.00 m 轮足与 46 cm 四足钻 58 cm 书桌实机动作链，校准 SetNeckLight 档位与 Q1 桌沿止步安全距离；
- W3：在真实家庭早/晚/阴天光照下录入安全基线，验证 4 点 1080p 单帧比对误报率与手机端远程回执推送；
- W4：完成 T1 Pro 与 Q1 双机全流程实机录屏验收，开源真机标定参数。
```

---

## 四、官网图片与附件清单（按正文位置依次上传）

1. **封面图**：`workspace/submission/assets/cover_1600x690.png`（已上传）
2. **演示视频链接**：`https://www.bilibili.com/video/BV1EVCQzqEKG`（已填报）
3. **字段一内嵌图文与动图（共 10 项）**：
   - 插图 1：`assets/dual_height_patrol.jpg`
   - 插图 2：`assets/sim_kitchen_diff.jpg`
   - 插动图 1：`assets/gif1_dual_height_patrol.gif`（0.93 MB）
   - 插图 3：`assets/sim_desk_crawl.jpg`
   - 插动图 2：`assets/gif2_q1_honest_stop_receipt.gif`（0.77 MB）
   - 插图 4：`assets/sim_q1_stop.jpg`
   - 插图 5：`assets/sim_receipt.jpg`
   - 插图 6：`assets/sim_overview.jpg`
   - 插图 7：`assets/sim_drawer.jpg`
   - 插图 8：`assets/fig1_architecture_safety_fsm.png`
   - 插图 9：`assets/fig2_benchmark_20cases_chart.png`
   *(注：正文按需插入上述 11 项视觉资产，其中 2 张交互动图 + 9 张高清静图/工程图。)*
4. **附件上传（2 份）**：
   - `workspace/submission/临门一巡LastCheck_专家评审与工程落地白皮书.pdf`（6 页，3.3 MB）
   - `workspace/submission/临门一巡LastCheck_开源工程与验证包.zip`（MIT 开源工程与离线验证包）
5. **开发说明**：方案定义、双形态安全状态机、本地 OpenCV 基线比对、3D 仿真台及自动化测试均由参赛者本人主导设计实现；开发期间局部借助 Gemini 查询官方 SDK 接口定义、补全测试样板与辅助梳理文稿结构。
