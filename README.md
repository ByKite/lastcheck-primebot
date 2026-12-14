# 临门一巡（LastCheck）：双高度全屋安全复核官

> 启元星计划暨首届创作者大赛 ·「安全看护」方向参赛原型  
> 适配机型：T1 Pro（主力双形态） / Q1 探索版（兼容并在低矮盲区诚实转人工） · 硬件改造成本：¥0

出门锁门后常会回头想：燃气灶关了没有、阳台推拉窗扣紧了吗、书桌底下那个总开关插排拔了没、卫生间地漏有没有渗水。装一堆固定摄像头既拍不到橱柜台面和桌底死角，也让人对客厅常开监控不舒服。

**临门一巡（LastCheck）**把这个问题收口成一件事：出门前或睡前按一次指令，机器人按固定路线绕屋巡查 4 处高频隐患点，每到一处先彻底刹停、等机身稳定后再拍 1080p 单帧原图，与用户首日确认的安全基线图做本地比对，最后发出一份带对照图和红框的复核回执。

**在线 3D 交互复核台**：[`https://lastcheck.thecode.blog`](https://lastcheck.thecode.blog)  
**演示视频（B 站）**：[`https://www.bilibili.com/video/BV1EVCQzqEKG`](https://www.bilibili.com/video/BV1EVCQzqEKG)（免登录、纯前端本地运行，可自由注入隐患、切换 T1 Pro / Q1 机型并展开右侧工程抽屉查看 ROS2 报文与运动曲线）

![临门一巡双高度全屋安全复核场景](submission/assets/cover_1600x690.jpg)

---

## 核心设计

### 1. 同一台机器完成高台平视与桌底钻入

家用安全复核最容易踩空的地方在高度差。厨房灶台和阳台窗锁都在 1 米上下，书桌底下的多口插排和地漏区域则贴近地面，书桌下方净空通常只有 58 cm。

- **T1 Pro 双形态**：检查厨房灶台（0.96 m）和阳台窗锁（1.02 m）时，保持 **100 cm 轮足 WBC 站姿**（`BIPED_LOCOMOTION_WBC = 300`），通过 `level` 高度微调平视拍清旋钮刻度和窗锁；前往 58 cm 净空的书桌底（0.44 m）和卫生间地漏（0.44 m）前，调用 `BIPED_TO_QUADRUPED (20)` 平滑降为 **46 cm 四足低姿**，打开颈部补光灯（`SetNeckLight`）钻入桌底拍清插排电源灯，退出桌底到安全桌沿后再起身。
- **Q1 探索版诚实兼容**：Q1 以 88 cm 静步双足（`BIPED_QUIET_WALK = 1011`）完成高处点位核查；到达 58 cm 书桌前，运行时检测到机身高度 `0.88 m > 0.58 m`，在桌沿安全位置提前止步，直接回传 `NEEDS_HUMAN_CHECK`（`UNREACHABLE_LOW_CLEARANCE`），既不硬闯，也不猜测安全。

| 巡检点位 | 视角高度 | 净空高度 | T1 Pro 执行方式 | Q1 探索版行为 |
| :--- | :---: | :---: | :--- | :--- |
| 1. 厨房燃气灶旋钮 | 0.96 m | 2.20 m | 轮足 WBC（`level +0.35`）+ 颈灯 70% | 88 cm 静步双足正常复核 |
| 2. 阳台推拉窗锁扣 | 1.02 m | 2.20 m | 轮足 WBC（`level +0.45`）+ 颈灯 35% | 88 cm 静步双足正常复核 |
| 3. 书桌底多口插排 | 0.44 m | 0.58 m | 切四足 46 cm 钻入 + 颈灯 95% | 桌沿止步，诚实报 `NEEDS_HUMAN_CHECK` |
| 4. 卫生间地漏区域 | 0.44 m | 1.40 m | 切四足 46 cm 斜角补光 85% | 依曝光与纹理质量判定，暗角转人工 |

### 2. 停稳再拍，本地 OpenCV 基线比对

官方 `qyro-t1-sdk` / `qyro-q1-sdk` 规定线速度存在 `0.2 m/s` 死区，相机单帧抓拍接口 `CaptureJpegImage` 帧率为 1 fps。若边走边拍，滚转和抖动会直接糊掉旋钮刻度和窗缝细节。

本方案把移动和拍照拆开执行：
1. 航点间巡航速度限定在 `0.26–0.55 m/s`（避开死区），`pitch_velocity` 恒置 `0.0`，配有 `1000 ms` 速度看门狗。
2. 到点后发送零速指令，连续监测直至 `v = 0.00 m/s` 维持满 `400 ms` 且 IMU 角速度 `|ω| < 0.05 rad/s`，才调用 `CaptureJpegImage` 取 1080p 原图；曝光期间若再检测到机身晃动，作废本帧并交回人工。
3. 视觉引擎（[`vision_diff.py`](ros2_mcp/lastcheck/vision_diff.py)）先遮蔽中心待检区域，用背景 ORB 特征点 + RANSAC 单应性与 Lucas-Kanade 光流完成亚像素对齐，再以边框中位数抵消环境光漂移，最后结合梯度方向、红光 HSV 掩码和镜面高光区域给出三态判定：
   - `VERIFIED_SAFE`：可见区域与安全基线一致；
   - `ANOMALY_FLAGGED`：检测到旋钮偏转、窗缝开启、插排红灯亮起或积水反光，输出红框坐标、红灯闪烁（`LedStripCommand`）与语音/远程提醒；
   - `NEEDS_HUMAN_CHECK`：遇到过暗、遮挡、对准失败、基线异常或低净空无法进入，保守交回人工确认。

### 3. 安全与合规红线

- **只核对、不碰危险开关**：燃气阀、灶具旋钮、带电插排与窗户锁舌一律禁止机器人执行物理触碰（代码中通过 `FORBIDDEN_PHYSICAL_ACTUATIONS` 明确锁定）。
- **零硬件改造**：完全调用原厂 `aimdk_msgs` 服务与话题，硬件 BOM 成本为 ¥0。
- **硬件级安全熔断**：前向 ToF `< 0.45 m`、机身倾角 `> 12°`、电量 `< 15%`、遥测超时或机身双击急停，立即清零速度并切换 `DAMPING_DEFAULT (2)`，同时保留已完成点位的部分回执。
- **隐私与实机前置门控**：只在离家或睡前按需触发，仅拍摄 4 个固定家居设施点位，不涉及未成年人画面，不做医疗健康判断，不开启常驻视频流上传。实机模式默认关闭真实相机（需显式开启 `--enable-real-camera` 且同时具备有效 JPEG 基线图与取景区无人预检通过后，才允许调用 `CaptureJpegImage`）。

---

## 交互界面预览

| T1 Pro 四足钻入 58 cm 书桌底 + 颈灯补光抓拍 | Q1 探索版桌沿止步诚实转人工 |
| :---: | :---: |
| ![T1 Pro 四足钻桌底](submission/assets/sim_desk_crawl.jpg) | ![Q1 桌沿止步](submission/assets/sim_q1_stop.jpg) |

| 巡检完成回执单（基线 vs 仿真抓拍） | ROS2 运动曲线与 `aimdk_msgs` 实时日志 |
| :---: | :---: |
| ![离家安全复核回执单](submission/assets/sim_receipt.jpg) | ![工程抽屉与遥测](submission/assets/sim_drawer.jpg) |

---

## 本地实测指标与验证边界

所有后端结果均可在本地一键复现（`bash scripts/verify_all.sh`）：

| 验证项 | 实测结果 | 口径说明 |
| :--- | :--- | :--- |
| Python 自动化测试（`pytest`） | `52 / 52` 通过 | 覆盖官方接口契约、T1/Q1 能力边界、同进程及跨进程 `MODIFY (1002)` 输入源复用、官方形态落地态（`101`/`201`）、实机相机隐私预检、桌底撤出防撞、停稳门控、阻尼拒绝诚实回执与 MCP 协议 |
| 1080p JPEG 扰动基准（20 组） | 精确判定 `20 / 20` | 合成 `1920×1080` JPEG 样本（19 组模拟拍摄 + 1 组离线回放），含位姿抖动、亮度偏移、4 类隐患、遮挡暗光与 Q1 净空样本 |
| 疑似异常召回率 / 异常误判安全 | `8 / 8` · `0 / 8` 误判安全 | 策略优先防止将真实隐患误判为安全 |
| 转人工复核召回率 | `6 / 6` | 遮挡、暗光、低净空均准确退回 `NEEDS_HUMAN_CHECK` |
| CPU 处理耗时 / 平均 JPEG 体积 | 均值 `33.77 ms` · 中位 `36.86 ms` · `381.9 KB` | 解码至输出判定全程 CPU 耗时；当前帧字节数 / 1024（`Case #07` 灶台旋钮 +35°：内点 `727`、差分 `0.0207`、红框 `[949, 431, 79, 113]`、`34.4 ms`；`Case #19` Q1 桌底：`capture_requested=false`、`UNREACHABLE_LOW_CLEARANCE`） |
| 前端仿真状态机测试与构建 | `3 / 3` 通过 · `0` 报错 | 三端（1440 / 768 / 390）0 横向溢出、0 Console 报错、零外部运行时请求 |

**验证边界声明**：以上视觉基准跑在真实 OpenCV 1080p JPEG 编解码和配准管线上（详见 `ros2_mcp/e2e_diff_report.json`），浏览器页面使用 2.4× 交互时钟仿真（停稳门控保持真实 0.40 s）并与 Python 算法解耦演示。当前赛程一尚未进行实体 T1 Pro / Q1 真机联调，`/lastcheck/odom` 与 `/lastcheck/tof` 作为部署安装输入待赛程二对接实机 SLAM/测距节点，手机端远程推送与真机光照标定亦在赛程二推进。

---

## 仓库结构与一键复现

```text
lastcheck-primebot/
├── ros2_mcp/
│   ├── lastcheck/
│   │   ├── aimdk_schema.py       # 官方 qyro-t1-sdk / qyro-q1-sdk 话题、服务与枚举定义
│   │   ├── checkpoints.py        # 4 处家庭复核点位、三态定义与禁行物理动作集合
│   │   ├── vision_diff.py        # OpenCV ORB+LK 亚像素对齐与 ROI 差分判定引擎
│   │   ├── scenes.py             # 1080p 扰动实景 JPEG 生成器（用于离线基准测试）
│   │   ├── ros2_transport.py     # Fake 仿真与 rclpy ROS2 双传输适配器
│   │   ├── patrol_runtime.py     # 双形态巡检状态机、停稳门控、看门狗与安全熔断
│   │   ├── mcp_server.py         # 标准库 JSON-RPC 2.0 stdio MCP 服务（4 个工具）
│   │   └── bringup.py            # ROS2 节点启动入口
│   ├── scripts/verify_e2e_baseline_diff.py
│   ├── tests/test_lastcheck.py   # 52 项单元与集成测试
│   ├── docker/Dockerfile.ros2_humble
│   └── launch/lastcheck_bringup.launch.py
├── web/                          # Vite + React + TypeScript + Tailwind v4 + Three.js 仿真台
├── scripts/verify_all.sh         # 后端一键验收脚本
└── submission/                   # 专家评审白皮书 PDF、提交文案与可视化素材
```

### 1. 复现后端测试、1080p 视觉基准与 MCP 协议

```bash
bash scripts/verify_all.sh
```

脚本会依次执行 `pytest`（52 项）、20 组 1080p JPEG 扰动基准（输出至 `ros2_mcp/e2e_diff_report.json` 并校验 `false_safe_on_anomaly == 0`），以及 MCP stdio 握手与 4 工具调用检查。

### 2. 本地启动 3D 交互复核台

```bash
cd web
pnpm install
pnpm test
pnpm dev
```

### 3. 赛程二真机 ROS2 Humble 接入方式

在搭载官方 `aimdk_msgs` 的 ROS2 Humble 环境（或基于 `ros2_mcp/docker/Dockerfile.ros2_humble` 构建的镜像）中启动：

```bash
ros2 launch lastcheck_bringup.launch.py robot_model:=T1_PRO transport:=ros2
```

自定义运动输入源固定为 `lastcheck_patrol`（优先级 `35`），不与内置 `rc`、`pnc`、`interaction` 等源冲突；实机需将定位与前向测距话题映射至 `/lastcheck/odom` 与 `/lastcheck/tof`，真实相机默认关闭，确认安全基线与取景区无人预检钩子后再以 `--enable-real-camera` 启用。

---

## 开源许可与致谢

本项目采用 [MIT License](LICENSE) 开源。项目架构设计、核心算法与交互验证由作者主导完成，开发期部分样板代码与文档梳理使用 Gemini 辅助整理。
