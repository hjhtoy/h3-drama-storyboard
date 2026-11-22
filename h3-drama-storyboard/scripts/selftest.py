#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_prompts.py 的回归测试：每个已知事故一个坏样例，一条命令跑完。

为什么要有这个文件
    规则是攒出来的（电灯、否定式静态、<Picture> 误用、取景板漏点名……）。
    后来改检查逻辑时，很容易修好一条、弄坏另一条，而"正式项目还能过"说明不了问题
    ——正式项目本来就不含那些坏写法。所以坏样例必须随规则一起留在仓库里。

用法
    python3 scripts/selftest.py            # 全部用例
    python3 scripts/selftest.py -v         # 同时打印每个用例的校验输出
退出码 0 表示全部符合预期。
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
CHECKER = os.path.join(HERE, "check_prompts.py")
LENS = os.path.join(HERE, "check_lens.py")

# 一条结构完整、能过全部检查的最小提示词（英文正文，8 秒两镜）
BASE = """subject_definitions:
<Subject 1> is the father, a clerk, see A02_菲利普_四视图.png <Picture 1>: grey wool coat, brass watch chain, yellowed stiff collar.
<Subject 2> is the dining room at night, see E01_家中客饭厅.png <Picture 2>: waxed boards, oval table, oil lamp hanging above, window left, inner door right.

summary:
[reference generation] A clerk comes home and sits down at the table under the lamp.

retention_analysis:
<Subject 1> (appears in [Shot 1], [Shot 2]): fully_preserved - keep the coat, the chain and the collar.
<Subject 2> (appears in [Shot 1], [Shot 2]): fully_preserved - keep every fixture, the floor and the light direction.

detailed_description:
Live-action, 35mm film grain, overcast diffuse light, low saturation, detail held in the shadows.
Environment for this segment: waxed narrow boards underfoot, the oval table at centre, a sash window at frame left with a heavy curtain half drawn, an oil lamp hanging above the table, the inner doorway at frame right; the flame is the only key light.
[Shot 1] Static medium, 45 degrees off axis: <Subject 1> (the father) sets a cloth purse on the table and pushes it with two fingers; left of frame the window and its curtain, right of frame the inner doorway. Plate for this shot: <Subject 2> (E01 plate) - camera inside the door facing west-north-west.
[Shot 2] At 00:04.000, Static medium close: <Subject 1> (the father) lifts his eyes and says, <d>[Chinese] 交了。</d> left of frame the lamp, right of frame the door jamb. Plate for this shot: <Subject 2> (E01 plate) - camera inside the door facing west-north-west.
The shot holds through to the end of the video at 8.00 seconds.

overall_soundscape: A clock ticks in the corridor; the lamp hisses faintly; cloth drags on waxed wood.

non_diegetic_music: N/A. No score, no music, and no musical instrument is audible anywhere in the video.
"""


def case(name, expect, edits, expect_kind="any", profile="cinematic"):
    """expect_kind: any=出现即可，error=必须是 ERROR 行，warn=必须是 WARN 行"""
    return dict(name=name, expect=expect, edits=edits, kind=expect_kind, profile=profile)


CASES = [
    case("电动灯未加否定（19 世纪题材）", "疑似电灯穿帮",
         [("an oil lamp hanging above the table", "a bare electric bulb hanging above the table")], "warn"),
    case("否定式静态（会外溢到整镜）", "疑似否定式静态",
         [("and pushes it with two fingers", "and pushes it with two fingers and stays completely still")], "warn"),
    case("正文误用 <Picture N>", "但无帧锚点语义",
         [("Static medium close: <Subject 1>", "Static medium close from <Picture 1>: <Subject 1>")], "warn"),
    case("取景板漏点名", "未点名本镜取景板",
         [(" Plate for this shot: <Subject 2> (E01 plate) - camera inside the door facing west-north-west.\nThe shot holds",
           "\nThe shot holds")], "error"),
    case("缺场景段落", "缺场景段落",
         [("Environment for this segment: waxed narrow boards underfoot, the oval table at centre, a sash window at frame left with a heavy curtain half drawn, an oil lamp hanging above the table, the inner doorway at frame right; the flame is the only key light.\n", "")], "error"),
    case("台词塞不进镜长", "台词塞不进镜长",
         [("<d>[Chinese] 交了。</d>",
           "<d>[Chinese] 这个月的房钱我已经交过了，你不必再问第二遍，我说话算数，绝没有拖欠过一天。</d>")], "warn"),
    case("说话人编号乱序", "说话人编号未按首次发声顺序",
         [("Static medium close: <Subject 1> (the father) lifts his eyes and says, <d>[Chinese] 交了。</d>",
           "Static medium close: <Subject 1> (the father) lifts his eyes and says, <d>[Chinese] 交了。</d> "
           "Then the mother answers from off screen (S2): <d>[Chinese] 好。</d> and he adds (S1): <d>[Chinese] 嗯。</d>")], "error"),
    case("远景里写微表情", "远景/全景里写了眼部或眉口细节",
         [("[Shot 1] Static medium, 45 degrees off axis:", "[Shot 1] Static wide shot, 45 degrees off axis:"),
          ("and pushes it with two fingers", "and pushes it with two fingers, the corner of his mouth tightening")], "warn"),
    case("旁白没写声线属性", "通篇没写声线属性",
         [("Plate for this shot:", "The voiceover says it again. Plate for this shot:")], "error"),
    case("叙事片正面机位报错（禁怼脸）", "叙事片禁怼脸",
         [("Static medium, 45 degrees off axis:", "Static medium, faces the camera directly:")], "error"),
    case("竖屏短剧正面机位放行", "error=0", [("Static medium, 45 degrees off axis:",
                                        "Static medium, faces the camera directly:")], "any", "short"),
    case("竖屏短剧看镜头仍报错", "看镜头", [("Static medium, 45 degrees off axis:",
                                        "Static medium, looks directly at the camera:")], "error", "short"),
    case("否定语境放行（不直视镜头）", "error=0",
         [("Static medium, 45 degrees off axis:", "Static medium, 45 degrees off axis, he never looks directly at the camera:")],
         "any", "cinematic"),
    case("旁白声源词不带身份", "没带身份",
         [("Plate for this shot:",
           "Narration is the boy narrator's, a clear and slightly thin adolescent male voice, unhurried. "
           "Plate for this shot:"),
          ("Plate for this shot:", "The voiceover says it again. Plate for this shot:")], "warn"),
    case("末镜缺收束句", "末镜未写明收束句",
         [("The shot holds through to the end of the video at 8.00 seconds.", "")], "warn"),
]


def run_case(c, workdir):
    d = os.path.join(workdir, c["name"].replace("/", "_"))
    os.makedirs(d, exist_ok=True)
    text = BASE
    for old, new in c["edits"]:
        if old not in text:
            return False, "样例注入失败（模板里找不到该片段）", ""
        text = text.replace(old, new, 1)
    with open(os.path.join(d, "S01_测试_8s.txt"), "w", encoding="utf-8") as f:
        f.write(text)
    r = subprocess.run([sys.executable, CHECKER, d, "--max", "25", "--require-scene",
                        "--profile", c.get("profile", "cinematic")],
                       capture_output=True, text=True)
    out = r.stdout + r.stderr
    hit = c["expect"] in out
    if not hit:
        return False, "未报出预期信息：%s" % c["expect"], out
    if c["kind"] == "error" and not re.search(r"ERROR.*" + re.escape(c["expect"]), out):
        return False, "预期是 ERROR，实际是 WARN", out
    if c["kind"] == "warn" and not re.search(r"WARN.*" + re.escape(c["expect"]), out):
        return False, "预期是 WARN，实际是 ERROR", out
    return True, "", out


def lens_case(name, expect_rc, expect_txt, table, profile="cinematic"):
    return dict(name=name, rc=expect_rc, txt=expect_txt, table=table, profile=profile)


LENS_11 = """# 03 导演分镜表

## 场 1｜门口｜外景·正午

### S01 · 进门（12 秒）

| # | 景别 | 机位 | 角色与场景资产编号 | 起始位置 | 动作 | 对白 | 预计时长 | 结束状态 | 相对前镜新增 | 转出 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 全景 | 固定 | A01·E01 | 东侧 | 走进 | — | 4s | 停步 | 入画 | 动作接 |
| 2 | 近景 | 缓推 | A01·E01 | 同上 | 抬手 | 交了 | 2.0s | 手放下 | 景别 | 硬切 |
"""

LENS_9 = """# 03 导演分镜表

## 场 1｜门口｜外景·正午

### S01 · 进门

| # | 镜号 | 景别 | 时长 | 机位 | 动作 | 对白 | 结束状态 | 转场 |
|---|---|---|---|---|---|---|---|---|
| 1 | 1 | 全景 | 4s | 固定 | 走进 | — | 停步 | 动作接 |
| 2 | 2 | 近景 | 2.0s | 缓推 | 抬手 | 交了 | 手放下 | 硬切 |
"""

LENS_NOHEAD = """# 03 导演分镜表

## 场 1｜门口

| 1 | 全景 | 固定 | A01·E01 | 东侧 | 走进 | — | 4s |
| 2 | 近景 | 缓推 | A01·E01 | 同上 | 抬手 | 交了 | 2.0s |
"""


LENS_CASES = [
    lens_case("03 十一列模板可读", 0, "1 场", LENS_11),
    lens_case("03 九列旧表兼容", 0, "2 镜", LENS_9),
    lens_case("竖屏短剧每场需 2 记短切", 1, "每场 ≥2", LENS_11, "short"),
    lens_case("无表头拒收（不猜列）", 2, "表头", LENS_NOHEAD),
]


def run_lens_case(c, workdir):
    d = os.path.join(workdir, "lens_" + c["name"].replace("/", "_").replace(" ", "_"))
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "03_导演分镜表.md"), "w", encoding="utf-8") as f:
        f.write(c["table"])
    r = subprocess.run([sys.executable, LENS, d, "--profile", c["profile"]],
                       capture_output=True, text=True)
    out = r.stdout + r.stderr
    if r.returncode != c["rc"]:
        return False, "退出码 %d，预期 %d" % (r.returncode, c["rc"]), out
    if c["txt"] and c["txt"] not in out:
        return False, "未报出预期信息：%s" % c["txt"], out
    return True, "", out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args()

    work = tempfile.mkdtemp(prefix="h3selftest-")
    fails = []
    try:
        # 基线：干净样例必须全过
        base_dir = os.path.join(work, "_baseline")
        os.makedirs(base_dir, exist_ok=True)
        with open(os.path.join(base_dir, "S01_测试_8s.txt"), "w", encoding="utf-8") as f:
            f.write(BASE)
        r = subprocess.run([sys.executable, CHECKER, base_dir, "--max", "25", "--require-scene", "--strict"],
                           capture_output=True, text=True)
        ok = "error=0" in r.stdout and "warn=0" in r.stdout
        print("%-34s %s" % ("基线（干净样例应零错零警）", "PASS" if ok else "FAIL"))
        if not ok:
            fails.append("基线")
            print(r.stdout)

        for c in CASES:
            ok, why, out = run_case(c, work)
            print("%-34s %s%s" % (c["name"], "PASS" if ok else "FAIL", "" if ok else "  ← " + why))
            if not ok:
                fails.append(c["name"])
            if a.verbose and out:
                print("    " + out.replace("\n", "\n    "))

        for c in LENS_CASES:
            ok, why, out = run_lens_case(c, work)
            print("%-34s %s%s" % (c["name"], "PASS" if ok else "FAIL", "" if ok else "  ← " + why))
            if not ok:
                fails.append(c["name"])
            if a.verbose and out:
                print("    " + out.replace("\n", "\n    "))
    finally:
        shutil.rmtree(work, ignore_errors=True)

    print()
    if fails:
        print("失败 %d 例：%s" % (len(fails), "、".join(fails)))
        return 1
    print("全部 %d 例符合预期" % (len(CASES) + len(LENS_CASES) + 1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
