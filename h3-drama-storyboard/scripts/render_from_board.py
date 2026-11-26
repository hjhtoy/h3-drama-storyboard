#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""单源渲染器：以 03_导演分镜表.md 为唯一镜头数据源，渲染 04 分场剧本 / 05 时间轴骨架（以及可选的 prompts）。

为什么要有它
    04/05/prompts 手抄一遍，改一段时长就会漂三处：剧本里的〔Sxx〕还是旧秒数、时间轴的总长对不上、
    提示词文件名里的 NNs 与收束句打架。这个脚本把"能机器算的东西"全部算掉：场号、段号、镜号、
    时间码、时长、台词字数、集归属、文件名秒数、收束句。人只负责两件机器算不出来的事——
    02C 的视听决策，和提示词里的英文/中文正文。

用法
    python3 scripts/render_from_board.py <project-dir>              # 只渲染 04 + 05
    python3 scripts/render_from_board.py <project-dir> --prompts    # 同时拼装 prompts/（需要 _build/en/）
    python3 scripts/render_from_board.py <project-dir> --dry-run    # 只打印将要写什么

取数约定（与 check_lens.py 同构）
    ## 场 N｜地点｜内/外景·时间      场标题
    ### S01 · 一句话（NN 秒）        段标题（S01b 表示插入/接续段）
    镜头表表头含「景别」「时长」「转出」即可，按表头名取列，加列不读错

04 / 05 的字段全部来自 03；03 里没有的（在场人物名、集归属）分别从 01 资产清单与 03 的分集表取。

prompts 的取数（可选）
    _build/en/S01.txt   英文正文（人写一次），格式见文末 SAMPLE
    _build/cn/S01.txt   中文对照轨（可选；没有就跳过 cn）
    机器负责：六段式骨架、<Subject N> 编号、<Picture N> 编号、At MM:SS.mmm 切点、
             <d>[Chinese] 台词逐字、文件名 NNs、收束句、retention 行；人负责：画面/表演/环境句。
"""
import argparse
import os
import re
import sys

from duration_limits import SEGMENT_MAX_SECONDS
from production_voices import NARRATION as NARR_SPK, description, load as load_voices

TC = lambda t: "%02d:%02d.%03d" % (int(t) // 60, int(t) % 60, int(round((t - int(t)) * 1000)))

SCENE_RE = re.compile(r"^##\s*场\s*(\d+)\s*[｜|]\s*([^｜|\n]+?)\s*[｜|]\s*(.+?)\s*$")
SEG_RE = re.compile(r"^###\s*(S\d+\w?)\s*[·・.、]\s*(.+?)\s*$")
DUR_IN_TITLE = re.compile(r"[（(]\s*(\d+(?:\.\d+)?)\s*秒\s*[）)]")
EP_RANGE = re.compile(r"(S\d+\w?)\s*[–—\-~]\s*(S\d+\w?)?")


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def num(v):
    m = re.search(r"\d+(?:\.\d+)?", v or "")
    return float(m.group(0)) if m else 0.0


def cjk(s):
    return len(re.sub(r"[^\u4e00-\u9fa5A-Za-z0-9]", "", s or ""))


def norm_sid(raw):
    """段号规范化：S1 / s01 / S04B → S01 / S04b（两位补零、后缀小写，全流程同一种写法）。"""
    m = re.match(r"^S(\d+)([a-zA-Z]?)$", (raw or "").strip(), re.I)
    return "S%02d%s" % (int(m.group(1)), m.group(2).lower()) if m else (raw or "")


def _seg_no(sid):
    m = re.match(r"S(\d+)([a-zA-Z]?)", sid or "")
    return (int(m.group(1)), m.group(2).lower()) if m else None


def parse_episodes(text):
    """分集表：| EP01 | 预计时长 | S01–S05 | … |  →  {"EP01": [(S01, S05)]}；S05– 视为开区间"""
    out, in_ep = {}, False
    for line in text.split("\n"):
        s = line.strip()
        if re.match(r"^##+\s*分集", s):
            in_ep = True
            continue
        if in_ep and s.startswith("##"):
            in_ep = False
        if not in_ep or not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if len(cells) < 3 or not re.match(r"^EP\d+", cells[0], re.I):
            continue
        rngs = []
        for m in EP_RANGE.finditer(cells[2]):
            rngs.append((norm_sid(m.group(1)), norm_sid(m.group(2)) if m.group(2) else None))
        out[cells[0].upper()] = rngs or None
    return out


def parse_03(text):
    scenes, cur_scene, cur_seg, cols = [], None, None, None
    for line in text.split("\n"):
        s = line.strip()

        m = SCENE_RE.match(s)
        if m:
            if "<" in s or ">" in s:
                cur_scene, cur_seg, cols = None, None, None
                continue
            cur_scene = dict(no=m.group(1), place=m.group(2), io=m.group(3), func="", segs=[])
            scenes.append(cur_scene)
            cur_seg = None
            cols = None
            continue

        m = SEG_RE.match(s)
        if m and cur_scene is not None:
            if "<" in s or ">" in s or "__" in s:
                cur_seg, cols = None, None
                continue
            title = m.group(2)
            dm = DUR_IN_TITLE.search(title)
            cur_seg = dict(id=norm_sid(m.group(1)), title=DUR_IN_TITLE.sub("", title).strip(),
                           declared=float(dm.group(1)) if dm else None, scene=cur_scene["no"],
                           func="", shots=[], start_note="", note="")
            cur_scene["segs"].append(cur_seg)
            cols = None
            continue

        if s.startswith(("**起幅**", "**说明", "**本段任务**", "**视觉论点", "**戏剧节拍**", "**段间衔接**")):
            if cur_seg is not None:
                body = re.sub(r"^\*\*[^*]+\*\*\s*[：:]?\s*", "", s).strip()
                if s.startswith("**起幅**"):
                    cur_seg["start_note"] = body
                elif s.startswith("**本段任务**"):
                    cur_seg["task"] = body
                elif s.startswith("**视觉论点"):
                    cur_seg["claim"] = body
                elif s.startswith("**戏剧节拍**"):
                    cur_seg["beat"] = body
                elif s.startswith("**段间衔接**"):
                    cur_seg["handoff"] = body
                else:
                    cur_seg["note"] = body
            continue

        if s.startswith("**场次功能") or s.startswith("**功能"):
            if cur_scene is not None:
                cur_scene["func"] = re.sub(r"^\*\*[^*]+\*\*\s*[：:]?\s*", "", s).strip()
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
                for k in ("景别", "机位", "动作", "说话人", "对白", "时长", "结束状态", "转出",
                          "资产", "起始位置", "相对前镜", "#", "镜号"):
                    if k in c and k not in cols:
                        cols[k] = i
            continue
        if cur_seg is None or "时长" not in cols:
            continue

        def cell(k):
            i = cols.get(k)
            return cells[i] if i is not None and i < len(cells) else ""

        dur = num(cell("时长"))
        if dur <= 0:
            continue
        dlg = cell("对白")
        dlg = "" if dlg in ("", "—", "-", "无") else dlg
        spk = cell("说话人")
        if not spk and dlg:
            # 旧表（无「说话人」列）兼容：若对白列写成「母亲：台词」，剥出说话人，
            # 免得它被当成台词念出来。列存在时一律以列为准，不做猜解。
            m = re.match(r"^([^：:]{1,8})\s*[：:]\s*(.+)$", dlg)
            if m:
                spk, dlg = m.group(1).strip(), m.group(2).strip()
        if spk in ("—", "-", "无"):
            spk = ""
        cur_seg["shots"].append(dict(
            no=len(cur_seg["shots"]) + 1, size=cell("景别"), cam=cell("机位"),
            assets=cell("资产"), pos=cell("起始位置"), action=cell("动作"), spk=spk, dlg=dlg,
            dur=dur, end=cell("结束状态"), diff=cell("相对前镜"), tr=cell("转出") or "硬切",
        ))
    scenes = [x for x in scenes if x["segs"]]
    return scenes


def seg_map(scenes):
    out = []
    for sc in scenes:
        for sg in sc["segs"]:
            out.append((sc, sg))
    return out


def ep_of(episodes, sid):
    n = _seg_no(sid)
    if not n:
        return "EP01"
    for ep, rngs in episodes.items():
        if not rngs:
            continue
        for a, b in rngs:
            na, nb = _seg_no(a), (_seg_no(b) if b else None)
            if not na:
                continue
            if nb:
                if na <= n <= nb:
                    return ep
            elif n >= na:
                return ep
    return "EP01"


def asset_names(project):
    """01 资产清单：### A01 父亲（…） → {"A01": "父亲"}；01C 的落盘文件名另取。"""
    names, pngs = {}, {}
    p1 = os.path.join(project, "01_资产清单.md")
    if os.path.isfile(p1):
        t1 = read(p1)
        for code, label in re.findall(r"^\|\s*([AEP]\d\d)\s*\|\s*([^|\n]+)", t1, re.M):
            if label.strip() and ".png" not in label:
                names.setdefault(code, label.strip())
        for m in re.finditer(r"^###\s*([AEP]\d\d)\s*([^\n（(]*)", t1, re.M):
            names[m.group(1)] = m.group(2).strip() or m.group(1)
        # 01 清单自带「落盘文件」，没有 01C 时也要能对账到真实 PNG 名
        for blk in re.split(r"^###\s+", t1, flags=re.M)[1:]:
            head = blk.split("\n", 1)[0]
            m = re.match(r"([AEP]\d\d)\b", head)
            fn = re.search(r"落盘文件[^：:]*[：:]\s*`?([^`\n]+\.png)`?", blk)
            if m and fn:
                pngs[m.group(1)] = os.path.basename(fn.group(1).strip())
    p2 = os.path.join(project, "01C_资产生图提示词.md")
    if os.path.isfile(p2):
        t = read(p2)
        for blk in re.split(r"^###\s+", t, flags=re.M)[1:]:
            head = blk.split("\n", 1)[0]
            m = re.match(r"([AEP]\d\d)\b", head)
            fn = re.search(r"落盘文件[：:]\s*`?([^`\n]+\.png)`?", blk)
            if m and fn:
                pngs[m.group(1)] = os.path.basename(fn.group(1).strip())
    return names, pngs


# ---------------------------------------------------------------- 04
def shot_utterances(shot):
    """展开同镜多句。旧表可用一个声源，其余格式使用与对白逐条对应的说话人。"""
    words = re.split(r"<br\s*/?>", shot["dlg"])
    speakers = [speaker.strip() for speaker in re.split(r"[／/]", shot["spk"])]
    if len(speakers) == 1:
        speakers *= len(words)
    return [(speakers[i] if i < len(speakers) else "", text.strip())
            for i, text in enumerate(words) if text.strip()]


def dlg_line(sh):
    """一句台词在 04 里的写法：人物用「名字：台词」，旁白用「（旁白·N1）正文」（与 00S 同构）。"""
    spk = (sh.get("spk") or "").strip()
    if not spk:
        return sh["dlg"]
    if NARR_SPK.match(spk):
        return "（%s）%s" % (spk, sh["dlg"])
    return "%s：%s" % (spk, sh["dlg"])


def render_04(title, scenes, names):
    L = ["# 04 分场剧本 · %s" % title, "",
         "> 由 `03_导演分镜表.md` 渲染（`scripts/render_from_board.py`），**不要手改**：改 03 再重渲染。",
         "> 用途：对词、配音、剪辑对位。台词逐字取自 03，台词创作与定稿在 `00S_场景稿.md`（开关=开时）。", ""]
    for sc in scenes:
        L.append("## 场 %s｜%s｜%s" % (sc["no"], sc["place"], sc["io"]))
        codes = []
        for sg in sc["segs"]:
            for sh in sg["shots"]:
                for c in re.findall(r"[AEP]\d\d", sh["assets"]):
                    if c.startswith("A") and c not in codes:
                        codes.append(c)
        if codes:
            L.append("**在场**：" + " · ".join("%s %s" % (c, names.get(c, "")) if names.get(c) else c
                                      for c in codes))
        if sc["func"]:
            L.append("**场次功能 / 冲突 / 状态变化**：%s" % sc["func"])
        L.append("")
        for sg in sc["segs"]:
            dur = sum(x["dur"] for x in sg["shots"])
            L.append("### 〔%s · %s〕（%.1f 秒 / %d 镜）" % (sg["id"], sg["title"], dur, len(sg["shots"])))
            L.append("")
            for sh in sg["shots"]:
                head = "｜".join(x for x in (sh["size"], sh["cam"]) if x)
                tail = (" ｜收：" + sh["end"]) if sh.get("end") else ""
                L.append("%d. %s：%s%s" % (sh["no"], head or "镜", sh["action"] or "（动作待补 03）", tail))
                for speaker, words in shot_utterances(sh):
                    L.append("   " + dlg_line({"spk": speaker, "dlg": words}))
            L.append("")
    return "\n".join(L).rstrip() + "\n"


# ---------------------------------------------------------------- 05
def render_05(title, scenes, episodes, profile):
    cap = SEGMENT_MAX_SECONDS
    segs = []
    t = 0.0
    for sc, sg in seg_map(scenes):
        d = sum(x["dur"] for x in sg["shots"])
        words = sum(cjk(text) for shot in sg["shots"] for _, text in shot_utterances(shot))
        segs.append(dict(scene=sc, sg=sg, start=t, dur=d, words=words, ep=ep_of(episodes, sg["id"])))
        t += d

    L = ["# 05 时间轴骨架 · %s" % title, "",
         "> 由 `03_导演分镜表.md` 渲染，**不要手改**；数值与 `prompts/Sxx_…_NNs.txt` 的收束句同源。",
         "> 片段上限：%.0f 秒/段（%s）。" % (cap, "竖屏短剧" if profile == "short" else "叙事片"), "",
         "## 一、段级（全片 %d 段 / 总长 %.2f 秒 / %d 分 %02d 秒）" % (
             len(segs), t, int(t // 60), int(t % 60)), "",
         "| 集 | 段号 | 标题 | 全片起止 | 集内起止 | 时长 | 镜数 | 台词字数 | 台词估算 | 无台词留白 | 戏剧节拍 |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    ep_start = {}
    for x in segs:
        ep = x["ep"]
        s0 = ep_start.setdefault(ep, x["start"])
        est = x["words"] / 4.3 + (1.2 if x["words"] else 0)
        L.append("| %s | %s | %s | %s–%s | %.1f–%.1f | %.1f 秒 | %d | %d | %.1f 秒 | %.1f 秒 | %s |" % (
            ep, x["sg"]["id"], x["sg"]["title"], TC(x["start"]), TC(x["start"] + x["dur"]),
            x["start"] - s0, x["start"] + x["dur"] - s0, x["dur"], len(x["sg"]["shots"]),
            x["words"], est, max(0.0, x["dur"] - est), x["sg"].get("beat") or "—"))

    L += ["", "## 二、镜级", "",
          "| 段-镜 | 起止 | 时长 | 景别 | 台词字数 | 动作 |", "|---|---|---|---|---|---|"]
    tt = 0.0
    for x in segs:
        for sh in x["sg"]["shots"]:
            L.append("| %s-%d | %s–%s | %.1f 秒 | %s | %d | %s |" % (
                x["sg"]["id"], sh["no"], TC(tt), TC(tt + sh["dur"]), sh["dur"],
                sh["size"] or "（空）",
                sum(cjk(text) for _, text in shot_utterances(sh)), (sh["action"] or "")[:40]))
            tt += sh["dur"]

    over = [x for x in segs if x["dur"] > cap]
    L += ["", "## 三、上限余量（上限 %.0f 秒）" % cap, "",
          "| 段号 | 时长 | 余量 | 判定 |", "|---|---|---|---|"]
    for x in segs:
        room = cap - x["dur"]
        L.append("| %s | %.1f 秒 | %+.1f 秒 | %s |" % (
            x["sg"]["id"], x["dur"], room, "**超限**" if room < 0 else "OK"))

    L += ["", "## 四、段间交接", "",
          "| 上段 → 下段 | 结束状态 | 下段起幅 | 承接方式与线索 | 判定 |", "|---|---|---|---|---|"]
    for i, x in enumerate(segs[:-1]):
        last = x["sg"]["shots"][-1]
        nxt = segs[i + 1]
        first = nxt["sg"]["shots"][0]
        start_note = nxt["sg"].get("start_note") or first["pos"] or "（未填）"
        L.append("| %s → %s | %s | %s | %s | 人工核（因果与时空、动作结果、人物、道具、场景与声线） |" % (
            x["sg"]["id"], nxt["sg"]["id"], last["end"] or "（未填）", start_note,
            nxt["sg"].get("handoff") or "（待注明）"))

    L += ["", "## 五、分集合计", "",
          "| 集 | 段数 | 时长 | 集尾时间码 |", "|---|---|---|---|"]
    eps = []
    for x in segs:
        if x["ep"] not in eps:
            eps.append(x["ep"])
    for ep in eps:
        rows = [x for x in segs if x["ep"] == ep]
        d = sum(r["dur"] for r in rows)
        end_tc = TC(max(r["start"] + r["dur"] for r in rows))
        L.append("| %s | %d | %.1f 秒 | %s |" % (ep, len(rows), d, end_tc))

    if over:
        tail = " **有 %d 段超过上限**：%s" % (len(over), "、".join(x["sg"]["id"] for x in over))
    else:
        tail = " 全部段在上限内"
    L += ["", "合计：%d 段 / %.2f 秒。" % (len(segs), t) + tail]
    return "\n".join(L) + "\n", segs, t


# ---------------------------------------------------------------- prompts
SAMPLE = """# _build/en/S01.txt —— 每段一个文件，键值行 + shots 块；{{A01}} 会被换成 <Subject N>
summary: A clerk comes home and pushes a brass watch across the table.
style: Photoreal, 35mm, low saturation, soft window light from the left.
env: 本段环境：19 世纪小职员家的夜饭厅，油灯吊在桌上，地面为打蜡木板，窗外左侧为深蓝夜色。
sound: Room tone, clock tick, a chair creak, low breath.
music: N/A
A01: is the father, a clerk in a grey wool coat, brass watch chain, yellowed stiff collar.
E01: is the dining room at night, oval table under the oil lamp, waxed boards, window left, inner door right.
P01: is the brass watch, worn case, hair-thin scratch on the lid.
A01 retention: partially_preserved - only hands and the watch chain enter frame.
shots:
1: 越肩中景，父亲坐下，把表推到桌心；本镜场景取 {{E01}}（E01 板）：机位在窗侧、朝内门方向；画面左侧是门框与墙，右侧是空椅与油灯；脚下打蜡木板；灯在画左上，影向右下压。
2: 近景，手停在半空；本镜场景取 {{E01}}（E01 板）：机位降到桌面高度；画面左侧是父亲袖口，右侧是表；脚下木板纹理清晰；灯焰在焦外画右上。
"""


def load_en(project, sid):
    p = os.path.join(project, "_build", "en", sid + ".txt")
    return p if os.path.isfile(p) else None


def load_cn(project, sid):
    p = os.path.join(project, "_build", "cn", sid + ".txt")
    return p if os.path.isfile(p) else None


def parse_en(text):
    meta, shots, cur = {}, {}, None
    for line in text.split("\n"):
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if s.lower().startswith("shots"):
            cur = "shots"
            continue
        if cur == "shots":
            m = re.match(r"^(\d+)\s*[：:]\s*(.+)$", s)
            if m:
                shots[int(m.group(1))] = m.group(2).strip()
            continue
        m = re.match(r"^([^:：]{1,24})\s*[：:]\s*(.+)$", s)
        if m:
            meta[m.group(1).strip()] = m.group(2).strip()
    return meta, shots


def build_prompt(project, sc, sg, meta, shots, names, pngs, ep, cn=False, voices=None):
    codes = []
    for sh in sg["shots"]:  # 先按 03 的资产列定出场顺序（真数据）
        for c in re.findall(r"[AEP]\d\d", sh["assets"]):
            if c not in codes:
                codes.append(c)
    for k in meta:  # 再补正文里额外声明的状态图等
        if re.match(r"^[AEP]\d\d$", k) and k not in codes:
            codes.append(k)
    idx = {c: i + 1 for i, c in enumerate(codes)}
    total = sum(x["dur"] for x in sg["shots"])

    L = ["subject_definitions:"]
    for c in codes:
        d = meta.get(c, "")
        if not d:
            d = "is %s, keep it exactly as numbered in 01_资产清单.md." % names.get(c, c)
        png = pngs.get(c) or "%s_%s.png" % (c, names.get(c, "未命名"))
        d = d.rstrip("。 .")
        d = re.sub(r"人物条目只提供人物形貌与服装，背景一律取本场景条目，不得保留任何灰.影棚无缝底[。.]?", "", d).rstrip("，,。 .")
        line = "<Subject %d> %s, see %s <Picture %d>。" % (idx[c], d, png, idx[c])
        if c.startswith("E"):
            line += "人物条目只提供人物形貌与服装，背景一律取本场景条目，不得保留任何灰白影棚无缝底。"
        L.append(line)

    L += ["", "summary:", "[reference generation] %s" % (meta.get("summary") or sg["title"]), "",
          "retention_analysis:"]
    used = {c: [] for c in codes}
    for sh in sg["shots"]:
        present = set(re.findall(r"[AEP]\d\d", sh["assets"]))
        for c in codes:
            if c in present or "{{%s}}" % c in shots.get(sh["no"], ""):
                used[c].append(sh["no"])
    def anchor_text(desc, cn=False):
        t = re.sub(r"\s*see\s+\S+\.png.*$", "", desc or "")
        t = re.sub(r"人物条目只提供人物形貌与服装，背景一律取本场景条目，不得保留任何灰.影棚无缝底[。.]?", "", t)
        t = re.sub(r"^\s*(is|是)\s+", "", t)
        parts = [x.strip(" 。.,，") for x in re.split(r"[,，]", t) if x.strip(" 。.,，")]
        if len(parts) > 1:
            parts = parts[1:]          # 去掉人名/条目名
        parts = parts[:5]
        if not parts:
            return ""
        if cn:
            return "保留" + "、".join(parts) + "。"
        if len(parts) == 1:
            return "keep " + parts[0] + "."
        return "keep " + ", ".join(parts[:-1]) + " and " + parts[-1] + "."

    for c in codes:
        n = idx[c]
        mark = meta.get("%s retention" % c)
        if not mark:
            a = anchor_text(meta.get(c, ""), cn)
            if a:
                mark = "fully_preserved - " + a
            else:
                mark = "fully_preserved - keep every anchor as numbered in 01_资产清单.md."
        where = used[c] or [sh["no"] for sh in sg["shots"]]
        L.append("<Subject %d> (appears in %s): %s" % (
            n, ", ".join("[Shot %d]" % x for x in where), mark))

    env_text = re.sub(r"^第?本段环境\s*[：:]\s*", "", meta.get("env") or "（待补本段环境）")
    L += ["", "detailed_description:", meta.get("style") or "Photoreal, natural light, restrained colour.",
          ("本段环境：%s" if cn else "Environment for this segment: %s") % env_text]
    segment_task = sg.get("task") or sg.get("claim")
    if cn:
        claim = (segment_task or meta.get("claim") or "").strip().rstrip("。 .")
        if claim and not re.match(r"本段要让观众看见", claim):
            claim = "本段要让观众看见：%s" % claim
    else:
        claim = (meta.get("task_en") or meta.get("claim_en") or meta.get("claim") or segment_task or "").strip().rstrip("。 .")
        if claim and not re.match(r"What this segment must show", claim, re.I):
            claim = "What this segment must show: %s" % claim
    if claim:
        L.append(claim)
    spk_map = {}
    character_subjects = {names[code]: idx[code] for code in codes if code.startswith("A") and code in names}
    for sh in sg["shots"]:
        body = shots.get(sh["no"], "")
        for c in codes:
            body = body.replace("{{%s}}" % c, "<Subject %d>" % idx[c])
        if sh["no"] == 1:
            L.append("[Shot 1] %s" % (body or "（待补第 1 镜正文）"))
        else:
            offset = sum(x["dur"] for x in sg["shots"][:sh["no"] - 1])
            L.append("[Shot %d] At %s, %s" % (sh["no"], TC(offset), body or "（待补本镜正文）"))
        for spk, words in shot_utterances(sh):
            voice_id = voices.speakers[spk] if voices is not None else None
            profile = voices.profiles[voice_id] if voice_id else None
            key = voice_id or spk
            sx = spk_map.setdefault(key, len(spk_map) + 1)
            subject_id = character_subjects.get(spk)
            subject = f"<Subject {subject_id}>" if subject_id else f"S{sx}"
            narrated = NARR_SPK.match(spk)
            language = profile.get("language", "Chinese") if profile else "Chinese"
            if cn:
                actor = "画外音" if narrated else subject
                specs = f"，{description(profile, 'cn')}" if profile else ""
                tag = f"{actor}开口说{specs}（S{sx}）"
            else:
                actor = "An off-screen voiceover" if narrated else subject
                specs = f", {description(profile, 'en')}" if profile else ""
                tag = f"{actor} says{specs}, (S{sx})"
            L.append(f"{tag} <d>[{language}] {words}</d>")
    close = "镜头保持到本片 %.2f 秒处结束。" % total
    L += [close, "", "overall_soundscape:", (meta.get("sound") or "Room tone only."),
          "", "non_diegetic_music:", "N/A",
          "No score, no background music, no added soundtrack."]
    return "\n".join(L) + "\n"


def title_slug(title):
    s = re.sub(r"[\\/:*?\"<>|\s]+", "", title or "")
    return s[:14] or "段"


def render_prompts(project, scenes, names, pngs, episodes, dry=False):
    voices = load_voices(project)
    if voices is not None:
        used = {speaker for _, segment in seg_map(scenes) for shot in segment["shots"]
                for speaker, _ in shot_utterances(shot)}
        missing = used - voices.speakers.keys()
        if missing:
            raise ValueError("以下说话人未登记声线：" + "、".join(name or "（空说话人）" for name in sorted(missing)))
    out = []
    for sc, sg in seg_map(scenes):
        src = load_en(project, sg["id"])
        if not src:
            out.append((sg["id"], None, "缺 _build/en/%s.txt（英文正文不在机器可生成范围内）" % sg["id"], None))
            continue
        meta, shots = parse_en(read(src))
        total = sum(x["dur"] for x in sg["shots"])
        fname = "%s_%s_%ds.txt" % (sg["id"], title_slug(sg["title"]), int(round(total)))
        body = build_prompt(project, sc, sg, meta, shots, names, pngs, ep_of(episodes, sg["id"]), voices=voices)
        body_cn = None
        cn_src = load_cn(project, sg["id"])
        if cn_src:
            meta_cn, shots_cn = parse_en(read(cn_src))
            body_cn = build_prompt(project, sc, sg, meta_cn, shots_cn, names, pngs,
                                   ep_of(episodes, sg["id"]), cn=True, voices=voices)
        out.append((sg["id"], fname, body, body_cn))
    return out


PROF_MARK = {
    "short": r"9\s*[:：]\s*16|竖屏|short",
    "cinematic": r"16\s*[:：]\s*9|横屏|cinematic",
}


def detect_profile(project):
    """从 02_视觉基准.md 的「画幅／片型」栏判定片型。判不出来就返回 (None, 原因)——不许猜。"""
    p = os.path.join(project, "02_视觉基准.md")
    if not os.path.isfile(p):
        return None, "缺少 02_视觉基准.md（片型是它拍板的，不能靠默认值）"
    txt = read(p)
    # 优先只看「画幅／片型」那几行；没有表格行（手写或单行键值）时退回全文
    rows = [ln for ln in txt.split("\n")
            if re.match(r"^\|\s*[^|]*(画幅|片型|比例|aspect|ratio)", ln, re.I)]
    scope = "\n".join(rows) or txt
    hit = {k: bool(re.search(v, scope, re.I)) for k, v in PROF_MARK.items()}
    if hit["short"] and hit["cinematic"]:
        return None, "「画幅／片型」栏同时出现横屏与竖屏（多半还是模板原文，或两种都写了）"
    if hit["short"]:
        return "short", "02 里写的是竖屏（9:16）"
    if hit["cinematic"]:
        return "cinematic", "02 里写的是横屏（16:9）"
    return None, "「画幅／片型」栏没有可识别的片型（没写 16:9 / 9:16 / 横屏 / 竖屏）"


def ask_profile(reason):
    print("片型未拍板，无法渲染：%s。" % reason)
    print("  这一步必须先问用户，二选一（中途不改）：")
    print(f"    A. 16:9 横屏 —— 叙事片 cinematic：单段 ≤{SEGMENT_MAX_SECONDS} 秒，机位禁令严（禁怼脸、视线偏 ≥20°）")
    print(f"    B. 9:16 竖屏 —— 短剧 short：单段 ≤{SEGMENT_MAX_SECONDS} 秒，允许正面近景（近景组 ≥40%），视线偏 ≥10°")
    print("  用户拍板后，把 02_视觉基准.md 的「画幅」栏改成只留一个，例如：")
    print("    | 画幅 | 16:9 横屏（叙事片 cinematic）；人物板 1536×1024 |")
    print("  或临时用 --profile cinematic|short 直接指定（会被当作已拍板）。")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--prompts", action="store_true", help="同时拼装 prompts/（需要 _build/en/）")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--clean-stale", action="store_true",
                    help="删掉 prompts/ 里同段号但秒数已变的旧文件（重命名后清理用）")
    ap.add_argument("--profile", choices=["cinematic", "short"], default=None,
                    help="片型；默认从 02_视觉基准.md 的「画幅」栏读，读不出就报错，不猜")
    a = ap.parse_args()

    board = os.path.join(a.project, "03_导演分镜表.md")
    if not os.path.isfile(board):
        print("缺少 %s：先把分镜表填出来（它是唯一镜头数据源）" % board)
        return 1
    text = read(board)
    scenes = parse_03(text)
    if not scenes or not seg_map(scenes):
        print("03 还是模板（场/段标题仍是 `<地点>` `__ 秒` 之类的占位）：先把表和镜填实再渲染")
        return 2
    title = ""
    m = re.search(r"^#\s*03[^\n·]*·\s*(\S+)", text, re.M)
    if m:
        title = m.group(1)
    episodes = parse_episodes(text) or {"EP01": []}
    names, pngs = asset_names(a.project)

    if a.profile:
        prof_note = "命令行 --profile 指定"
    else:
        a.profile, why = detect_profile(a.project)
        if not a.profile:
            ask_profile(why)
            return 2
        prof_note = why

    doc04 = render_04(title, scenes, names)
    doc05, segs, total = render_05(title, scenes, episodes, a.profile)

    print("渲染源：03_导演分镜表.md（%d 场 / %d 段 / %d 镜 / %.2f 秒）" % (
        len(scenes), len(segs), sum(len(x["sg"]["shots"]) for x in segs), total))
    print("片型：%s（%s）" % (a.profile, prof_note))
    if a.prompts:
        over = [f'{row["sg"]["id"]}（{row["dur"]:g} 秒）'
                for row in segs if row["dur"] > SEGMENT_MAX_SECONDS]
        if over:
            print(f"提示词渲染失败：{'、'.join(over)}超过 {SEGMENT_MAX_SECONDS} 秒上限。请在自然断点拆段。",
                  file=sys.stderr)
            return 1
    if a.dry_run:
        print("\n--- 04 预览 ---\n" + "\n".join(doc04.split("\n")[:12]))
        print("\n--- 05 预览 ---\n" + "\n".join(doc05.split("\n")[:12]))
        return 0

    if a.prompts:
        try:
            res = render_prompts(a.project, scenes, names, pngs, episodes)
        except (OSError, ValueError) as exc:
            print(f"无法渲染提示词：{exc}", file=sys.stderr)
            return 1

    open(os.path.join(a.project, "04_分场剧本.md"), "w", encoding="utf-8").write(doc04)
    open(os.path.join(a.project, "05_时间轴骨架.md"), "w", encoding="utf-8").write(doc05)
    print("  ✓ 04_分场剧本.md")
    print("  ✓ 05_时间轴骨架.md（总长 %.2f 秒%s）" % (
        total, "" if a.profile == "cinematic" else "／短剧口径"))

    if a.prompts:
        pd = os.path.join(a.project, "prompts")
        os.makedirs(pd, exist_ok=True)
        ok, miss = 0, 0
        pcn = os.path.join(a.project, "prompts_cn")
        os.makedirs(pcn, exist_ok=True)
        for sid, fname, body, body_cn in res:
            if fname is None:
                print("  · %s %s" % (sid, body))
                miss += 1
                continue
            open(os.path.join(pd, fname), "w", encoding="utf-8").write(body)
            print("  ✓ prompts/%s" % fname)
            if body_cn:
                open(os.path.join(pcn, fname), "w", encoding="utf-8").write(body_cn)
                print("  ✓ prompts_cn/%s" % fname)
            else:
                print("  · %s 缺 _build/cn 正文，中文轨未出" % sid)
            ok += 1
        print("  prompts：%d 段已渲染（骨架/编号/时间码/台词由机器负责，正文取自 _build/en/）" % ok)
        fresh = {f for _, f, _, _ in res if f}
        stale = [f for f in os.listdir(pd)
                 if re.match(r"S\d+\w?_", f) and f.endswith(".txt") and f not in fresh]
        for f in stale:
            if a.clean_stale:
                os.remove(os.path.join(pd, f))
                print("  · 已删同段旧文件 prompts/%s" % f)
            else:
                print("  · 同段旧文件仍在：prompts/%s（加 --clean-stale 可清掉）" % f)
        for sid, fname, body, _ in res:
            if fname:
                src_en = load_en(a.project, sid)
                if not src_en:
                    miss += 1
                    continue
                meta, shots = parse_en(read(src_en))
                missing = [n for n in range(1, len([s for s in seg_map(scenes) if s[1]["id"] == sid][0][1]["shots"]) + 1)
                           if n not in shots]
                if missing:
                    print("  · %s 缺镜正文：%s（先补 _build/en 再重跑）" % (sid, missing))
                    miss += 1
        if miss:
            print("  ！有 %d 段正文没渲染出来：prompts/ 不完整，别当交付" % miss)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
