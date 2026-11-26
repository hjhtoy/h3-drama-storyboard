#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""检查 H3 Ref2VA 提示词目录：结构 / 时间轴 / 台词覆盖（原文或场景稿双基线） / 反配乐 / 忌正对镜头 / 场景段落 / 逐镜取景板 / 时代穿帮（电灯） / 说话人编号 / 单镜台词超长 / 否定式静态 / 保留度标记 / 旁白声线 / 双轨一致性（--pair）。

用法:
    python3 check_prompts.py <提示词目录> [--source 原文.txt | --screenplay 00S_场景稿.md]
                              [--max 30] [--strict]

可选:
    --source  原文引号内容按文本与出现次数核对，顺序可随改编变化。交付时加 --require-full。
    --screenplay  00S_场景稿.md，逐条按定稿顺序核对白、旁白及新增对白；场次与说话人由 check_cross.py 对账。
    --max     工作流单条时长上限，默认且最多 30 秒
    --require-scene  要求每段挂 E 系列场景资产、写「本段环境」，且每一镜都点名本镜取景板并写清画左画右（默认仅告警）
    --profile  cinematic=叙事片（默认，正面近景建议复看）/ short=竖屏短剧。两档均检查直视镜头。
    --strict  把全部 WARN 升级为失败

退出码: 0 全通过 / 1 有错误 / 2 参数问题
"""
import argparse
from collections import Counter
import os
import re
import sys

from duration_limits import SEGMENT_MAX_SECONDS
from production_voices import load as load_voices, speech_lines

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
ON_AXIS_SHORT = ["looks directly at the camera", "looks into the lens", "stares into the lens",
                 "eye contact with the lens", "直视镜头", "看向镜头", "看镜头"]
FRONTAL_CINEMATIC = ["faces the camera directly", "正面特写", "正对镜头", "frontal close-up"]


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


def check_file(path, max_dur, require_scene=False, rate=5.0, profile="cinematic", voices=None, voice_lang="en"):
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
    declared = re.findall(r"镜头保持到本片\s*(\d+(?:\.\d+)?)\s*秒处结束", text) or \
               re.findall(r"holds through to the end of the video at (\d+(?:\.\d+)?) seconds", text)
    total = float(declared[-1]) if declared else None
    if not fn:
        errs.append("文件名缺时长秒数（须为 Sxx_标题_NNs.txt）")
    elif total is None:
        errs.append("末镜缺收束句（镜头保持到本片 X.XX 秒处结束）")
    elif round(total) != int(fn.group(1)):
        errs.append(f"文件名秒数 {fn.group(1)}s 与收束句 {declared[-1]} 秒不一致")
    if total is not None and total > max_dur:
        errs.append(f"本段时长 {total:g} 秒超过上限 {max_dur:g} 秒")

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
    if voices is not None:
        local_voices, voice_numbers = {}, {}
        for index, (prefix, lang, _) in enumerate(speech_lines(dd), 1):
            voice = voices.identify(prefix, voice_lang)
            sid = re.search(r"[（(](S\d+)[）)]", prefix)
            if voice is None or not sid:
                errs.append(f"第 {index} 条发声与项目声线不符，须有完整声线字段及同行说话人编号")
                continue
            if lang != voices.profiles[voice].get("language", "Chinese"):
                errs.append(f"第 {index} 条发声语言与 {voice} 的登记不一致")
            local = sid.group(1)
            if local_voices.setdefault(local, voice) != voice or voice_numbers.setdefault(voice, local) != local:
                errs.append(f"第 {index} 条发声的段内编号 {local} 与声线 {voice} 映射冲突")
    if not dd:
        errs.append("detailed_description 为空")
    else:
        first = re.search(r"\[Shot\s+1\]", dd)
        if not first:
            errs.append("缺 [Shot 1]")
        elif not dd[:first.start()].strip():
            errs.append("[Shot 1] 之前缺风格句")
        if NARR_TEXTS:
            NARR_SRC2 = r"voiceover|narration|画外音|旁白|内心独白"
            VOICE_ATTR2 = (r"(?:男|女|少年|少女|儿童|老年|中年|孩童)[^。；，]{0,4}(?:声|音色|嗓音)"
                           r"|(?:male|female|boy|girl|man|woman|adolescent|child|teenage)[^.]{0,80}(?:voice|timbre|vocal)")
            SAY_VERB = (r"\b(?:says|speaks|voiceover|narration|whispers|mutters|answers|replies|shouts|"
                        r"calls|adds)\b|画外音|旁白|开口|说道|说：|问：|答：")
            for bm in re.finditer(r"(?m)^([^\n]{0,400}?)<d>(.*?)</d>", dd):
                pre, body = bm.group(1), bm.group(2)
                if not re.search(r"[（(]S\d+[）)]", pre):
                    errs.append("台词行自身缺说话人编号（Sx）：`… says, (Sx) <d>…</d>` 必须写在同一行；"
                                "编号写在上一条动作行、台词另起一行时，模型会把它配给上一行的在场角色")
                    continue
                if not re.search(SAY_VERB, pre, re.I):
                    errs.append("台词行缺说话动作（says / voiceover / 旁白 / 开口）——只有编号没有人称动词，"
                                "模型分不清这是谁在念")
                if any(t and t in body for t in NARR_TEXTS):
                    if not re.search(NARR_SRC2, pre, re.I):
                        errs.append("这句在场景稿里是旁白，但台词行没写「An off-screen voiceover says / 画外音」——"
                                    "会被配成上一个动作角色的声音")
                    elif voices is None and not (re.search(VOICE_ATTR2, pre, re.I)
                              and re.search(r"字/秒|characters per second", pre, re.I)):
                        errs.append("旁白台词行没写全声线（性别＋年龄＋音色＋语速）")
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
            elif total is not None and t >= total:
                errs.append(f"[Shot {num}] 切点 {t:.2f}s 必须早于段尾 {total:.2f}s")
            prev = t
        if not (re.search(r"holds through to the end of the video", dd)
                or re.search(r"镜头保持到本片\s*\d+(?:\.\d+)?\s*秒", dd)):
            warns.append("末镜未写明收束句（镜头保持到本片 X 秒处结束 / holds through to the end）")
        framing_terms = ON_AXIS_SHORT + (FRONTAL_CINEMATIC if profile == "cinematic" else [])
        low = dd.lower()
        for w in framing_terms:
            pos = low.find(w.lower())
            if pos < 0:
                continue
            # 否定语境放行：不直视镜头 / 禁止看镜头 / never looks into the lens
            ctx = low[max(0, pos - 12):pos]
            if re.search(r"不|禁|勿|避免|无需|no |not |never|avoid|without", ctx):
                continue
            if w in ON_AXIS_SHORT:
                errs.append(f"出现「看镜头」措辞：{w}（对戏时写清视线落在谁或什么物件上）")
                break
            warns.append(f"叙事片正面机位建议复看：{w}。确认该景别服务表演，写清视线落点。")
            break
        # 否定式静态：H3 没有否定通道，"什么都不动"会外溢到整镜（实测见 phileiny 对照）
        NEG_STATIC = [r"什么都不(动|变)", r"谁都不动", r"一动不动", r"没有动", r"站着不动",
                      r"nothing (?:about \w+ )?(?:moves|changes)", r"does not move at all",
                      r"stays (?:completely )?still", r"no movement whatsoever"]
        for pat in NEG_STATIC:
            mm = re.search(pat, dd)
            if mm:
                warns.append(f"疑似否定式静态：「{mm.group(0)}」——H3 没有否定通道，这句会外溢到整镜。"
                             f"改法：物件写正面状态（距离/接触不变），人写正在做的小事（呼吸、眨眼、重心微沉），"
                             f"摄影机静止只写一句 static, on a tripod")
                break

        # 景别与表演不匹配：远景/全景里写微表情，模型没有像素可演（见 references/07 §4.5）
        SIZE_WIDE = r"远景|大远景|全景|\bwide shot|\blong shot|\bfull shot|\bextreme long"
        FACE = r"眼神|眼角|眼窝|眼睑|眼白|眼底|眉毛|眉梢|眉头|皱眉|嘴角|抿嘴|睫毛|瞳孔|eyelid|brow|pupil|eyelash|corner of (?:his|her|the) mouth|lip corner"
        for m in re.finditer(r"\[Shot\s+(\d+)\]([^\[]*)", dd):
            body = m.group(2)
            if re.search(SIZE_WIDE, body, re.I) and re.search(FACE, body, re.I):
                warns.append(f"[Shot {m.group(1)}] 远景/全景里写了眼部或眉口细节——该景别下模型没有像素可演，"
                             f"十之八九会被抹平。改法：表情挪到近景（脸占画面高 ≥1/3），远景改写大肢体或站位")
                break

        # 时代穿帮高发项：电气化。年代早于 1900s 的题材几乎不该出现电灯词汇；
        # 只有在写成否定式（"没有电灯""禁止电灯泡"）时才放行。
        ELECTRIC = (r"电灯泡|电灯|灯泡|白炽灯|日光灯|\bLED\b|"
                    r"electric (?:light|lighting|bulb|lamp)s?|light ?bulb|incandescent|fluorescent")
        for mm in re.finditer(ELECTRIC, dd, re.I):
            ctx = dd[max(0, mm.start() - 40):mm.start()]
            if not re.search(r"无|没有|禁止|不得|不许|不用|不含|非|尚无|未有|"
                             r"\bno\b|\bnot\b|without|never|none|absent|\bno\b", ctx, re.I):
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

    # 旁白声线：裸的 "The voiceover"/"旁白" 不带身份，模型可以给任何性别年龄的声音。
    # 规则：① 有声源词就要求本文件写明声线属性；② 声源词前须有“谁的”或其后 48 字内有声线词。
    NARR_SRC = r"voiceover|inner monologue|narration|画外音|旁白|内心独白"
    VOICE_ATTR = (r"(?:男|女|少年|少女|儿童|老年|中年|孩童)[^。；，]{0,4}(?:声|音色|嗓音)"
                  r"|(?:male|female|boy|girl|man|woman|adolescent|child|teenage)[^.]{0,80}(?:voice|timbre|vocal)")
    if voices is None and re.search(NARR_SRC, dd, re.I):
        if not re.search(VOICE_ATTR, dd, re.I):
            errs.append("本段有旁白/内心独白，但通篇没写声线属性（性别＋年龄＋音色＋语速）——"
                        "模型会给任意声音，跨段性别可能不一致。中英两轨都要写全")
        # 只查真正的声源词：英文 bare voiceover、中文 画外音（旁白/叙述 常作抽象名词或比较对象，不在此列）
        for mm in re.finditer(r"\b(?:[Tt]he voiceover)\b|画外音", dd):
            head = dd[max(0, mm.start() - 18):mm.start()]
            tail = dd[mm.end():mm.end() + 48]
            if re.search(r"narrator's\s*$|boy's\s*$|girl's\s*$|少年的$|叙述者的$", head):
                continue
            if re.search(r"(?:boy|girl|male|female|adolescent|child)'?s? voice|young male voice|"
                         r"少年声|男声|女声|嗓音|音色", tail, re.I):
                continue
            warns.append(f"旁白声源词「{mm.group(0)}」没带身份（谁的旁白／什么声音）——"
                         f"英文请写 the boy narrator's voiceover / in a boy's voice, clear and light；"
                         f"中文请写 少年叙述者的画外音（Sx）")
            break

    # 说话人编号：必须按首次发声顺序 1..n，不跳号、不回头
    spk = re.findall(r"[（(]S(\d+)[）)]", dd)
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

    definitions = sec.get("subject_definitions", "")
    if not re.search(r"E\d\d_[^\s<]*\.png", definitions):
        msg = "缺场景资产引用（E 系列场景图必须写进 subject_definitions），成片背景会退回纯色影棚底"
        (errs if require_scene else warns).append(msg)
    _dd0 = sec.get("detailed_description", "")
    if ("本段环境" not in _dd0) and ("Environment for this segment" not in _dd0):
        msg = "detailed_description 缺场景段落（中文「本段环境」或英文「Environment for this segment」；须写地面材质/背景固定物/光位）"
        (errs if require_scene else warns).append(msg)
    # 本段任务用固定引导语，可交代转变、延续、建立或余韵。
    if not (re.search(r"本段要让观众看见", _dd0) or re.search(r"What this segment must show", _dd0, re.I)):
        msg = ("环境段缺视觉论点句（亦称本段任务，固定引导语「本段要让观众看见：…」"
               "/「What this segment must show: …」；它不是剧情概括，见 references/09-prose-craft.md 第 4 节）")
        (errs if require_scene else warns).append(msg)

    # 每镜是否点名本镜取景板（口径 A：正文写 <Subject N>，不写文件名），
    # 且该 Subject 确实在本段被定义为场景条目
    scene_subj = set()
    for ln in definitions.splitlines():
        sm = re.match(r"\s*<Subject\s+(\d+)>", ln)
        if sm and re.search(r"E\d\d_[^\s<（(]*?\.png", ln):
            scene_subj.add(sm.group(1))
    body_sections = (sec.get(section, "") for section in SECTIONS if section != "subject_definitions")
    body_files = sorted(set(re.findall(r"[AEP]\d\d_[^\s<（(]*?\.png", "\n".join(body_sections))))
    if body_files:
        (errs if require_scene else warns).append(
            "正文重复写了参考图文件名，改用已定义的 <Subject N>：%s" % "、".join(body_files))
    dd_text = sec.get("detailed_description", "")
    marks = list(re.finditer(r"\[Shot\s+(\d+)\]", dd_text))
    shot_bodies = []
    for k, mk in enumerate(marks):
        end = marks[k + 1].start() if k + 1 < len(marks) else len(dd_text)
        shot_bodies.append((int(mk.group(1)), dd_text[mk.end():end]))
    for num, body in shot_bodies:
        m = re.search(r"(?:本镜场景取|Plate for this shot[:：])\s*<Subject\s+(\d+)>", body, re.I)
        if not m:
            msg = (f"[Shot {num}] 未点名本镜取景板（应写「本镜场景取 <Subject N>（Exx 板）：机位…；"
                   f"画面左…；画面右…；脚下…；光位…」）")
            (errs if require_scene else warns).append(msg)
            continue
        if m.group(1) not in scene_subj:
            (errs if require_scene else warns).append(
                f"[Shot {num}] 点名的 <Subject {m.group(1)}> 未在本段被定义为场景条目（E 系列）")
        visual = re.sub(r"<d>.*?</d>", "", body, flags=re.S)
        for side, cn_side in (("left", "左"), ("right", "右")):
            framing = (rf"画(?:面)?{cn_side}|镜头{cn_side}侧|\b(?:frame|screen)[- ]{side}\b"
                       rf"|\b{side} of (?:the )?frame\b|\b(?:at|on|to) (?:the )?{side}\b"
                       rf"|\b{side}[- ](?:side|edge|margin|rail|rear|foreground|background|half|corner|third)\b"
                       rf"|\b(?:upper|lower|back|front) {side}\b|\b(?:from (?:the )?)?{side}\s*[:：.,]"
                       rf"|\bthe {side} (?:door(?:way)?|window|casement|recess|lane|wall|rail|panel|shelf|aisle)\b"
                       rf"|(?:^|[，、；;。])\s*{cn_side}(?!手|脚|腿|臂|眼|肩|拇|掌|肘|袖|膝)[\u4e00-\u9fff:]")
            if not re.search(framing, visual, re.I):
                (errs if require_scene else warns).append(
                    f"[Shot {num}] 场景句缺「画面{cn_side}侧」取景关系")

    # 口径 A：正文（各镜）里除帧锚点外不应再出现 <Picture N>
    for num, body in shot_bodies:
        for pm in re.finditer(r"<Picture\s+\d+>", body):
            ctx = body[max(0, pm.start() - 24):pm.start()]
            if not re.search(r"首帧|关键帧|尾帧|构图锚|帧锚|begins from|keyframe|first frame|last frame|composition anchor", ctx):
                warns.append(f"[Shot {num}] 正文出现 <Picture {pm.group(0)[9:-1]}> 但无帧锚点语义——"
                             f"复述应只写 <Subject N>，<Picture N> 只留在定义里")

    pngs = re.findall(r"[AEP]\d{2}_[^\s<（(]+\.png", text)
    return name, errs, warns, sec, pngs


def pair_check(dir_a, dir_b, voices=None, lang_a="en"):
    """双轨比对：同一份数据渲染的两条轨，关键信息必须逐项一致。
    抓的是"一侧有、另一侧丢了"这类差异——数据没错、渲染或手改出错。"""
    fa = {f for f in os.listdir(dir_a) if f.endswith(".txt") and re.search(r"S\d+", f)}
    fb = {f for f in os.listdir(dir_b) if f.endswith(".txt") and re.search(r"S\d+", f)}
    errs = []
    for f in sorted(fa - fb):
        errs.append(f"{f} 只存在于 {os.path.basename(dir_a)}/，另一轨缺失")
    for f in sorted(fb - fa):
        errs.append(f"{f} 只存在于 {os.path.basename(dir_b)}/，另一轨缺失")

    def digest(path, lang):
        t = read(path)
        dd = t.split("detailed_description:")[1] if "detailed_description:" in t else t
        dd = dd.split("overall_soundscape:")[0]
        spk = re.findall(r"[（(](S\d+)[）)]", dd)
        shots = re.findall(r"\[Shot\s+\d+\]", dd)
        dlg = re.findall(r"<d>[^<]*?\[[^\]]*\](.*?)</d>", dd, re.S)
        clean = lambda x: re.sub(r"[^\u4e00-\u9fa5A-Za-z0-9]", "", x)
        voice = bool(re.search(
            r"(?:男|女|少年|少女|老年|中年)[^。；，]{0,4}(?:声|音色|嗓音)"
            r"|(?:male|female|boy|girl|man|woman|adolescent|child|teenage)[^.]{0,80}(?:voice|timbre|vocal)", dd, re.I))
        voice_ids = [voices.identify(prefix, lang) for prefix, _, _ in speech_lines(dd)] if voices is not None else None
        return dict(spk=spk, shots=len(shots), dlg=[clean(d) for d in dlg], voice=voice, voice_ids=voice_ids)

    for f in sorted(fa & fb):
        A = digest(os.path.join(dir_a, f), lang_a)
        B = digest(os.path.join(dir_b, f), "en" if lang_a == "cn" else "cn")
        if A["shots"] != B["shots"]:
            errs.append(f"{f} 镜数不一致：{A['shots']} vs {B['shots']}")
        if A["spk"] != B["spk"]:
            errs.append(f"{f} 说话人编号序列不一致：{A['spk']} vs {B['spk']}"
                        f"（同一句台词的声源在两轨必须指向同一个人）")
        if len(A["dlg"]) != len(B["dlg"]):
            errs.append(f"{f} 台词条数不一致：{len(A['dlg'])} vs {len(B['dlg'])}")
        else:
            for i, (da, db) in enumerate(zip(A["dlg"], B["dlg"]), 1):
                if da != db:
                    errs.append(f"{f} 第 {i} 条台词正文不一致（原文必须逐字照抄，两轨相同）："
                                f"{da[:24]}… vs {db[:24]}…")
        if voices is not None and (A["voice_ids"] != B["voice_ids"] or None in A["voice_ids"]):
            errs.append(f"{f} 双轨逐句声线不一致或声线字段未登记：{A['voice_ids']} vs {B['voice_ids']}")
        if voices is None and A["voice"] != B["voice"]:
            na, nb = os.path.basename(dir_a.rstrip("/")), os.path.basename(dir_b.rstrip("/"))
            has, lost = (na, nb) if A["voice"] else (nb, na)
            errs.append(f"{f} 声线属性只在 {has}/ 出现，{lost}/ 里缺失——"
                        f"丢了性别/年龄/音色，模型会给任意声音")
    return errs


SCENE_STOP_LABELS = {"功能", "冲突", "入场", "出场", "预估", "时长", "说明", "在场", "场头", "状态", "地点"}


NARR_TEXTS = ()


def raw_lines_of(path):
    with open(path, encoding="utf-8") as f:
        return f.read().split("\n")


def parse_screenplay(path):
    """返回定稿发声条目（场号、说话人、正文）以及新增、拆句、旁白和疑似动作行统计。"""
    units, added, splits, narr, suspects = [], 0, 0, 0, []
    scene = None
    for raw in read(path).splitlines():
        line = raw.strip()
        heading = re.match(r"^##\s*场\s*(\d+)\s*[｜|]", line)
        if heading:
            scene = heading.group(1)
            continue
        if not line or line.startswith(("#", ">", "|")):
            continue
        if "<" in line and ">" in line:  # 模板占位行（<人物甲>：<台词>），不算台词
            continue
        m = re.match(r"^（(?:转)?(旁白[^）]*)）(.*)$", line)
        if m:
            txt = re.sub(r"^〔拆〕\s*", "", m.group(2).strip())
            if txt:
                narr += 1
                units.append((scene, m.group(1), txt))
            continue
        if line.startswith("（"):
            continue
        m = re.match(r"^([^：:<（(\s>]{1,12})\s*(（新增）|\(新增\))?\s*：\s*(.+)$", line)
        if not m:
            continue
        spk, spk_added, txt = m.group(1), m.group(2), m.group(3).strip()
        if spk in SCENE_STOP_LABELS:
            continue
        if len(spk) > 6:  # 名字不会这么长，多半是动作行里带了冒号
            suspects.append(line[:40])
            continue
        is_added = bool(spk_added) or ("（新增）" in txt) or ("(新增)" in txt)
        txt = txt.replace("（新增）", "").replace("(新增)", "").strip()
        if "〔拆〕" in txt:
            splits += 1
            txt = txt.replace("〔拆〕", "").strip()
        if is_added:
            added += 1
        if txt:
            units.append((scene, spk, txt))
    return units, added, splits, narr, suspects


def _norm(t):
    return "".join(char for char in t if char.isalnum())


def read_switch(project_dir):
    """从 00_改编蓝图.md 读改编开关，返回 'on' / 'off' / None。"""
    bp = os.path.join(project_dir, "00_改编蓝图.md")
    if not os.path.isfile(bp):
        return None
    try:
        text = read(bp)
    except OSError:
        return None
    m = re.search(r"改编开关[：:]\s*(开|关)", text)
    return {"开": "on", "关": "off"}.get(m.group(1)) if m else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--source", default=None)
    ap.add_argument("--screenplay", default=None, metavar="FILE",
                    help="00S_场景稿.md：以场景稿为台词基线对账；〔拆〕片段仍要求出现，（新增）单独计数")
    ap.add_argument("--max", type=float, default=SEGMENT_MAX_SECONDS,
                    help=f"单条时长上限（秒），默认且最多 {SEGMENT_MAX_SECONDS}")
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--require-full", action="store_true",
                    help="要求台词 100%% 覆盖；默认允许阶段性缺口（仅告警）")
    ap.add_argument("--rate", type=float, default=5.0,
                    help="台词语速基准（字/秒），默认 5.0；沉郁表演可给 4.3，朗读信可给 5.4")
    ap.add_argument("--require-scene", action="store_true",
                    help="要求每段都挂场景资产（E 系列）并写明「本段环境」；默认仅告警")
    ap.add_argument("--pair", default=None, metavar="DIR",
                    help="双轨比对：与另一条轨（如 prompts_cn）逐文件比对镜数/说话人编号/台词正文/声线属性")
    ap.add_argument("--assets", default=None,
                    help="素材目录，默认提示词目录同级的 assets/；用于对账引用的 PNG 是否真实存在")
    ap.add_argument("--profile", choices=["cinematic", "short"], default="cinematic",
                    help="片型：cinematic=叙事片（默认，正面近景建议复看）/ short=竖屏短剧。两档均检查直视镜头。")
    a = ap.parse_args()
    if not a.max > 0:
        ap.error("--max 须为正数")
    if a.max > SEGMENT_MAX_SECONDS:
        print(f"（提示）工作流单条上限 {SEGMENT_MAX_SECONDS} 秒，--max {a.max:g} 已按 {SEGMENT_MAX_SECONDS} 秒执行。")
        a.max = SEGMENT_MAX_SECONDS
    project = os.path.dirname(os.path.abspath(a.dir))
    try:
        voices = load_voices(project)
    except (OSError, ValueError) as exc:
        print(f"项目声线表无效：{exc}")
        return 2
    voice_lang = "cn" if os.path.basename(os.path.normpath(a.dir)) == "prompts_cn" else "en"
    if not a.screenplay and not a.source and read_switch(project) == "on":
        nearby = os.path.join(project, "00S_场景稿.md")
        if os.path.isfile(nearby):
            a.screenplay = nearby
            print("自动台词基线：00S_场景稿.md")
    global NARR_TEXTS
    NARR_TEXTS = ()
    if a.screenplay and os.path.isfile(a.screenplay):
        NARR_TEXTS = tuple(
            m.group(1).strip()
            for m in (re.match(r"^（(?:旁白|转旁白)[^）]*）(.*)$", ln.strip())
                      for ln in raw_lines_of(a.screenplay))
            if m and m.group(1).strip())

    if not os.path.isdir(a.dir):
        print("目录不存在:", a.dir)
        return 2
    files = [f for f in os.listdir(a.dir) if f.endswith(".txt") and not f.startswith("_")]
    def segment_key(name):
        match = re.search(r"S(\d+)([a-z]?)", name, re.I)
        return int(match.group(1)), match.group(2).lower(), name

    files = sorted((f for f in files if re.search(r"S\d+", f)), key=segment_key)
    if not files:
        print("未找到提示词文件（文件名需含 S01 这类编号）")
        return 2
    for flag, path in (("--source", a.source), ("--screenplay", a.screenplay)):
        if path and not os.path.isfile(path):
            print("%s 指定的基线不存在：%s（先落盘基线，再跑对账；本次未做台词覆盖检查）" % (flag, path))
            return 2

    all_err = 0
    all_warn = 0
    dialogues = []
    asset_refs = {}
    recs = []
    for f in files:
        name, errs, warns, sec, pngs = check_file(os.path.join(a.dir, f), a.max, a.require_scene,
                                                  a.rate, a.profile, voices, voice_lang)
        for p in pngs:
            asset_refs.setdefault(p, []).append(name)
        dialogues.append("".join(re.findall(r"<d>.*?\[[^\]]*\](.*?)</d>", sec.get("detailed_description", ""), re.S)))
        recs.append(dict(name=name, errs=list(errs), warns=list(warns)))

    # 素材存在性对账：提示词引用的 PNG 必须在 assets/ 目录真实落盘
    # 先对账、再把素材错并进对应文件的 errs，避免出现「[PASS] 之后跟着一条 ERROR」的自相矛盾
    assets_dir = a.assets or os.path.join(os.path.dirname(os.path.abspath(a.dir)), "assets")
    asset_errs = {}
    if os.path.isdir(assets_dir):
        for p in sorted(asset_refs):
            if not os.path.isfile(os.path.join(assets_dir, p)):
                msg = (f"引用素材在 {os.path.basename(assets_dir)}/ 下不存在：{p}"
                       f"（文件名须照抄清单落盘名，禁止缩写）")
                asset_errs.setdefault(asset_refs[p][0], []).append(msg)
    else:
        all_warn += 1
        print("        WARN 未找到 assets 目录，跳过素材存在性对账（出图阶段后再跑一次）")

    for r in recs:
        errs = r["errs"] + asset_errs.get(r["name"], [])
        all_err += len(errs)
        all_warn += len(r["warns"])
        status = "PASS" if not errs else "FAIL"
        print(f"[{status}] {r['name']}  error={len(errs)} warn={len(r['warns'])}")
        for e in errs:
            print("        ERROR", e)
        for w in r["warns"]:
            print("        WARN ", w)

    joined = _norm("".join(dialogues))

    def report(label, units, extra="", raw="", ordered=False):
        """对账一组台词单元，返回未覆盖数与覆盖条数。"""
        nonlocal all_err, all_warn
        if not units:
            print(f"\n台词对账（基线：{label}）：0 条 ｜ 覆盖率 —（基线为空，没法对账）{extra}")
            if "<" in raw:
                all_err += 1
                print("        ERROR 基线还是模板（含 <…> 占位）：先把台词逐字写进基线，再跑这一轮")
            else:
                all_warn += 1
                print("        WARN 基线 0 条：确认它是不是还没写台词（空基线会让覆盖率假绿）")
            return []
        miss = []
        if ordered:
            cursor = 0
            for unit in units:
                sentence = _norm(unit)
                start = joined.find(sentence, cursor)
                if start < 0:
                    miss.append(unit)
                else:
                    cursor = start + len(sentence)
        else:
            seen = Counter()
            for unit in units:
                sentence = _norm(unit)
                seen[sentence] += 1
                if sentence and seen[sentence] > joined.count(sentence):
                    miss.append(unit)
        cover = 100.0 * (len(units) - len(miss)) / len(units) if units else 100.0
        print(f"\n台词对账（基线：{label}）：{len(units)} 条 ｜ 已覆盖 {len(units) - len(miss)} 条"
              f" ｜ 覆盖率 {cover:.1f}%{extra}")
        for q in miss[:20]:
            print("        [待补]", q[:60])
        return miss

    def settle(miss, require_full):
        nonlocal all_err, all_warn
        if not miss:
            return
        if require_full:
            all_err += len(miss)
        else:
            all_warn += len(miss)
            print("        （阶段性缺口，未覆盖部分按告警计；加 --require-full 可升级为错误）")

    if not a.screenplay and not a.source:
        proj = os.path.dirname(os.path.abspath(a.dir))
        near = os.path.join(proj, "00S_场景稿.md")
        sw = read_switch(proj)
        if os.path.isfile(near):
            print("\n提示：项目里有 00S_场景稿.md（蓝图开关为 %s），如需对场景稿请显式加 --screenplay"
                  % (sw or "未记录"))
        bp = os.path.join(proj, "00_改编蓝图.md")
        if sw == "off":
            all_warn += 1
            print("        WARN 改编开关=关，但没给 --source：这一轮只查了结构，台词覆盖率没核")
        elif sw is None and os.path.isfile(bp):
            all_warn += 1
            print("        WARN 改编蓝图没记改编开关（待定），也没给基线：台词覆盖率没核")

    if a.screenplay:
        if a.source:
            print("\n同时给了 --source 与 --screenplay，以 --screenplay 为准（开关=开时台词基线是场景稿）")
        try:
            units, added, splits, narr, suspects = parse_screenplay(a.screenplay)
        except OSError as e:
            print("场景稿读取失败:", e)
            return 2
        extra = f" ｜ 拆句 {splits} 处 ｜ 新增 {added} 条（计入定稿覆盖） ｜ 旁白 {narr} 条"
        raw_scene = read(a.screenplay)
        if suspects:
            print("        （提示）%d 行疑似动作行带冒号、未计为台词，例如：%s"
                  % (len(suspects), suspects[0]))
        miss = report(os.path.basename(a.screenplay), [words for _, _, words in units if _norm(words)],
                      extra, raw=raw_scene, ordered=True)
        if added:
            print(f"        （定稿新增对白 {added} 条：完整保留，并在交付说明里报给用户）")
        settle(miss, a.require_full)
    elif a.source:
        try:
            src = read(a.source)
        except OSError as e:
            print("原文读取失败:", e)
            return 2
        src = re.sub(r"\(\d+\)", "", src)  # 去掉脚注编号
        quotes = re.findall(r"“([^”]*)”", src) or re.findall(r'"([^"]*)"', src)
        miss = report(os.path.basename(a.source), quotes, raw=src)
        settle(miss, a.require_full)

    if a.pair:
        if not os.path.isdir(a.pair):
            print("\n双轨比对失败：目录不存在", a.pair)
            all_err += 1
        else:
            pe = pair_check(a.dir, a.pair, voices, voice_lang)
            print(f"\n双轨比对（{os.path.basename(a.dir)} ↔ {os.path.basename(a.pair)}）："
                  + ("一致" if not pe else f"{len(pe)} 处不一致"))
            for e in pe:
                print("        ERROR", e)
            all_err += len(pe)

    print(f"\n合计 error={all_err} warn={all_warn}")
    if all_err or (a.strict and all_warn):
        print("结果: FAIL")
        return 1
    print("结果: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
