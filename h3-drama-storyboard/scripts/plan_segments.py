#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把节拍表按单条时长上限切成生成单元，输出时间轴骨架。

节拍表格式（TSV，三列，制表符分隔）：
    台	-	你竟敢咬人，该死的东西！          # 人物对白，第二列写 - 表示字数自动统计
    旁	-	多年以后，他仍记得那只手。          # 旁白，按对白语速计时并计入旁白占比
    动	4	狗三条腿从木门窜出                  # 动作，第二列是秒数
    台	12	伙计们，别放走它！如今咬人可不行！    # 也可手动指定字数

用法:
    python3 plan_segments.py beats.tsv [--profile cinematic|short] [--max 30] [--rate 4.3]
        [--out 03_骨架.md] [--margin 1.2] [--narration-cap 0.35（可选阈值，不传不告警）]

  两种片型的工作流上限都是 30 秒。片型影响排段密度与机位口径。
  --max 可设更短的上限。大于 30 会按 30 执行并提示。
  两列也能跑：`台\t你竟敢咬人`（省略第二列，字数自动统计）。

输出: 段号、段内起止秒、段时长、镜头数、内容摘要、全片总长与条数、旁白字数占比。
内容摘要只用于定位节拍，制作时完整使用定稿。
旁白占比仅作参考统计，不设默认上限；只有显式传入 --narration-cap 时才对超 cap 告警。
"""
import argparse
import re
import sys

from duration_limits import SEGMENT_MAX_SECONDS


def cjk_len(s):
    return len(re.sub(r"[^\u4e00-\u9fa5A-Za-z0-9]", "", s))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tsv")
    ap.add_argument("--profile", choices=["cinematic", "short"], default=None,
                    help="片型：不传时按叙事片口径并在输出里提示，请与 02 的拍板一致")
    ap.add_argument("--max", type=float, default=None,
                    help=f"单条时长上限（秒），默认且最多 {SEGMENT_MAX_SECONDS}")
    ap.add_argument("--rate", type=float, default=4.3, help="中文语速（字/秒）")
    ap.add_argument("--margin", type=float, default=1.2, help="台词余量（秒）")
    ap.add_argument("--out", default=None, help="把骨架写入文件")
    ap.add_argument("--narration-cap", type=float, default=None,
                    help="可选：旁白字数占（对白+旁白）的参考阈值；不传则只统计不告警")
    a = ap.parse_args()
    guessed = a.profile is None and a.max is None
    if a.profile is None:
        a.profile = "cinematic"
    if a.max is None:
        a.max = SEGMENT_MAX_SECONDS
    if not a.max > 0:
        ap.error("--max 须为正数")
    if a.max > SEGMENT_MAX_SECONDS:
        print(f"（提示）工作流单条上限 {SEGMENT_MAX_SECONDS} 秒，--max {a.max:g} 已按 {SEGMENT_MAX_SECONDS} 秒执行。")
        a.max = SEGMENT_MAX_SECONDS
    if guessed:
        print(f"（提示）片型未指定，按叙事片 cinematic 取 {SEGMENT_MAX_SECONDS} 秒上限。"
              "竖屏短剧可传 --profile short，与 02 的选择一致。")

    def num(val, default):
        """允许 "-"（自动）、整数、小数。返回 (是否自动, 值)。"""
        if val in ("-", ""):
            return True, float(default)
        try:
            return False, float(val)
        except ValueError:
            raise SystemExit(f"第二列不是数字: {val!r}（写 - 表示自动，或写秒数/字数）")

    shots = []
    n_dialog = n_narr = 0
    with open(a.tsv, encoding="utf-8") as f:
        for ln, line in enumerate(f, 1):
            line = line.rstrip("\n")
            if not line.strip() or line.startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) == 2:  # 两列：第二列当正文，数量自动
                kind, val, text = parts[0].strip(), "-", parts[1].strip()
            elif len(parts) >= 3:
                kind, val, text = parts[0].strip(), parts[1].strip(), "\t".join(parts[2:]).strip()
            else:
                print(f"第 {ln} 行格式错（至少两列：台/旁/动 + 内容）: {line[:40]}")
                return 2
            if kind.startswith("台"):
                auto, v = num(val, 0)
                n = cjk_len(text) if auto else int(round(v))
                dur = max(2, round(n / a.rate + a.margin))
                n_dialog += n
                shots.append((dur, f"台词[{n}字] {text[:24]}"))
            elif kind.startswith("旁"):
                auto, v = num(val, 0)
                n = cjk_len(text) if auto else int(round(v))
                dur = max(2, round(n / a.rate + a.margin))
                n_narr += n
                shots.append((dur, f"旁白[{n}字] {text[:24]}"))
            elif kind.startswith("动"):
                auto, v = num(val, 3)
                dur = 3 if auto else max(0.5, v)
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
        head.append(f"> 注意：以下段超过单条时长上限 {over}。在自然停顿或动作节点拆为接续段，保留完整内容。")
        head.append("")

    say_total = n_dialog + n_narr
    narr_ratio = n_narr / say_total if say_total else 0.0
    cap_text = (f"，参考上限 {a.narration_cap * 100:.0f}%"
                if a.narration_cap is not None else "，不设上限")
    head.append(f"旁白占比：{narr_ratio * 100:.1f}%（旁白 {n_narr} 字 ／ 对白 {n_dialog} 字{cap_text}）")
    head.append("")
    if a.narration_cap is not None and narr_ratio > a.narration_cap:
        print(f"WARN 旁白占比 {narr_ratio * 100:.1f}% 超过参考上限 {a.narration_cap * 100:.0f}%："
              "该值仅供统计参考。完整保留定稿旁白，按自然语速安排镜头与接续段。")

    out = "\n".join(head + lines) + "\n"
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(out)
        print(f"已写入 {a.out}")
    print(out)
    return 1 if over else 0


if __name__ == "__main__":
    sys.exit(main())
