#!/usr/bin/env python3
"""
初一学习助手本地题库管理工具（SQLite）
用于自动记录学生问过的原题、AI 生成的同类练习题，支持检索、统计与标记掌握状态。
"""

import argparse
import datetime
import json
import os
import shutil
import sqlite3
import sys
from pathlib import Path

DEFAULT_DATA_DIR = Path.home() / ".hermes" / "data" / "grade7_tutor"
DEFAULT_DB_PATH = Path(os.environ.get("GRADE7_TUTOR_DB", DEFAULT_DATA_DIR / "questions.db"))

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS questions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    subject TEXT NOT NULL DEFAULT '数学',
    topic TEXT NOT NULL DEFAULT '',
    source_type TEXT NOT NULL DEFAULT 'asked',   -- asked(原题求助) | practice(同类练习)
    parent_id INTEGER,
    difficulty TEXT NOT NULL DEFAULT '中等',     -- 基础 | 中等 | 提高
    input_mode TEXT NOT NULL DEFAULT 'text',     -- text | image | voice
    question_text TEXT NOT NULL,
    solution_text TEXT NOT NULL,
    key_takeaway TEXT NOT NULL DEFAULT '',
    image_path TEXT NOT NULL DEFAULT '',
    mastered INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_questions_created_at ON questions(created_at);
CREATE INDEX IF NOT EXISTS idx_questions_subject ON questions(subject);
CREATE INDEX IF NOT EXISTS idx_questions_source_type ON questions(source_type);
"""


def get_conn(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA_SQL)
    return conn


def copy_image_if_exists(image_src: str, db_path: Path) -> str:
    if not image_src:
        return ""
    src = Path(image_src).expanduser()
    if not src.is_file():
        return ""
    images_dir = db_path.parent / "images"
    images_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    dst = images_dir / f"q_{stamp}{src.suffix.lower() or '.jpg'}"
    shutil.copy2(src, dst)
    return str(dst)


def cmd_add(args: argparse.Namespace) -> None:
    db_path = Path(args.db)
    payload = {}
    if args.json_file:
        with open(args.json_file, "r", encoding="utf-8") as f:
            payload = json.load(f)
    elif args.stdin_json:
        payload = json.load(sys.stdin)

    question_text = (payload.get("question_text") or args.question or "").strip()
    solution_text = (payload.get("solution_text") or args.solution or "").strip()
    if not question_text:
        print(json.dumps({"error": "question_text is required"}, ensure_ascii=False))
        sys.exit(1)

    subject = (payload.get("subject") or args.subject or "数学").strip()
    topic = (payload.get("topic") or args.topic or "").strip()
    source_type = (payload.get("source_type") or args.source_type or "asked").strip()
    if source_type not in ("asked", "practice"):
        source_type = "asked"
    parent_id = payload.get("parent_id", args.parent_id)
    difficulty = (payload.get("difficulty") or args.difficulty or "中等").strip()
    input_mode = (payload.get("input_mode") or args.input_mode or "text").strip()
    key_takeaway = (payload.get("key_takeaway") or args.key_takeaway or "").strip()
    image_src = (payload.get("image_path") or args.image or "").strip()
    saved_image = copy_image_if_exists(image_src, db_path)

    created_at = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    with get_conn(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO questions (
                created_at, subject, topic, source_type, parent_id,
                difficulty, input_mode, question_text, solution_text,
                key_takeaway, image_path, mastered
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
            """,
            (
                created_at,
                subject,
                topic,
                source_type,
                parent_id,
                difficulty,
                input_mode,
                question_text,
                solution_text,
                key_takeaway,
                saved_image,
            ),
        )
        new_id = cur.lastrowid

    print(
        json.dumps(
            {
                "ok": True,
                "id": new_id,
                "created_at": created_at,
                "subject": subject,
                "topic": topic,
                "source_type": source_type,
                "image_path": saved_image,
                "db_path": str(db_path),
            },
            ensure_ascii=False,
        )
    )


def build_filters(args: argparse.Namespace):
    clauses = []
    params = []

    if getattr(args, "subject", None):
        clauses.append("subject = ?")
        params.append(args.subject)
    if getattr(args, "topic", None):
        clauses.append("topic LIKE ?")
        params.append(f"%{args.topic}%")
    if getattr(args, "source_type", None):
        clauses.append("source_type = ?")
        params.append(args.source_type)
    if getattr(args, "unmastered_only", False):
        clauses.append("mastered = 0")
    if getattr(args, "days", None):
        since = (datetime.datetime.now() - datetime.timedelta(days=args.days)).strftime(
            "%Y-%m-%d 00:00:00"
        )
        clauses.append("created_at >= ?")
        params.append(since)
    if getattr(args, "from_date", None):
        clauses.append("created_at >= ?")
        params.append(f"{args.from_date} 00:00:00")
    if getattr(args, "to_date", None):
        clauses.append("created_at <= ?")
        params.append(f"{args.to_date} 23:59:59")

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return where_sql, params


def cmd_list(args: argparse.Namespace) -> None:
    db_path = Path(args.db)
    where_sql, params = build_filters(args)
    limit = args.limit or 50

    with get_conn(db_path) as conn:
        rows = conn.execute(
            f"""
            SELECT id, created_at, subject, topic, source_type, parent_id,
                   difficulty, input_mode, question_text, mastered
            FROM questions
            {where_sql}
            ORDER BY id DESC
            LIMIT ?
            """,
            (*params, limit),
        ).fetchall()

    items = []
    for r in rows:
        preview = r["question_text"].replace("\n", " ")
        if len(preview) > 80:
            preview = preview[:80] + "..."
        items.append(
            {
                "id": r["id"],
                "created_at": r["created_at"],
                "subject": r["subject"],
                "topic": r["topic"],
                "source_type": r["source_type"],
                "parent_id": r["parent_id"],
                "difficulty": r["difficulty"],
                "input_mode": r["input_mode"],
                "mastered": bool(r["mastered"]),
                "question_preview": preview,
            }
        )

    print(json.dumps({"count": len(items), "items": items}, ensure_ascii=False, indent=2))


def cmd_search(args: argparse.Namespace) -> None:
    db_path = Path(args.db)
    kw = f"%{args.keyword}%"
    with get_conn(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, created_at, subject, topic, source_type, difficulty, question_text, mastered
            FROM questions
            WHERE question_text LIKE ? OR topic LIKE ? OR solution_text LIKE ? OR key_takeaway LIKE ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (kw, kw, kw, kw, args.limit or 30),
        ).fetchall()

    items = [dict(r) for r in rows]
    print(json.dumps({"count": len(items), "items": items}, ensure_ascii=False, indent=2))


def cmd_get(args: argparse.Namespace) -> None:
    db_path = Path(args.db)
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT * FROM questions WHERE id = ?", (args.id,)).fetchone()
    if not row:
        print(json.dumps({"error": f"Question #{args.id} not found"}, ensure_ascii=False))
        sys.exit(1)
    print(json.dumps(dict(row), ensure_ascii=False, indent=2))


def cmd_master(args: argparse.Namespace) -> None:
    db_path = Path(args.db)
    with get_conn(db_path) as conn:
        cur = conn.execute(
            "UPDATE questions SET mastered = ? WHERE id = ?",
            (1 if args.status else 0, args.id),
        )
    print(
        json.dumps(
            {"ok": cur.rowcount > 0, "id": args.id, "mastered": bool(args.status)},
            ensure_ascii=False,
        )
    )


def cmd_stats(args: argparse.Namespace) -> None:
    db_path = Path(args.db)
    with get_conn(db_path) as conn:
        total = conn.execute("SELECT COUNT(*) FROM questions").fetchone()[0]
        mastered = conn.execute("SELECT COUNT(*) FROM questions WHERE mastered = 1").fetchone()[0]
        by_subject = [
            dict(r)
            for r in conn.execute(
                """
                SELECT subject,
                       COUNT(*) AS total,
                       SUM(CASE WHEN source_type='asked' THEN 1 ELSE 0 END) AS asked,
                       SUM(CASE WHEN source_type='practice' THEN 1 ELSE 0 END) AS practice,
                       SUM(CASE WHEN mastered=1 THEN 1 ELSE 0 END) AS mastered
                FROM questions
                GROUP BY subject
                ORDER BY total DESC
                """
            ).fetchall()
        ]
        since_7d = (datetime.datetime.now() - datetime.timedelta(days=7)).strftime(
            "%Y-%m-%d 00:00:00"
        )
        recent_7d = conn.execute(
            "SELECT COUNT(*) FROM questions WHERE created_at >= ?", (since_7d,)
        ).fetchone()[0]

    print(
        json.dumps(
            {
                "db_path": str(db_path),
                "total": total,
                "mastered": mastered,
                "unmastered": total - mastered,
                "recent_7_days": recent_7d,
                "by_subject": by_subject,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def cmd_delete(args: argparse.Namespace) -> None:
    db_path = Path(args.db)
    with get_conn(db_path) as conn:
        cur = conn.execute("DELETE FROM questions WHERE id = ?", (args.id,))
    print(json.dumps({"ok": cur.rowcount > 0, "deleted_id": args.id}, ensure_ascii=False))


def main() -> None:
    parser = argparse.ArgumentParser(description="初一学习助手题库管理工具")
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH), help="SQLite 数据库路径")
    sub = parser.add_subparsers(dest="command", required=True)

    p_add = sub.add_parser("add", help="新增一道题目记录")
    p_add.add_argument("--subject", default="数学", help="学科（如 数学/英语/语文/生物/地理/历史/道法）")
    p_add.add_argument("--topic", default="", help="知识点标签（如 一元一次方程应用题）")
    p_add.add_argument("--source-type", default="asked", choices=["asked", "practice"], help="asked=原题求助, practice=同类练习")
    p_add.add_argument("--parent-id", type=int, default=None, help="关联的原题 ID")
    p_add.add_argument("--difficulty", default="中等", help="难度：基础/中等/提高")
    p_add.add_argument("--input-mode", default="text", choices=["text", "image", "voice"], help="输入方式")
    p_add.add_argument("--question", default="", help="题干内容")
    p_add.add_argument("--solution", default="", help="详细解题过程与答案")
    p_add.add_argument("--key-takeaway", default="", help="易错点与方法总结")
    p_add.add_argument("--image", default="", help="原题图片路径（会自动备份到题库目录）")
    p_add.add_argument("--json-file", default="", help="从 JSON 文件读取字段（适合多行文本）")
    p_add.add_argument("--stdin-json", action="store_true", help="从 stdin 读取 JSON 字段")
    p_add.set_defaults(func=cmd_add)

    p_list = sub.add_parser("list", help="列出题库记录")
    p_list.add_argument("--subject", help="按学科过滤")
    p_list.add_argument("--topic", help="按知识点模糊过滤")
    p_list.add_argument("--source-type", choices=["asked", "practice"], help="按来源过滤")
    p_list.add_argument("--days", type=int, help="最近 N 天")
    p_list.add_argument("--from-date", help="起始日期 YYYY-MM-DD")
    p_list.add_argument("--to-date", help="结束日期 YYYY-MM-DD")
    p_list.add_argument("--unmastered-only", action="store_true", help="仅看未掌握的题")
    p_list.add_argument("--limit", type=int, default=50, help="最多返回条数")
    p_list.set_defaults(func=cmd_list)

    p_search = sub.add_parser("search", help="按关键词搜索题目")
    p_search.add_argument("keyword", help="搜索关键词")
    p_search.add_argument("--limit", type=int, default=30)
    p_search.set_defaults(func=cmd_search)

    p_get = sub.add_parser("get", help="查看单题详情")
    p_get.add_argument("--id", type=int, required=True)
    p_get.set_defaults(func=cmd_get)

    p_master = sub.add_parser("master", help="标记题目掌握状态")
    p_master.add_argument("--id", type=int, required=True)
    p_master.add_argument("--status", type=int, choices=[0, 1], default=1, help="1=已掌握, 0=未掌握")
    p_master.set_defaults(func=cmd_master)

    p_stats = sub.add_parser("stats", help="查看题库统计")
    p_stats.set_defaults(func=cmd_stats)

    p_del = sub.add_parser("delete", help="删除指定题目")
    p_del.add_argument("--id", type=int, required=True)
    p_del.set_defaults(func=cmd_delete)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
