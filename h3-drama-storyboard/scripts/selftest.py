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
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
CHECKER = os.path.join(HERE, "check_prompts.py")
LENS = os.path.join(HERE, "check_lens.py")
PROSE = os.path.join(HERE, "check_prose.py")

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
What this segment must show: the father's day moves from outside to accounted for, and the proof is the purse pushed across the table.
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
         [("Environment for this segment: waxed narrow boards underfoot, the oval table at centre, a sash window at frame left with a heavy curtain half drawn, an oil lamp hanging above the table, the inner doorway at frame right; the flame is the only key light.\nWhat this segment must show: the father's day moves from outside to accounted for, and the proof is the purse pushed across the table.\n", "")], "error"),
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
    case("叙事片正面机位作为复看提示", "叙事片正面机位建议复看",
         [("Static medium, 45 degrees off axis:", "Static medium, faces the camera directly:")], "warn"),
    case("画左成立仍须有画右", "场景句缺「画面右侧」",
         [("right of frame the inner doorway", "the inner doorway is behind the table")], "error"),
    case("正文只用场景 Subject", "正文重复写了参考图文件名",
         [("Plate for this shot: <Subject 2> (E01 plate)", "Plate for this shot: <Subject 2> (E01_家中客饭厅.png)")], "error"),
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
    r = subprocess.run([sys.executable, CHECKER, d, "--require-scene",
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


def lens_case(name, expect_rc, expect_txt, table, profile="cinematic", extra=None):
    return dict(name=name, rc=expect_rc, txt=expect_txt, table=table, profile=profile,
                extra=extra or [])


LENS_11 = """# 03 导演分镜表

## 场 1｜门口｜外景·正午

### S01 · 进门（12 秒）

| # | 景别 | 机位 | 角色与场景资产编号 | 起始位置 | 动作 | 对白 | 预计时长 | 结束状态 | 相对前镜新增 | 转出 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 全景 | 固定 | A01·E01 | 东侧 | 走进 | — | 4s | 停步 | 入画 | 动作接 |
| 2 | 近景 | 缓推 | A01·E01 | 同上 | 抬手 | 交了 | 2.0s | 手放下 | 景别 | 硬切 |
"""

LENS_12 = """# 03 导演分镜表

## 场 1｜门口｜外景·正午

### S01 · 进门（12 秒）

| # | 景别 | 机位 | 角色与场景资产编号 | 起始位置 | 动作 | 说话人 | 对白 | 预计时长 | 结束状态 | 相对前镜新增 | 转出 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 全景 | 固定 | A01·E01 | 东侧 | 走进 | — | — | 4s | 停步 | 入画 | 动作接 |
| 2 | 近景 | 缓推 | A01·E01 | 同上 | 抬手 | 父亲 | 交了 | 2.0s | 手放下 | 景别 | 硬切 |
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


LENS_2SC = """# 03 导演分镜表

## 场 1｜门口｜外景·正午

### S01 · 进门（7 秒）

| # | 景别 | 机位 | 角色与场景资产编号 | 起始位置 | 动作 | 对白 | 预计时长 | 结束状态 | 相对前镜新增 | 转出 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 全景（俯） | 固定 | A01·E01 | 东侧 | 走进 | — | 3s | 停步 | 入画 | 动作接 |
| 2 | 近景 | 缓推 | A01·E01 | 同上 | 抬手 | 交了 | 2.0s | 手放下 | 景别 | 硬切 |
| 3 | 近景 | 固定 | A01·E01 | 桌边 | 落座 | — | 2.0s | 坐定 | 景别 | 硬切 |

## 场 2｜内室｜内景·夜

### S02 · 沉默（12 秒）

| # | 景别 | 机位 | 角色与场景资产编号 | 起始位置 | 动作 | 对白 | 预计时长 | 结束状态 | 相对前镜新增 | 转出 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 中景 | 固定 | A01·E01 | 桌边 | 不动 | — | 9s | 钟响 | 时间 | 淡出 |
| 2 | 中景 | 固定 | A01·E01 | 桌边 | 吹灯 | — | 3s | 黑场 | 光型 | 淡出 |
"""

LENS_BLANK = """# 03 导演分镜表

## 场 1｜门口｜外景·正午

### S01 · 进门

| # | 景别 | 机位 | 角色与场景资产编号 | 起始位置 | 动作 | 对白 | 预计时长 | 结束状态 | 相对前镜新增 | 转出 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 |  |  |  |  |  |  | 3s |  |  |  |
"""

LENS_BREATH_OK = """# 03 导演分镜表

## 场 1｜门口｜外景·正午

### S01 · 进门（6 秒）

| # | 景别 | 机位 | 角色与场景资产编号 | 起始位置 | 动作 | 对白 | 预计时长 | 结束状态 | 相对前镜新增 | 转出 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 全景 | 缓推 | A01·E01 | 东侧 | 走进 | — | 4s | 停步 | 入画 | 动作接 |
| 2 | 近景 | 缓推 | A01·E01 | 同上 | 抬手 | 交了 | 2s | 手放下 | 景别 | 硬切 |
"""

LENS_BREATH_BAD = """# 03 导演分镜表

## 场 1｜门口｜外景·正午

### S01 · 进门（6 秒）

| # | 景别 | 机位 | 角色与场景资产编号 | 起始位置 | 动作 | 对白 | 预计时长 | 结束状态 | 相对前镜新增 | 转出 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 全景 | 缓推 | A01·E01 | 东侧 | 走进 | 你来了 | 2s | 停步 | 入画 | 动作接 |
| 2 | 近景 | 缓推 | A01·E01 | 同上 | 抬手 | 交了 | 2s | 手放下 | 景别 | 硬切 |
| 3 | 近景 | 缓推 | A01·E01 | 同上 | 转身 | 去吧 | 2s | 转身 | 景别 | 硬切 |
"""

LENS_CASES = [
    lens_case("空表（景别列空）不判配额", 2, "景别列还是空的", LENS_BLANK),
    lens_case("03 十一列模板可读", 0, "1 场", LENS_11),
    lens_case("03 十二列（含说话人）可读", 0, "2 镜", LENS_12),
    lens_case("大景别认修饰语（全景（俯））", 0, "大景别", LENS_2SC, extra=["--exempt", "2"]),
    lens_case("豁免场号真生效", 0, "豁免", LENS_2SC, extra=["--exempt", "2"]),
    lens_case("短切不足默认建议复看", 0, "建议复看", LENS_2SC),
    lens_case("显式配额模式才判短切不足", 1, "每场", LENS_2SC, extra=["--strict-quotas"]),
    lens_case("03 九列旧表兼容", 0, "2 镜", LENS_9),
    lens_case("严格竖屏配额每场核两记短切", 1, "每场 ≥2", LENS_11, "short", extra=["--strict-quotas"]),
    lens_case("无表头拒收（不猜列）", 2, "表头", LENS_NOHEAD),
    lens_case("呼吸配额：一处 4 秒空当放行", 0, "纯视听呼吸", LENS_BREATH_OK, extra=["--breath", "4.0"]),
    lens_case("呼吸统计：全是对白仅提示", 0, "建议复看", LENS_BREATH_BAD, extra=["--breath", "4.0"]),
]


def run_lens_case(c, workdir):
    d = os.path.join(workdir, "lens_" + c["name"].replace("/", "_").replace(" ", "_"))
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "03_导演分镜表.md"), "w", encoding="utf-8") as f:
        f.write(c["table"])
    cmd = [sys.executable, LENS, d, "--profile", c["profile"]] + c["extra"]
    if "--breath" not in c["extra"]:
        cmd.append("--no-breath")          # 呼吸配额另有专测，旧夹具不参与
    r = subprocess.run(cmd, capture_output=True, text=True)
    out = r.stdout + r.stderr
    if r.returncode != c["rc"]:
        return False, "退出码 %d，预期 %d" % (r.returncode, c["rc"]), out
    if c["txt"] and c["txt"] not in out:
        return False, "未报出预期信息：%s" % c["txt"], out
    return True, "", out


PROSE_GOOD = """subject_definitions:
<Subject 1> is a clerk, see A01_test.png <Picture 1>: a thin man in a grey coat.

summary:
[reference generation] A clerk folds a letter under an oil lamp while his wife scrapes the pot.

retention_analysis:
<Subject 1> (appears in [Shot 1]): fully_preserved - coat, cuffs, watch chain.

detailed_description:
Live-action, 35mm film grain, cold grey-green grade, light ratio 1:4, 4300K overcast daylight.
Environment for this segment: the dining room at dusk, its boards waxed to a dull sheen; the oil lamp sits at the table's left third and throws the man's shadow across the ledger, where it stops at the inkwell. A thin ring of water has already formed under the pot. What this segment must show: the family's poverty moves from hidden to visible, and the proof is the salt jar, scraped empty with a knife.
[Shot 1] A medium shot from the right side at ninety degrees: he folds the letter along its old crease, twice, until the paper will not close; the wool of his cuff drags audibly on the stiff shirt.
[Shot 2] At 00:04.500, the shot cuts to a close shot of his hands: the brass watch chain is wound twice around his finger, then released; the lid is not shut, and the second hand casts a small moving patch of light on the wood.

overall_soundscape: The lamp wick hisses low; a knife scrapes ceramic in the next room.

non_diegetic_music: N/A. No score, no music.
"""

PROSE_BAD = PROSE_GOOD.replace(
    "Live-action, 35mm film grain, cold grey-green grade, light ratio 1:4, 4300K overcast daylight.",
    "Cinematic, moody, dramatic, stunning 35mm film look with a heavy sense of unease.").replace(
    "A medium shot from the right side at ninety degrees: he folds the letter along its old crease, twice, until the paper will not close; the wool of his cuff drags audibly on the stiff shirt.",
    "A beautiful, dramatic, very heavy shot of the man standing in the room with an epic sense of dignity and despair while the camera slowly pushes in with a profound and extremely emotional feeling that is deeply haunting.")

PROSE_NO_CLAIM = PROSE_GOOD.replace(
    " What this segment must show: the family's poverty moves from hidden to visible, and the proof is the salt jar, scraped empty with a knife.", "")

PROSE_BOILER_A = PROSE_GOOD.replace(
    "the dining room at dusk, its boards waxed to a dull sheen",
    "behind the characters are the fence and the gate, the ground is yellow earth")
PROSE_BOILER_B = PROSE_GOOD.replace(
    "the dining room at dusk, its boards waxed to a dull sheen",
    "behind the characters are the fence and the gate, the ground is yellow earth").replace(
    "S01", "S02")

PROSE_CASES = [
    dict(name="文风：空词要报", files=[("S01_测试_9s.txt", PROSE_BAD)],
         args=[], rc=1, txt="空词"),
    dict(name="文风：合格样本零错", files=[("S01_测试_9s.txt", PROSE_GOOD)],
         args=[], rc=0, txt="结果: PASS"),
    dict(name="文风：缺论点句只提示", files=[("S01_测试_9s.txt", PROSE_NO_CLAIM)],
         args=[], rc=0, txt="缺视觉论点句"),
    dict(name="文风：--strict 把缺论点当门槛", files=[("S01_测试_9s.txt", PROSE_NO_CLAIM)],
         args=["--strict"], rc=1, txt="结果: FAIL"),
    dict(name="文风：跨段通稿句", files=[("S01_测试_9s.txt", PROSE_BOILER_A), ("S02_测试_9s.txt", PROSE_BOILER_B)],
         args=[], rc=0, txt="跨段通稿句"),
]


def run_prose_case(c, workdir):
    d = os.path.join(workdir, "prose_" + _slug(c["name"]))
    os.makedirs(os.path.join(d, "prompts"), exist_ok=True)
    for fn, body in c["files"]:
        with open(os.path.join(d, "prompts", fn), "w", encoding="utf-8") as f:
            f.write(body)
    cmd = [sys.executable, PROSE, d] + c["args"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    out = r.stdout + r.stderr
    if r.returncode != c["rc"]:
        return False, "退出码 %d，预期 %d" % (r.returncode, c["rc"]), out
    if c["txt"] and c["txt"] not in out:
        return False, "未报出预期信息：%s" % c["txt"], out
    return True, "", out


NARR_SCENE = """（旁白·N1）几天后掌柜说我干不了，幸亏荐头的情面大，辞退不得，便改为专管温酒。
"""


def _narr_prompt(clause):
    """把 BASE 的对白镜改成「动作行 + 单行台词行（人称+编号+<d>）」的官方形态。"""
    t = BASE.replace(
        "<Subject 1> (the father) lifts his eyes and says, <d>[Chinese] 交了。</d>",
        "<Subject 1> (the father) flicks a hand; the boy steps back behind the bucket.\n"
        + clause + " <d>[Chinese] 几天后掌柜说我干不了，幸亏荐头的情面大，辞退不得，便改为专管温酒。</d>")
    return t


NARR_CASES = [
    dict(name="台词行缺 (Sx) 要报错",
         clause="He says it.",
         expect="缺说话人编号", kind="error"),
    dict(name="旁白写成人名要报错",
         clause="The keeper says, in a thick low-pitched male voice, fifty-two years old, quick delivery, (S1)",
         expect="没写「An off-screen voiceover", kind="error"),
    dict(name="官方旁白写法放行",
         clause="An off-screen voiceover says, in the adult male narrator's voice, about thirty years old, low-mid and restrained, 4.3 characters per second, (S1)",
         expect="合计 error=0", kind="any"),
]


def run_narr_case(c, workdir):
    d = os.path.join(workdir, "nn_" + _slug(c["name"]))
    os.makedirs(os.path.join(d, "prompts"), exist_ok=True)
    with open(os.path.join(d, "prompts", "S01_测试_8s.txt"), "w", encoding="utf-8") as f:
        f.write(_narr_prompt(c["clause"]))
    scene = os.path.join(d, "00S_场景稿.md")
    with open(scene, "w", encoding="utf-8") as f:
        f.write(NARR_SCENE)
    r = subprocess.run([sys.executable, CHECKER, os.path.join(d, "prompts"),
                        "--screenplay", scene], capture_output=True, text=True)
    out = r.stdout + r.stderr
    if c["kind"] in ("error", "warn"):
        tag = c["kind"].upper()
        if not any(tag in ln for ln in out.split("\n") if c["expect"] in ln):
            return False, "没报出 %s：%s" % (tag, c["expect"]), out
        return True, "", out
    if c["expect"] not in out:
        return False, "未出现预期信息：%s" % c["expect"], out
    return True, "", out


SCENE_CASES = [
    dict(name="场景稿台词全覆盖", scene="## 场 1｜起居室｜内景·夜｜父亲\n\n父亲：交了。\n",
         expect="覆盖率 100.0%", rc=0, full=False),
    dict(name="场景稿缺一句报待补", scene="## 场 1｜起居室｜内景·夜｜父亲\n\n父亲：交了。\n母亲：这件还能再穿三年。\n",
         expect="待补", rc=1, full=True),
    dict(name="定稿新增对白同样必须覆盖", scene="## 场 1｜起居室｜内景·夜｜父亲\n\n父亲（新增）：来了。\n",
         expect="待补", rc=1, full=True),
    dict(name="同句在两场出现两次必须逐次覆盖",
         scene="## 场 1｜起居室｜内景·夜｜父亲\n父亲：交了。\n\n## 场 2｜栈桥｜外景·日｜父亲\n父亲：交了。\n",
         expect="覆盖率 50.0%", rc=1, full=True),
    dict(name="拆句片段仍须出现", scene="## 场 1｜起居室｜内景·夜｜父亲\n\n父亲：〔拆〕半个月的工钱。\n",
         expect="待补", rc=1, full=True),
    dict(name="场景稿还是模板要拦", scene="## 场 1｜<地点>｜<内/外景·时间>｜<在场人物>\n\n<人物甲>：<原文台词，逐字>\n",
         expect="基线还是模板", rc=1, full=False),
]

ANIMATIC = os.path.join(HERE, "make_animatic.py")
RENDER = os.path.join(HERE, "render_from_board.py")
CROSS = os.path.join(HERE, "check_cross.py")
PLANNER = os.path.join(HERE, "plan_segments.py")
ASSETS = os.path.join(HERE, "check_assets.py")

T03 = """# 03 导演分镜表

## 场 1｜办公室｜内景·日

### S01 · 推表（6 秒）

**起幅**：无
**视觉论点**：本段要让观众看见：父亲从"想交出去"变成"被拒绝"，证据是怀表停在桌面中间。

| # | 景别 | 机位 | 角色与场景资产编号 | 起始位置 | 动作 | 对白 | 预计时长 | 结束状态 | 相对前镜新增 | 转出 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 全景（俯） | 越肩 | A01·E01 | 门口 | 坐下 | 父亲：这块表，你留着。 | 4s | 表在桌上 | 空间 | 硬切 |
"""

TOOL_CASES = [
    dict(name="粗剪无 _build 走 03 节奏版", tool=ANIMATIC, args=[], src=T03,
         rc=0, txt=["节奏版", "父亲：这块表"]),
    dict(name="粗剪连 03 都没有要拦下", tool=ANIMATIC, args=[], src=None,
         rc=1, txt=["03_导演分镜表"]),
    dict(name="只有 _build/en 时回落 03 节奏版", tool=ANIMATIC, args=[], src=T03,
         files={"_build/en/README.md": "x"}, rc=0, txt=["没有 seg_*.py", "节奏版"]),
    dict(name="模板占位不渲染粗剪", tool=ANIMATIC, args=[],
         src="## 场 1｜<地点>｜<内景·日>\n\n### S01 · <概括>（__ 秒）\n",
         rc=1, txt=["先把表填实"]),
    dict(name="时长写成 4s / 0.2s 短镜不崩不错位", tool=ANIMATIC, args=[], src=None,
         files={"_build/seg_01.py": (
             "SEGMENTS=[{'id':'S01','shots':["
             "{'dur':'4s','size':'中景','cam':'取板 E01','action':'推表','prose':'<d>[父亲] 你留着。</d>','voice':'父亲'},"
             "{'dur':0.2,'size':'特写','cam':'取板 E01','action':'手','prose':'<d>[父亲] 别急。</d>','voice':'父亲'}]}]\n")},
         rc=0, txt=["4.2 秒", "父亲：别急"], srt_ok=True),
    dict(name="台词标签没闭合要提醒", tool=ANIMATIC, args=[], src=None,
         files={"_build/seg_01.py": (
             "SEGMENTS=[{'id':'S01','shots':["
             "{'dur':3,'size':'中景','cam':'取板 E01','action':'推表','prose':'<d>[父亲] 你留着。','voice':'父亲'}]}]\n")},
         rc=0, txt=["没有闭合"]),
    dict(name="seg 模块顶层抛错时 --table 能逃生", tool=ANIMATIC,
         args=["--table"], src=T03,
         files={"_build/seg_01.py": "raise RuntimeError('拼错了')\n"},
         rc=0, txt=["--table", "节奏版"]),
    dict(name="节拍表两列/小数都能跑", tool=PLANNER,
         args=["--profile", "short"], src="台\t你竟敢咬人\n动\t2.5\t狗窜出\n",
         rc=0, txt=["上限 30s", "共 **1** 条"]),
    dict(name="两组节拍刚好 30 秒可同段", tool=PLANNER,
         args=["--profile", "cinematic"], src="动\t14\t进院\n动\t16\t在门边停住\n",
         rc=0, txt=["上限 30s", "共 **1** 条", "30.0s"]),
    dict(name="31 秒的可分节拍须分段", tool=PLANNER,
         args=["--profile", "short"], src="动\t15\t进院\n动\t16\t在门边停住\n",
         rc=0, txt=["上限 30s", "共 **2** 条"]),
    dict(name="不可分的 31 秒单节拍报超限", tool=PLANNER,
         args=["--max", "40"], src="动\t31\t连续走位\n",
         rc=1, txt=["按 30 秒执行", "超过单条时长上限"]),
    dict(name="节拍表非数字第二列要拦", tool=PLANNER, args=[], src="台\t仨\t台词\n",
         rc=1, txt=["不是数字"]),
]


def run_tool_case(c, workdir):
    d = os.path.join(workdir, "tool_" + _slug(c["name"]))
    os.makedirs(d, exist_ok=True)
    tsv = os.path.join(d, "beats.tsv")
    if c["tool"] == ANIMATIC:
        if c["src"]:
            with open(os.path.join(d, "03_导演分镜表.md"), "w", encoding="utf-8") as f:
                f.write(c["src"])
        for rel, body in (c.get("files") or {}).items():
            fp = os.path.join(d, rel)
            os.makedirs(os.path.dirname(fp), exist_ok=True)
            with open(fp, "w", encoding="utf-8") as f:
                f.write(body)
        argv = [sys.executable, c["tool"], d] + c["args"]
    else:
        with open(tsv, "w", encoding="utf-8") as f:
            f.write(c["src"])
        argv = [sys.executable, c["tool"], tsv] + c["args"]
    r = subprocess.run(argv, capture_output=True, text=True)
    out = r.stdout + r.stderr
    if c["tool"] == ANIMATIC and r.returncode == 0:
        for fn in ("06_animatic.md", "animatic.srt"):
            fp = os.path.join(d, fn)
            if os.path.isfile(fp):
                out += "\n" + open(fp, encoding="utf-8").read()
        if c.get("srt_ok"):
            fp = os.path.join(d, "animatic.srt")
            bad = []
            if os.path.isfile(fp):
                for blk in open(fp, encoding="utf-8").read().strip().split("\n\n"):
                    ls = blk.split("\n")
                    if len(ls) >= 2 and "-->" in ls[1]:
                        a, b = [t.strip() for t in ls[1].split("-->")]
                        if _sec(b) <= _sec(a):
                            bad.append(ls[1])
            else:
                bad.append("没有 animatic.srt")
            if bad:
                return False, "字幕时间倒挂或缺失：%s" % bad[0], out
    if r.returncode != c["rc"]:
        return False, "退出码 %d，预期 %d" % (r.returncode, c["rc"]), out
    for t in c["txt"]:
        if t not in out:
            return False, "未见到预期信息：%s" % t, out
    return True, "", out


INIT = os.path.join(HERE, "init_story_project.py")
INIT_CASES = [
    dict(name="开关开：生成 00S 场景稿", adapt="on", expect_file=True, expect_txt="00S_场景稿.md"),
    dict(name="开关关：不生成 00S", adapt="off", expect_file=False, expect_txt="跳过 00S"),
    dict(name="开关未问：不替用户拍板", adapt="ask", expect_file=False, expect_txt="改编开关＝待定"),
]


def _sec(tc):
    h, m, rest = tc.split(":")
    s, ms = rest.split(",")
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0


def _slug(name):
    return name.replace("/", "_").replace(" ", "_").replace("：", "-")


def run_scene_case(c, workdir):
    d = os.path.join(workdir, "sp_" + _slug(c["name"]))
    os.makedirs(os.path.join(d, "prompts"), exist_ok=True)
    with open(os.path.join(d, "prompts", "S01_测试_8s.txt"), "w", encoding="utf-8") as f:
        f.write(BASE)
    scene = os.path.join(d, "00S_场景稿.md")
    with open(scene, "w", encoding="utf-8") as f:
        f.write(c["scene"])
    cmd = [sys.executable, CHECKER, os.path.join(d, "prompts"), "--screenplay", scene]
    if c["full"]:
        cmd.append("--require-full")
    r = subprocess.run(cmd, capture_output=True, text=True)
    out = r.stdout + r.stderr
    if r.returncode != c["rc"]:
        return False, "退出码 %d，预期 %d" % (r.returncode, c["rc"]), out
    if c["expect"] and c["expect"] not in out:
        return False, "未报出预期信息：%s" % c["expect"], out
    return True, "", out


def run_init_case(c, workdir):
    d = os.path.join(workdir, "init_" + _slug(c["name"]))
    os.makedirs(d, exist_ok=True)
    r = subprocess.run([sys.executable, INIT, d, "--title", "回归", "--adapt", c["adapt"]],
                       capture_output=True, text=True)
    out = r.stdout + r.stderr
    if r.returncode != 0:
        return False, "脚手架退出码 %d" % r.returncode, out
    base02 = open(os.path.join(d, "02_视觉基准.md"), encoding="utf-8").read()
    stage02c = Path(d, "02C_导演工作台本.md").read_text(encoding="utf-8")
    voices = json.loads(Path(d, "_build", "voices.json").read_text(encoding="utf-8"))
    if "摄影风格与适用场景" not in base02 or "场景坐标及高度" not in stage02c:
        return False, "模板缺摄影风格或场景光位", base02[:300]
    if voices != {"profiles": {}, "speakers": {}}:
        return False, "新项目缺声线注册表", str(voices)
    exists = os.path.isfile(os.path.join(d, "00S_场景稿.md"))
    if exists != c["expect_file"]:
        return False, "00S 存在性不符（实际 %s）" % exists, out
    if c["expect_txt"] and c["expect_txt"] not in out:
        return False, "未报出预期信息：%s" % c["expect_txt"], out
    return True, "", out


def run_asset_case(workdir):
    root = os.path.join(workdir, "asset_missing")
    d = os.path.join(root, "prompts")
    os.makedirs(d, exist_ok=True)
    os.makedirs(os.path.join(root, "assets"), exist_ok=True)  # 有 assets/ 但里面没图
    with open(os.path.join(d, "S01_测试_8s.txt"), "w", encoding="utf-8") as f:
        f.write(BASE)
    r = subprocess.run([sys.executable, CHECKER, d], capture_output=True, text=True)
    out = r.stdout + r.stderr
    if r.returncode != 1:
        return False, "退出码 %d，预期 1" % r.returncode, out
    if "[FAIL] S01_测试_8s.txt" not in out:
        return False, "素材缺失时该文件仍被判 PASS（先 PASS 后 ERROR 的老毛病）", out
    return True, "", out


R03 = """# 03 导演分镜表 · 推表

## 分集（叙事片只写 EP01）

| 集 | 目标时长 | 包含段 | 开场钩子（前 3 秒） | 集尾悬念 | 钩子类型 |
|---|---|---|---|---|---|
| EP01 | | S01–S02 | | | |

## 场 1｜办公室｜内景·日

**场次功能 / 冲突点 / 状态变化**：父亲交出表，女儿拒收

### S01 · 推表（6 秒）

**起幅**：无
**视觉论点**：本段要让观众看见：父亲从"想交出去"变成"被拒绝"，证据是怀表停在桌面中间。

| # | 景别 | 机位 | 角色与场景资产编号 | 起始位置 | 动作 | 对白 | 预计时长 | 结束状态 | 相对前镜新增 | 转出 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 近景 | 越肩 | A01 · E01 | 门口 | 坐下 | 父亲：这块表，你留着。 | 4s | 表在桌上 | 空间 | 硬切 |
| 2 | 近景 | 侧 90° | A01 · P01 | 桌边 | 推表 | 女儿：我不要。 | 2s | 手停半空 | 动作 | 动作接 |

### S02 · 沉默（9 秒）

**段间衔接**：声音桥，钟声先入 0.3 秒。
**视觉论点**：本段要让观众看见：沉默从"尴尬"变成"默认"，证据是钟摆响过两声他仍没有起身。

| # | 景别 | 机位 | 角色与场景资产编号 | 起始位置 | 动作 | 对白 | 预计时长 | 结束状态 | 相对前镜新增 | 转出 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 中景 | 侧 45° | A01 · E01 | 桌边 | 坐着 | — | 9s | 钟摆响 | 时间 | 淡出 |
"""

EN01 = """summary: A father pushes a watch across the table.
style: Photoreal, 35mm, low saturation, soft window light.
env: 本段环境：办公室内景，木桌与窗，旧木地板。
sound: Room tone, clock tick, a chair creak.
music: N/A
A01: is the father, a clerk in a grey wool coat.
E01: is the office, a wooden desk under the window, worn floorboards.
P01: is the brass watch, worn case.
shots:
1: 越肩近景，父亲坐下推表；本镜场景取 {{E01}}（E01 板）：机位在窗侧；画面左侧是门框，右侧是空椅；脚下旧木地板；窗光在画左上。
2: 侧 90° 近景，手停半空；本镜场景取 {{E01}}（E01 板）：机位齐桌沿；画面左侧是袖口，右侧是怀表；脚下木纹清晰；窗光在画右后。
"""

EN02 = """summary: Silence settles after the refusal.
style: Photoreal, 35mm, low saturation, soft window light.
env: 本段环境：同一间办公室，桌上一只怀表，旧木地板。
sound: Clock tick, wind outside.
music: N/A
A01: is the father, a clerk in a grey wool coat.
E01: is the office, a wooden desk under the window, worn floorboards.
shots:
1: 中景，父亲坐着，呼吸与手指轻动；本镜场景取 {{E01}}（E01 板）：机位侧 45°；画面左侧是窗，右侧是门；脚下旧木地板；窗光斜压桌面。
"""


def mk_render_project(workdir, name="render"):
    d = os.path.join(workdir, name)
    os.makedirs(os.path.join(d, "assets"), exist_ok=True)
    os.makedirs(os.path.join(d, "_build", "en"), exist_ok=True)
    for fn, body in (
        ("03_导演分镜表.md", R03),
        ("01_资产清单.md", "# 01\n\n### A01 父亲（小职员）\n\n### E01 办公室\n\n### P01 怀表\n"),
        ("01C_资产生图提示词.md", "# 01C\n\n### A01 父亲\n- 落盘文件：`A01_父亲_四视图.png`\n\n"
                                  "### E01 办公室\n- 落盘文件：`E01_办公室.png`\n\n"
                                  "### P01 怀表\n- 落盘文件：`P01_怀表.png`\n"),
        ("02_视觉基准.md", "画幅：16:9 横屏｜片型：cinematic\n"),
        ("_build/en/S01.txt", EN01),
        ("_build/en/S02.txt", EN02),
    ):
        with open(os.path.join(d, fn), "w", encoding="utf-8") as f:
            f.write(body)
    for png in ("A01_父亲_四视图.png", "E01_办公室.png", "P01_怀表.png"):
        open(os.path.join(d, "assets", png), "w").close()
    return d


def run_duration_boundary_case(workdir):
    project = Path(mk_render_project(workdir, "duration_boundary"))
    board = project / "03_导演分镜表.md"
    source = board.read_text(encoding="utf-8")
    board.write_text(source.replace("推表（6 秒）", "推表（30 秒）").replace(
        "| 4s | 表在桌上", "| 28s | 表在桌上"), encoding="utf-8")
    render = [sys.executable, RENDER, str(project), "--prompts"]
    result = subprocess.run(render, capture_output=True, text=True)
    prompt_dir = project / "prompts"
    file30 = prompt_dir / "S01_推表_30s.txt"
    if result.returncode or not file30.is_file():
        return False, "30 秒没有作为单条提示词交付", result.stdout + result.stderr
    timeline = (project / "05_时间轴骨架.md").read_text(encoding="utf-8")
    if "| S01 | 30.0 秒 | +0.0 秒 | OK |" not in timeline:
        return False, "时间轴未把 30 秒标为上限内", timeline

    check = [sys.executable, CHECKER, str(prompt_dir), "--require-scene"]
    result = subprocess.run(check, capture_output=True, text=True)
    if result.returncode:
        return False, "默认校验拦截了 30 秒提示词", result.stdout + result.stderr
    lower_limit = subprocess.run(check + ["--max", "20"], capture_output=True, text=True)
    if lower_limit.returncode != 1 or "本段时长 30 秒超过上限 20 秒" not in lower_limit.stdout:
        return False, "显式指定更短上限没有生效", lower_limit.stdout + lower_limit.stderr

    # 切点仍小于 30 秒，校验器必须按末镜收束句拦住 31 秒。
    file31 = prompt_dir / "S01_推表_31s.txt"
    file31.write_text(file30.read_text(encoding="utf-8").replace(
        "镜头保持到本片 30.00 秒处结束", "镜头保持到本片 31.00 秒处结束"), encoding="utf-8")
    result = subprocess.run(check + ["--max", "40"], capture_output=True, text=True)
    if result.returncode != 1 or "本段时长 31 秒超过上限 30 秒" not in result.stdout:
        return False, "校验器没有按实际段尾拦截 31 秒", result.stdout + result.stderr
    file31.unlink()

    board.write_text(source.replace("推表（6 秒）", "推表（31 秒）").replace(
        "| 4s | 表在桌上", "| 29s | 表在桌上"), encoding="utf-8")
    result = subprocess.run(render, capture_output=True, text=True)
    if result.returncode != 1 or file31.exists() or "超过 30 秒上限" not in result.stderr:
        return False, "渲染器未拦住 31 秒的分镜", result.stdout + result.stderr
    result = subprocess.run([sys.executable, CROSS, str(project)], capture_output=True, text=True)
    if result.returncode != 1 or "S01 实际时长 31 秒超过上限 30 秒" not in result.stdout:
        return False, "跨层核对未拦住 31 秒的分镜", result.stdout + result.stderr
    return True, "", result.stdout


def run_render_case(workdir):
    d = mk_render_project(workdir)
    out = ""
    r = subprocess.run([sys.executable, RENDER, d, "--prompts"], capture_output=True, text=True)
    out += r.stdout + r.stderr
    if r.returncode != 0:
        return False, "渲染器退出码 %d" % r.returncode, out
    prom = [f for f in os.listdir(os.path.join(d, "prompts")) if f.startswith("S01")][0]
    if "本段要让观众看见：父亲从" not in open(os.path.join(d, "prompts", prom), encoding="utf-8").read():
        return False, "渲染器没有把 03 的视觉论点追加进提示词", out
    d04 = open(os.path.join(d, "04_分场剧本.md"), encoding="utf-8").read()
    d05 = open(os.path.join(d, "05_时间轴骨架.md"), encoding="utf-8").read()
    if "〔S01 · 推表〕（6.0 秒 / 2 镜）" not in d04:
        return False, "04 的段标/时长/镜数不对", d04[:400]
    if "总长 15.00 秒" not in d05:
        return False, "05 没有总长", d05[:400]
    if "承接方式与线索" not in d05 or "声音桥，钟声先入 0.3 秒。" not in d05:
        return False, "05 没有把 03 的段间声桥带进交接表", d05
    # 生成出来的提示词必须能过 --require-scene
    rc = subprocess.run([sys.executable, CHECKER, os.path.join(d, "prompts"),
                         "--require-scene"], capture_output=True, text=True)
    out += rc.stdout + rc.stderr
    if rc.returncode != 0:
        return False, "机器渲染出来的提示词过不了 check_prompts", rc.stdout
    # 跨层核对：一致时应 PASS
    cr = subprocess.run([sys.executable, CROSS, d], capture_output=True, text=True)
    out += cr.stdout + cr.stderr
    if cr.returncode != 0:
        return False, "刚渲染完跨层核对就该 PASS", cr.stdout
    prompt_path = os.path.join(d, "prompts", prom)
    with open(prompt_path, encoding="utf-8") as f:
        prompt_text = f.read()
    with open(prompt_path, "w", encoding="utf-8") as f:
        f.write(prompt_text.replace("<Subject 1> says, (S1)", "An off-screen voiceover says, (S1)"))
    bad_voice = subprocess.run([sys.executable, CROSS, d], capture_output=True, text=True)
    if bad_voice.returncode != 1 or "说话人不一致" not in bad_voice.stdout:
        return False, "提示词逐镜声源错误应被拦截", bad_voice.stdout
    with open(prompt_path, "w", encoding="utf-8") as f:
        f.write(prompt_text)

    screenplay = os.path.join(d, "00S_场景稿.md")
    with open(screenplay, "w", encoding="utf-8") as f:
        f.write("## 场 1｜办公室｜内景·日｜父亲、女儿\n父亲：这块表，你留着。\n女儿：我不要。\n")
    cr = subprocess.run([sys.executable, CROSS, d], capture_output=True, text=True)
    if cr.returncode != 0:
        return False, "正确拆镜和说话人应通过 00S 对账", cr.stdout
    with open(screenplay, "w", encoding="utf-8") as f:
        f.write("## 场 1｜办公室｜内景·日｜父亲、女儿\n女儿：这块表，你留着。\n女儿：我不要。\n")
    cr = subprocess.run([sys.executable, CROSS, d], capture_output=True, text=True)
    if cr.returncode != 1 or "说话人不一致" not in cr.stdout:
        return False, "台词相同而说话人错配应被拦截", cr.stdout
    os.remove(screenplay)

    # 改 03 不重渲染：必须抓到
    with open(os.path.join(d, "03_导演分镜表.md"), encoding="utf-8") as f:
        t = f.read()
    t = t.replace("| 4s | 表在桌上 |", "| 6s | 表在桌上 |")
    with open(os.path.join(d, "03_导演分镜表.md"), "w", encoding="utf-8") as f:
        f.write(t)
    cr2 = subprocess.run([sys.executable, CROSS, d], capture_output=True, text=True)
    out += cr2.stdout
    if cr2.returncode != 1 or "该重渲染" not in cr2.stdout:
        return False, "改了 03 没重渲染，跨层核对却没报警", cr2.stdout
    # 空骨架/占位标题：两个新脚本都得拦，不能一本正经渲染出垃圾
    tpl = os.path.join(workdir, "tpl")
    os.makedirs(tpl, exist_ok=True)
    with open(os.path.join(tpl, "03_导演分镜表.md"), "w", encoding="utf-8") as f:
        f.write("## 场 1｜<地点>｜<内景·日>\n\n### S01 · <一句话概括>（__ 秒）\n")
    rr = subprocess.run([sys.executable, RENDER, tpl], capture_output=True, text=True)
    out += rr.stdout
    if rr.returncode != 2 or "模板" not in rr.stdout:
        return False, "03 还是模板，渲染器却没拦", rr.stdout
    cc = subprocess.run([sys.executable, CROSS, tpl], capture_output=True, text=True)
    out += cc.stdout
    if cc.returncode != 2 or "模板" not in cc.stdout:
        return False, "03 还是模板，跨层核对却没拦", cc.stdout
    # 段号规范化：S4B / 小写后缀 → S04b，且标题时长要与镜和对上
    seg = os.path.join(workdir, "segcase")
    os.makedirs(seg, exist_ok=True)
    with open(os.path.join(seg, "03_导演分镜表.md"), "w", encoding="utf-8") as f:
        f.write("## 场 1｜屋｜内景·夜\n\n### S4B · 插入（5 秒）\n\n"
                "| # | 景别 | 机位 | 动作 | 说话人 | 对白 | 预计时长 | 转出 |\n"
                "|---|---|---|---|---|---|---|---|\n"
                "| 1 | 中景 | 越肩 | 坐 | 父亲 | 停了。 | 4 | 硬切 |\n")
    with open(os.path.join(seg, "02_视觉基准.md"), "w", encoding="utf-8") as f:
        f.write("| 画幅 | 16:9 横屏 |\n")
    rs = subprocess.run([sys.executable, RENDER, seg], capture_output=True, text=True)
    out += rs.stdout
    if rs.returncode != 0:
        return False, "S4B 这种写法应当被规范成 S04b 后正常渲染", rs.stdout
    d05s = open(os.path.join(seg, "05_时间轴骨架.md"), encoding="utf-8").read()
    if "S04b" not in d05s or "S4B" in d05s:
        return False, "段号没规范化成 S04b", d05s[:300]
    cs = subprocess.run([sys.executable, CROSS, seg], capture_output=True, text=True)
    out += cs.stdout
    if cs.returncode != 1 or "标题写" not in cs.stdout:
        return False, "段标题写 5 秒、镜和 4 秒，跨层核对没抓", cs.stdout

    # --prompts 缺一段正文：必须 rc=1 并明说 prompts 不完整
    half = mk_render_project(workdir, "half")
    os.remove(os.path.join(half, "_build", "en", "S02.txt"))
    rh = subprocess.run([sys.executable, RENDER, half, "--prompts"], capture_output=True, text=True)
    out += rh.stdout
    if rh.returncode != 1 or "不完整" not in rh.stdout:
        return False, "缺段正文时 --prompts 仍返回 0（会交付残缺口径）", rh.stdout
    return True, "", out


SPK03 = """# 03 导演分镜表

## 场 1｜办公室｜内景·日

### S01 · 交表（8 秒）

| # | 景别 | 机位 | 角色与场景资产编号 | 起始位置 | 动作 | 说话人 | 对白 | 预计时长 | 结束状态 | 相对前镜新增 | 转出 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 近景 | 越肩 | A01 · E01 | 门口 | 坐下 | 父亲 | 这块表，你留着。 | 4s | 表在桌上 | 空间 | 硬切 |
| 2 | 中景 | 侧 45° | A01 · E01 | 桌边 | 看向窗外 | 旁白·N1 | 那天的风很硬。 | 4s | 人未动 | 景别 | 硬切 |
"""

SPK_EN = """summary: The father pushes a watch across the table.
style: Photoreal, natural light.
env: 本段环境：旧木桌，窗在西侧；背景取 E01。
sound: A clock ticks in the corridor.
music: N/A
A01: is the father, grey wool coat, brass watch chain.
E01: is the office at noon, wood table, sash window west.
shots:
1: {{A01}} sits down. 本镜场景取 {{E01}}（E01 板）：机位在门口朝西；画面左侧是书架，右侧是窗；脚下木地板。 He says in a flat middle-aged male voice,
2: A still frame of {{A01}} looking out of the window. 本镜场景取 {{E01}}（E01 板）：机位在桌侧；画面左侧是窗，右侧是门；脚下木地板。 Narration in this segment is the boy narrator's: Joseph, sixteen, a clear adolescent male voice, unhurried. The boy narrator's voiceover says: (S2)
"""


def run_versioned_delivery_case(workdir):
    project = Path(mk_render_project(workdir, "delivery"))
    board_path = project / "03_导演分镜表.md"
    board_text = (board_path.read_text()
                  .replace("父亲：这块表，你留着。", "旁白·N1：这块表，你留着。")
                  .replace("女儿：我不要。", "旁白·N2：我不要。"))
    for title, task in (("推表", "父亲把表推到桌上。"), ("沉默", "人物继续等着，没有收回怀表。")):
        board_text = re.sub(rf"(### S\d+ · {title}[^\n]*\n)",
                            rf"\1\n**戏剧节拍**：B01\n**本段任务**：{task}\n", board_text)
    board_path.write_text(board_text, encoding="utf-8")
    (project / "_build" / "cn").mkdir()
    for sid in ("S01", "S02"):
        (project / "_build" / "cn" / f"{sid}.txt").write_text(
            (project / "_build" / "en" / f"{sid}.txt").read_text(), encoding="utf-8"
        )
    voice_profiles = {
        "V01": {"name": {"en": "Father", "cn": "父亲"}, "sex": "male",
                "age": {"en": "fifty years old", "cn": "五十岁"},
                "timbre": {"en": "low and steady", "cn": "中低而平稳"}, "rate": 4.4},
        "V02": {"name": {"en": "Daughter", "cn": "女儿"}, "sex": "female",
                "age": {"en": "seventeen years old", "cn": "十七岁"},
                "timbre": {"en": "clear and quiet", "cn": "清亮轻缓"}, "rate": 4.1},
    }
    voices = project / "_build" / "voices.json"
    voices.write_text(json.dumps({"profiles": voice_profiles,
                                  "speakers": {"旁白·N1": "V01", "旁白·N2": "V02"}}), encoding="utf-8")
    manifest = os.path.join(HERE, "reference_manifest.py")

    def run(script, *args):
        result = subprocess.run([sys.executable, script, *map(str, args)], capture_output=True, text=True)
        return result.returncode, result.stdout + result.stderr

    for script, args in (
        (RENDER, (project, "--prompts")),
        (CHECKER, (project / "prompts", "--pair", project / "prompts_cn", "--require-scene")),
        (ANIMATIC, (project, "--preview")),
        (CROSS, (project,)),
        (manifest, (project, "--write")),
        (manifest, (project,)),
    ):
        code, out = run(script, *args)
        if code:
            return False, "交付基线未通过：" + os.path.basename(script), out

    english = next((project / "prompts").glob("S01*.txt"))
    first = english.read_text()
    if "(S1) <d>[Chinese] 这块表" not in first or "(S2) <d>[Chinese] 我不要" not in first:
        return False, "两个人的旁白合并成了同一声线", first
    if (project / "05_时间轴骨架.md").read_text().count("B01") != 2:
        return False, "跨段共用的戏剧节拍没有传到时间轴", ""
    if "What this segment must show: 父亲把表推到桌上" not in first:
        return False, "渲染器没有采用新的本段任务字段", first
    preview = (project / "animatic.html").read_text()
    if "id=\"timeline\"" not in preview or "这块表" not in preview or "E01_" not in preview:
        return False, "可播放粗剪缺少静帧或字幕", ""

    other = project / "prompts_cn" / english.name
    valid = other.read_text()
    other.write_text(valid.replace("4.1 字/秒", "9 字/秒"), encoding="utf-8")
    code, out = run(CHECKER, project / "prompts", "--pair", project / "prompts_cn")
    if code != 1 or "双轨逐句声线不一致" not in out:
        return False, "双轨声线参数改了却未被发现", out
    other.write_text(valid, encoding="utf-8")

    (project / "assets" / "E01_办公室.png").write_bytes(b"new version under the same name")
    code, out = run(manifest, project)
    if code != 1 or "同名素材已换版" not in out:
        return False, "同名参考图换版未被发现", out

    timing = project / "06_animatic.md"
    timing.write_text(timing.read_text().replace("0.000–4.000s", "0.000–3.000s")
                      .replace("4.000–6.000s", "3.000–6.000s"), encoding="utf-8")
    code, out = run(CROSS, project)
    if code != 1 or "06 S01-1 的起止" not in out:
        return False, "镜数和总长不变时错位切点未被发现", out
    return True, "", out


def run_claim_case(workdir):
    d = mk_render_project(workdir, "claimless")
    subprocess.run([sys.executable, RENDER, d, "--prompts"], capture_output=True, text=True)
    with open(os.path.join(d, "03_导演分镜表.md"), encoding="utf-8") as f:
        t = f.read()
    t = "\n".join(x for x in t.split("\n") if not x.strip().startswith("**视觉论点**"))
    with open(os.path.join(d, "03_导演分镜表.md"), "w", encoding="utf-8") as f:
        f.write(t)
    r = subprocess.run([sys.executable, CROSS, d], capture_output=True, text=True)
    out = r.stdout + r.stderr
    if r.returncode != 0:
        return False, "缺论点只应告警，不该失败", out
    if "没有「视觉论点」" not in out:
        return False, "缺视觉论点没有被报出来", out
    return True, "", out


def run_speaker_case(workdir):
    """说话人列：旁白也要进 <d>、04 与 srt 都要有归属、对白列不许再写「名字：」。"""
    d = os.path.join(workdir, "speaker")
    os.makedirs(os.path.join(d, "_build", "en"), exist_ok=True)
    for fn, body in (
        ("03_导演分镜表.md", SPK03),
        ("01_资产清单.md", "# 01\n\n### A01 父亲\n\n### E01 办公室\n"),
        ("01C_资产生图提示词.md", "# 01C\n\n### A01 父亲\n- 落盘文件：`A01_父亲_四视图.png`\n\n"
                                  "### E01 办公室\n- 落盘文件：`E01_办公室.png`\n"),
        ("02_视觉基准.md", "| 画幅 | 16:9 横屏（叙事片 cinematic） |\n"),
        ("_build/en/S01.txt", SPK_EN),
    ):
        with open(os.path.join(d, fn), "w", encoding="utf-8") as f:
            f.write(body)
    out = ""
    r = subprocess.run([sys.executable, RENDER, d, "--prompts"], capture_output=True, text=True)
    out += r.stdout + r.stderr
    if r.returncode != 0:
        return False, "渲染器退出码 %d" % r.returncode, out

    d04 = open(os.path.join(d, "04_分场剧本.md"), encoding="utf-8").read()
    if "父亲：这块表，你留着。" not in d04:
        return False, "04 里台词没带说话人", d04
    if "（旁白·N1）那天的风很硬。" not in d04:
        return False, "04 里旁白没按（旁白·N）写法", d04

    pf = [f for f in os.listdir(os.path.join(d, "prompts")) if f.startswith("S01")][0]
    pt = open(os.path.join(d, "prompts", pf), encoding="utf-8").read()
    if "<d>[Chinese] 那天的风很硬。</d>" not in pt:
        return False, "旁白没被渲染成 <d>（官方要求旁白也进 <d>）", pt
    if "父亲：" in pt or "旁白·N1" in pt:
        return False, "说话人漏进了提示词正文", pt

    a = subprocess.run([sys.executable, ANIMATIC, d], capture_output=True, text=True)
    out += a.stdout + a.stderr
    if a.returncode != 0:
        return False, "粗剪退出码 %d" % a.returncode, a.stdout
    srt = open(os.path.join(d, "animatic.srt"), encoding="utf-8").read()
    for want in ("父亲：这块表，你留着。", "旁白：那天的风很硬。"):
        if want not in srt:
            return False, "srt 缺声源归属：%s" % want, srt

    # 旧表（无说话人列）靠「名字：」兼容：也要剥出来，不能念名字
    old = os.path.join(workdir, "speaker_old")
    os.makedirs(old, exist_ok=True)
    with open(os.path.join(old, "02_视觉基准.md"), "w", encoding="utf-8") as f:
        f.write("| 画幅 | 16:9 横屏（叙事片 cinematic） |\n")
    with open(os.path.join(old, "03_导演分镜表.md"), "w", encoding="utf-8") as f:
        f.write(SPK03.replace("| 动作 | 说话人 | 对白 |", "| 动作 | 对白 |")
                    .replace("| 坐下 | 父亲 | 这块表，你留着。 |", "| 坐下 | 父亲：这块表，你留着。 |")
                    .replace("| 看向窗外 | 旁白·N1 | 那天的风很硬。 |", "| 看向窗外 | 那天的风很硬。 |"))
    ro = subprocess.run([sys.executable, RENDER, old], capture_output=True, text=True)
    out += ro.stdout
    if ro.returncode != 0:
        return False, "旧表（11 列）渲染失败", ro.stdout
    o04 = open(os.path.join(old, "04_分场剧本.md"), encoding="utf-8").read()
    if "父亲：这块表，你留着。" not in o04:
        return False, "旧表里的「名字：台词」没被剥成说话人", o04

    # 说话人写进对白列（列已存在）：必须报错，否则会被念出来
    with open(os.path.join(d, "03_导演分镜表.md"), encoding="utf-8") as f:
        t = f.read()
    t = t.replace("| 坐下 | 父亲 | 这块表，你留着。 |", "| 坐下 | 父亲 | 父亲：这块表，你留着。 |")
    with open(os.path.join(d, "03_导演分镜表.md"), "w", encoding="utf-8") as f:
        f.write(t)
    c = subprocess.run([sys.executable, CROSS, d], capture_output=True, text=True)
    out += c.stdout
    if c.returncode != 1 or "说话人要写在" not in c.stdout:
        return False, "说话人写进对白列，跨层核对没拦", c.stdout
    return True, "", out


def run_profile_case(workdir):
    """片型必须拍板：模板未改 / 两者都写 / 缺 02 → 拒绝渲染；写明一个 → 按它出 05。"""
    d = mk_render_project(workdir, "profile")
    base = os.path.join(d, "02_视觉基准.md")
    tpl = ("# 02 视觉基准\n\n| 维度 | 设定 |\n|---|---|\n"
           "| 画幅 | **待用户拍板**：16:9 横屏（叙事片 cinematic）／9:16 竖屏（短剧 short），二者只留一个 |\n")
    out = ""

    with open(base, "w", encoding="utf-8") as f:
        f.write(tpl)
    r = subprocess.run([sys.executable, RENDER, d], capture_output=True, text=True)
    out += r.stdout + r.stderr
    if r.returncode != 2 or "片型未拍板" not in r.stdout:
        return False, "02 还是模板（两者都写），渲染器没拒绝", r.stdout

    os.remove(base)
    r = subprocess.run([sys.executable, RENDER, d], capture_output=True, text=True)
    out += r.stdout
    if r.returncode != 2 or "缺少 02_视觉基准.md" not in r.stdout:
        return False, "缺 02 时没拒绝", r.stdout

    for body, cap, word in (("| 画幅 | 9:16 竖屏（短剧 short） |\n", "30 秒", "短剧"),
                            ("| 画幅 | 16:9 横屏（叙事片 cinematic） |\n", "30 秒", "叙事片")):
        with open(base, "w", encoding="utf-8") as f:
            f.write("# 02\n\n" + body)
        r = subprocess.run([sys.executable, RENDER, d], capture_output=True, text=True)
        out += r.stdout
        if r.returncode != 0:
            return False, "写明片型后仍渲染失败：%s" % body.strip(), r.stdout
        d05 = open(os.path.join(d, "05_时间轴骨架.md"), encoding="utf-8").read()
        if ("上限：%s/段" % cap) not in d05.replace("上限 %s/段" % cap, "上限：%s/段" % cap):
            if cap not in d05 or word not in d05:
                return False, "05 的片型上限没跟着 02 走（期望 %s / %s）" % (cap, word), d05[:300]
    return True, "", out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args()

    work = tempfile.mkdtemp(prefix="h3selftest-")
    fails = []
    ran = []

    def say(label, ok, why="", out=""):
        ran.append(label)
        print("%-34s %s%s" % (label, "PASS" if ok else "FAIL", "" if ok else "  ← " + why))
        if not ok:
            fails.append(label)
        if a.verbose and out:
            print("    " + out.replace("\n", "\n    "))

    try:
        # 基线：干净样例必须全过
        base_dir = os.path.join(work, "_baseline")
        os.makedirs(base_dir, exist_ok=True)
        with open(os.path.join(base_dir, "S01_测试_8s.txt"), "w", encoding="utf-8") as f:
            f.write(BASE)
        # 基线也要有 assets/，否则「素材未对账」这条告警会让基线不再是零警
        adir = os.path.join(work, "assets")
        os.makedirs(adir, exist_ok=True)
        for png in ("A02_菲利普_四视图.png", "E01_家中客饭厅.png"):
            open(os.path.join(adir, png), "w").close()
        r = subprocess.run([sys.executable, CHECKER, base_dir, "--require-scene",
                            "--strict", "--assets", adir], capture_output=True, text=True)
        ok = "合计 error=0 warn=0" in r.stdout  # 只看合计行，别被每个文件的 error=0 warn=0 蒙住
        ran.append("基线")
        print("%-34s %s" % ("基线（干净样例应零错零警）", "PASS" if ok else "FAIL"))
        if not ok:
            fails.append("基线")
            print(r.stdout)

        for c in CASES:
            ok, why, out = run_case(c, work)
            say(c["name"], ok, why, out)

        for c in SCENE_CASES:
            ok, why, out = run_scene_case(c, work)
            say(c["name"], ok, why, out)

        for c in NARR_CASES:
            ok, why, out = run_narr_case(c, work)
            say(c["name"], ok, why, out)

        for c in INIT_CASES:
            ok, why, out = run_init_case(c, work)
            say(c["name"], ok, why, out)

        say("素材缺失要判该文件 FAIL", *run_asset_case(work))

        say("单源渲染 + 提示词 + 跨层核对", *run_render_case(work))
        say("单片段 30 秒通过、31 秒拦截", *run_duration_boundary_case(work))

        say("03 缺视觉论点要告警", *run_claim_case(work))
        say("双旁白、参考图版本、逐镜粗剪交付", *run_versioned_delivery_case(work))

        ok, why, out = run_speaker_case(work)
        say("说话人列：旁白进 <d> / 04 与 srt 有归属", ok, why, out)

        ok, why, out = run_profile_case(work)
        say("片型未拍板要拒绝，拍板后按它出 05", ok, why, out)

        for c in TOOL_CASES:
            ok, why, out = run_tool_case(c, work)
            say(c["name"], ok, why, out)

        for c in LENS_CASES:
            ok, why, out = run_lens_case(c, work)
            say(c["name"], ok, why, out)

        for c in PROSE_CASES:
            ok, why, out = run_prose_case(c, work)
            say(c["name"], ok, why, out)
    finally:
        shutil.rmtree(work, ignore_errors=True)

    print()
    if fails:
        print("失败 %d 例：%s" % (len(fails), "、".join(fails)))
        return 1
    print("全部 %d 例符合预期" % len(ran))
    return 0


if __name__ == "__main__":
    sys.exit(main())
