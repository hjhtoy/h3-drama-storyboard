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

import render_from_board as board

NARR_SPK = board.NARR_SPK


def _ms(sec):
    seconds, ms = divmod(max(0, round(sec * 1000)), 1000)
    minutes, s = divmod(seconds, 60)
    h, m = divmod(minutes, 60)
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
            gid = board.norm_sid("S" + m.group(1) if m.group(1) else m.group(2))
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
        utterances = board.shot_utterances({"spk": voice or "", "dlg": dlg})
        asset = cell("资产")
        camera = cell("机位")
        me = re.search(r"E\d{2,}", camera) or re.search(r"E\d{2,}", asset)
        cur["shots"].append({
            "dur": dur,
            "size": cell("景别"),
            "cam": ("取板 %s" % me.group(0)) if me else camera,
            "action": cell("动作"),
            "utterances": utterances,
            "tr": cell("转出") or "硬切",
        })
    segs = [x for x in segs if x["shots"]]
    if not segs:
        sys.exit("03 里没读到可用镜（段标题还带 `<…>` `__` 占位，或时长列全空）：先把表填实")
    _, files = board.asset_names(project)
    return segs, {code: (name,) for code, name in files.items()}, {}, {}, "节奏版：取自 03 分镜表"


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
    m = re.search(r"\b(E\d{2,})\b|(?:取板|同)\s*(E\d{2,})", cam or "")
    if not m:
        return "—"
    code = m.group(1) or m.group(2)
    return reg[code][0] if code in reg else code


def dlg_of(prose):
    return re.findall(r"<d>\[[^\]]*\]\s*(.*?)</d>", prose or "", re.S)


def shot_lines(shot):
    if "utterances" in shot:
        return shot["utterances"]
    prose = shot.get("prose") or ""
    voice = shot.get("voice") or shot.get("spk")
    if not voice:
        voice = "旁白" if re.search(r"画外音|内心独白|旁白|voiceover|inner monologue", prose[:200], re.I) else ""
    return [(voice, line) for line in dlg_of(prose)]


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
            lines = shot_lines(x)
            dcell = "<br>".join(words for _, words in lines) if lines else "—"
            tr = trans.get((s["id"], j))
            trc = x.get("tr") or (("%s：%s" % tr) if tr else "硬切")
            q = "**静场**" if s["id"] in quiet else "环境声"
            md.append("| %.3f–%.3fs | %s-%d | %.3fs | %s | `%s` | %s | %s | %s | %s |"
                      % (t, t + d, s["id"], j, d, x.get("size", ""),
                         plate_of(x.get("cam"), reg), x.get("action", ""), dcell, q, trc))
            if lines:
                total = sum(len(words) for _, words in lines) or 1
                pos = t + min(0.3, max(0.0, d - 0.4))   # 短镜不预留下白，避免起止倒挂
                avail = max(0.0, t + d - pos)
                for voice, y in lines:
                    label = "旁白" if NARR_SPK.match(voice or "") else (voice or "台词")
                    end = pos + avail * len(y) / total
                    if end - pos < 0.2:
                        end = min(pos + 0.2, t + d)
                    if end <= pos:                       # 兜底：SRT 不允许 end <= start
                        end = pos + 0.001
                    idx += 1
                    srt.append("%d\n%s --> %s\n%s：%s\n" % (idx, _ms(pos), _ms(end), label, y))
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
    ap.add_argument("--preview", action="store_true", help="另出可在浏览器播放的 animatic.html")
    audio = ap.add_mutually_exclusive_group()
    audio.add_argument("--scratch-voices", action="store_true", help="用 macOS say 生成临时配音，须配合 --preview")
    audio.add_argument("--preview-audio", help="挂载与时间轴对齐的临时混音文件，须配合 --preview")
    a = ap.parse_args()
    if (a.scratch_voices or a.preview_audio) and not a.preview:
        ap.error("--scratch-voices 与 --preview-audio 须配合 --preview")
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
    if a.preview:
        from animatic_preview import write_preview
        clips = []
        for segment in segs:
            for i, shot in enumerate(segment["shots"], 1):
                duration = _dur(shot)
                if duration <= 0.05:
                    continue
                clips.append((f"{board.norm_sid(segment['id'])}-{i}", duration,
                              plate_of(shot.get("cam"), reg), shot.get("action", ""), shot_lines(shot)))
        try:
            preview, review = write_preview(a.project, out, clips, a.scratch_voices, a.preview_audio,
                                            board.detect_profile(a.project)[0] == "short")
        except (OSError, ValueError) as exc:
            print(f"可播放粗剪生成失败：{exc}", file=sys.stderr)
            return 1
        print(f"    {preview}")
        for message in review:
            print(f"    复看：{message}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
