#!/usr/bin/env python3
"""
重新產生 index.html 內嵌的 Tailwind 樣式。

為什麼：原本用 cdn.tailwindcss.com 在手機上即時產生樣式，很慢。
現在改成事先產生好、放在 index.html 的 <style id="tw-css"> 裡。

什麼時候要跑：在 index.html 新增或修改了 Tailwind class（例如 text-xs、bg-[var(--paper)]）之後。
怎麼跑：  python3 tools/build_css.py
需要：    Node.js（會用 npx 下載 tailwindcss v3）
"""
import pathlib, re, subprocess, tempfile, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
HTML = ROOT / "index.html"
START, END = "/* TAILWIND:START */", "/* TAILWIND:END */"

html = HTML.read_text(encoding="utf-8")
if START not in html or END not in html:
    sys.exit("找不到 TAILWIND:START / TAILWIND:END 標記")

# 掃描時先拿掉已內嵌的 CSS，避免把 CSS 本身當成 class 來源
scan = re.sub(re.escape(START) + r".*?" + re.escape(END), "", html, flags=re.S)

with tempfile.TemporaryDirectory() as tmp:
    tmp = pathlib.Path(tmp)
    (tmp / "scan.html").write_text(scan, encoding="utf-8")
    (tmp / "in.css").write_text("@tailwind base;@tailwind components;@tailwind utilities;", encoding="utf-8")
    subprocess.run(["npx", "--yes", "tailwindcss@3", "-i", str(tmp / "in.css"), "-o", str(tmp / "out.css"),
                    "--content", str(tmp / "scan.html"), "--minify"], check=True, cwd=tmp)
    css = (tmp / "out.css").read_text(encoding="utf-8").strip()

new = re.sub(re.escape(START) + r".*?" + re.escape(END), lambda m: f"{START}\n{css}\n{END}", html, count=1, flags=re.S)
HTML.write_text(new, encoding="utf-8")
print(f"已更新內嵌樣式：{len(css):,} 字元")
