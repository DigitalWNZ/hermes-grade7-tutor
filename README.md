# Hermes 初一微信学习助手（Grade 7 Tutor）

基于 **Hermes Agent** + **Google Cloud Vertex AI (`gemini-4-neon`, `location=global`)** + **个人微信 (`Weixin`)** 构建的初一全科学习辅导机器人。

## 功能亮点

1. **接入个人微信**：通过 Hermes 原生 `Weixin` 网关（iLink Bot API 长轮询，无需公网 IP / 域名），终端扫码即可上线。
2. **多模态审题（文本 / 拍照图片 / 语音）**：
   - 支持直接发文字、拍作业/试卷照片（多模态识图）、发微信语音（通过 Vertex AI `gemini-4-neon` 精准转写中文题目）。
   - 严格贴合初一（七年级）课纲，绝不超纲；微信消息自动使用易读 Unicode 数学符号排版（无原始 LaTeX 乱码）。
   - 结构化讲解：【题目确认】→【思路点拨】→【详细步骤】→【最终答案】→【易错点提醒】。
3. **举一反三（同类练习题）**：
   - 根据刚讲过的题目自动生成 2 道梯度练习题（基础巩固 + 变式提升），先发题目不发答案，等学生做完再批改。
4. **自动记录与 A4 打印导出（HTML）**：
   - 所有问过的原题、AI 生成的同类题、原题图片自动存入本地 SQLite 数据库（`~/.hermes/data/grade7_tutor/questions.db`）。
   - 微信里说一句“把这周的数学题整理出来打印”，自动导出单个自包含 `.html` 文件：
     - 浏览器打开即可一键打印 / 存为 PDF（A4 排版，题目卷与答案解析卷自动分页）；
     - 支持切换「完整版 / 仅题目卷（留答题空白线）/ 仅答案解析」，并可调整留白高度；
     - 原题照片已 base64 内嵌，发到微信/手机离线打开也不会丢图。

## 目录结构

```text
hermes-grade7-tutor/
├── SOUL.md                                      # 初一助教人设与微信排版规范
├── config.yaml.template                         # Vertex AI (gemini-4-neon, global) 配置模板
├── install_to_hermes.sh                         # 一键同步配置与技能到 ~/.hermes/
└── skills/grade7-tutor/
    ├── SKILL.md                                 # 教学/出题/入库/导出工作流定义
    └── scripts/
        ├── question_bank.py                     # SQLite 题库增删查改与统计
        ├── export_printable.py                  # A4 可打印 HTML 错题本导出器
        └── transcribe_vertex.py                 # Google Cloud Vertex AI 语音转写脚本
```

## 快速启动步骤（新机器一键部署）

```bash
git clone https://github.com/DigitalWNZ/hermes-grade7-tutor.git
cd hermes-grade7-tutor
./bootstrap.sh
```

`bootstrap.sh` 会自动安装 Hermes Agent、微信网关依赖、部署 `SOUL.md` 与 `grade7-tutor` 技能，并配置好 Google Cloud Vertex AI（默认 `google/gemini-4-neon`、`cloud-llm-preview1`、`global`；可通过环境变量 `VERTEX_PROJECT_ID=gcr-evalution-hub ./bootstrap.sh` 覆盖）。

### 1. Google Cloud 认证（ADC）
确保本机已完成 Google Cloud 认证，且当前账号对 `cloud-llm-preview1`（或 `gcr-evalution-hub`）有 Vertex AI 调用权限：
```bash
gcloud auth application-default login
```
如需切换 GCP Project，运行 `hermes config set vertex.project_id gcr-evalution-hub` 即可。

### 2. 绑定个人微信（扫码登录）
在终端运行微信网关配置向导，选择 `Weixin` 并用手机微信扫码确认：
```bash
hermes gateway setup
```

### 3. 启动并设为后台常驻
```bash
hermes gateway install
hermes gateway restart
```

### 4. 错题本数据备份与跨机迁移
```bash
# 旧机器打包 SQLite 题库与原题照片
./backup_data.sh backup

# 新机器一键恢复
./backup_data.sh restore grade7_tutor_backup_YYYYMMDD_HHMMSS.tar.gz
```

## 常用微信指令示例

- 直接发一道题（文字 / 拍题照片 / 语音）→ 自动详细分步解答并记入错题本
- “出两道类似的题练练手” → 生成基础 + 变式两道题并记入题库
- “看看最近记录了多少道题” → 统计各学科原题与练习题数量
- “把这周的数学错题导出打印” → 生成 A4 可打印 HTML 文件并回传微信
- “第 3 题我已经完全掌握了” → 标记 `#3` 为已掌握，后续导出“仅未掌握”时自动过滤
