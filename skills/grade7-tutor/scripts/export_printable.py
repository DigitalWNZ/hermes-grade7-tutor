#!/usr/bin/env python3
"""
初一学习助手 HTML 错题本 / 练习卷导出工具
生成自包含、适配 A4 打印的精美 HTML 文件：
- 支持原题图片 base64 内嵌（单个 HTML 文件发微信即可离线打开）
- 支持 KaTeX 自动渲染数学公式（离线优雅降级）
- 顶部交互式工具栏（打印时自动隐藏）：一键打印、切换“完整版/仅题目卷/仅答案卷”、调整答题留白
- 打印时自动分页：前半部分为“题目练习卷（留作答空间）”，后半部分换页为“参考答案与详细解析”
"""

import argparse
import base64
import datetime
import html
import json
import mimetypes
import os
import sqlite3
import sys
from pathlib import Path

DEFAULT_DATA_DIR = Path.home() / ".hermes" / "data" / "grade7_tutor"
DEFAULT_DB_PATH = Path(os.environ.get("GRADE7_TUTOR_DB", DEFAULT_DATA_DIR / "questions.db"))
DEFAULT_EXPORT_DIR = DEFAULT_DATA_DIR / "exports"


def image_to_data_uri(image_path: str) -> str:
    if not image_path:
        return ""
    p = Path(image_path)
    if not p.is_file():
        return ""
    mime, _ = mimetypes.guess_type(str(p))
    mime = mime or "image/jpeg"
    data = base64.b64encode(p.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{data}"


def format_multiline(text: str) -> str:
    escaped = html.escape(text.strip())
    return escaped.replace("\n", "<br>")


def fetch_questions(args: argparse.Namespace) -> list[dict]:
    db_path = Path(args.db)
    if not db_path.is_file():
        return []

    clauses = []
    params = []

    if args.ids:
        id_list = [int(x.strip()) for x in args.ids.split(",") if x.strip().isdigit()]
        if id_list:
            placeholders = ",".join("?" for _ in id_list)
            clauses.append(f"id IN ({placeholders})")
            params.extend(id_list)
    if args.subject:
        clauses.append("subject = ?")
        params.append(args.subject)
    if args.topic:
        clauses.append("topic LIKE ?")
        params.append(f"%{args.topic}%")
    if args.source_type:
        clauses.append("source_type = ?")
        params.append(args.source_type)
    if args.unmastered_only:
        clauses.append("mastered = 0")
    if args.days:
        since = (datetime.datetime.now() - datetime.timedelta(days=args.days)).strftime(
            "%Y-%m-%d 00:00:00"
        )
        clauses.append("created_at >= ?")
        params.append(since)
    if args.from_date:
        clauses.append("created_at >= ?")
        params.append(f"{args.from_date} 00:00:00")
    if args.to_date:
        clauses.append("created_at <= ?")
        params.append(f"{args.to_date} 23:59:59")

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            f"SELECT * FROM questions {where_sql} ORDER BY id ASC", params
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def render_html(questions: list[dict], title: str, subtitle: str, mode: str) -> str:
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    subjects = sorted({q["subject"] for q in questions})
    subjects_label = " / ".join(subjects) if subjects else "综合"

    question_cards = []
    answer_cards = []

    for idx, q in enumerate(questions, start=1):
        source_badge = "原题整理" if q["source_type"] == "asked" else "同类练习"
        source_cls = "badge-asked" if q["source_type"] == "asked" else "badge-practice"
        topic_html = (
            f'<span class="badge badge-topic">{html.escape(q["topic"])}</span>'
            if q["topic"]
            else ""
        )
        diff_html = f'<span class="badge badge-diff">{html.escape(q["difficulty"])}</span>'
        date_short = q["created_at"][:10]

        img_html = ""
        data_uri = image_to_data_uri(q.get("image_path", ""))
        if data_uri:
            img_html = (
                f'<div class="q-image-wrap">'
                f'<img src="{data_uri}" alt="原题图片" class="q-image">'
                f"</div>"
            )

        q_card = f"""
        <article class="card question-card">
          <div class="card-header">
            <div class="card-num">第 {idx} 题 <span class="qid">(#{q["id"]})</span></div>
            <div class="badges">
              <span class="badge badge-subject">{html.escape(q["subject"])}</span>
              <span class="badge {source_cls}">{source_badge}</span>
              {topic_html}
              {diff_html}
              <span class="q-date">{date_short}</span>
            </div>
          </div>
          <div class="q-body">{format_multiline(q["question_text"])}</div>
          {img_html}
          <div class="answer-workspace">
            <div class="workspace-label">解 / 答：</div>
            <div class="workspace-lines"></div>
          </div>
        </article>
        """
        question_cards.append(q_card)

        takeaway_html = ""
        if q.get("key_takeaway"):
            takeaway_html = f"""
            <div class="takeaway-box">
              <strong>💡 易错点与方法总结：</strong>{format_multiline(q["key_takeaway"])}
            </div>
            """

        a_card = f"""
        <article class="card answer-card">
          <div class="card-header">
            <div class="card-num">第 {idx} 题解析 <span class="qid">(#{q["id"]})</span></div>
            <div class="badges">
              <span class="badge badge-subject">{html.escape(q["subject"])}</span>
              {topic_html}
            </div>
          </div>
          <div class="a-body">{format_multiline(q["solution_text"] or "（暂无解析）")}</div>
          {takeaway_html}
        </article>
        """
        answer_cards.append(a_card)

    initial_body_class = f"mode-{mode}"

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{html.escape(title)}</title>
  <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css" crossorigin="anonymous">
  <script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.js" crossorigin="anonymous"></script>
  <script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/contrib/auto-render.min.js" crossorigin="anonymous"
          onload="if (window.renderMathInElement) {{ renderMathInElement(document.body, {{ delimiters: [{{left: '$$', right: '$$', display: true}}, {{left: '$', right: '$', display: false}}, {{left: '\\\\(', right: '\\\\)', display: false}}, {{left: '\\\\[', right: '\\\\]', display: true}}] }}); }}"></script>
  <style>
    :root {{
      --ink: #1f2937;
      --muted: #6b7280;
      --border: #d1d5db;
      --accent: #2563eb;
      --bg: #f3f4f6;
      --workspace-height: 110px;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      padding: 0;
      font-family: "PingFang SC", "Microsoft YaHei", "Noto Sans SC", -apple-system, sans-serif;
      color: var(--ink);
      background: var(--bg);
      line-height: 1.7;
      font-size: 14.5px;
    }}
    .toolbar {{
      position: sticky;
      top: 0;
      z-index: 100;
      background: #111827;
      color: #fff;
      padding: 10px 20px;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      box-shadow: 0 2px 8px rgba(0,0,0,0.15);
    }}
    .toolbar-group {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 8px;
    }}
    .toolbar button {{
      border: 1px solid rgba(255,255,255,0.25);
      background: rgba(255,255,255,0.1);
      color: #fff;
      padding: 6px 12px;
      border-radius: 6px;
      cursor: pointer;
      font-size: 13px;
    }}
    .toolbar button:hover {{ background: rgba(255,255,255,0.2); }}
    .toolbar button.active {{ background: var(--accent); border-color: var(--accent); }}
    .toolbar button.print-btn {{ background: #10b981; border-color: #10b981; font-weight: 600; }}

    .page-container {{
      max-width: 210mm;
      margin: 20px auto;
      background: #fff;
      padding: 18mm 16mm;
      box-shadow: 0 4px 20px rgba(0,0,0,0.08);
      border-radius: 6px;
    }}
    .paper-header {{
      text-align: center;
      border-bottom: 2px solid #111827;
      padding-bottom: 12px;
      margin-bottom: 18px;
    }}
    .paper-header h1 {{
      margin: 0 0 6px 0;
      font-size: 22px;
      letter-spacing: 1px;
    }}
    .paper-meta {{
      font-size: 13px;
      color: var(--muted);
      display: flex;
      justify-content: center;
      flex-wrap: wrap;
      gap: 16px;
    }}
    .student-line {{
      margin-top: 10px;
      font-size: 13.5px;
      display: flex;
      justify-content: center;
      gap: 28px;
    }}
    .section-title {{
      font-size: 17px;
      font-weight: 700;
      border-left: 4px solid var(--accent);
      padding-left: 10px;
      margin: 20px 0 14px 0;
    }}
    .card {{
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 12px 15px;
      margin-bottom: 14px;
      break-inside: avoid;
      page-break-inside: avoid;
    }}
    .card-header {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 6px;
      margin-bottom: 8px;
      border-bottom: 1px dashed #e5e7eb;
      padding-bottom: 6px;
    }}
    .card-num {{ font-weight: 700; font-size: 15px; }}
    .qid {{ font-weight: 400; font-size: 12px; color: var(--muted); }}
    .badges {{ display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }}
    .badge {{
      font-size: 11.5px;
      padding: 1px 7px;
      border-radius: 999px;
      border: 1px solid #d1d5db;
    }}
    .badge-subject {{ background: #eff6ff; color: #1d4ed8; border-color: #bfdbfe; }}
    .badge-asked {{ background: #fef3c7; color: #92400e; border-color: #fde68a; }}
    .badge-practice {{ background: #ecfdf5; color: #065f46; border-color: #a7f3d0; }}
    .badge-topic {{ background: #f3f4f6; color: #374151; }}
    .badge-diff {{ background: #fdf2f8; color: #9d174d; border-color: #fbcfe8; }}
    .q-date {{ font-size: 11.5px; color: var(--muted); }}

    .q-body, .a-body {{
      font-size: 14.5px;
      word-break: break-word;
    }}
    .q-image-wrap {{
      margin-top: 10px;
      text-align: left;
    }}
    .q-image {{
      max-width: 100%;
      max-height: 260px;
      border: 1px solid #e5e7eb;
      border-radius: 6px;
      object-fit: contain;
    }}
    .answer-workspace {{
      margin-top: 10px;
      padding-top: 6px;
      border-top: 1px dotted #d1d5db;
    }}
    .workspace-label {{
      font-size: 12.5px;
      color: var(--muted);
    }}
    .workspace-lines {{
      height: var(--workspace-height);
      background-image: repeating-linear-gradient(
        to bottom,
        transparent,
        transparent 27px,
        #e5e7eb 27px,
        #e5e7eb 28px
      );
    }}
    .takeaway-box {{
      margin-top: 10px;
      padding: 8px 12px;
      background: #fffbeb;
      border-left: 3px solid #f59e0b;
      border-radius: 4px;
      font-size: 13.5px;
    }}
    .answers-section {{
      page-break-before: always;
      break-before: page;
    }}

    /* View modes */
    body.mode-questions-only .answers-section {{ display: none; }}
    body.mode-answers-only .questions-section {{ display: none; }}
    body.mode-answers-only .answers-section {{ page-break-before: auto; break-before: auto; }}

    @page {{
      size: A4 portrait;
      margin: 14mm 12mm;
    }}
    @media print {{
      body {{ background: #fff; }}
      .toolbar {{ display: none !important; }}
      .page-container {{
        max-width: none;
        margin: 0;
        padding: 0;
        box-shadow: none;
        border-radius: 0;
      }}
      .card {{ border-color: #9ca3af; }}
    }}
  </style>
</head>
<body class="{initial_body_class}">
  <div class="toolbar">
    <div class="toolbar-group">
      <strong>📚 初一错题本打印预览</strong>
      <button id="btn-both" class="{'active' if mode == 'both' else ''}" onclick="setMode('both')">完整版（题目+解析）</button>
      <button id="btn-questions-only" class="{'active' if mode == 'questions-only' else ''}" onclick="setMode('questions-only')">仅题目卷（重做）</button>
      <button id="btn-answers-only" class="{'active' if mode == 'answers-only' else ''}" onclick="setMode('answers-only')">仅答案解析</button>
    </div>
    <div class="toolbar-group">
      <span style="font-size:12.5px;color:#d1d5db;">答题留白：</span>
      <button onclick="setSpace('60px')">紧凑</button>
      <button onclick="setSpace('110px')">标准</button>
      <button onclick="setSpace('180px')">宽裕</button>
      <button class="print-btn" onclick="window.print()">🖨️ 打印 / 存为 PDF</button>
    </div>
  </div>

  <main class="page-container">
    <header class="paper-header">
      <h1>{html.escape(title)}</h1>
      <div class="paper-meta">
        <span>学科：{html.escape(subjects_label)}</span>
        <span>共 {len(questions)} 题</span>
        <span>{html.escape(subtitle)}</span>
        <span>生成时间：{now_str}</span>
      </div>
      <div class="student-line">
        <span>姓名：____________</span>
        <span>日期：____________</span>
        <span>订正/掌握情况：____________</span>
      </div>
    </header>

    <section class="questions-section">
      <div class="section-title">一、题目练习卷</div>
      {''.join(question_cards)}
    </section>

    <section class="answers-section">
      <div class="section-title">二、参考答案与详细解析</div>
      {''.join(answer_cards)}
    </section>
  </main>

  <script>
    function setMode(mode) {{
      document.body.className = 'mode-' + mode;
      ['both', 'questions-only', 'answers-only'].forEach(function(m) {{
        var btn = document.getElementById('btn-' + m);
        if (btn) btn.classList.toggle('active', m === mode);
      }});
    }}
    function setSpace(px) {{
      document.documentElement.style.setProperty('--workspace-height', px);
    }}
  </script>
</body>
</html>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="导出初一错题本/练习卷（可打印 HTML）")
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH), help="SQLite 数据库路径")
    parser.add_argument("--subject", help="按学科筛选")
    parser.add_argument("--topic", help="按知识点关键词筛选")
    parser.add_argument("--source-type", choices=["asked", "practice"], help="按来源筛选")
    parser.add_argument("--days", type=int, help="最近 N 天")
    parser.add_argument("--from-date", help="起始日期 YYYY-MM-DD")
    parser.add_argument("--to-date", help="结束日期 YYYY-MM-DD")
    parser.add_argument("--ids", help="指定题目 ID（逗号分隔，如 1,2,5）")
    parser.add_argument("--unmastered-only", action="store_true", help="仅导出未掌握的题")
    parser.add_argument("--title", default="初一学习错题本与同类练习卷", help="试卷标题")
    parser.add_argument(
        "--mode",
        default="both",
        choices=["both", "questions-only", "answers-only"],
        help="默认展示模式",
    )
    parser.add_argument("--output", default="", help="输出 HTML 文件路径")
    args = parser.parse_args()

    questions = fetch_questions(args)
    if not questions:
        print(json.dumps({"ok": False, "error": "没有找到符合条件的题目记录"}, ensure_ascii=False))
        sys.exit(1)

    parts = []
    if args.days:
        parts.append(f"近 {args.days} 天")
    if args.from_date or args.to_date:
        parts.append(f"{args.from_date or ''} ~ {args.to_date or ''}")
    if args.unmastered_only:
        parts.append("仅未掌握")
    subtitle = " | ".join(parts) if parts else "全部精选记录"

    if args.output:
        out_path = Path(args.output).expanduser()
    else:
        DEFAULT_EXPORT_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        subj_tag = args.subject or "all"
        out_path = DEFAULT_EXPORT_DIR / f"grade7_{subj_tag}_{stamp}.html"

    out_path.parent.mkdir(parents=True, exist_ok=True)
    html_content = render_html(questions, args.title, subtitle, args.mode)
    out_path.write_text(html_content, encoding="utf-8")

    print(
        json.dumps(
            {
                "ok": True,
                "output_path": str(out_path.resolve()),
                "question_count": len(questions),
                "title": args.title,
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
