#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""粗剪（animatic）生成器：从项目的镜头数据渲染两份东西，用于在生成视频前验节奏。

  06_animatic.md   镜级粗剪表（时间码 / 用哪张图 / 时长 / 台词 / 声音 / 转出）
  animatic.srt     精确到毫秒的字幕轨（含旁白，标注声源），可直接拖进剪辑软件

用法：
  python3 scripts/make_animatic.py <project-dir>
  python3 scripts/make_animatic.py <project-dir> --no-srt
  python3 scripts/make_animatic.py <project-dir> --out /tmp

两条取数路线（自动选）：
  ① 有 `_build/seg_*.py` → 全字段（推荐，与 03/04/05/prompts 同源）
  ② 没有 `_build` → 直接读 `03_导演分镜表.md` 出「节奏版」粗剪（时长/景别/台词/转出取自表格；
     没有图、没有环境声细节，只用来验节奏）

约定：项目里有 `_build/` 目录，内含 `seg_*.py`，每个模块暴露 `SEGMENTS`（段列表，
每段含 id / shots，每镜含 dur / size / cam / action / prose / spk）。
可选：`_build/registry.py` 的 `REG`（编号 → (落盘文件名, …)）用来显示"用哪张图"；
      `_build/craft.py` 的 `TRANS` / `QUIET` 用来标转场与静场。
"""
import argparse
import glob
import importlib
import os
import re
import sys

NARR_SPK = re.compile(r"^(旁白|画外音|内心独白)")


def _ms(sec):
    sec = max(0.0, sec)
    h = int(sec // 3600)
    m = int(sec % 3600 // 60)
    s = int(sec % 60)
    ms = int(round((sec - int(sec)) * 1000))
    if ms == 1000:
        s += 1
        ms = 0
    return "%02d:%02d:%02d,%03d" % (h, m, s, ms)


def _num(v):
    m = re.search(r"[\d.]+", v or "")
    return float(m.group(0)) if m else 0.0


def load_table(project):
    """没有 _build 时，直接从 03 分镜表取数（节奏版）。"""
    p = os.path.join(project, "03_导演分镜表.md")
    if not os.path.isfile(p):
        sys.exit("既没有 _build/seg_*.py，也没有 03_导演分镜表.md：先把分镜表填出来")
    text = open(p, encoding="utf-8").read()
    head = re.compile(r"^##+\s*(?:场\s*(\d+)|(S\d+\w?))", re.I)
    segs, cur, cols = [], None, None
    for line in text.split("\n"):
        s = line.strip()
        m = head.match(s)
        if m:
            if "<" in s or ">" in s or "__" in s:      # 模板占位，别当正片
                cur, cols = None, None
                continue
            gid = ("S%02d" % int(m.group(1))) if m.group(1) else m.group(2).upper()
            cur = {"id": gid, "shots": []}
            segs.append(cur)
            cols = None
            continue
        if not s.startswith("|"):
            cols = None
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if all(not c or re.fullmatch(r":?-{2,}:?", c) for c in cells):
            continue
        if cols is None:
            cols = {}
            for i, c in enumerate(cells):
                for k in ("#", "景别", "机位", "动作", "说话人", "对白", "时长", "转出", "资产"):
                    if k in c and k not in cols:
                        cols[k] = i
            continue
        if cur is None or "时长" not in cols:
            continue

        def cell(k):
            i = cols.get(k)
            return cells[i] if i is not None and i < len(cells) else ""

        dur = _num(cell("时长"))
        if dur <= 0:
            continue
        dlg = cell("对白")
        dlg = "" if dlg in ("", "—", "-", "无") else dlg
        voice = cell("说话人").strip() or None
        if voice in ("—", "-", "无"):
            voice = None
        if not voice and dlg:
            # 旧表兼容：对白列写成「母亲：台词」时，把说话人剥出来，别读成台词
            m2 = re.match(r"^([^：:<（(\s>]{1,6})\s*[：:]\s*(.+)$", dlg)
            if m2:
                voice, dlg = m2.group(1), m2.group(2)
        if NARR_SPK.match(voice or ""):
            voice = "旁白"
        if dlg:
            prose = "<d>[%s] %s</d>" % (voice or "台词", dlg)
        else:
            prose = ""
        asset = cell("资产")
        me = re.search(r"E\d\d", asset)
        cur["shots"].append({
            "dur": dur,
            "size": cell("景别"),
            "cam": ("取板 %s" % me.group(0)) if me else cell("机位"),
            "action": cell("动作"),
            "prose": prose,
            "voice": voice,
            "tr": cell("转出") or "硬切",
        })
    segs = [x for x in segs if x["shots"]]
    if not segs:
        sys.exit("03 里没读到可用镜（段标题还带 `<…>` `__` 占位，或时长列全空）：先把表填实")
    return segs, {}, {}, {}, "节奏版：取自 03 分镜表（无 _build，无图/无环境声细节）"


def load(project, force_table=False):
    """两条取数路线。_build/ 存在但里面没有 seg_*.py（比如只有 _build/en/）时回落表格路线。"""
    build = os.path.join(project, "_build")
    files = sorted(glob.glob(os.path.join(build, "seg_*.py"))) if os.path.isdir(build) else []
    if force_table or not files:
        if force_table:
            print("（--table）强制从 03 分镜表取数")
        else:
            print("（提示）_build/ 里没有 seg_*.py，改用 03 分镜表出「节奏版」粗剪")
        return load_table(project)
    sys.path.insert(0, build)
    segs = []
    for f in files:
        name = os.path.basename(f)[:-3]
        print("读取 %s …" % os.path.basename(f), file=sys.stderr, flush=True)
        try:
            mod = importlib.import_module(name)
        except Exception as e:
            sys.exit("seg 模块导入失败：%s（%s: %s）\n"
                     "  _build/seg_*.py 顶层只能放常量，别放循环/网络/input()；"
                     "急用可加 --table 从 03 分镜表取数" % (os.path.basename(f), type(e).__name__, e))
        segs.extend(getattr(mod, "SEGMENTS", []))
    reg, trans, quiet = {}, {}, {}
    try:
        from registry import REG
        reg = REG
    except Exception:
        pass
    try:
        from craft import TRANS, QUIET
        trans, quiet = TRANS, QUIET
    except Exception:
        pass
    return segs, reg, trans, quiet, ""


def _dur(x):
    return _num(str(x.get("dur", "")))


def plate_of(cam, reg):
    m = re.search(r"取板 (E\d\d)", cam or "")
    if not m:
        return "—"
    code = m.group(1)
    return reg[code][0] if code in reg else code


def dlg_of(prose):
    return re.findall(r"<d>\[[^\]]*\]\s*(.*?)</d>", prose or "", re.S)


def render(segs, reg, trans, quiet, note="", warns=None):
    warns = [] if warns is None else warns
    md = ["# 06 · 粗剪（animatic）", ""]
    if note:
        md += ["> **%s**。这张表只验节奏与信息，别拿它判断表演或画面质量。" % note, ""]
    md += [
          "与分镜表／剧本／时间轴／提示词同源渲染。**先按这张表把整片「看」一遍，再生成视频**：",
          "每镜用哪张场景板、停多久、谁在说话、声音是什么、怎么转出，全在这一页。", "",
          "| 全片起止 | 段-镜 | 时长 | 景别 | 用哪张图 | 画面一句话 | 台词／旁白 | 声音 | 转出 |",
          "|---|---|---|---|---|---|---|---|---|"]
    srt, idx, t, bad = [], 0, 0.0, 0
    for s in segs:
        for j, x in enumerate(s["shots"], 1):
            d = _dur(x)
            if d <= 0.05:
                bad += 1
                continue
            prose = x.get("prose") or ""
            if prose.count("<d>") != prose.count("</d>"):
                warns.append("%s-%d 的 <d> 没有闭合，这句台词不会进字幕" % (s["id"], j))
            lines = dlg_of(prose)
            voice = x.get("voice") or ("旁白" if re.search(
                r"画外音|内心独白|旁白|voiceover|inner monologue",
                (x.get("prose") or "")[:200], re.I) else "台词")
            dcell = "<br>".join(lines) if lines else "—"
            tr = trans.get((s["id"], j))
            trc = x.get("tr") or (("%s：%s" % tr) if tr else "硬切")
            q = "**静场**" if s["id"] in quiet else "环境声"
            md.append("| %6.1f–%6.1fs | %s-%d | %.1fs | %s | `%s` | %s | %s | %s | %s |"
                      % (t, t + d, s["id"], j, d, x.get("size", ""),
                         plate_of(x.get("cam"), reg), x.get("action", ""), dcell, q, trc))
            if lines:
                total = sum(len(y) for y in lines) or 1
                pos = t + min(0.3, max(0.0, d - 0.4))   # 短镜不预留下白，避免起止倒挂
                avail = max(0.0, t + d - pos)
                for y in lines:
                    end = pos + avail * len(y) / total
                    if end - pos < 0.2:
                        end = min(pos + 0.2, t + d)
                    if end <= pos:                       # 兜底：SRT 不允许 end <= start
                        end = pos + 0.001
                    idx += 1
                    srt.append("%d\n%s --> %s\n%s：%s\n" % (idx, _ms(pos), _ms(end), voice, y))
                    pos = end
            t = round(t + d, 3)
    md += ["", "总长 **%.1f 秒**。字幕轨见 `animatic.srt`（%d 条）。" % (t, idx), "",
           "**怎么用**：① 按本表时长把每个镜的场景板摆进时间线；② 拖入 `animatic.srt` 当字幕；"
           "③ 用配音或人声代读走一遍；④ 只改三件事——哪段让人想快进、哪句听不清、哪个转场生硬；"
           "⑤ 改完重跑渲染再走一遍。**这一步改的是文字，成本几乎为零。**", "",
           "**注意**：粗剪只看节奏与信息，不看表演。表演问题要到生成后才看得见，但节奏问题在这一步就能定死。"]
    return "\n".join(md) + "\n", "\n".join(srt), t, idx


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--out", default=None, help="输出目录，默认就是项目根")
    ap.add_argument("--no-srt", action="store_true")
    ap.add_argument("--table", action="store_true",
                    help="跳过 _build/，强制从 03 分镜表取数（seg 模块疑似卡住时的逃生口）")
    a = ap.parse_args()
    segs, reg, trans, quiet, note = load(a.project, force_table=a.table)
    if not segs:
        sys.exit("没读到任何 SEGMENTS（段里没有时长 >0 的镜）")
    ids = [s["id"] for s in segs]
    warns = []
    dup = sorted(set(i for i in ids if ids.count(i) > 1))
    if dup:
        warns.append("段号重复：%s（多份 seg_*.py 里同号段会重复进表）" % "、".join(dup))
    md, srt, total, n = render(segs, reg, trans, quiet, note, warns)
    out = a.out or a.project
    os.makedirs(out, exist_ok=True)
    open(os.path.join(out, "06_animatic.md"), "w", encoding="utf-8").write(md)
    if not a.no_srt:
        open(os.path.join(out, "animatic.srt"), "w", encoding="utf-8").write(srt)
    print("OK  粗剪：%d 段 / %d 镜 / %.1f 秒" % (len(segs), sum(len(s["shots"]) for s in segs), total))
    for w in warns:
        print("    ⚠ " + w)
    print("    06_animatic.md" + ("（--no-srt：本次没写字幕轨）" if a.no_srt else " ｜ animatic.srt（%d 条）" % n))
    return 0


if __name__ == "__main__":
    sys.exit(main())
