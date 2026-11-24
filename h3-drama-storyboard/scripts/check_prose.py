#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文风体检：查画面句的可量化信号，不判美丑。

用法:
    python3 scripts/check_prose.py <project-dir>
    python3 scripts/check_prose.py <project-dir> --strict          # 有任何 WARN 即失败
    python3 scripts/check_prose.py <prompt-dir> --lang en
    python3 scripts/check_prose.py <project-dir> --seg S03 --show 20

查什么（口径与 `references/09-prose-craft.md` 第 3–9 节一一对应）:
    1. 空词（cinematic / 氛围感 / a sense of …）        → ERROR
    2. 程度副词（very / 很 / 非常…）每段 ≤1               → WARN
    3. 评价性形容词每段 ≤ 镜数（约每镜 1 个）              → WARN
    4. 抽象名词每段 ≤2                                    → WARN
    5. 单句过长（英文 >35 词 / 中文 >45 字）              → WARN
    6. 连续同构句（≥3 句同开头）                          → WARN
    7. 跨段通稿句（同一场景句出现在 ≥2 段）               → WARN
    8. 视觉论点句（`What this segment must show`）缺失     → WARN（--strict 下 ERROR）
    9. 感官细节密度 <3 处/段                              → INFO

输入优先级：给了 project-dir 时读 `prompts/`（已渲染的成稿），没有则读 `_build/en/`；
也可直接指向任一目录（其下 `*.txt` 即被测文件）。中文轨用 `--lang cn` 指 `prompts_cn/`。

退出码: 0 通过 / 1 有 ERROR（或 --strict 下有 WARN） / 2 参数或输入问题
"""
import argparse
import os
import re
import sys
from collections import Counter, defaultdict

SECTIONS = ["subject_definitions", "summary", "retention_analysis",
            "detailed_description", "overall_soundscape", "non_diegetic_music"]

BANNED_EN = ["cinematic", "atmospheric", "moody", "dramatic", "epic", "stunning",
             "haunting", "breathtaking", "emotional weight", "a sense of",
             "tension fills", "fear fills", "sense of dread", "sense of unease",
             "beautifully", "masterpiece", "visually striking"]
BANNED_CN = ["电影感", "氛围感", "高级感", "质感拉满", "史诗感", "震撼", "唯美",
             "压抑感", "张力十足", "情绪饱满", "充满张力", "极具美感", "大片感"]

INTENSIFIERS_EN = ["very", "quite", "extremely", "really", "deeply", "incredibly",
                   "utterly", "absolutely", "totally", "highly"]
INTENSIFIERS_CN = ["很", "非常", "十分", "极其", "格外", "异常", "极度", "特别"]

EVAL_ADJ_EN = ["dramatic", "tense", "grim", "bleak", "sombre", "somber", "oppressive",
               "elegant", "gorgeous", "beautiful", "stunning", "moody", "haunting",
               "powerful", "intense", "cinematic", "epic", "deep", "heavy", "silent"]
EVAL_ADJ_CN = ["压抑", "沉重", "唯美", "凄美", "苍凉", "悲凉", "温馨", "静谧",
               "紧张", "震撼", "华丽", "精致", "高级", "深沉"]

ABSTRACT_EN = ["sense", "tension", "mood", "atmosphere", "emotion", "feeling",
               "dignity", "poverty", "despair", "fate", "destiny", "presence",
               "aura", "weight", "suffering", "loneliness", "nostalgia"]
ABSTRACT_CN = ["体面", "尊严", "压抑", "绝望", "命运", "氛围", "气场", "情绪",
               "感受", "张力", "温情", "悲凉", "苍凉", "孤独感", "存在感", "宿命"]

SENSORY_EN = ["dust", "damp", "steam", "smoke", "soot", "rust", "salt", "mud", "sweat",
              "oil", "wax", "wool", "linen", "leather", "brass", "iron", "wood", "stone",
              "ceramic", "paper", "ink", "grain", "stubble", "breath", "heat", "cold",
              "sound", "creak", "scrape", "rattle", "clink", "thud", "hiss", "smell",
              "sour", "wet", "sticky", "rough", "smooth", "heavy", "warm", "chill"]
SENSORY_CN = ["尘", "潮", "水汽", "烟", "油烟", "煤烟", "锈", "盐", "泥", "汗",
              "油", "蜡", "呢", "麻布", "皮", "铜", "铁", "木", "石", "瓷", "纸",
              "墨", "木屑", "草屑", "呼吸", "热", "冷", "声", "响", "吱", "刮",
              "磕", "碰", "湿", "黏", "粗糙", "沉重", "暖", "凉", "烫"]

CLAIM_EN = "what this segment must show"
CLAIM_CN = "本段要让观众看见"

SCENE_HINT_EN = ["behind", "background", "ground", "wall", "gate", "frame",
                 "left of frame", "right of frame", "underfoot", "doorway", "fence"]
SCENE_HINT_CN = ["背景", "身后", "脚下", "画面左", "画面右", "门前", "墙", "地面", "栅栏"]

CJK = re.compile(r"[\u4e00-\u9fff]")


def read(path):
    with open(path, encoding="utf-8-sig") as f:
        return f.read()


def split_sections(text):
    lines = text.split("\n")
    hits = []
    for i, line in enumerate(lines):
        m = re.match(r"^([a-z_]+):", line)
        if m and m.group(1) in SECTIONS:
            hits.append((i, m.group(1)))
    out = {}
    for k, (i, name) in enumerate(hits):
        end = hits[k + 1][0] if k + 1 < len(hits) else len(lines)
        out.setdefault(name, "\n".join(lines[i:end]).split(":", 1)[1].strip())
    return out


def is_cn(text):
    return len(CJK.findall(text)) >= max(20, len(text) * 0.05)


def sentences(text, cn):
    text = re.sub(r"\d{2}:\d{2}\.\d{3}", " TSTAMP ", text)
    text = re.sub(r"\b\d+(?:\.\d+)?\b", " NUM ", text)
    if cn:
        parts = re.split(r"[。！？]", text)
    else:
        parts = re.split(r"[.!?]\s+|\n", text)
    return [p.strip() for p in parts if p.strip()]


def words(s, cn):
    if cn:
        return len(CJK.findall(s))
    return len(re.findall(r"[A-Za-z][A-Za-z'-]*", s))


def norm_key(s):
    s = s.lower()
    s = re.sub(r"[\W_]+", " ", s, flags=re.UNICODE)
    return " ".join(s.split())


def count_terms(s, en_terms, cn_terms, cn):
    low = s.lower()
    hits = []
    for t in (cn_terms if cn else en_terms):
        if cn:
            n = s.count(t)
        else:
            n = len(re.findall(r"\b%s\b" % re.escape(t), low)) if " " not in t and "-" not in t else low.count(t)
        if n:
            hits.append((t, n))
    return hits


def first_key(s, cn):
    if cn:
        return "".join(CJK.findall(s))[:4]
    toks = re.findall(r"[A-Za-z][A-Za-z'-]*", s.lower())
    return " ".join(toks[:2])


def segments_of(text, name):
    """返回 [(段号, 环境段正文, [镜正文…])]"""
    if "detailed_description:" in text:
        sec = split_sections(text)
        dd = sec.get("detailed_description", "")
        env, plain = "", sec.get("summary", "")
        m0 = re.search(r"(?:本段环境|Environment for this segment)", dd)
        plain += "\n" + (dd[:m0.start()] if m0 else dd[:0])
        m = re.search(r"(?:本段环境|Environment for this segment)\s*[:：]", dd)
        if m:
            end = dd.find("[Shot", m.end())
            env = dd[m.end(): end if end > 0 else len(dd)]
        marks = list(re.finditer(r"\[Shot\s+(\d+)\]", dd))
        shots = []
        for k, mk in enumerate(marks):
            end = marks[k + 1].start() if k + 1 < len(marks) else len(dd)
            shots.append(dd[mk.end():end])
        sid = name.split("_")[0] if "_" in name else os.path.splitext(name)[0]
        return [(sid, env, shots, plain)]
    # _build/en 格式：summary/style/env/sound/shots 块
    env, shots, sid, plain = "", [], os.path.splitext(name)[0], ""
    in_shots = False
    for line in text.split("\n"):
        s = line.strip()
        if not s:
            continue
        m = re.match(r"^([a-z_]+):\s*(.*)$", s, re.I)
        if m and m.group(1).lower() in ("summary", "style", "env", "sound", "music", "shots") or \
                re.match(r"^(A|E|P)\d\d", s):
            in_shots = m.group(1).lower() == "shots" if m else False
            if m and m.group(1).lower() == "env":
                env = m.group(2).strip()
            elif m and m.group(1).lower() in ("summary", "style"):
                plain += " " + m.group(2).strip()
            continue
        if in_shots:
            mm = re.match(r"^(\d+):\s*(.*)$", s)
            if mm:
                shots.append(mm.group(2))
    return [(sid, env, shots, plain)]


def analyse(path):
    text = read(path)
    name = os.path.basename(path)
    cn = is_cn(text)
    issues, infos = [], []
    segs = segments_of(text, name)
    totals = Counter()

    for sid, env, shots, plain in segs:
        body = "\n".join([plain, env] + shots)
        # 1 空词
        for t, n in count_terms(body, BANNED_EN, BANNED_CN, cn):
            issues.append(("ERROR", sid, "空词「%s」×%d（换成能拍到的物或动作）" % (t, n)))
            totals["banned"] += n
        # 2 程度副词
        inten = sum(n for _, n in count_terms(body, INTENSIFIERS_EN, INTENSIFIERS_CN, cn))
        totals["inten"] += inten
        if inten > 1:
            issues.append(("WARN", sid, "程度副词 %d 个（每段 ≤1；多出来的换成具体量）" % inten))
        # 3 评价性形容词
        adj = sum(n for _, n in count_terms(body, EVAL_ADJ_EN, EVAL_ADJ_CN, cn))
        totals["adj"] += adj
        if adj > max(1, len(shots)):
            issues.append(("WARN", sid, "评价性形容词 %d 个 / %d 镜（约每镜 1 个；多的是作者判断，不是像素）"
                           % (adj, len(shots))))
        # 4 抽象名词（论点句允许点名一次抽象赌注，阈值 +1）
        claim = (CLAIM_EN in (env or "").lower()) or (CLAIM_CN in (env or ""))
        cap_abst = 3 if claim else 2
        abst = sum(n for _, n in count_terms(body, ABSTRACT_EN, ABSTRACT_CN, cn))
        totals["abstract"] += abst
        if abst > cap_abst:
            issues.append(("WARN", sid, "抽象名词 %d 个（每段 ≤%d，且都要有物承载）" % (abst, cap_abst)))
        # 5 长句
        for s in sentences(body, cn):
            w = words(s, cn)
            if (cn and w > 55) or (not cn and w > 45):
                issues.append(("WARN", sid, "单句 %d %s过长（%s…）" % (
                    w, "字" if cn else "词", s[:30])))
                totals["long"] += 1
        # 6 连续同构句
        ss = sentences(body, cn)
        run, prev = 1, None
        for s in ss:
            k = first_key(s, cn)
            if k and k == prev:
                run += 1
                if run == 3:
                    issues.append(("WARN", sid, "连续 3 句同开头「%s」（改一句的起句方式）" % k))
                    totals["iso"] += 1
            else:
                run, prev = 1, k
        # 8 视觉论点句
        if not claim:
            issues.append(("WARN", sid, "环境段缺视觉论点句（固定引导语「%s」/「%s」）"
                           % (CLAIM_EN, CLAIM_CN)))
            totals["claim"] += 1
        # 9 感官密度
        sen = sum(n for _, n in count_terms(body, SENSORY_EN, SENSORY_CN, cn))
        totals["sensory"] += sen
        if sen < 3:
            infos.append(("INFO", sid, "可触可听的细节只有 %d 处（<3 时画面容易发干）" % sen))
    return dict(name=name, cn=cn, segs=[s[0] for s in segs], issues=issues, infos=infos,
                totals=totals, text=text)


def boilerplate(all_texts):
    """跨段通稿句：同一句场景描述出现在 ≥2 个文件/段。"""
    seen = defaultdict(set)
    sample = {}
    for name, segs in all_texts:
        for sid, env, shots, plain in segs:
            for place in [env] + shots:
                for s in sentences(place, is_cn(place)):
                    if is_cn(s):
                        hint = any(h in s for h in SCENE_HINT_CN)
                        if not hint or len(CJK.findall(s)) < 12:
                            continue
                    else:
                        low = s.lower()
                        hint = any(h in low for h in SCENE_HINT_EN)
                        if not hint or len(re.findall(r"[A-Za-z]", s)) < 40:
                            continue
                    k = norm_key(s)
                    if len(k) < 8:
                        continue
                    seen[k].add("%s-%s" % (name, sid))
                    sample.setdefault(k, s)
    out = []
    for k, where in seen.items():
        if len(where) >= 2:
            out.append((sorted(where), sample[k]))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("target")
    ap.add_argument("--lang", choices=["auto", "en", "cn"], default="auto")
    ap.add_argument("--seg", default="", help="只查某段，如 S03")
    ap.add_argument("--strict", action="store_true", help="有任何 WARN 即失败")
    ap.add_argument("--show", type=int, default=12, help="每类最多显示几条明细")
    a = ap.parse_args()

    root = a.target
    files = []
    if os.path.isdir(root):
        for sub in (["prompts_cn"] if a.lang == "cn" else ["prompts", "_build/en"]):
            d = os.path.join(root, sub)
            if os.path.isdir(d):
                files = [os.path.join(d, f) for f in sorted(os.listdir(d))
                         if f.endswith(".txt") and not f.startswith(".")]
                if files:
                    break
        if not files:
            files = [os.path.join(root, f) for f in sorted(os.listdir(root)) if f.endswith(".txt")]
    elif os.path.isfile(root):
        files = [root]
    if not files:
        print("没有可测的 .txt：给项目目录（读 prompts/ 或 _build/en/），或直接给一个目录/文件")
        return 2

    results = []
    for f in files:
        try:
            r = analyse(f)
        except Exception as e:                                    # noqa: BLE001
            print("读不了 %s（%s）" % (f, e))
            continue
        if a.seg:
            r["issues"] = [x for x in r["issues"] if x[1] == a.seg]
            r["infos"] = [x for x in r["infos"] if x[1] == a.seg]
            # 汇总口径也要跟着缩小：否则 --seg 时统计仍按全量展示
            r["segs"] = [x for x in r["segs"] if x == a.seg]
        results.append((r, segments_of(read(f), os.path.basename(f))))

    if not results:
        print("没有可读的文件")
        return 2

    errs = sum(1 for r, _ in results for i in r["issues"] if i[0] == "ERROR")
    warns = sum(1 for r, _ in results for i in r["issues"] if i[0] == "WARN")
    infos = sum(1 for r, _ in results for i in r["infos"])
    tot = Counter()
    for r, _ in results:
        tot.update(r["totals"])

    print("文风体检：%d 段 / %d 文件（%s）" % (
        sum(len(r["segs"]) for r, _ in results), len(results),
        "中文轨" if any(r["cn"] for r, _ in results) else "英文轨"))
    print("  空词 %d ｜ 程度副词 %d ｜ 评价形容词 %d ｜ 抽象名词 %d ｜ 长句 %d ｜ 同构 %d ｜ 论点缺失 %d ｜ 感官细节 %d"
          % (tot["banned"], tot["inten"], tot["adj"], tot["abstract"], tot["long"],
             tot["iso"], tot["claim"], tot["sensory"]))
    print()

    shown = defaultdict(int)
    for r, _ in results:
        items = r["issues"]
        if not items:
            continue
        print("%s（%s）" % (r["name"], "、".join(r["segs"])))
        for lvl, sid, msg in items:
            if shown[(lvl, msg)] >= 1:
                continue
            shown[(lvl, msg)] += 1
            print("  %-5s %s  %s" % (lvl, sid, msg))
        print()

    bp = boilerplate([(r["name"], segs) for r, segs in results])
    if bp:
        print("跨段通稿句 %d 条（换到别的机位板还成立 → 退回重写）：" % len(bp))
        for where, s in bp[:max(1, a.show // 2)]:
            print("  %s  出现于 %s" % (s[:80], "、".join(where)))
        print()

    if infos:
        print("提示 %d 条（不阻断）：" % infos)
        for r, _ in results:
            for _, sid, msg in r["infos"][:2]:
                print("  %s  %s" % (sid, msg))
        print()

    bad = errs > 0 or (a.strict and warns > 0)
    print("结果:", "FAIL" if bad else "PASS",
          "（error=%d warn=%d info=%d）" % (errs, warns, infos))
    if not bad and warns:
        print("  未加 --strict 时 WARN 只提示；要当门槛用就加 --strict")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
