#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨层轻核对：只核"能数出来的东西"，不核语义、不评质量。

它抓的是这一类事故：03 改了时长，05 还是旧总长；03 加了一镜，04 还是三镜；提示词文件名写着 12s，
这一段的实际时长是 9s；00S 里写过的一句台词，在 03 的镜头表里根本没落下来。

用法
    python3 scripts/check_cross.py <project-dir> [--profile cinematic|short]

核对项目
    1. 03 场号 ↔ 04 场头（04 由 03 渲染，应逐场对上）
    2. 03 每段镜数/时长 ↔ 04 每段〔Sxx〕标注
    3. 03 每段镜数/时长 ↔ 05 段级表与镜级表行数
    4. 05 总时长 ↔ 03 合计
    5. 03 分集表 ↔ 05 分集合计（集名与段归属）
    6. prompts/ 段覆盖与文件名秒数 ↔ 03 段时长
    7. 按场核 00S → 03 的全部定稿发声，再按镜核 03 → 双轨提示词的文字与可辨的声源

缺文件只告警（流程早期本来就没有），数值打架才算错。
"""
import argparse
from collections import defaultdict
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render_from_board as R  # 同一套 03 解析，避免两份口径
from check_prompts import _norm, parse_screenplay, split_sections
from duration_limits import SEGMENT_MAX_SECONDS
from production_voices import load as load_voices, speech_lines

TC_RE = re.compile(r"(\d{2}):(\d{2})\.(\d{3})")


def tc(v):
    m = TC_RE.search(v or "")
    return int(m.group(1)) * 60 + int(m.group(2)) + int(m.group(3)) / 1000 if m else None


def speech_stream(lines):
    """保留全文、顺序和逐字声源，允许同一条台词在相邻镜头续读。"""
    text, speakers = [], []
    for speaker, words in lines:
        sentence = _norm(words)
        text.append(sentence)
        speakers.extend([speaker] * len(sentence))
    return "".join(text), speakers


def speech_mismatch(expected, actual):
    words, speakers = speech_stream(expected)
    heard, sources = speech_stream(actual)
    if words != heard:
        offset = next((i for i, (a, b) in enumerate(zip(words, heard)) if a != b), min(len(words), len(heard)))
        return f"对白或旁白正文、次数或顺序不一致。此处应为「{words[offset:offset + 24] or '已结束'}」，实际「{heard[offset:offset + 24] or '已结束'}」"
    for required, source in zip(speakers, sources):
        if required and source and required != source:
            return f"说话人不一致，应为「{required}」，实际「{source}」"
    return ""


def prompt_speech(text, names, voices=None, lang="en"):
    """按镜取提示词发声。画外音按角色类型核，表内人物用引用资产匹配。"""
    sections, _ = split_sections(text)
    subjects = {}
    for line in sections.get("subject_definitions", "").splitlines():
        match = re.match(r"\s*<Subject\s+(\d+)>.*?\b(A\d\d)_[^\s<]*\.png", line)
        if match and match.group(2) in names:
            subjects[match.group(1)] = names[match.group(2)]

    shots = {}
    description = sections.get("detailed_description", "")
    parts = re.split(r"\[Shot\s+(\d+)\]", description)
    for number, body in zip(parts[1::2], parts[2::2]):
        lines = []
        for prefix, _, words in speech_lines(body):
            if re.search(r"\b(?:voiceover|narration|inner (?:voice|monologue))\b|画外音|旁白|内心独白", prefix, re.I):
                speaker = "旁白"
            else:
                refs = re.findall(r"<Subject\s+(\d+)>", prefix)
                speaker = subjects.get(refs[-1], "") if refs else ""
            voice = (voices.identify(prefix, lang) or "（未匹配声线）") if voices is not None else ""
            lines.append((speaker, words, voice))
        shots[int(number)] = lines
    return shots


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


ANIMATIC_ROW = re.compile(
    r"^\|\s*(\d+(?:\.\d+)?)\s*[–—-]\s*(\d+(?:\.\d+)?)\s*s\s*\|\s*(S\d+[a-z]?)-(\d+)\s*\|",
    re.M | re.I,
)


def animatic_timing_errors(text, scenes):
    """按镜头键和顺序检查粗剪起止，兼容旧表显示的秒数精度。"""
    expected, elapsed = [], 0.0
    for _, segment in R.seg_map(scenes):
        for shot in segment["shots"]:
            end = round(elapsed + shot["dur"], 3)
            expected.append(((segment["id"], shot["no"]), elapsed, end))
            elapsed = end
    rows = ANIMATIC_ROW.findall(text)
    if not rows:
        return ["06 没有可核对的逐镜起止时间码，请重新生成粗剪"]
    keys = [(R.norm_sid(sid), int(number)) for _, _, sid, number in rows]
    if keys != [key for key, _, _ in expected]:
        return ["06 与 03 的逐镜编号、数量或顺序不一致，请重新生成粗剪"]

    def differs(raw, value):
        decimals = len(raw.partition(".")[2])
        return abs(float(raw) - value) > 0.5 * 10 ** -decimals + 1e-8

    return [
        f"06 {sid}-{number} 的起止 {ts}–{te}s 与 03 的 {start:.3f}–{end:.3f}s 不一致"
        for (ts, te, _, _), ((sid, number), start, end) in zip(rows, expected)
        if differs(ts, start) or differs(te, end)
    ]


def parse_prompts(project):
    d = os.path.join(project, "prompts")
    out = {}
    if not os.path.isdir(d):
        return out
    for f in os.listdir(d):
        m = re.fullmatch(r"(S\d+[a-z]?)_.+_(\d+)s\.txt", f, re.I)
        if m:
            out[R.norm_sid(m.group(1))] = (int(m.group(2)), f)
    return out


def parse_00s(project):
    p = os.path.join(project, "00S_场景稿.md")
    if not os.path.isfile(p):
        return None, []
    scenes = set(re.findall(r"^##\s*场\s*(\d+)\s*[｜|]", R.read(p), re.M))
    lines, *_ = parse_screenplay(p)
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
    try:
        voices = load_voices(proj)
    except (OSError, ValueError) as exc:
        print(f"项目声线表无效：{exc}")
        return 2

    # 0b. 每段必须有可拍的本段任务，兼容旧表「视觉论点」。
    no_claim = []
    for _, segment in R.seg_map(scenes):
        task = segment.get("task") or segment.get("claim") or ""
        if not task.strip() or "<" in task:
            no_claim.append(segment["id"])
    if no_claim:
        warns.append("以下段没有「视觉论点」或「本段任务」行（`**本段任务**：本段要让观众看见什么`）：%s"
                     % "、".join(no_claim[:8]))

    # 0. 段标题括号里的时长必须等于镜和（找不到就靠这条最省事地抓出来）
    for sc, sg in R.seg_map(scenes):
        dec = sg.get("declared")
        dsum = seg_info[sg["id"]]["dur"]
        if dsum > SEGMENT_MAX_SECONDS:
            errs.append(f'{sg["id"]} 实际时长 {dsum:g} 秒超过上限 {SEGMENT_MAX_SECONDS} 秒')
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
    narration_off = bool(re.search(
        r"^[ \t>]*(?:[-*] )?(?:\*\*)?旁白模式\s*[：:]\s*(?:\*\*)?不启用旁白(?=$|[\s*（(｜|])",
        sw, re.M,
    ))
    switch = "on" if re.search(r"改编开关\s*[：:]\s*开", sw) else ("off" if re.search(r"改编开关\s*[：:]\s*关", sw) else None)
    has00 = os.path.isfile(os.path.join(proj, "00S_场景稿.md"))
    if switch is None and not lines00:
        warns.append("改编开关未定（00_改编蓝图.md 头部没写「改编开关：开／关」）：Phase 0 还没问用户，先问再开工")
    if switch == "on" and not has00:
        errs.append("改编开关=开，但没有 00S_场景稿.md：台词基线丢了，这一轮的对账等于没做")
    if switch == "off" and has00:
        warns.append("改编开关=关，00S_场景稿.md 却还在：僵尸稿，只能删除或标作废，别继续改台词")
    if has00 and switch != "off":
        expected, actual = defaultdict(list), defaultdict(list)
        for scene, speaker, words in lines00:
            expected[scene].append((speaker, words))
            if narration_off and R.NARR_SPK.match(speaker):
                errs.append(f"旁白模式为「不启用旁白」，00S 场 {scene} 仍有 {speaker}")
        for sc, sg in R.seg_map(scenes):
            for shot in sg["shots"]:
                actual[sc["no"]].extend(R.shot_utterances(shot))
        for scene in dict.fromkeys([*expected, *actual]):
            problem = speech_mismatch(expected[scene], actual[scene])
            if problem:
                errs.append(f"场 {scene} 的 00S → 03 台词对账：{problem}")
        if s00 and s00 != set(sc["no"] for sc in scenes):
            errs.append("场号不一致：00S=%s ／ 03=%s" % (sorted(s00, key=int),
                                                    sorted(set(sc["no"] for sc in scenes), key=int)))
    elif lines00 and switch is None:
        notes.append("00S 存在但 00_改编蓝图.md 没记改编开关，跳过台词下传核对")

    # 7b. 粗剪镜像：核逐镜 ID、顺序、起止和总长。
    p06 = os.path.join(proj, "06_animatic.md")
    if not os.path.isfile(p06):
        warns.append("还没做粗剪（06_animatic.md 不存在）：生成视频前必须先按节奏版看一遍")
    else:
        t06 = R.read(p06)
        errs.extend(animatic_timing_errors(t06, scenes))
        m06 = re.search(r"总长\s*\*\*(\d+(?:\.\d+)?)\s*秒", t06)
        if m06 and abs(float(m06.group(1)) - total03) > 0.1:
            errs.append("06 总长 %.1fs ≠ 03 的 %.2fs（粗剪该重做了）" % (float(m06.group(1)), total03))

    # 8. 说话人：不许写进对白列（会随 <d> 被念出来），且台词行要有归属
    names, _ = R.asset_names(proj)
    spk_known = {speaker for _, speaker, _ in lines00} | {name for code, name in names.items() if code.startswith("A")}
    no_spk = []
    for sc, sg in R.seg_map(scenes):
        sid = sg["id"]
        for folder in ("prompts", "prompts_cn"):
            if sid not in prom:
                continue
            prompt = os.path.join(proj, folder, prom[sid][1])
            if not os.path.isfile(prompt):
                continue
            spoken = prompt_speech(R.read(prompt), names, voices, "cn" if folder == "prompts_cn" else "en")
            for sh in sg["shots"]:
                utterances = R.shot_utterances(sh)
                lines = spoken.get(sh["no"], [])
                expected = [("旁白" if R.NARR_SPK.match(speaker) else speaker, words)
                            for speaker, words in utterances]
                location = f"{folder} {sid}-{sh['no']}"
                if narration_off and any(speaker == "旁白" for speaker, _, _ in lines):
                    errs.append(f"旁白模式为「不启用旁白」，{location} 仍有旁白")
                problem = speech_mismatch(expected, [(speaker, words) for speaker, words, _ in lines])
                if problem:
                    errs.append(f"{location} 与 03 台词对账：{problem}")
                if voices is not None:
                    expected_ids = [(voices.speakers.get(speaker, "（未登记声线）"), words)
                                    for speaker, words in utterances]
                    mismatch = speech_mismatch(expected_ids, [(voice, words) for _, words, voice in lines])
                    if mismatch and not problem:
                        errs.append(f"{location} 与 03 声线对账：{mismatch}")
            extra = [str(i) for i, lines in spoken.items() if i > len(sg["shots"]) and lines]
            if extra:
                errs.append(f"{folder} {sid} 有 03 未登记的发声镜头：{', '.join(extra)}")

        for sh in sg["shots"]:
            if not sh["dlg"]:
                continue
            if narration_off and any(R.NARR_SPK.match(speaker) for speaker, _ in R.shot_utterances(sh)):
                errs.append(f"旁白模式为「不启用旁白」，03 {sid}-{sh['no']} 仍有旁白")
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
