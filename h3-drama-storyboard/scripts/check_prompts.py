#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""检查 H3 Ref2VA 提示词目录：结构 / 时间轴 / 台词覆盖 / 反配乐 / 忌正对镜头 / 场景段落 / 逐镜取景板 / 时代穿帮（电灯） / 说话人编号 / 单镜台词超长。

用法:
    python3 check_prompts.py <提示词目录> [--source 原文.txt] [--max 25] [--strict]

可选:
    --source  原文文件，提供后做「台词覆盖率」比对（缺一句即报错）
    --max     单条时长上限，默认 25 秒
    --require-scene  要求每段挂 E 系列场景资产、写「本段环境」，且每一镜都点名本镜取景板并写清画左画右（默认仅告警）
    --strict  把全部 WARN 升级为失败

退出码: 0 全通过 / 1 有错误 / 2 参数问题
"""
import argparse
import os
import re
import sys

SECTIONS = [
    "subject_definitions",
    "summary",
    "retention_analysis",
    "detailed_description",
    "overall_soundscape",
    "non_diegetic_music",
]
VISUAL_MARKERS = {"fully_preserved", "partially_preserved", "attribute_transfer", "weak_reference"}
AUDIO_MARKERS = {"fully_copy", "partially_copy", "reference", "weak_reference"}
TASK_TYPES = {
    "keyframe completion", "reference generation", "video editing",
    "video continuation", "audio reuse", "audio reference",
}
ON_AXIS = ["looks directly at the camera", "stares into the lens", "faces the camera directly",
           "直视镜头", "正对镜头", "看向镜头"]


def read(path):
    with open(path, encoding="utf-8-sig") as f:
        return f.read()


def split_sections(text):
    hits = []
    for i, line in enumerate(text.split("\n")):
        m = re.match(r"^([a-z_]+):", line)
        if m and m.group(1) in SECTIONS:
            hits.append((i, m.group(1)))
    out = {}
    lines = text.split("\n")
    for k, (i, name) in enumerate(hits):
        end = hits[k + 1][0] if k + 1 < len(hits) else len(lines)
        out.setdefault(name, "\n".join(lines[i:end]).split(":", 1)[1].strip())
    return out, [n for _, n in hits]


def check_file(path, max_dur, require_scene=False, rate=5.0):
    errs, warns = [], []
    text = read(path)
    name = os.path.basename(path)
    sec, order = split_sections(text)

    missing = [s for s in SECTIONS if s not in sec]
    if missing:
        errs.append(f"缺字段 {missing}")
    if order != [s for s in SECTIONS if s in order]:
        errs.append(f"字段顺序错乱：{order}")

    # 文件名须带本段时长：Sxx_标题_NNs.txt，且与末镜收束句一致
    fn = re.search(r"_(\d+)s\.txt$", name)
    if not fn:
        errs.append("文件名缺时长秒数（须为 Sxx_标题_NNs.txt）")
    else:
        declared = re.findall(r"镜头保持到本片\s*(\d+(?:\.\d+)?)\s*秒处结束", text) or \
                   re.findall(r"holds through to the end of the video at (\d+(?:\.\d+)?) seconds", text)
        if not declared:
            errs.append("末镜缺收束句（镜头保持到本片 X.XX 秒处结束）")
        elif round(float(declared[-1])) != int(fn.group(1)):
            errs.append(f"文件名秒数 {fn.group(1)}s 与收束句 {declared[-1]} 秒不一致")

    summ = sec.get("summary", "")
    m = re.match(r"^\[([^\]]+)\]", summ)
    if not m:
        errs.append("summary 缺 [task type] 前缀")
    else:
        bad = [t.strip() for t in m.group(1).split("+") if t.strip() not in TASK_TYPES]
        if bad:
            errs.append(f"task type 非法：{bad}")

    defined = set()
    for ln in sec.get("subject_definitions", "").split("\n"):
        for lm in re.finditer(r"<(Subject|Picture|Video|Audio)\s+(\d+)>", ln):
            defined.add((lm.group(1), int(lm.group(2))))

    used = set()
    for s in ("summary", "retention_analysis", "detailed_description",
              "overall_soundscape", "non_diegetic_music"):
        for lm in re.finditer(r"<(Subject|Picture|Video|Audio)\s+(\d+)>", sec.get(s, "")):
            used.add((lm.group(1), int(lm.group(2))))
    undef = sorted(used - defined)
    if undef:
        errs.append(f"标签未在 subject_definitions 定义：{undef}")

    ra = sec.get("retention_analysis", "")
    if re.search(r"\(S\d+\)", ra):
        warns.append("retention_analysis 不应出现说话人 ID")
    for (cat, n) in sorted(d for d in defined if d[0] != "Picture"):
        pat = re.compile(r"^<%s\s+%d>\s*(?:\([^)]*\))?\s*:\s*([a-z_]+)\s*-" % (cat, n))
        line = next((l.strip() for l in ra.split("\n") if l.strip().startswith(f"<{cat} {n}>")), None)
        if line is None:
            warns.append(f"retention_analysis 缺 <{cat} {n}> 条目")
        else:
            mm = pat.match(line)
            if not mm:
                errs.append(f"retention 行格式错：{line[:50]}")
            else:
                valid = AUDIO_MARKERS if cat == "Audio" else VISUAL_MARKERS
                if mm.group(1) not in valid:
                    errs.append(f"retention 标记非法：{mm.group(1)}（<{cat} {n}>）")

    dd = sec.get("detailed_description", "")
    if not dd:
        errs.append("detailed_description 为空")
    else:
        first = re.search(r"\[Shot\s+1\]", dd)
        if not first:
            errs.append("缺 [Shot 1]")
        elif not dd[:first.start()].strip():
            errs.append("[Shot 1] 之前缺风格句")
        shots = [(int(m.group(1)), m.group(2))
                 for m in re.finditer(r"\[Shot\s+(\d+)\]([^\[]*)", dd)]
        if shots and shots[0][0] != 1:
            errs.append("必须以 [Shot 1] 开头")
        prev = None
        for num, body in shots[1:]:
            tm = re.search(r"At\s+(\d{2}):(\d{2})\.(\d{3})", body)
            if not tm:
                errs.append(f"[Shot {num}] 缺切点（须为 'At MM:SS.mmm,'）")
                continue
            t = int(tm.group(1)) * 60 + int(tm.group(2)) + int(tm.group(3)) / 1000
            if prev is not None and t <= prev:
                errs.append(f"[Shot {num}] 切点未递增")
            if t > max_dur:
                errs.append(f"[Shot {num}] 切点 {t:.2f}s 超过上限 {max_dur}s")
            prev = t
        if not (re.search(r"holds through to the end of the video", dd)
                or re.search(r"镜头保持到本片\s*\d+(?:\.\d+)?\s*秒", dd)):
            warns.append("末镜未写明收束句（镜头保持到本片 X 秒处结束 / holds through to the end）")
        for w in ON_AXIS:
            if w in dd.lower() or w in dd:
                errs.append(f"出现忌讳机位措辞：{w}")
        # 时代穿帮高发项：电气化。年代早于 1900s 的题材几乎不该出现电灯词汇；
        # 只有在写成否定式（"没有电灯""禁止电灯泡"）时才放行。
        for mm in re.finditer(r"电灯泡|电灯|灯泡|白炽灯|日光灯|LED", dd):
            ctx = dd[max(0, mm.start() - 10):mm.start()]
            if not re.search(r"无|没有|禁止|不得|不许|不用|不含|非|尚无|未有|不用", ctx):
                warns.append(f"疑似电灯穿帮：「{mm.group(0)}」未加否定（《{name}》年代若早于电气化普及期，"
                             f"应改为煤油灯并写明火焰形制；确实需要电灯时请在本条注明年代依据）")
                break

    opens, closes = dd.count("<d>"), dd.count("</d>")
    if opens != closes:
        errs.append(f"<d> 标签不配对：{opens} 开 / {closes} 闭")
    for m in re.finditer(r"<d>(.*?)</d>", dd, re.S):
        inner = m.group(1)
        if not re.match(r"^\s*\[[^\]]+\]", inner):
            errs.append(f"<d> 缺 [Language]：{inner[:30]}")

    # 说话人编号：必须按首次发声顺序 1..n，不跳号、不回头
    spk = re.findall(r"（S(\d+)）", dd)
    if spk:
        order = []
        for n in spk:
            if n not in order:
                order.append(n)
        if order != [str(k) for k in range(1, len(order) + 1)]:
            errs.append(f"说话人编号未按首次发声顺序 1..{len(order)} 递增：{order}"
                        f"（旁白/内心独白算一个声源，同一角色跨镜复用同一编号）")

    # 单镜台词必须塞得进这一镜（注意：正文里含 "<d>[Chinese]"，不能用 [^\[]* 切镜）
    _marks = list(re.finditer(r"\[Shot\s+(\d+)\]", dd))
    full = []
    for _i, _m in enumerate(_marks):
        _end = _marks[_i + 1].start() if _i + 1 < len(_marks) else len(dd)
        full.append((int(_m.group(1)), dd[_m.end():_end]))
    if full:
        times = {}
        for num, body in full:
            tm = re.search(r"At\s+(\d{2}):(\d{2})\.(\d{3})", body)
            if tm:
                times[num] = int(tm.group(1)) * 60 + int(tm.group(2)) + int(tm.group(3)) / 1000
        total = None
        decl = re.findall(r"镜头保持到本片\s*(\d+(?:\.\d+)?)\s*秒处结束", text) or \
               re.findall(r"holds through to the end of the video at (\d+(?:\.\d+)?) seconds", text)
        if decl:
            total = float(decl[-1])
        for num, body in full:
            start = times.get(num, 0.0)
            ends = [v for k, v in times.items() if k > num]
            end = min(ends) if ends else (total if total else None)
            if end is None:
                continue
            dur = end - start
            words = "".join(re.findall(r"<d>\[[^\]]*\]\s*(.*?)</d>", body, re.S))
            n = len(re.sub(r"[^\u4e00-\u9fa5A-Za-z0-9]", "", words))
            est = n / rate + 0.9 if n else 0.0
            if n and est > dur + 1.5:
                warns.append(f"[Shot {num}] 台词塞不进镜长：{n} 字按 {rate} 字/秒约需 {est:.1f}s，"
                             f"本镜只有 {dur:.1f}s（加时长、拆到下一镜，或用 --rate 指定本片语速）")

    # <Picture N> 编号校验：按首次出现顺序 1..k，不跳号
    order, nums = [], []
    for m in re.finditer(r"<Picture\s+(\d+)>", text):
        n = int(m.group(1))
        if n not in nums:
            nums.append(n)
    if nums:
        if nums != list(range(1, len(nums) + 1)):
            errs.append(f"<Picture N> 编号须按首次出现顺序 1..{len(nums)} 递增且不跳号，实际 {nums}")
        if nums[0] != 1:
            errs.append("<Picture> 编号须从 1 开始")

    music = sec.get("non_diegetic_music", "").strip()
    if music and not music.startswith("N/A"):
        warns.append("non_diegetic_music 非 N/A —— 成片可能自带配乐")

    # 场景资产与场景段落：每段必须挂 E 系列场景图，并写明「本段环境」
    if not re.search(r"E\d\d_[^\s<]*\.png", text):
        msg = "缺场景资产引用（E 系列场景图必须写进 subject_definitions），成片背景会退回纯色影棚底"
        (errs if require_scene else warns).append(msg)
    if "本段环境" not in sec.get("detailed_description", ""):
        msg = "detailed_description 缺「本段环境」场景段落（地面材质/背景固定物/光位）"
        (errs if require_scene else warns).append(msg)

    # 每镜是否点名本镜取景板（口径 A：正文写 <Subject N>，不写文件名），
    # 且该 Subject 确实在本段被定义为场景条目
    declared = set(re.findall(r"E\d\d_[^\s<（(]*?\.png", text))
    scene_subj = set()
    for ln in sec.get("subject_definitions", "").split("\n"):
        sm = re.search(r"<Subject\s+(\d+)>", ln)
        if sm and (re.search(r"E\d\d_[^\s<（(]*?\.png", ln) or "是场景" in ln):
            scene_subj.add(sm.group(1))
    dd_text = sec.get("detailed_description", "")
    marks = list(re.finditer(r"\[Shot\s+(\d+)\]", dd_text))
    shot_bodies = []
    for k, mk in enumerate(marks):
        end = marks[k + 1].start() if k + 1 < len(marks) else len(dd_text)
        shot_bodies.append((int(mk.group(1)), dd_text[mk.end():end]))
    for num, body in shot_bodies:
        m = re.search(r"本镜场景取\s*(?:<Subject\s+(\d+)>|(E\d\d_[^\s<（(]*?\.png))", body)
        if not m:
            msg = (f"[Shot {num}] 未点名本镜取景板（应写「本镜场景取 <Subject N>（Exx 板）：机位…；"
                   f"画面左…；画面右…；脚下…；光位…」）")
            (errs if require_scene else warns).append(msg)
            continue
        if m.group(1):
            if m.group(1) not in scene_subj:
                (errs if require_scene else warns).append(
                    f"[Shot {num}] 点名的 <Subject {m.group(1)}> 未在本段被定义为场景条目（E 系列）")
        else:
            plate = m.group(2)
            if plate not in declared:
                (errs if require_scene else warns).append(
                    f"[Shot {num}] 点名的取景板 {plate} 未作为场景 Subject 定义在本段")
        # 画左画右是否写全
        if not re.search(r"画面左", body):
            (errs if require_scene else warns).append(
                f"[Shot {num}] 场景句缺「画面左侧/右侧」取景关系，等于没写机位视角")

    # 口径 A：正文（各镜）里除帧锚点外不应再出现 <Picture N>
    for num, body in shot_bodies:
        for pm in re.finditer(r"<Picture\s+\d+>", body):
            ctx = body[max(0, pm.start() - 24):pm.start()]
            if not re.search(r"首帧|关键帧|尾帧|构图锚|帧锚|begins from|keyframe|first frame|last frame|composition anchor", ctx):
                warns.append(f"[Shot {num}] 正文出现 <Picture {pm.group(0)[9:-1]}> 但无帧锚点语义——"
                             f"复述应只写 <Subject N>，<Picture N> 只留在定义里")

    pngs = re.findall(r"[AEP]\d{2}_[^\s<（(]+\.png", text)
    return name, errs, warns, sec, pngs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--source", default=None)
    ap.add_argument("--max", type=float, default=25.0)
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--require-full", action="store_true",
                    help="要求台词 100%% 覆盖；默认允许阶段性缺口（仅告警）")
    ap.add_argument("--rate", type=float, default=5.0,
                    help="台词语速基准（字/秒），默认 5.0；沉郁表演可给 4.3，朗读信可给 5.4")
    ap.add_argument("--require-scene", action="store_true",
                    help="要求每段都挂场景资产（E 系列）并写明「本段环境」；默认仅告警")
    ap.add_argument("--assets", default=None,
                    help="素材目录，默认提示词目录同级的 assets/；用于对账引用的 PNG 是否真实存在")
    a = ap.parse_args()

    if not os.path.isdir(a.dir):
        print("目录不存在:", a.dir)
        return 2
    files = sorted(f for f in os.listdir(a.dir) if f.endswith(".txt") and not f.startswith("_"))
    files = [f for f in files if re.search(r"S\d+", f)]
    if not files:
        print("未找到提示词文件（文件名需含 S01 这类编号）")
        return 2

    all_err = 0
    all_warn = 0
    dialogues = []
    asset_refs = {}
    for f in files:
        name, errs, warns, sec, pngs = check_file(os.path.join(a.dir, f), a.max, a.require_scene, a.rate)
        all_err += len(errs)
        all_warn += len(warns)
        status = "PASS" if not errs else "FAIL"
        print(f"[{status}] {name}  error={len(errs)} warn={len(warns)}")
        for e in errs:
            print("        ERROR", e)
        for w in warns:
            print("        WARN ", w)
        for p in pngs:
            asset_refs.setdefault(p, []).append(name)
        dialogues.append("".join(re.findall(r"<d>.*?\[[^\]]*\](.*?)</d>", sec.get("detailed_description", ""), re.S)))

    # 素材存在性对账：提示词引用的 PNG 必须在 assets/ 目录真实落盘
    assets_dir = a.assets or os.path.join(os.path.dirname(os.path.abspath(a.dir)), "assets")
    if os.path.isdir(assets_dir):
        for p in sorted(asset_refs):
            if not os.path.isfile(os.path.join(assets_dir, p)):
                all_err += 1
                print(f"        ERROR 引用素材在 {os.path.basename(assets_dir)}/ 下不存在：{p}"
                      f"（见于 {asset_refs[p][0]}；文件名须照抄清单落盘名，禁止缩写）")
    else:
        all_warn += 1
        print("        WARN 未找到 assets 目录，跳过素材存在性对账（出图阶段后再跑一次）")

    if a.source:
        try:
            src = read(a.source)
        except OSError as e:
            print("原文读取失败:", e)
            return 2
        src = re.sub(r"\(\d+\)", "", src)  # 去掉脚注编号
        quotes = re.findall(r"“([^”]*)”", src) or re.findall(r'"([^"]*)"', src)
        joined = re.sub(r"[^\u4e00-\u9fa5A-Za-z0-9]", "", "".join(dialogues))
        miss = [q for q in quotes
                if re.sub(r"[^\u4e00-\u9fa5A-Za-z0-9]", "", q) not in joined]
        cover = 100.0 * (len(quotes) - len(miss)) / len(quotes) if quotes else 100.0
        print(f"\n台词覆盖：原文 {len(quotes)} 条 ｜ 已覆盖 {len(quotes) - len(miss)} 条"
              f" ｜ 覆盖率 {cover:.1f}%")
        for q in miss[:20]:
            print("        [待补]", q[:60])
        if miss:
            if a.require_full:
                all_err += len(miss)
            else:
                all_warn += len(miss)
                print("        （阶段性缺口，未覆盖部分按告警计；加 --require-full 可升级为错误）")

    print(f"\n合计 error={all_err} warn={all_warn}")
    if all_err or (a.strict and all_warn):
        print("结果: FAIL")
        return 1
    print("结果: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
