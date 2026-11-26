"""项目级发声身份与双语声线。旧项目的 en/cn 后处理表可继续独立使用。"""
import json
import math
from pathlib import Path
import re

NARRATION = re.compile(r"^(?:转)?(?:旁白|画外音|内心独白)")
SEX = {"male": ("male", "男"), "female": ("female", "女"), "neutral": ("gender-neutral", "中性")}
SPEECH = re.compile(r"<d>\s*\[([^\]]+)\]\s*(.*?)</d>", re.S)


def description(profile, lang):
    name = profile["name"][lang]
    sex_en, sex_cn = SEX[profile["sex"]]
    sex = sex_cn if lang == "cn" else sex_en
    age = profile["age"][lang]
    timbre = profile["timbre"][lang]
    rate = profile["rate"]
    if lang == "cn":
        return f"以{name}的{sex}声，{age}，{timbre}，{rate:g} 字/秒"
    return f"in the {sex} voice of {name}, {age}, {timbre}, {rate:g} characters per second"


class VoiceBook:
    def __init__(self, profiles, speakers):
        self.profiles = profiles
        self.speakers = speakers
        self.signatures = {}
        for lang in ("en", "cn"):
            signatures = {description(profile, lang): key for key, profile in profiles.items()}
            if len(signatures) != len(profiles):
                raise ValueError(f"声线有无法区分的 {lang} 描述，请区分人物身份或声线")
            self.signatures[lang] = signatures

    def identify(self, prefix, lang):
        matches = [key for signature, key in self.signatures[lang].items() if signature in prefix]
        return matches[0] if len(matches) == 1 else None


def load(project):
    path = Path(project) / "_build" / "voices.json"
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("_build/voices.json 的根必须是对象")
    if "profiles" not in data and "speakers" not in data:
        return None
    profiles, speakers = data.get("profiles"), data.get("speakers")
    if not isinstance(profiles, dict) or not isinstance(speakers, dict):
        raise ValueError("_build/voices.json 必须包含 profiles 与 speakers 对象")
    for key, profile in profiles.items():
        if not re.fullmatch(r"V\d{2,}", key) or not isinstance(profile, dict):
            raise ValueError(f"声线条目须用 V01 形式的编号：{key}")
        for field in ("name", "age", "timbre"):
            value = profile.get(field)
            if not isinstance(value, dict) or any(
                not isinstance(value.get(lang), str) or not value[lang].strip() or "\n" in value[lang]
                for lang in ("en", "cn")
            ):
                raise ValueError(f"{key}.{field} 须分别填写 en 与 cn")
        if not isinstance(profile.get("sex"), str) or profile["sex"] not in SEX:
            raise ValueError(f"{key}.sex 须为 male、female 或 neutral")
        rate = profile.get("rate")
        if type(rate) not in (int, float) or not math.isfinite(rate) or rate <= 0:
            raise ValueError(f"{key}.rate 须为正数")
        if not isinstance(profile.get("language", "Chinese"), str) or not re.fullmatch(
            r"[a-zA-Z][a-zA-Z -]*", profile.get("language", "Chinese")
        ):
            raise ValueError(f"{key}.language 须为 H3 使用的英文发声语言标签")
        if "preview_voice" in profile and not isinstance(profile["preview_voice"], str):
            raise ValueError(f"{key}.preview_voice 须为本机朗读声线名称")
    for speaker, key in speakers.items():
        if not speaker.strip() or not isinstance(key, str) or key not in profiles:
            raise ValueError(f"{speaker} 指向不存在的声线：{key}")
    return VoiceBook(profiles, speakers)


def speech_lines(text):
    """依播放顺序读取（台词同行前缀、语言、正文）。"""
    previous = 0
    for match in SPEECH.finditer(text):
        start = max(previous, text.rfind("\n", 0, match.start()) + 1)
        yield text[start:match.start()], match.group(1), match.group(2)
        previous = match.end()

