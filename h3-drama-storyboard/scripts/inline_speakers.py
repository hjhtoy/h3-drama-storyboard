#!/usr/bin/env python3
"""把「说话人描述」并进台词所在的那一行（官方 `ref-en.txt` §5.4 口径）。

渲染器出稿时是「动作行（段末挂 Speaker (Sx) — 声线）」＋「独立一行 `<d>…</d>`」，
模型按行配声，会把台词配给上一行的在场角色。本脚本把段末的说话人子句摘下来，
改写成一句「人称动词 + 声音描述 + (Sx)」并直接拼到 `<d>` 行首：

    An off-screen voiceover says, in a boy's voice, clear and light, unhurried, (S1) <d>[Chinese] …</d>
    <Subject 3> (S2) says, in a thick low-pitched male voice, fifty-two, quick delivery, <d>[Chinese] …</d>

用法：
    python3 inline_speakers.py <项目目录> --voices <voices.json> [--dry-run]

voices.json 形如：
    {
      "en": {"Narration": "An off-screen voiceover says, in …, (S{n})"},
      "cn": {"旁白": "画外音由…念出，…，（S{n}）"}
    }
键名必须与渲染器写在段末的说话人名一致（旁白两侧分别用 Narration / 旁白）。
脚本可重复运行：已内联的行不会再被拆开（上一行没有说话人子句时原样保留）。
"""
import argparse
import glob
import json
import os
import re
import sys

EN_RX = re.compile(
    r"\s*(?P<spk>[A-Za-z][A-Za-z']*(?:\s+[A-Za-z']+){0,2})\s+\(S(?P<n>\d+)\)"
    r"(?:\s*[—–-]\s*|,\s*(?:the\s+)?same\s+voice:\s*)[^\n]*$")
CN_RX = re.compile(
    r"\s*(?P<spk>[^\s，。]{1,8})（S(?P<n>\d+)）(?:——|，同一人声：)[^\n]*$")


def convert_file(path, table, rx):
    lines = open(path, encoding="utf-8").read().split("\n")
    out, changed, skipped = [], 0, []
    for line in lines:
        if "<d>" in line and out:
            m = rx.search(out[-1])
            if m and m.group("spk") in table:
                sentence = table[m.group("spk")].replace("{n}", m.group("n"))
                out[-1] = out[-1][:m.start()].rstrip()
                out.append("%s %s" % (sentence, line.lstrip()))
                changed += 1
                continue
            if m:
                skipped.append(m.group("spk"))
        out.append(line)
    if changed:
        open(path, "w", encoding="utf-8").write("\n".join(out))
    return changed, sorted(set(skipped))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project", help="项目目录（其下有 prompts/ 与 prompts_cn/）")
    ap.add_argument("--voices", required=True, help="声线句模板 JSON")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    cfg = json.load(open(a.voices, encoding="utf-8"))
    if "profiles" in cfg and "speakers" in cfg:
        print("项目声线由 render_from_board.py 内联，旧版后处理可跳过。")
        return 0
    en, cn = cfg.get("en", {}), cfg.get("cn", {})
    total, unknown = 0, set()
    for sub, table, rx in (("prompts", en, EN_RX), ("prompts_cn", cn, CN_RX)):
        d = os.path.join(a.project, sub)
        if not os.path.isdir(d):
            continue
        if not table:
            print("跳过 %s/：voices.json 没给 %s 表" % (sub, "en" if sub == "prompts" else "cn"))
            continue
        for p in sorted(glob.glob(os.path.join(d, "S*.txt"))):
            if a.dry_run:
                cur = open(p, encoding="utf-8").read().split("\n")
                for i, ln in enumerate(cur[1:], 1):
                    if "<d>" in ln:
                        m = rx.search(cur[i - 1])
                        if m:
                            total += 1
                            if m.group("spk") not in table:
                                unknown.add(m.group("spk"))
                continue
            n, sk = convert_file(p, table, rx)
            total += n
            unknown.update(sk)
    print("内联台词行：%d 条%s" % (total, "（dry-run）" if a.dry_run else ""))
    if unknown:
        print("WARN 这些说话人在 voices.json 里没有声线句，行保持原样：%s" % "、".join(unknown))
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
