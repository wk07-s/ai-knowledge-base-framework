#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""知识库工具 v2 —— 纯标准库，零依赖。

用法:
  python kb.py index              生成 .index/索引.md + .index/tags.md + 图谱.html
  python kb.py check              两方对账（文件系统 ↔ 概览），只报不改
  python kb.py move <相对路径> <新category>   改分类：改字段 + 搬文件 + 重建索引
  python kb.py split <相对路径> [--yes]       按 --- 拆分成多篇（默认只预览）
  python kb.py tags               列出所有标签及篇数
  python kb.py search <关键词>     按标题/标签/摘要搜索
"""

import sys
import re
import json
import datetime
from pathlib import Path

KB_ROOT = Path(__file__).resolve().parent
INDEX_DIR = KB_ROOT / ".index"
TAGS_FILE = INDEX_DIR / "tags.md"
INDEX_FILE = INDEX_DIR / "索引.md"
GRAPH_FILE = KB_ROOT / "图谱.html"
TRIPLES_FILE = INDEX_DIR / "triples.json"

EXCLUDE_NAMES = {"概览.md", "AGENTS.md", "README.md", "CLAUDE.md",
                 "知识索引.md", "分类判例.md", "标签立法.md"}


def _excluded(p: Path) -> bool:
    for part in p.parts:
        if part.startswith(".backup") or part in (".workbuddy", ".trae", ".index", "__pycache__"):
            return True
    return False


# ---------------- frontmatter ----------------

def parse_frontmatter(text: str) -> dict:
    if not text.startswith("---"):
        return {}
    m = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n", text, re.DOTALL)
    if not m:
        return {}
    raw = m.group(1)
    fm = {}
    for line in raw.split("\n"):
        if ":" in line:
            k, v = line.split(":", 1)
            fm[k.strip()] = v.strip()
    for k in ("tags", "related", "triples"):
        v = fm.get(k, "").strip("[]")
        fm[k] = [t.strip().strip("\"'") for t in v.split(",")] if v else []
    for k in ("title", "category", "summary", "source", "status", "updated"):
        if k in fm:
            fm[k] = fm[k].strip().strip("\"'")
    return fm


def scan() -> list:
    notes = []
    for p in sorted(KB_ROOT.rglob("*.md")):
        if _excluded(p) or p.name in EXCLUDE_NAMES:
            continue
        text = p.read_text(encoding="utf-8")
        fm = parse_frontmatter(text)
        if not fm.get("title"):
            continue
        notes.append({
            "rel": p.relative_to(KB_ROOT).as_posix(),
            "file": p,
            "title": fm.get("title", p.stem),
            "category": fm.get("category", ""),
            "tags": fm.get("tags", []),
            "summary": fm.get("summary", ""),
            "source": fm.get("source", ""),
            "status": fm.get("status", ""),
            "related": fm.get("related", []),
            "triples": fm.get("triples", []),
        })
    return notes


# ---------------- index ----------------

def cmd_index(_args=None):
    notes = scan()
    notes.sort(key=lambda n: (n["category"], n["title"]))
    by_cat = {}
    for n in notes:
        by_cat.setdefault(n["category"], []).append(n)

    lines = [
        "# 知识库索引（生成）",
        "",
        f"> 由 `kb.py index` 生成，勿手改。共 {len(notes)} 篇。",
        f"> 生成时间：{datetime.date.today()}",
        "",
    ]
    for cat in sorted(by_cat):
        lines.append(f"## {cat}")
        for n in by_cat[cat]:
            tags = " ".join("#" + t for t in n["tags"])
            lines.append(f"- [{n['title']}]({n['rel']}) — {n['summary']}  {tags}")
        lines.append("")
    INDEX_FILE.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")

    _write_tags(notes)
    _write_triples(notes)
    _write_graph(notes)
    print(f"✅ 索引已生成：.index/索引.md（{len(notes)} 篇）")
    print(f"✅ 标签总表已生成：.index/tags.md")
    print(f"✅ 三元组投影已生成：.index/triples.json")
    print(f"✅ 图谱已生成：图谱.html")


def _write_triples(notes):
    """从 frontmatter 的 triples 投影出三元组总表。triples.json 是生成层，禁止手写。

    frontmatter 里的紧凑格式：triples: ["主体|关系|客体", ...]
    """
    rows = []
    for n in notes:
        for t in n["triples"]:
            parts = [x.strip() for x in t.split("|")]
            if len(parts) != 3 or not all(parts):
                continue
            rows.append({
                "s": parts[0], "p": parts[1], "o": parts[2],
                "source_title": n["title"], "source_path": n["rel"],
            })
    payload = {
        "generated": str(datetime.date.today()),
        "count": len(rows),
        "triples": rows,
    }
    TRIPLES_FILE.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _write_tags(notes):
    """从 frontmatter 的 tags 投影出倒排标签总表。tags.md 是生成层，禁止手写。"""
    by_tag = {}
    for n in notes:
        for t in n["tags"]:
            by_tag.setdefault(t, []).append(n)

    lines = [
        "# 标签总表",
        "",
        "> 由 `kb.py index` 生成，勿手改。",
        "> 双通道之一：标签按“主题”切，与概览的“目录切”互验。",
        "",
    ]
    for tag in sorted(by_tag):
        lines.append(f"## {tag}")
        for n in sorted(by_tag[tag], key=lambda x: x["rel"]):
            lines.append(f"- [{n['title']}](../{n['rel']})")
        lines.append("")
    TAGS_FILE.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def _write_graph(notes):
    by_cat = {}
    for n in notes:
        by_cat.setdefault(n["category"], []).append(n)

    cards = []
    for cat in sorted(by_cat):
        items = []
        for n in by_cat[cat]:
            tags = " ".join(f'<span class="tag">#{t}</span>' for t in n["tags"])
            items.append(
                f'<li><a href="{n["rel"]}">{n["title"]}</a>'
                f'<span class="sum">{n["summary"]}</span>{tags}</li>'
            )
        cards.append(f'<section><h2>{cat}<em>{len(by_cat[cat])}</em></h2><ul>{"".join(items)}</ul></section>')

    # 关系视图数据：从 frontmatter triples 投影，按关系分组
    by_pred = {}
    n_triples = 0
    for n in notes:
        for t in n["triples"]:
            parts = [x.strip() for x in t.split("|")]
            if len(parts) != 3 or not all(parts):
                continue
            n_triples += 1
            by_pred.setdefault(parts[1], []).append(
                (parts[0], parts[2], n["title"], n["rel"]))
    rel_cards = []
    for pred in sorted(by_pred):
        items = []
        for s, o, title, rel in sorted(by_pred[pred]):
            items.append(
                f'<li><b>{s}</b><span class="arrow">—{pred}→</span><b>{o}</b>'
                f'<a class="src" href="{rel}">出自：{title}</a></li>'
            )
        rel_cards.append(
            f'<section><h2>{pred}<em>{len(by_pred[pred])}</em></h2><ul>{"".join(items)}</ul></section>')

    html = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>知识库图谱</title>
<style>
*{{box-sizing:border-box}}body{{font-family:"Microsoft YaHei",sans-serif;margin:0;background:#f6f7f9;color:#222}}
header{{padding:18px 24px;background:#fff;border-bottom:1px solid #e5e7eb;position:sticky;top:0}}
header h1{{margin:0;font-size:18px}}header p{{margin:4px 0 0;color:#888;font-size:12px}}
nav{{padding:10px 24px;background:#fff;border-bottom:1px solid #e5e7eb;position:sticky;top:63px}}
nav button{{border:1px solid #d1d5db;background:#fff;border-radius:6px;padding:5px 14px;font-size:13px;cursor:pointer;margin-right:8px}}
nav button.on{{background:#2563eb;color:#fff;border-color:#2563eb}}
main{{padding:16px 24px;max-width:1000px;margin:0 auto}}
section{{background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:16px 20px;margin-bottom:16px}}
section h2{{margin:0 0 10px;font-size:15px}}section h2 em{{font-style:normal;color:#999;margin-left:8px;font-size:12px}}
ul{{list-style:none;margin:0;padding:0}}li{{padding:8px 0;border-top:1px solid #f0f0f0;font-size:14px}}
li a{{color:#2563eb;text-decoration:none;font-weight:600}}
.sum{{color:#666;margin-left:10px;font-size:13px}}
.tag{{display:inline-block;background:#eef2ff;color:#4f46e5;border-radius:4px;padding:1px 7px;margin-left:6px;font-size:11px}}
.arrow{{color:#16a34a;margin:0 8px;font-size:13px}}
.src{{margin-left:12px;font-size:12px;font-weight:400!important;color:#9ca3af!important}}
input{{width:100%;padding:10px 14px;border:1px solid #d1d5db;border-radius:8px;font-size:14px;margin-bottom:16px}}
.empty{{color:#9ca3af;font-size:13px;padding:20px;text-align:center}}
</style></head><body>
<header><h1>📚 知识库图谱</h1><p>共 {len(notes)} 篇 · {n_triples} 条三元组 · 由 kb.py index 生成</p></header>
<nav><button id="b1" class="on" onclick="v(0)">分类视图</button><button id="b2" onclick="v(1)">关系视图</button></nav>
<main id="m0"><input id="q" placeholder="🔍 按标题 / 标签 / 摘要搜索…" oninput="f('q','m0')">
{"".join(cards)}</main>
<main id="m1" style="display:none"><input id="q2" placeholder="🔍 按实体 / 关系搜索…" oninput="f('q2','m1')">
{"".join(rel_cards) if rel_cards else '<div class="empty">还没有三元组。在笔记 frontmatter 里加 triples: ["主体|关系|客体"] 后重跑 kb.py index。</div>'}</main>
<script>
function v(i){{
  document.getElementById('m0').style.display = i==0?'':'none';
  document.getElementById('m1').style.display = i==1?'':'none';
  document.getElementById('b1').className = i==0?'on':'';
  document.getElementById('b2').className = i==1?'on':'';
}}
function f(qid,mid){{var q=document.getElementById(qid).value.toLowerCase();
document.querySelectorAll('#'+mid+' li').forEach(function(li){{
  li.style.display = li.textContent.toLowerCase().includes(q) ? '' : 'none';}});}}
</script></body></html>"""
    GRAPH_FILE.write_text(html, encoding="utf-8")


# ---------------- check ----------------

def _extract_links(text: str):
    return re.findall(r"\[([^\]]+)\]\(([^)]+)\)", text)


def cmd_check(_args=None):
    notes = scan()
    note_paths = {n["rel"] for n in notes}
    problems = []

    # 1) 无摘要 / 分类不符
    for n in notes:
        if not n["summary"]:
            problems.append(f"[缺摘要] {n['rel']}")
        dirpart = "/".join(n["rel"].split("/")[:-1])
        if n["category"] != dirpart:
            problems.append(f"[分类不符] {n['rel']} → frontmatter={n['category']!r}，实际目录={dirpart!r}")

    # 2) 概览 ↔ 文件系统
    overview_seen = set()
    for ov in sorted(KB_ROOT.rglob("概览.md")):
        if _excluded(ov):
            continue
        base = ov.parent
        for _title, url in _extract_links(ov.read_text(encoding="utf-8")):
            if url.endswith("概览.md") or url.startswith("http"):
                continue
            target = (base / url).resolve()
            rel = target.relative_to(KB_ROOT).as_posix()
            overview_seen.add(rel)
            if not target.exists():
                problems.append(f"[概览断链] {ov.relative_to(KB_ROOT)} → {url}")
    for rel in sorted(note_paths - overview_seen):
        problems.append(f"[未入概览] {rel}")

    # tags.md 已由 index 生成，不可能漂移，不再对账

    if not problems:
        print("✅ 两方对账通过，无漂移。")
        return
    print(f"⚠️  发现 {len(problems)} 处问题：")
    for p in problems:
        print("  " + p)


# ---------------- move ----------------

def cmd_move(args):
    if len(args) < 2:
        print("用法: kb.py move <相对路径> <新category>")
        return
    rel, newcat = args[0], args[1]
    src = KB_ROOT / rel
    if not src.exists():
        print("找不到文件:", rel)
        return
    text = src.read_text(encoding="utf-8")
    text = re.sub(r"(category:\s*)[^\n]+",
                  lambda m: m.group(1) + json.dumps(newcat, ensure_ascii=False), text, count=1)
    newdir = KB_ROOT / newcat
    newdir.mkdir(parents=True, exist_ok=True)
    dst = newdir / src.name
    dst.write_text(text, encoding="utf-8")
    src.unlink()
    print(f"✅ 已移动到 {dst.relative_to(KB_ROOT).as_posix()}（category={newcat}）")
    cmd_index()


# ---------------- split ----------------

def cmd_split(args):
    if not args:
        print("用法: kb.py split <相对路径> [--yes]")
        return
    rel = args[0]
    yes = "--yes" in args
    src = KB_ROOT / rel
    if not src.exists():
        print("找不到文件:", rel)
        return
    text = src.read_text(encoding="utf-8")
    fm_match = re.match(r"^---\r?\n.*?\r?\n---\r?\n", text, re.DOTALL)
    fm_block = fm_match.group(0) if fm_match else ""
    body = text[fm_match.end():] if fm_match else text
    parts = [p.strip() for p in body.split("\n---\n") if p.strip()]
    if len(parts) < 2:
        print("没有可拆分的 --- 分隔，跳过。")
        return
    print(f"将拆成 {len(parts)} 篇（原文件 {'将删除' if yes else '保留'}）：")
    for i, p in enumerate(parts, 1):
        print(f"  {i}. {src.stem}（{i}） — {p.split(chr(10))[0][:30]}")
    if not yes:
        print("加 --yes 确认执行。")
        return
    for i, p in enumerate(parts, 1):
        title = f"{src.stem}（{i}）"
        new_fm = re.sub(r"(title:\s*)[^\n]+",
                        lambda m: m.group(1) + json.dumps(title, ensure_ascii=False), fm_block, count=1)
        dst = src.parent / f"{src.stem}（{i}）.md"
        dst.write_text(new_fm + "\n" + p + "\n", encoding="utf-8")
    src.unlink()
    print(f"✅ 已拆成 {len(parts)} 篇并删除原文件")
    cmd_index()


# ---------------- tags / search ----------------

def cmd_tags(_args=None):
    notes = scan()
    counter = {}
    for n in notes:
        for t in n["tags"]:
            counter[t] = counter.get(t, 0) + 1
    for t in sorted(counter):
        print(f"  #{t}  ({counter[t]} 篇)")
    print(f"\n共 {len(counter)} 个标签")


def cmd_search(args):
    q = " ".join(args)
    if not q:
        print("用法: kb.py search <关键词>")
        return
    notes = scan()
    hit = False
    for n in notes:
        blob = n["title"] + n["summary"] + " ".join(n["tags"]) + n["rel"]
        if q.lower() in blob.lower():
            hit = True
            print(f"[{n['title']}] {n['rel']}  #{' #'.join(n['tags'])}")
            print(f"    {n['summary']}")
    if not hit:
        print("未找到。可用 kb.py check 看看索引是否完整。")


HELP = """知识库工具 kb.py v2.1

用法:
  python kb.py index              生成 .index/索引.md + .index/tags.md + .index/triples.json + 图谱.html
  python kb.py check              两方对账（文件系统 ↔ 概览）
  python kb.py move <相对路径> <新category>
  python kb.py split <相对路径> [--yes]
  python kb.py tags
  python kb.py search <关键词>
"""

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(HELP)
        sys.exit(0)
    cmd, args = sys.argv[1], sys.argv[2:]
    {"index": cmd_index, "check": cmd_check, "move": cmd_move,
     "split": cmd_split, "tags": cmd_tags, "search": cmd_search}.get(cmd, lambda a: print(HELP))(args)
