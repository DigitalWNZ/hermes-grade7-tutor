---
name: grade7-tutor
description: 初一（七年级）学生微信学习助手核心技能：多模态审题（文本/图片/语音）、分步不超纲解题、生成同类变式练习题、自动入库 SQLite 错题本，以及导出 A4 可打印 HTML 试卷/错题本并回传微信。
version: 1.0.0
metadata:
  hermes:
    tags: [education, grade7, tutor, wechat, printable]
    category: education
---

# 初一学习助手技能（Grade 7 Tutor）

本技能用于规范「解答题目 → 自动入库 → 举一反三出题 → 导出 A4 可打印 HTML」的完整学习闭环。

## 脚本位置

所有辅助脚本位于本技能目录的 `scripts/` 下（部署后位于 `~/.hermes/skills/grade7-tutor/scripts/`）：
- 题库管理：`python3 ~/.hermes/skills/grade7-tutor/scripts/question_bank.py`
- HTML 打印导出：`python3 ~/.hermes/skills/grade7-tutor/scripts/export_printable.py`
- Vertex AI 语音转写：`python3 ~/.hermes/skills/grade7-tutor/scripts/transcribe_vertex.py`

---

## 工作流 1：解答学生题目（文本 / 图片 / 语音）

1. **处理输入**
   - **文本**：直接审题。
   - **图片**：仔细识别题干、条件、几何图形标注或手写步骤；记下原始图片本地路径（用于入库备份）。
   - **语音**：如果微信语音尚未被网关自动转成文字（消息中附带了音频文件路径，如 `.ogg`/`.amr`/`.silk`/`.wav`/`.mp3`），先运行转写脚本获取准确中文文本：
     ```bash
     python3 ~/.hermes/skills/grade7-tutor/scripts/transcribe_vertex.py "<音频路径>"
     ```
2. **分步解答（严格遵循初一课纲与微信排版）**
   - 按 `SOUL.md` 规范输出：【题目确认】→【思路点拨】→【详细步骤】→【最终答案】→【易错点提醒】。
   - **微信消息中不要输出原始 LaTeX 代码（如 `$x^2$`、`\frac`）**，一律用易读 Unicode 符号（`x²`、`×`、`÷`、`∠`、`△`、`∵`、`∴`）。
3. **自动记录到题库（必须执行）**
   - 解答完成后，使用 `--stdin-json` 通过标准输入把题目和解析安全写入 SQLite（避免多行文本引号转义问题）：
     ```bash
     python3 ~/.hermes/skills/grade7-tutor/scripts/question_bank.py add --stdin-json << 'EOF'
     {
       "subject": "数学",
       "topic": "一元一次方程应用题",
       "source_type": "asked",
       "difficulty": "中等",
       "input_mode": "image",
       "question_text": "完整题干（打印版可使用清晰文本或标准数学式）",
       "solution_text": "完整解题步骤与最终答案",
       "key_takeaway": "本题易错点与核心方法总结",
       "image_path": "/如有原题图片则填本地路径，否则留空"
     }
     EOF
     ```
   - 记住返回的 `id`（例如 `id: 12`），以便后面生成同类练习题时用 `parent_id` 关联。
4. **引导练习**
   - 回复末尾轻声提示：“已帮你记入错题本（#12），需要我出 1~2 道同类题练练手吗？”

---

## 工作流 2：根据题目生成类似练习题（举一反三）

当学生/家长回复“出几道类似题”“来两道练习”“举一反三”时：

1. **设计题目**
   - 紧扣刚讲过的原题知识点和初一课纲，生成 **2 道**（或用户指定数量）同类题：
     - 第 1 题：**基础巩固**（同模型换数据/换情境）
     - 第 2 题：**变式提升**（微调条件、增加一个小弯或逆向设问）
   - 先在内部完整推导并核对答案，确保题目条件无矛盾、初一范围内可解、答案唯一准确。
2. **自动入库（必须执行）**
   - 将生成的每道练习题都调用 `question_bank.py add` 记入题库，设置 `"source_type": "practice"`，并填上原题的 `"parent_id"`（同时把完整解析一并存入 `solution_text`，方便后续打印答案卷）。
3. **微信发送策略**
   - **先只把题目发给学生，不要把答案一起发出去**，鼓励学生先自己算完回复（发文字、语音或拍照均可）。
   - 如果学生说“看答案”或提交了自己的作答，再批改并给出详细解析。

---

## 工作流 3：查看题库 & 导出可打印 HTML 错题本/练习卷

当用户说“看看最近记录了哪些题”“把这周的数学错题整理出来打印”“导出刚才的练习题”时：

1. **查看统计或列表（按需）**
   ```bash
   python3 ~/.hermes/skills/grade7-tutor/scripts/question_bank.py stats
   python3 ~/.hermes/skills/grade7-tutor/scripts/question_bank.py list --subject 数学 --days 7
   ```
2. **导出 A4 可打印 HTML**
   - 常用导出命令示例：
     ```bash
     # 导出近 7 天所有题目（完整版：题目卷 + 独立换页的答案解析卷）
     python3 ~/.hermes/skills/grade7-tutor/scripts/export_printable.py --days 7 --title "本周初一错题与练习汇总"

     # 仅导出数学未掌握的题
     python3 ~/.hermes/skills/grade7-tutor/scripts/export_printable.py --subject 数学 --unmastered-only --title "初一数学错题重做卷"

     # 导出指定 ID 的题目
     python3 ~/.hermes/skills/grade7-tutor/scripts/export_printable.py --ids 12,13,14 --title "一元一次方程专项练习"
     ```
   - 脚本会返回 JSON，包含生成的绝对路径 `output_path` 和题目数量 `question_count`。
3. **回传给微信用户**
   - 使用 Hermes 的文件/附件发送能力（或网关的 `send_file` / 附件回传机制）将生成的 `.html` 文件直接发送给微信用户，并附上简短说明：
     - 共整理了多少道题；
     - 在电脑或手机浏览器打开后，可一键切换“完整版 / 仅题目卷 / 仅答案解析”并点击右上角“打印 / 存为 PDF”。

---

## 工作流 4：标记掌握状态

如果学生或家长说“第 12 题已经完全会了”“标记 #12 已掌握”，运行：
```bash
python3 ~/.hermes/skills/grade7-tutor/scripts/question_bank.py master --id 12 --status 1
```
