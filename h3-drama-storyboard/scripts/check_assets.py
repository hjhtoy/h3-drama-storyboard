#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""对账 01C_资产生图提示词.md 与 assets/ 目录。

检查四件事：
  1. assets/ 里每张成品图（不含 _备选/）在 01C 都有条目
  2. 01C 每条登记的「落盘文件」真实存在
  3. 01C 每条都有非空的提示词正文（含尺寸、参考图两栏）
  4. 01_资产清单.md 里提到的 .png 都真实存在
  5. 用了参考图的条目：参考图文件存在，且写了「参考图作用 / 本条只改 / 本条不采信参考图」

用法:
    python3 check_assets.py <项目目录> [--strict]
"""

import argparse
import os
import re
import sys

DOC = "01C_资产生图提示词.md"
INV = "01_资产清单.md"
ASSETS = "assets"


def read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def sections(text):
    """按 ### 切条目，返回 [(id, 标题, 正文)]"""
    out = []
    marks = list(re.finditer(r"^###\s+([AEP]\d{2})\b(.*)$", text, re.M))
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        # 也截到下一个二级标题
        nxt2 = re.search(r"^##\s", text[m.end():end], re.M)
        if nxt2:
            end = m.end() + nxt2.start()
        out.append((m.group(1), m.group(2).strip(), text[m.end():end]))
    return out


def prompt_body(sec):
    """取「提示词」之后第一个 ``` 代码块的内容"""
    i = sec.find("提示词")
    body = sec[i:] if i >= 0 else sec  # 没写「提示词」标签时退回整节，别把有正文的条目判成空
    blk = re.search(r"```[a-zA-Z]*\n(.*?)```", body, re.S)
    return blk.group(1).strip() if blk else ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--strict", action="store_true", help="缺尺寸/参考图栏也记为错误")
    a = ap.parse_args()

    root = os.path.abspath(a.dir)
    doc_p = os.path.join(root, DOC)
    errors, warns = [], []

    text = read(doc_p)
    if text is None:
        print(f"[FAIL] 缺少 {DOC}（每张 A/E/P 的出图提示词应逐字落盘）")
        return 1

    adir = os.path.join(root, ASSETS)
    on_disk, alt_names = set(), set()
    if os.path.isdir(adir):
        for fn in os.listdir(adir):
            if fn.lower().endswith((".png", ".jpg", ".jpeg", ".webp")) and not fn.startswith("."):
                on_disk.add(fn)
        alt = os.path.join(adir, "_备选")
        if os.path.isdir(alt):
            for fn in os.listdir(alt):
                if fn.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
                    alt_names.add(fn)

    secs = sections(text)
    registered, ids, unfilled = {}, [], 0
    for sid, title, body in secs:
        ids.append(sid)
        m = re.search(r"落盘文件：?\s*`([^`]+\.(?:png|jpg|jpeg|webp))`", body)
        if not m:
            errors.append(f"{sid} 没有写「落盘文件：`xxx.png`」")
            continue
        fn = os.path.basename(m.group(1))
        if "<" in fn or ">" in fn:  # 脚手架模板未填，不算错
            unfilled += 1
            continue
        registered[fn] = sid
        if fn not in on_disk:
            errors.append(f"{sid} 登记的落盘文件不存在：{fn}")
        pb = prompt_body(body)
        if not pb:
            errors.append(f"{sid} 没有提示词正文（```text 代码块为空或缺失）")
        elif len(pb) < 80:
            warns.append(f"{sid} 提示词只有 {len(pb)} 字，疑似写了精简版而不是原文")
        if "尺寸" not in body:
            (errors if a.strict else warns).append(f"{sid} 缺「尺寸」栏")
        if "参考图" not in body:
            (errors if a.strict else warns).append(f"{sid} 缺「参考图」栏（无参考图也要显式写“无”）")
        else:
            refm = re.search(r"参考图[^：:]*[：:]\s*`?([^`\n]*?\.(?:png|jpg|jpeg|webp))`?", body)
            if refm:
                ref = os.path.basename(refm.group(1))
                if ref not in on_disk and ref not in alt_names:
                    errors.append(f"{sid} 的参考图 {ref} 不在 assets/（含 _备选/）里")
                for need, hint in (("参考图作用", "它锁死哪些固定物/形制"),
                                   ("本条只改", "机位搬到哪、朝哪看、高度多少"),
                                   ("不采信", "哪些元素不许从参考图照搬进来")):
                    if need not in body:
                        errors.append(f"{sid} 用了参考图但没写「{need}」（{hint}）")
            else:
                pb_now = prompt_body(body)
                if "参考图" in pb_now and "参考图：无" not in body and "参考图： 无" not in body:
                    errors.append(f"{sid} 提示词里提到了参考图，但条目的「参考图」栏没写落盘文件名")

    for fn in sorted(on_disk):
        if fn not in registered:
            errors.append(f"assets/{fn} 没有对应的 01C 条目（出图后忘了记提示词？）")

    # 编号连续性
    for prefix in ("A", "E", "P"):
        nums = sorted(int(x[1:]) for x in ids if x.startswith(prefix))
        if nums:
            gap = [n for n in range(1, max(nums) + 1) if n not in nums]
            if gap:
                warns.append(f"{prefix} 系列缺号：{gap}（若确实没有该资产，请在 01_资产清单.md 注明）")

    # 资产清单里提到的图是否存在
    inv = read(os.path.join(root, INV))
    if inv is None:
        warns.append(f"未找到 {INV}，跳过该步对账")
    else:
        inv_check = "\n".join(l for l in inv.split("\n") if not ("<" in l and ">" in l))
        for m in re.finditer(r"[\w\u4e00-\u9fa5\-]+\.png", inv_check):
            fn = m.group(0)
            if "<" in fn or ">" in fn:
                continue
            if fn in on_disk:
                continue
            if fn in alt_names:
                continue  # 废稿放在 assets/_备选/，属于正常留档
            errors.append(f"{INV} 提到的 {fn} 在 assets/（含 _备选/）里不存在")

    for e in errors:
        print(f"  ERROR {e}")
    for w in warns:
        print(f"  WARN  {w}")
    if unfilled:
        print(f"\n        （提示）{unfilled} 条登记的是模板占位文件名（含 <…>），已跳过对账；填好真实文件名后再跑")
    print(f"\n条目 {len(secs)} 条 ｜ 磁盘成品 {len(on_disk)} 张 ｜ 备选 {len(alt_names)} 张 ｜ "
          f"error={len(errors)} warn={len(warns)}")
    if not on_disk:
        print("结果: 未对账（assets/ 里 0 张成品图）——先出图，这张对账单才有意义")
        return 2
    print("结果:", "PASS" if not errors else "FAIL")
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
