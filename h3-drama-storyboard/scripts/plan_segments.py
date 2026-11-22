#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把节拍表按单条时长上限切成生成单元，输出时间轴骨架。

节拍表格式（TSV，三列，制表符分隔）：
    台	-	你竟敢咬人，该死的东西！          # 人物对白，第二列写 - 表示字数自动统计
    旁	-	多年以后，他仍记得那只手。          # 旁白，按对白语速计时并计入旁白占比
    动	4	狗三条腿从木门窜出                  # 动作，第二列是秒数
    台	12	伙计们，别放走它！如今咬人可不行！    # 也可手动指定字数

用法:
    python3 plan_segments.py beats.tsv --max 25 --rate 4.3 [--out 03_骨架.md] [--margin 1.2]
        [--narration-cap 0.35（可选阈值，不传不告警）]

输出: 段号、段内起止秒、段时长、镜头数、内容摘要、全片总长与条数、旁白字数占比。
旁白占比仅作参考统计，不设默认上限；只有显式传入 --narration-cap 时才对超 cap 告警。
"""
import argparse
import re
import sys


def cjk_len(s):
    return len(re.sub(r"[^\u4e00-\u9fa5A-Za-z0-9]", "", s))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tsv")
    ap.add_argument("--max", type=float, default=25.0, help="单条时长上限（秒）")
    ap.add_argument("--rate", type=float, default=4.3, help="中文语速（字/秒）")
    ap.add_argument("--margin", type=float, default=1.2, help="台词余量（秒）")
    ap.add_argument("--out", default=None, help="把骨架写入文件")
    ap.add_argument("--narration-cap", type=float, default=None,
                    help="可选：旁白字数占（对白+旁白）的上限；不传则只统计不告警")
    a = ap.parse_args()

    shots = []
    n_dialog = n_narr = 0
    with open(a.tsv, encoding="utf-8") as f:
        for ln, line in enumerate(f, 1):
            line = line.rstrip("\n")
            if not line.strip() or line.startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) < 3:
                print(f"第 {ln} 行格式错（需要三列）: {line[:40]}")
                return 2
            kind, val, text = parts[0].strip(), parts[1].strip(), parts[2].strip()
            if kind.startswith("台"):
                n = cjk_len(text) if val in ("-", "") else int(val)
                dur = max(2, round(n / a.rate + a.margin))
                n_dialog += n
                shots.append((dur, f"台词[{n}字] {text[:24]}"))
            elif kind.startswith("旁"):
                n = cjk_len(text) if val in ("-", "") else int(val)
                dur = max(2, round(n / a.rate + a.margin))
                n_narr += n
                shots.append((dur, f"旁白[{n}字] {text[:24]}"))
            elif kind.startswith("动"):
                dur = int(val) if val not in ("-", "") else 3
                shots.append((dur, f"动作 {text[:24]}"))
            else:
                print(f"第 {ln} 行类型未知（应为 台/旁/动）: {kind}")
                return 2

    segs, cur, acc = [], [], 0
    for dur, desc in shots:
        if acc + dur > a.max and cur:
            segs.append(cur)
            cur, acc = [], 0
        cur.append((dur, desc))
        acc += dur
    if cur:
        segs.append(cur)

    lines = []
    total = 0
    lines.append("| 段号 | 段内时长 | 镜数 | 起止（全片秒） | 内容 |")
    lines.append("|---|---|---|---|---|")
    for i, seg in enumerate(segs, 1):
        d = sum(x for x, _ in seg)
        lines.append(f"| S{i:02d} | {d}s | {len(seg)} | {total}–{total + d} | "
                     f"{'；'.join(s for _, s in seg)} |")
        total += d

    head = [f"# 时间轴骨架（上限 {a.max:g}s／语速 {a.rate:g} 字每秒）", "",
            f"共 **{len(segs)}** 条，总长 **{total} 秒**（{total // 60} 分 {total % 60} 秒）。", ""]
    over = [i for i, seg in enumerate(segs, 1) if sum(x for x, _ in seg) > a.max]
    if over:
        head.append(f"> 注意：以下段超过上限，请检查单镜是否过长：{over}")
        head.append("")

    say_total = n_dialog + n_narr
    narr_ratio = n_narr / say_total if say_total else 0.0
    cap_text = (f"，参考上限 {a.narration_cap * 100:.0f}%"
                if a.narration_cap is not None else "，不设上限")
    head.append(f"旁白占比：{narr_ratio * 100:.1f}%（旁白 {n_narr} 字 ／ 对白 {n_dialog} 字{cap_text}）")
    head.append("")
    if a.narration_cap is not None and narr_ratio > a.narration_cap:
        print(f"WARN 旁白占比 {narr_ratio * 100:.1f}% 超过参考上限 {a.narration_cap * 100:.0f}%："
              f"可优先把背景材料改成动作 / 对手戏 / 道具承载；剧情需要时旁白保留")

    out = "\n".join(head + lines) + "\n"
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(out)
        print(f"已写入 {a.out}")
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
