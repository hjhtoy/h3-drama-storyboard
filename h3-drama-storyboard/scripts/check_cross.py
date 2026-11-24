#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨层轻核对：只核"能数出来的东西"，不核语义、不评质量。

它抓的是这一类事故：03 改了时长，05 还是旧总长；03 加了一镜，04 还是三镜；提示词文件名写着 12s，
这一段的实际时长是 9s；00S 里写过的一句台词，在 03 的镜头表里根本没落下来。

用法
    python3 scripts/check_cross.py <project-dir> [--profile cinematic|short]

查六件
    1. 03 场号 ↔ 04 场头（04 由 03 渲染，应逐场对上）
    2. 03 每段镜数/时长 ↔ 04 每段〔Sxx〕标注
    3. 03 每段镜数/时长 ↔ 05 段级表与镜级表行数
    4. 05 总时长 ↔ 03 合计
    5. 03 分集表 ↔ 05 分集合计（集名与段归属）
    6. prompts/ 段覆盖与文件名秒数 ↔ 03 段时长
    7. 开关=开时：00S 的每句台词都要在 03 的对白列里出现过（丢了就是违约）

缺文件只告警（流程早期本来就没有），数值打架才算错。
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render_from_board as R  # 同一套 03 解析，避免两份口径

TC_RE = re.compile(r"(\d{2}):(\d{2})\.(\d{3})")


def tc(v):
    m = TC_RE.search(v or "")
    return int(m.group(1)) * 60 + int(m.group(2)) + int(m.group(3)) / 1000 if m else None


def norm(s):
    s = re.sub(r"（新增）|\(新增\)|〔拆〕", "", s or "")
    s = re.sub(r"^[^：:]{1,12}[：:]\s*", "", s)
    return re.sub(r"[\s，。！？、；：“”‘’\"'…—·,.\-!?;:]", "", s)


def tables(text):
    """把正文里的 markdown 表全取出来：[(header_cells, [row_cells…]), …]"""
    blocks, head, rows = [], None, []
    for line in text.split("\n"):
        s = line.strip()
        if not s.startswith("|"):
            if head and rows:
                blocks.append((head, rows))
            head, rows = None, []
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if all(not c or re.fullmatch(r":?-{2,}:?", c) for c in cells):
            continue
        if head is None:
            head = cells
        else:
            rows.append(cells)
    if head and rows:
        blocks.append((head, rows))
    return blocks


def col(head, *keys):
    for i, c in enumerate(head):
        if any(k in c for k in keys):
            return i
    return None


def cell(row, i):
    return row[i] if i is not None and i < len(row) else ""


def find_table(text, *keys):
    for head, rows in tables(text):
        if all(col(head, k) is not None for k in keys):
            yield head, rows


def parse_04(text):
    """〔Sxx · 标题〕（6.0 秒 / 2 镜）→ {Sxx: (秒, 镜数)}，场号集合另取"""
    segs = {}
    for m in re.finditer(r"〔(S\d+\w?)\s*·.*?〕\s*[（(]\s*(\d+(?:\.\d+)?)\s*秒\s*/\s*(\d+)\s*镜", text):
        segs[m.group(1)] = (float(m.group(2)), int(m.group(3)))
    scenes = set(re.findall(r"^##\s*场\s*(\d+)\s*[｜|]", text, re.M))
    return segs, scenes


def parse_05(text):
    """返回 (段级 {Sxx:{dur,shots,ep}}, 镜级 {Sxx: 行数}, 总长, 分集 {EP:[段…]})"""
    seg, shots, total, eps = {}, {}, None, {}
    for head, rows in find_table(text, "段号", "时长"):
        i_id, i_ep = col(head, "段号"), col(head, "集")
        i_dur, i_n = col(head, "时长"), col(head, "镜数")
        for r in rows:
            sid = cell(r, i_id)
            if not re.match(r"S\d+\w?", sid):
                continue
            seg[sid] = dict(dur=R.num(cell(r, i_dur)), shots=int(R.num(cell(r, i_n)) or 0),
                            ep=cell(r, i_ep))
    for head, rows in find_table(text, "段-镜"):
        for r in rows:
            m = re.match(r"(S\d+\w?)-\d+", cell(r, 0))
            if m:
                shots[m.group(1)] = shots.get(m.group(1), 0) + 1
    m = re.search(r"总长\s*\**(\d+(?:\.\d+)?)\s*秒|合计：\s*\d+\s*段\s*/\s*(\d+(?:\.\d+)?)\s*秒", text)
    if m:
        total = float(m.group(1) or m.group(2))
    for head, rows in find_table(text, "集", "段数"):
        i_ep, i_n, i_d = col(head, "集"), col(head, "段数"), col(head, "时长")
        for r in rows:
            ep = cell(r, i_ep)
            if re.match(r"EP\d+", ep):
                eps[ep] = int(R.num(cell(r, i_n)) or 0)
    return seg, shots, total, eps


def parse_prompts(project):
    d = os.path.join(project, "prompts")
    out = {}
    if not os.path.isdir(d):
        return out
    for f in os.listdir(d):
        m = re.match(r"(S\d+\w?)_([^_]*)_(\d+)s\.txt", f)
        if m:
            out[m.group(1)] = (int(m.group(3)), f)
    return out


def parse_00s(project):
    p = os.path.join(project, "00S_场景稿.md")
    if not os.path.isfile(p):
        return None, {}
    text = R.read(p)
    scenes, lines = set(re.findall(r"^##\s*场\s*(\d+)\s*[｜|]", text, re.M)), []
    cur = None
    for ln in text.split("\n"):
        s = ln.strip()
        m = re.match(r"^##\s*场\s*(\d+)\s*[｜|]", s)
        if m:
            cur = m.group(1)
            continue
        if not s or s.startswith(("#", ">", "功能", "预估")):
            continue
        if s.startswith("（旁白"):          # （旁白·N1）正文 → 旁白也是 <d>，必须核它落进 03
            m2 = re.match(r"^（旁白[^）]*）\s*(.+)$", s)
            if m2:
                lines.append((cur, m2.group(1)))
            continue
        if re.match(r"^[^：:]{1,12}[：:]\s*", s) or s.startswith("（新增）"):
            lines.append((cur, s))
    return scenes, lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    a = ap.parse_args()

    proj = a.project
    board = os.path.join(proj, "03_导演分镜表.md")
    if not os.path.isfile(board):
        print("缺少 03_导演分镜表.md，无从核对")
        return 2
    text = R.read(board)
    scenes = R.parse_03(text)
    if not scenes or not R.seg_map(scenes):
        print("03 还是模板（场/段标题仍是占位）：先把表和镜填实再核对")
        return 2
    seg_info = {}
    for sc, sg in R.seg_map(scenes):
        seg_info[sg["id"]] = dict(scene=sc["no"], title=sg["title"],
                                  dur=sum(x["dur"] for x in sg["shots"]), shots=len(sg["shots"]))
    total03 = sum(v["dur"] for v in seg_info.values())

    errs, warns, notes = [], [], []

    # 0b. 每段必须有「视觉论点」：一句"从 A 变成 B + 可见证据"，不是剧情概括
    no_claim = [sg["id"] for _, sg in R.seg_map(scenes)
                if not (sg.get("claim") or "").strip() or "<" in (sg.get("claim") or "")]
    if no_claim:
        warns.append("以下段没有「视觉论点」行（`**视觉论点**：本段要让观众看见…从 A 变成 B，证据是…`）：%s"
                     % "、".join(no_claim[:8]))

    # 0. 段标题括号里的时长必须等于镜和（找不到就靠这条最省事地抓出来）
    for sc, sg in R.seg_map(scenes):
        dec = sg.get("declared")
        dsum = seg_info[sg["id"]]["dur"]
        if dec and abs(dec - dsum) > 0.05:
            errs.append("%s 标题写「%g 秒」，但镜子的时长加起来是 %.2f 秒（改标题或改镜长，别两边各说一套）"
                        % (sg["id"], dec, dsum))

    # 1/2. 04
    p04 = os.path.join(proj, "04_分场剧本.md")
    if not os.path.isfile(p04):
        warns.append("没有 04_分场剧本.md：先跑 scripts/render_from_board.py（04/05 由 03 渲染）")
    else:
        segs04, scenes04 = parse_04(R.read(p04))
        if scenes04 != set(sc["no"] for sc in scenes):
            errs.append("场号不一致：03=%s ／ 04=%s" % (
                sorted(set(sc["no"] for sc in scenes), key=int), sorted(scenes04, key=int)))
        for sid, v in seg_info.items():
            if sid not in segs04:
                errs.append("04 缺段：%s" % sid)
                continue
            d4, n4 = segs04[sid]
            if abs(d4 - v["dur"]) > 0.05:
                errs.append("04 的 %s 时长 %.1fs ≠ 03 的 %.1fs（04 该重渲染了）" % (sid, d4, v["dur"]))
            if n4 != v["shots"]:
                errs.append("04 的 %s 镜数 %d ≠ 03 的 %d" % (sid, n4, v["shots"]))
        for sid in segs04:
            if sid not in seg_info:
                errs.append("04 里有 03 不存在的段：%s" % sid)

    # 3/4/5. 05
    p05 = os.path.join(proj, "05_时间轴骨架.md")
    if not os.path.isfile(p05):
        warns.append("没有 05_时间轴骨架.md：先跑 scripts/render_from_board.py")
    else:
        seg05, shots05, total05, eps05 = parse_05(R.read(p05))
        for sid, v in seg_info.items():
            if sid not in seg05:
                errs.append("05 缺段：%s" % sid)
                continue
            if abs(seg05[sid]["dur"] - v["dur"]) > 0.05:
                errs.append("05 的 %s 时长 %.1fs ≠ 03 的 %.1fs" % (sid, seg05[sid]["dur"], v["dur"]))
            if shots05.get(sid, 0) != v["shots"] and seg05[sid]["shots"] != v["shots"]:
                errs.append("05 的 %s 镜数 %s/%s ≠ 03 的 %d" % (
                    sid, shots05.get(sid, 0), seg05[sid]["shots"], v["shots"]))
        if total05 is not None and abs(total05 - total03) > 0.1:
            errs.append("05 总长 %.2fs ≠ 03 合计 %.2fs" % (total05, total03))
        eps03 = R.parse_episodes(text) or {"EP01": None}
        for ep in eps03:
            real = [sid for sid in seg_info if R.ep_of(eps03, sid) == ep]
            if not real:
                continue
            if eps05 and ep not in eps05:
                errs.append("05 分集合计缺 %s" % ep)
            elif eps05 and eps05[ep] != len(real):
                errs.append("05 记 %s 有 %d 段，03 分集表里是 %d 段" % (ep, eps05[ep], len(real)))

    # 6. prompts
    prom = parse_prompts(proj)
    if not prom:
        warns.append("prompts/ 里没有 Sxx_…_NNs.txt：还没渲染或有文件命名不合规")
    else:
        for sid, v in seg_info.items():
            if sid not in prom:
                errs.append("prompts 缺段 %s（%d 镜 / %.1fs）" % (sid, v["shots"], v["dur"]))
                continue
            secs, fn = prom[sid]
            if secs != int(round(v["dur"])):
                errs.append("prompts/%s 文件名 %ds ≠ 03 的 %.1fs（四舍五入应为 %ds）" % (
                    fn, secs, v["dur"], int(round(v["dur"]))))
        for sid in prom:
            if sid not in seg_info:
                errs.append("prompts 里有 03 不存在的段：%s" % sid)

    # 7. 00S 台词是否都落进 03
    s00, lines00 = parse_00s(proj)
    sw = R.read(os.path.join(proj, "00_改编蓝图.md")) if os.path.isfile(os.path.join(proj, "00_改编蓝图.md")) else ""
    switch = "on" if re.search(r"改编开关\s*[：:]\s*开", sw) else ("off" if re.search(r"改编开关\s*[：:]\s*关", sw) else None)
    has00 = os.path.isfile(os.path.join(proj, "00S_场景稿.md"))
    if switch is None and not lines00:
        warns.append("改编开关未定（00_改编蓝图.md 头部没写「改编开关：开／关」）：Phase 0 还没问用户，先问再开工")
    if switch == "on" and not has00:
        errs.append("改编开关=开，但没有 00S_场景稿.md：台词基线丢了，这一轮的对账等于没做")
    if switch == "off" and has00:
        warns.append("改编开关=关，00S_场景稿.md 却还在：僵尸稿，只能删除或标作废，别继续改台词")
    if lines00 and switch != "off":
        dlg03, joined = set(), {}
        for sc, sg in R.seg_map(scenes):
            buf = []
            for sh in sg["shots"]:
                if sh["dlg"]:
                    d = norm(sh["dlg"])
                    dlg03.add(d)
                    buf.append(d)
            joined.setdefault(sc["no"], "")
            joined[sc["no"]] += "".join(buf)
        lost = []
        for sid, ln in lines00:
            n = norm(ln)
            if not n:
                continue
            # 整句落在某一镜里，或拆成几镜后按顺序拼起来仍连着，都算落位
            if n in dlg03 or any(n in d for d in dlg03) or (sid in joined and n in joined[sid]):
                continue
            lost.append((sid, ln[:40]))
        if lost:
            errs.append("00S 有 %d 句台词没落进 03 的对白列（台词定稿在 00S，03 只切镜）：%s" % (
                len(lost), "；".join("场%s「%s」" % (a, b) for a, b in lost[:4])))
        if s00 and s00 != set(sc["no"] for sc in scenes):
            errs.append("场号不一致：00S=%s ／ 03=%s" % (sorted(s00, key=int),
                                                    sorted(set(sc["no"] for sc in scenes), key=int)))
    elif lines00 and switch is None:
        notes.append("00S 存在但 00_改编蓝图.md 没记改编开关，跳过台词下传核对")

    # 7b. 粗剪镜像（约束 #29）：有 06 就核镜数与总长，没有就提醒
    p06 = os.path.join(proj, "06_animatic.md")
    if not os.path.isfile(p06):
        warns.append("还没做粗剪（06_animatic.md 不存在）：生成视频前必须先按节奏版看一遍")
    else:
        t06 = R.read(p06)
        n06 = len(re.findall(r"^\|\s*[\d.]+–\s*[\d.]+s\s*\|\s*S\d+[a-z]?-\d+\s*\|", t06, re.M))
        m06 = re.search(r"总长\s*\*\*(\d+(?:\.\d+)?)\s*秒", t06)
        n03 = sum(v["shots"] for v in seg_info.values())
        if n06 and n06 != n03:
            errs.append("06 镜数 %d ≠ 03 的 %d（粗剪该重做了）" % (n06, n03))
        if m06 and abs(float(m06.group(1)) - total03) > 0.1:
            errs.append("06 总长 %.1fs ≠ 03 的 %.2fs（粗剪该重做了）" % (float(m06.group(1)), total03))

    # 8. 说话人：不许写进对白列（会随 <d> 被念出来），且台词行要有归属
    spk_known = {re.match(r"^([^：:]{1,12})[：:]", ln).group(1).strip()
                 for _, ln in (lines00 or []) if re.match(r"^([^：:]{1,12})[：:]", ln)}
    inv = os.path.join(proj, "01_资产清单.md")
    if os.path.isfile(inv):
        spk_known |= {m.group(2).strip() for m in
                      re.finditer(r"^###\s*([AEP]\d\d)\s*([^\n（(]*)", R.read(inv), re.M)
                      if m.group(2).strip()}
    no_spk = []
    for sc, sg in R.seg_map(scenes):
        for sh in sg["shots"]:
            if not sh["dlg"]:
                continue
            m = re.match(r"^([^：:]{1,8})\s*[：:]\s*\S", sh["dlg"])
            # 只在「前缀确实是已知人名」时判定，避免把「他说：我不去」这类台词误伤
            if m and m.group(1).strip() in spk_known:
                errs.append("%s-%d 的对白列以「%s：」开头——说话人要写在「说话人」列，"
                            "留在对白列会随 <d> 一起被念出来" % (sg["id"], sh["no"], m.group(1)))
            elif not (sh.get("spk") or "").strip():
                no_spk.append("%s-%d" % (sg["id"], sh["no"]))
    if no_spk:
        warns.append("以下镜有台词但没写「说话人」，04 与粗剪字幕会没有归属：%s"
                     % "、".join(no_spk[:8]))

    print("跨层核对：%s（%d 场 / %d 段 / %d 镜 / %.2f 秒）" % (
        os.path.basename(os.path.abspath(proj)), len(scenes), len(seg_info),
        sum(v["shots"] for v in seg_info.values()), total03))
    for n in notes:
        print("        （提示）%s" % n)
    for w in warns:
        print("        WARN  %s" % w)
    for e in errs:
        print("        ERROR %s" % e)
    print("\n合计 error=%d warn=%d" % (len(errs), len(warns)))
    if errs:
        print("结果: FAIL")
        return 1
    print("结果: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
