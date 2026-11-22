#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""粗剪（animatic）生成器：从项目的镜头数据渲染两份东西，用于在生成视频前验节奏。

  06_animatic.md   镜级粗剪表（时间码 / 用哪张图 / 时长 / 台词 / 声音 / 转出）
  animatic.srt     精确到毫秒的字幕轨（含旁白，标注声源），可直接拖进剪辑软件

用法：
  python3 scripts/make_animatic.py <project-dir>
  python3 scripts/make_animatic.py <project-dir> --no-srt
  python3 scripts/make_animatic.py <project-dir> --out /tmp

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


def load(project):
    build = os.path.join(project, "_build")
    if not os.path.isdir(build):
        sys.exit("找不到 %s/_build（本脚本要求镜头数据在 _build/seg_*.py 里）" % project)
    sys.path.insert(0, build)
    files = sorted(glob.glob(os.path.join(build, "seg_*.py")))
    if not files:
        sys.exit("_build/ 下没有 seg_*.py")
    segs = []
    for f in files:
        mod = importlib.import_module(os.path.basename(f)[:-3])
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
    return segs, reg, trans, quiet


def plate_of(cam, reg):
    m = re.search(r"取板 (E\d\d)", cam or "")
    if not m:
        return "—"
    code = m.group(1)
    return reg[code][0] if code in reg else code


def dlg_of(prose):
    return re.findall(r"<d>\[[^\]]*\]\s*(.*?)</d>", prose or "", re.S)


def render(segs, reg, trans, quiet):
    md = ["# 06 · 粗剪（animatic）", "",
          "与分镜表／剧本／时间轴／提示词同源渲染。**先按这张表把整片「看」一遍，再生成视频**：",
          "每镜用哪张场景板、停多久、谁在说话、声音是什么、怎么转出，全在这一页。", "",
          "| 全片起止 | 段-镜 | 时长 | 景别 | 用哪张图 | 画面一句话 | 台词／旁白 | 声音 | 转出 |",
          "|---|---|---|---|---|---|---|---|---|"]
    srt, idx, t = [], 0, 0.0
    for s in segs:
        for j, x in enumerate(s["shots"], 1):
            d = float(x["dur"])
            lines = dlg_of(x.get("prose", ""))
            voice = "旁白" if re.search(r"画外音|内心独白|旁白|voiceover|inner monologue",
                                       (x.get("prose") or "")[:200], re.I) else "台词"
            dcell = "<br>".join(lines) if lines else "—"
            tr = trans.get((s["id"], j))
            trc = ("%s：%s" % tr) if tr else "硬切"
            q = "**静场**" if s["id"] in quiet else "环境声"
            md.append("| %6.1f–%6.1fs | %s-%d | %.1fs | %s | `%s` | %s | %s | %s | %s |"
                      % (t, t + d, s["id"], j, d, x.get("size", ""),
                         plate_of(x.get("cam"), reg), x.get("action", ""), dcell, q, trc))
            if lines:
                total = sum(len(y) for y in lines) or 1
                cur = t + 0.3
                for y in lines:
                    span = max(0.8, (d - 0.6) * len(y) / total)
                    end = min(cur + span, t + d)
                    idx += 1
                    srt.append("%d\n%s --> %s\n%s：%s\n" % (idx, _ms(cur), _ms(end), voice, y))
                    cur = end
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
    a = ap.parse_args()
    segs, reg, trans, quiet = load(a.project)
    if not segs:
        sys.exit("没读到任何 SEGMENTS")
    md, srt, total, n = render(segs, reg, trans, quiet)
    out = a.out or a.project
    os.makedirs(out, exist_ok=True)
    open(os.path.join(out, "06_animatic.md"), "w", encoding="utf-8").write(md)
    if not a.no_srt:
        open(os.path.join(out, "animatic.srt"), "w", encoding="utf-8").write(srt)
    print("OK  粗剪：%d 段 / %d 镜 / %.1f 秒" % (len(segs), sum(len(s["shots"]) for s in segs), total))
    print("    06_animatic.md" + ("" if a.no_srt else " ｜ animatic.srt（%d 条）" % n))
    return 0


if __name__ == "__main__":
    sys.exit(main())
