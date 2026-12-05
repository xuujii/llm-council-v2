"""Offline, per-discussion HTML views and a local history index."""

from datetime import datetime
from html import escape, unescape
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
import webbrowser

from model_config import CONFIG_PATH

try:
    from markdown_it import MarkdownIt
except ImportError:
    MarkdownIt = None

ARCHIVE = CONFIG_PATH.parent / "reviews"
STYLE = Path(__file__).with_name("replay.css")
FILENAME = re.compile(r"\d{8}-\d{6}-[0-9a-f]{32}")


def prose(text):
    if MarkdownIt is None:
        return '<div class="plain">' + escape(text) + '</div>'
    renderer = MarkdownIt("commonmark", {"html": False}).enable("table").disable("image")
    return renderer.render(text)


def page(title, body):
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>{escape(title)}</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<style>{STYLE.read_text(encoding="utf-8")}</style></head><body>
<header><div>LLM Council V2 <span>圆桌复盘</span></div></header><main>{body}</main></body></html>"""


def save_page(path, html):
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
            pending = Path(file.name)
            file.write(html)
        pending.replace(path)
    finally:
        if pending is not None:
            pending.unlink(missing_ok=True)
    return path


def tabs(group, entries, empty):
    if not entries:
        return f'<p class="muted">{empty}</p>'
    parts = []
    for index, (name, body) in enumerate(entries):
        key = f"{group}-{index}"
        checked = " checked" if index == 0 else ""
        parts.append(f'<input type="radio" name="{group}" id="{key}"{checked}>'
                     f'<label for="{key}">{escape(name)}</label><article>{body}</article>')
    return '<div class="tabs">' + "".join(parts) + '</div>'


def publish(report, answer, directory=ARCHIVE):
    run = report["review_id"]
    if not FILENAME.fullmatch(run):
        raise ValueError("Invalid review ID")
    names = report["models"]
    def name(member):
        return names.get(member, member)

    question = report["question"]
    drafts = [(name(member), prose(draft)) for member, draft in report["drafts"].items()]
    reviews = []
    for reviewer, ranking in report["reviews"].items():
        items = "".join(f'<li><strong>{escape(name(row["provider"]))}</strong>{prose(row["comment"])}</li>'
                        for row in ranking)
        reviews.append((name(reviewer), f"<ol>{items}</ol>"))
    ranks = "".join(f'<tr><td>{escape(name(row["provider"]))}</td><td>{row["average_rank"]:.2f}</td>'
                    f'<td>{row["reviews"]}</td></tr>' for row in report["rankings"])
    summary = ('<table><thead><tr><th>模型</th><th>平均名次 ↑</th><th>有效评审数</th></tr></thead>'
               f'<tbody>{ranks}</tbody></table>') if ranks else '<p class="muted">本场没有有效排名。</p>'
    chair = (report.get("final") or {}).get("provider", "codex")
    issues = "".join(f'<li>{escape(name(e.get("provider", "")))} {escape(e["stage"])} · {escape(e["message"])}</li>'
                     for e in report.get("errors", []))
    warning = f'<details><summary>本场有未完成的环节</summary><ul>{issues}</ul></details>' if issues else ""
    body = ('<nav><a href="index.html">全部讨论</a></nav>'
            f'<h1>{escape(question)}</h1>{warning}<section><h2>独立回答</h2>'
            + tabs("draft", drafts, "本场没有独立回答。") + '</section><section><h2>匿名互评</h2>'
            + tabs("review", reviews, "本场没有有效互评。") + '<h3>综合排名</h3>' + summary
            + f'</section><section><h2>主持人结论</h2><p class="muted">{escape(name(chair))}</p>'
            + prose(answer) + '</section>')
    title = " ".join(question.split())[:120]
    path = save_page(directory / f"{run}.html", page(title, body))
    history(directory)
    return path


def history(directory=ARCHIVE):
    links = []
    for path in sorted(directory.glob("*.html"), reverse=True):
        if FILENAME.fullmatch(path.stem):
            with path.open(encoding="utf-8") as file:
                line = file.readline(2048)
            match = re.search(r"<title>(.*?)</title>", line)
            title = unescape(match[1]) if match else path.stem
            date = datetime.strptime(path.stem[:15], "%Y%m%d-%H%M%S")
            links.append(f'<li><a href="{path.name}">{escape(title)}</a><small>{date:%Y-%m-%d %H:%M}</small></li>')
    content = '<ul class="history">' + "".join(links) + '</ul>' if links else '<p>完成下一场圆桌后，可以在这里查看回答、互评和结论。</p>'
    return save_page(directory / 'index.html', page("讨论记录", '<h1>讨论记录</h1>' + content))


def open_history():
    webbrowser.open(history().as_uri())


if __name__ == "__main__":
    open_history()
