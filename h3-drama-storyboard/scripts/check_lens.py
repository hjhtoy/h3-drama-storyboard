#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""镜头体检：读 `03_导演分镜表.md`，统计镜头语言分布并与配额比对。

用法：
  python3 scripts/check_lens.py <project-dir>
  python3 scripts/check_lens.py <project-dir> --profile short
  python3 scripts/check_lens.py <project-dir> --motion 0.08 --wide 0.12 --short 2.0

解析口径（与 init_story_project.py 生成的模板严格同构，也与 SKILL.md Phase 3 的十二列一致）：
  场标题：`## 场 1｜…`（可选 `## EP02｜场 3｜…`）
  段标题：`### S01 · <标题>`（插入段 `### S04b · …`）
  镜头表：首行为表头，必须含「景别」与「时长」两列；其余列按表头名取，不按位次取。
          因此 9 列旧表、11 列新表都能读；加列不会把时长读错。

判定口径见 `references/07-directing.md` 第 6.5 节（叙事片）与第 4.8 节（竖屏短剧）：
  cinematic：运动镜头 ≥8%、大景别 ≥12%、每场 ≥1 个 ≤2.0 秒短切
  short    ：运动镜头 ≥5%、大景别 ≥6%、近景组 ≥40%、每场 ≥2 个 ≤1.5 秒短切

退出码：0=全部达标（或有豁免），1=有项未达标，2=读不到表。
"""
import argparse
import os
import re
import sys
from collections import Counter, OrderedDict

MOTION = ("横移", "跟移", "摇镜", "摇摄", "缓推", "推镜", "推进", "拉远", "拉镜", "移镜",
          "跟镜", "升降", "环绕", "弧拍", "变焦", "truck", "pan", "push", "pull", "zoom",
          "dolly", "track", "arc", "pedestal", "tilt")
WIDE = ("远景", "大远景", "全景")
CLOSE = ("近景", "中近景", "特写")

PROFILES = {
    "cinematic": dict(motion=0.08, wide=0.12, close=None, short=2.0, shorts_per="场", shorts_min=1),
    "short": dict(motion=0.05, wide=0.06, close=0.40, short=1.5, shorts_per="场", shorts_min=2),
}


def _cells(line):
    return [x.strip() for x in line.strip().strip("|").split("|")]


def _is_sep(cells):
    return cells and all(re.fullmatch(r":?-{2,}:?", c.replace(" ", "")) for c in cells if c)


def parse(md):
    """返回 (rows, groups_of_scene?)

    rows: list of dict(no, scene, seg, size, cam, dur, out)
    """
    rows = []
    scene, seg, cols = None, None, None
    for line in md.split("\n"):
        s = line.strip()
        if not s:
            cols = None if cols and not s.startswith("|") else cols
            continue
        if not s.startswith("|"):
            cols = None
            m = re.match(r"^#{1,4}\s*(?:EP\s*\d+\s*[·｜|/]\s*)?场\s*(\d+)", s)
            if m:
                scene = int(m.group(1))
                seg = None
                continue
            m = re.match(r"^#{1,4}\s*(S\d+b?)\b", s)
            if m:
                seg = m.group(1)
                continue
            continue
        cells = _cells(s)
        if _is_sep(cells):
            continue
        # 表头：必须同时含「景别」与「时长」，否则这是分集表/段汇总表，不是镜头表
        joined = "".join(cells)
        if "景别" in joined and "时长" in joined:
            cols = {}
            for i, c in enumerate(cells):
                k = c.replace(" ", "")
                if k == "景别":
                    cols["size"] = i
                elif "机位" in k:
                    cols["cam"] = i
                elif "时长" in k:
                    cols["dur"] = i
                elif "转出" in k:
                    cols["out"] = i
                elif "对白" in k or "台词" in k:
                    cols["dlg"] = i
                elif k in ("#", "镜号", "编号"):
                    cols["no"] = i
            continue
        if not cols or "size" not in cols or "dur" not in cols:
            continue
        # 数据行：镜号列必须是数字（防止把别的表的数据行当镜头）
        no_i = cols.get("no", 0)
        if no_i >= len(cells) or not re.fullmatch(r"\d+", cells[no_i]):
            continue
        dur = 0.0
        dm = re.search(r"(\d+(?:\.\d+)?)", cells[cols["dur"]] if cols["dur"] < len(cells) else "")
        if dm:
            dur = float(dm.group(1))
        rows.append(dict(
            no=int(cells[no_i]),
            scene=scene,
            seg=seg,
            size=cells[cols["size"]] if cols["size"] < len(cells) else "",
            cam=cells[cols["cam"]] if "cam" in cols and cols["cam"] < len(cells) else "",
            dur=dur,
            out=cells[cols["out"]] if "out" in cols and cols["out"] < len(cells) else "",
            dlg=cells[cols["dlg"]] if "dlg" in cols and cols["dlg"] < len(cells) else "",
        ))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--file", default="03_导演分镜表.md")
    ap.add_argument("--profile", choices=sorted(PROFILES), default=None,
                    help="片型：不传就读 02_视觉基准.md 的画幅栏；读不出按叙事片口径并提示")
    ap.add_argument("--strict-quotas", action="store_true", help="项目明确采用这些配额时，将偏离参考值判为失败")
    ap.add_argument("--motion", type=float, default=None, help="运动镜头参考值，默认按片型")
    ap.add_argument("--wide", type=float, default=None, help="大景别配额，默认按片型")
    ap.add_argument("--short", type=float, default=None, help="短切阈值秒数，默认按片型")
    ap.add_argument("--exempt", default="", help="豁免的场号，逗号分隔，如 4")
    ap.add_argument("--breath", type=float, default=4.0,
                    help="纯视听呼吸阈值：连续多少秒无台词算一次（默认 4.0，每集至少一次）")
    ap.add_argument("--no-breath", action="store_true", help="跳过呼吸配额检查（仅限明确豁免的项目）")
    a = ap.parse_args()

    prof_note = ""
    if a.profile:
        prof_note = "命令行指定"
    else:
        # 片型以 02 的拍板为准；读不出就不猜，按叙事片口径核对并明确提示
        try:
            import render_from_board as _R
            a.profile, why = _R.detect_profile(a.project)
        except Exception as e:                                    # noqa: BLE001
            a.profile, why = None, "读不到 02 的判定（%s）" % e
        if a.profile:
            prof_note = why
        else:
            a.profile = "cinematic"
            prof_note = "片型未确认，按叙事片口径核对——请先让用户拍板并写进 02 画幅栏"

    prof = PROFILES[a.profile]
    q_motion = prof["motion"] if a.motion is None else a.motion
    q_wide = prof["wide"] if a.wide is None else a.wide
    q_short = prof["short"] if a.short is None else a.short
    q_close = prof["close"]

    path = os.path.join(a.project, a.file)
    if not os.path.isfile(path):
        print("找不到", path)
        return 2
    rows = parse(open(path, encoding="utf-8").read())
    if not rows:
        print("没解析到镜头行：表头需含「景别」与「时长」，场标题 `## 场 N｜…`，段标题 `### S01 · …`")
        return 2

    n = len(rows)
    sizes = Counter(r["size"] for r in rows)
    motion = [r for r in rows if any(w in r["cam"] for w in MOTION)]

    def _hit(cell, words):
        """景别匹配按包含判断：`全景（俯）`、`大远景`、`中近景` 都要能算进去。"""
        return any(w in cell for w in words)

    wide = sum(v for k, v in sizes.items() if _hit(k, WIDE))
    close = sum(v for k, v in sizes.items() if _hit(k, CLOSE))
    shorts = [r for r in rows if r["dur"] and r["dur"] <= q_short + 1e-6]
    total = sum(r["dur"] for r in rows)
    no_dur = [r for r in rows if not r["dur"]]

    groups = OrderedDict()
    key = "scene" if any(r["scene"] is not None for r in rows) else "seg"
    for r in rows:
        groups.setdefault(r[key], []).append(r)

    raw_ex = [x.strip() for x in a.exempt.split(",") if x.strip()]
    if key == "scene":
        exempt = {int(x) for x in raw_ex if x.isdigit()}
    else:
        exempt = {x for x in raw_ex if re.fullmatch(r"S\d+b?", x)}
    judged = OrderedDict((g, rs) for g, rs in groups.items() if g not in exempt)
    covered = {g for g, rs in judged.items()
               if any(r["dur"] and r["dur"] <= q_short + 1e-6 for r in rs)}
    need = prof["shorts_min"]
    short_bad = [g for g, rs in judged.items()
                 if len([r for r in rs if r["dur"] and r["dur"] <= q_short + 1e-6]) < need]
    trans = [(r["seg"], r["no"], r["out"]) for r in rows if r["out"] and r["out"] != "硬切"]

    print("镜头体检（片型 %s）：%d 镜 / %d %s ｜ 合计 %.1f 秒" % (
        a.profile, n, len(groups), "场" if key == "scene" else "段", total))
    if prof_note:
        print("  片型依据：%s" % prof_note)
    if key == "seg":
        print("  提示：分镜表没有 `## 场 N` 标题，按段分组统计短切覆盖率")
    if None in groups:
        print("  提示：有 %d 镜不在任何场/段标题下（标题格式须为 `## 场 N` 或 `### S01`）"
              % len(groups[None]))
    if exempt:
        print("  豁免：%s（%s）" % ("、".join(map(str, sorted(exempt, key=str))), "场" if key == "scene" else "段"))
    if no_dur:
        print("  提示：%d 镜未填时长（这些镜不计入短切与总时长）：%s"
              % (len(no_dur), "、".join("%s-%d" % (r["seg"] or "?", r["no"]) for r in no_dur[:6])))
    print("景别：" + "、".join("%s %d" % (k or "(空)", v) for k, v in sizes.most_common()))
    if not any(k for k in sizes if k):
        print("\n03 的景别列还是空的——先把景别/时长/转出填上再来体检（现在判配额等于拿空表开会）")
        return 2
    ok = True

    def judge(name, val, quota, ok_flag, extra=""):
        nonlocal ok
        flag = "达到参考值" if ok_flag else "**建议复看**"
        if not ok_flag:
            ok = False
        print("  %-14s %6s %8s   统计 %-7s %s%s" % (name, val, "", quota, flag, extra))

    print()
    judge("运动镜头", "%d 镜" % len(motion), "%.1f%%" % (len(motion) / n * 100),
          len(motion) / n >= q_motion, "（≥%.0f%%）" % (q_motion * 100))
    judge("大景别", "%d 镜" % wide, "%.1f%%" % (wide / n * 100),
          wide / n >= q_wide, "（≥%.0f%%）" % (q_wide * 100))
    if q_close:
        judge("近景组", "%d 镜" % close, "%.1f%%" % (close / n * 100),
              close / n >= q_close, "（≥%.0f%%）" % (q_close * 100))
    judge("≤%.1f 秒短切" % q_short, "%d 镜" % len(shorts),
          "覆盖 %d/%d %s" % (len(covered), len(judged), "场" if key == "scene" else "段"),
          not short_bad, "（每%s ≥%d）%s" % (
              "场" if key == "scene" else "段", need,
              "　不足：%s" % "、".join(str(g) for g in sorted(short_bad, key=str)) if short_bad else ""))

    if trans:
        print("\n设计过的转场 %d 处：" % len(trans))
        for seg, j, t in trans:
            print("  %s-%d  %s" % (seg or "?", j, t))
    else:
        print("\n转场：全片使用硬切。复看重要切点上信息、动作与声音的承接。")

    # 10. 纯视听呼吸：每集至少一次连续 ≥N 秒无台词（只有环境声与动作）
    if not a.no_breath:
        def run_len(rs):
            best, cur = 0.0, 0.0
            for r in rs:
                d = (r.get("dlg") or "").strip()
                if d in ("", "—", "-", "无"):
                    cur += r["dur"] or 0
                    best = max(best, cur)
                else:
                    cur = 0.0
            return best

        episodes = {"EP01": None}
        try:
            import render_from_board as _R2
            board = open(os.path.join(a.project, a.file), encoding="utf-8").read()
            episodes = _R2.parse_episodes(board) or {"EP01": None}
        except Exception:                                          # noqa: BLE001
            pass
        best_by_ep = OrderedDict((e, 0.0) for e in episodes)
        prev_seg, cur = None, 0.0
        for g, rs in groups.items():
            if g in exempt:
                continue
            for r in rs:
                ep = "EP01"
                if r["seg"]:
                    try:
                        ep = _R2.ep_of(episodes, r["seg"])
                    except Exception:                              # noqa: BLE001
                        ep = "EP01"
                # 呼吸不能跨段：段间有切点与状态交接，连续无台词只在段内算
                if r["seg"] != prev_seg:
                    cur, prev_seg = 0.0, r["seg"]
                d = (r.get("dlg") or "").strip()
                if d in ("", "—", "-", "无"):
                    cur += r["dur"] or 0
                    best_by_ep[ep] = max(best_by_ep.get(ep, 0.0), cur)
                else:
                    cur = 0.0
        eps_bad = [e for e, b in best_by_ep.items() if b + 1e-6 < a.breath]
        judge("纯视听呼吸", "%d/%d 集" % (len(best_by_ep) - len(eps_bad), len(best_by_ep)),
              "每集 ≥%.1fs" % a.breath, not eps_bad,
              "（最长无台词连续：%s）%s" % (
                  "、".join("%s %.1fs" % (e, b) for e, b in best_by_ep.items()),
                  "　不足：%s" % "、".join(eps_bad) if eps_bad else ""))

    if ok:
        print("\n结果: PASS")
        return 0
    if a.strict_quotas:
        print("\n结果: FAIL（项目要求严格执行配额）")
        return 1
    print("\n结果: 建议复看。按剧情与表演决定是否调整镜头。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
