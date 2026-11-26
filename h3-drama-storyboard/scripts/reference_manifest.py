#!/usr/bin/env python3
"""冻结或核验 H3 每段参考图的挂载顺序、用途和实际文件版本。"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

from check_prompts import split_sections
from render_from_board import norm_sid

MANIFEST = "references_manifest.json"
PROMPT = re.compile(r"^(S\d+[a-z]?)_.+_\d+s\.txt$", re.I)
PICTURE = re.compile(r"<Picture\s+(\d+)>")
ASSET = re.compile(r"(?<![A-Za-z0-9_])([AEP]\d{2,})_[^<>\r\n]+?\.png", re.I)
SUBJECT = re.compile(r"<Subject\s+\d+>")
ROLE = {"A": "character", "E": "scene", "P": "prop"}


def image_bindings(text):
    sections, _ = split_sections(text)
    retention = {}
    for line in sections.get("retention_analysis", "").splitlines():
        subject = SUBJECT.match(line.strip())
        if subject and ":" in line:
            retention[subject.group(0)] = line.split(":", 1)[1].strip()

    anchors = {int(i) for i in PICTURE.findall(sections.get("detailed_description", ""))}
    entries = []
    for line in sections.get("subject_definitions", "").splitlines():
        pictures = PICTURE.findall(line)
        if not pictures:
            continue
        assets = list(ASSET.finditer(line))
        if len(pictures) != 1 or len(assets) != 1:
            raise ValueError("每个 Picture 定义须明确绑定一张 A/E/P PNG：" + line.strip()[:120])
        asset = assets[0]
        name = asset.group(0)
        number = int(pictures[0])
        subject = SUBJECT.search(line)
        label = subject.group(0) if subject else None
        if Path(name).name != name or "\\" in name:
            raise ValueError(f"参考图须用 assets/ 中的文件名：{name}")
        entries.append({
            "input": number,
            "picture": f"<Picture {number}>",
            "subject": label,
            "asset": asset.group(1).upper(),
            "file": f"assets/{name}",
            "role": ROLE[asset.group(1)[0].upper()],
            "frame_anchor": number in anchors,
            "retention": retention.get(label, ""),
        })

    indices = [entry["input"] for entry in entries]
    if not indices or indices != list(range(1, len(indices) + 1)):
        raise ValueError(f"定义区须按挂载顺序逐一列出 <Picture 1> … <Picture N>，实际编号：{indices}")
    if not anchors.issubset(indices):
        raise ValueError("镜头引用未定义的帧锚点")
    return entries


def snapshot(project):
    cache, segments = {}, {}
    for path in sorted((project / "prompts").glob("*.txt")):
        match = PROMPT.fullmatch(path.name)
        if not match:
            continue
        segment = norm_sid(match.group(1))
        if segment in segments:
            raise ValueError(f"{segment} 有多个提示词，先确定交付文件")
        raw = path.read_bytes()
        try:
            entries = image_bindings(raw.decode("utf-8-sig"))
            chinese = project / "prompts_cn" / path.name
            if chinese.is_file():
                cn_entries = image_bindings(chinese.read_text(encoding="utf-8-sig"))
                fields = ("picture", "subject", "file", "frame_anchor")
                if [[e[key] for key in fields] for e in entries] != [[e[key] for key in fields] for e in cn_entries]:
                    raise ValueError("双轨参考图挂载顺序、Subject 或帧锚点不一致")
            for entry in entries:
                file = entry["file"]
                if file not in cache:
                    cache[file] = hashlib.sha256((project / file).read_bytes()).hexdigest()
                entry["sha256"] = cache[file]
        except (OSError, ValueError) as exc:
            raise ValueError(f"{path.name}：{exc}") from exc
        segments[segment] = {
            "prompt": f"prompts/{path.name}",
            "prompt_sha256": hashlib.sha256(raw).hexdigest(),
            "images": entries,
        }
    if not segments:
        raise ValueError("prompts/ 中没有可冻结的分段提示词")
    return {"version": 1, "segments": segments}


def differences(old, new):
    before, after = old["segments"], new["segments"]
    for key in sorted(before.keys() | after.keys()):
        left, right = before.get(key), after.get(key)
        if left is None or right is None:
            yield f"{key} {'新增' if left is None else '移除'}提示词"
            continue
        if left["prompt_sha256"] != right["prompt_sha256"] or left["prompt"] != right["prompt"]:
            yield f"{key} 提示词已变更"
        for original, current in zip(left["images"], right["images"]):
            if original["file"] == current["file"] and original["sha256"] != current["sha256"]:
                yield f"{key} {current['picture']} 同名素材已换版：{current['file']}"
        if left["images"] != right["images"]:
            yield f"{key} 参考图挂载、用途或版本需复核"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("project", type=Path)
    ap.add_argument("--write", action="store_true", help="将当前已验收的素材与提示词冻结为交付版本")
    args = ap.parse_args()
    target = args.project / MANIFEST
    try:
        if not args.write and not target.is_file():
            raise ValueError(f"缺 {MANIFEST}，素材确认后用 --write 冻结")
        current = snapshot(args.project)
        if args.write:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent,
                                             delete=False, prefix=".references-") as fh:
                json.dump(current, fh, ensure_ascii=False, indent=2)
                fh.write("\n")
            try:
                os.replace(fh.name, target)
            finally:
                Path(fh.name).unlink(missing_ok=True)
            print(f"已冻结 {len(current['segments'])} 段参考图：{target}")
            return 0
        previous = json.loads(target.read_text(encoding="utf-8"))
        if previous.get("version") != current["version"]:
            raise ValueError(f"不支持的 {MANIFEST} 版本")
        changes = list(differences(previous, current))
        if changes:
            print("\n".join("ERROR " + detail for detail in changes))
            return 1
        print(f"{len(current['segments'])} 段参考图顺序与文件版本一致")
        return 0
    except (OSError, ValueError, KeyError, AttributeError, TypeError) as exc:
        print(f"参考图清单校验失败：{exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

