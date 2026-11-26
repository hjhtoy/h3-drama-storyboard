"""带静帧、字幕和可选临时声轨的本地粗剪。"""
from contextlib import nullcontext
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from urllib.parse import quote
import wave

from production_voices import load as load_voices

SAMPLE_RATE = 22050


def local_url(file, directory):
    return quote(os.path.relpath(file, directory).replace(os.sep, "/"), safe="/")


def synthesize(command, voice, text, tmp):
    script, result = tmp / "line.txt", tmp / "line.wav"
    script.write_text(text, encoding="utf-8")
    result.unlink(missing_ok=True)
    args = [command, "-v", voice, "-o", str(result), "--file-format=WAVE",
            "--data-format=LEI16@22050", "-f", str(script)]
    try:
        run = subprocess.run(args, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired as exc:
        raise ValueError(f"临时声线 {voice} 朗读超时") from exc
    if run.returncode != 0 or not result.is_file():
        raise ValueError(f"临时声线 {voice} 朗读失败：{run.stderr.strip() or '无音频输出'}")
    with wave.open(str(result), "rb") as audio:
        if (audio.getnchannels(), audio.getsampwidth(), audio.getframerate()) != (1, 2, SAMPLE_RATE):
            raise ValueError(f"临时声线 {voice} 输出了不支持的 WAV 格式")
        return audio.readframes(audio.getnframes())


def still_for(assets, plate, directory):
    candidate = assets / Path(plate or "").name
    if candidate.is_file():
        return local_url(candidate, directory)
    if re.fullmatch(r"E\d+", plate or ""):
        candidates = sorted(assets.glob(plate + "_*.png"))
        if len(candidates) == 1:
            return local_url(candidates[0], directory)
    return ""


def write_preview(project, directory, clips, scratch=False, audio_path=None, vertical=False):
    directory, assets = Path(directory).resolve(), Path(project).resolve() / "assets"
    if not clips:
        raise ValueError("没有可播放的镜头")
    source = Path(audio_path).resolve() if audio_path else None
    if source and not source.is_file():
        raise ValueError(f"找不到提供的音轨：{source}")
    book = load_voices(project) if scratch else None
    command = shutil.which("say") if scratch else None
    if scratch and not command:
        raise ValueError("自动临时配音需要 macOS say。可用 --preview-audio 提供配音或混音")
    available = {}
    if command:
        voices = subprocess.run([command, "-v", "?"], capture_output=True, text=True, check=False).stdout
        for line in voices.splitlines():
            match = re.match(r"(.+?)\s{2,}([a-z]{2}_[A-Z]{2})\s+#", line)
            if match:
                available.setdefault(match[2], match[1].strip())
        if not available:
            raise ValueError("无法读取本机可用的 say 声线")

    timeline, notes, frames = [], [], 0
    missing_stills, default_voices = [], set()
    with tempfile.TemporaryDirectory(prefix="h3-scratch-") as work:
        tmp = Path(work)
        mix = tmp / "animatic_preview.wav"
        with (wave.open(str(mix), "wb") if scratch else nullcontext()) as audio:
            if audio:
                audio.setparams((1, 2, SAMPLE_RATE, 0, "NONE", "not compressed"))
            for shot_id, duration, plate, action, utterances in clips:
                start = frames
                planned = round(duration * SAMPLE_RATE)
                subtitles = []
                if audio and utterances:
                    position = round(0.15 * SAMPLE_RATE)
                    audio.writeframesraw(bytes(position * 2))
                    for speaker, words in utterances:
                        profile = book.profiles.get(book.speakers.get(speaker), {}) if book else {}
                        name = profile.get("preview_voice")
                        if not name:
                            locale = "zh_CN" if profile.get("language", "Chinese") == "Chinese" else "en_US"
                            name = available.get(locale)
                            if not name:
                                raise ValueError(f"找不到 {locale} 临时声线，请为 {speaker or shot_id} 填 preview_voice")
                            default_voices.add(locale)
                        data = synthesize(command, name, words, tmp)
                        length = len(data) // 2
                        audio.writeframesraw(data)
                        subtitles.append(((frames + position) / SAMPLE_RATE,
                                          (frames + position + length) / SAMPLE_RATE,
                                          f"{speaker or '台词'}：{words}"))
                        position += length
                    span = max(planned, position)
                    if span > planned:
                        notes.append(f"{shot_id} 临时朗读多用 {(span - planned) / SAMPLE_RATE:.2f}s，预览保留全句")
                    audio.writeframesraw(bytes((span - position) * 2))
                else:
                    span = planned
                    if audio:
                        audio.writeframesraw(bytes(span * 2))
                    weight = sum(max(1, len(words)) for _, words in utterances) or 1
                    offset = 0
                    for speaker, words in utterances:
                        begin = frames + round(span * offset / weight)
                        offset += max(1, len(words))
                        end = frames + round(span * offset / weight)
                        subtitles.append((begin / SAMPLE_RATE, end / SAMPLE_RATE, f"{speaker or '台词'}：{words}"))
                frames += span
                image = still_for(assets, plate, directory)
                if not image:
                    missing_stills.append(shot_id)
                timeline.append({
                    "id": shot_id, "start": start / SAMPLE_RATE, "end": frames / SAMPLE_RATE,
                    "image": image, "plate": plate, "action": action, "subtitles": subtitles,
                })
        if scratch:
            source = directory / mix.name
            shutil.copyfile(mix, source)
    if default_voices:
        notes.append("部分发声使用本机语言默认声线，仅用于校节奏")
    if missing_stills:
        notes.append("缺取景静帧，已用镜头信息占位：" + "、".join(missing_stills))
    audio_url = local_url(source, directory) if source else ""
    data = json.dumps({"shots": timeline, "audio": audio_url, "notes": notes},
                      ensure_ascii=False).replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    output = directory / "animatic.html"
    output.write_text(HTML.replace("__ASPECT__", "9 / 16" if vertical else "16 / 9")
                      .replace("__FRAME_MAX__", "39.375vh" if vertical else "124.44vh")
                      .replace("__TIMELINE__", data), encoding="utf-8")
    return output, notes


HTML = """<!doctype html>
<html lang="zh-CN">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>可播放粗剪</title>
<style>
:root{color-scheme:dark;font:16px system-ui;background:#171719;color:#f5f1ea}
main{max-width:1024px;margin:2vh auto;padding:0 1rem}
.frame{aspect-ratio:__ASPECT__;max-width:__FRAME_MAX__;background:#242326;position:relative;margin:auto;display:grid;place-items:center}
.frame img{position:absolute;width:100%;height:100%;object-fit:contain}
#placeholder{padding:1rem;text-align:center;color:#ccc}
#subtitle{position:absolute;bottom:3%;margin:0 5%;white-space:pre-wrap;text-align:center;
font-size:clamp(1rem,2.6vw,1.6rem);background:#111e;padding:.15em .5em}
#subtitle:empty{display:none}
.controls{display:flex;gap:.65rem;align-items:center;margin-top:.75rem}
button{padding:.45rem .8rem;white-space:nowrap}input{min-width:0;flex:1}
#position{white-space:nowrap}#review{color:#ddd}
</style></head>
<body><main>
<div class="frame">
  <img id="still" alt="" hidden><div id="placeholder"></div><div id="subtitle" aria-live="off"></div>
</div>
<div class="controls">
  <button id="play" type="button">播放</button>
  <input id="seek" type="range" min="0" step="0.01" value="0" aria-label="播放位置">
  <output id="position"></output>
</div>
<p id="shot"></p><details id="notes" hidden><summary>复看提示</summary><ul id="review"></ul></details>
<audio id="audio" preload="metadata"></audio>
</main>
<script id="timeline" type="application/json">__TIMELINE__</script>
<script>
const el = id => document.getElementById(id);
const data = JSON.parse(el("timeline").textContent);
const shots = data.shots;
const audio = el("audio"), seek = el("seek"), button = el("play");
const still = el("still"), placeholder = el("placeholder");
const planned = shots[shots.length - 1].end;
let position = 0, total = planned, base = 0, since = 0, playing = false;
let active = null, frame = 0, hasAudio = Boolean(data.audio);

function addNote(value) {
  const li = document.createElement("li");
  li.textContent = value; el("review").append(li); el("notes").hidden = false;
}
data.notes.forEach(addNote);
if (hasAudio) audio.src = data.audio;
seek.max = total;

function paint(t) {
  const shot = shots.find(item => t < item.end) || shots[shots.length - 1];
  if (shot !== active) {
    active = shot;
    still.hidden = !shot.image;
    if (shot.image) still.src = shot.image;
    placeholder.hidden = Boolean(shot.image);
    placeholder.textContent = shot.plate || "取景静帧待补";
    el("shot").textContent = shot.id + " · " + (shot.action || "");
  }
  const words = shot.subtitles.find(line => t >= line[0] && t < line[1]);
  el("subtitle").textContent = words ? words[2] : "";
  seek.value = t;
  el("position").textContent = t.toFixed(2) + " / " + total.toFixed(2) + " s";
}
function stop() {
  playing = false;
  cancelAnimationFrame(frame);
  audio.pause();
  button.textContent = "播放";
}
function tick() {
  if (!playing) return;
  const audioRunning = hasAudio && !audio.paused && !audio.ended;
  position = Math.min(total, audioRunning ? audio.currentTime : base + (performance.now() - since) / 1000);
  paint(position);
  if (position < total) frame = requestAnimationFrame(tick);
  else stop();
}
async function start() {
  if (position >= total) position = 0;
  base = position; since = performance.now();
  playing = true;
  button.textContent = "暂停";
  if (hasAudio && (!Number.isFinite(audio.duration) || position < audio.duration)) {
    audio.currentTime = position;
    try { await audio.play(); }
    catch { hasAudio = false; addNote("声轨无法播放，继续无声预览"); }
  }
  if (playing) {
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(tick);
  }
}
button.addEventListener("click", () => playing ? stop() : start());
seek.addEventListener("input", () => {
  position = Number(seek.value);
  base = position; since = performance.now();
  if (hasAudio && Number.isFinite(audio.duration)) {
    audio.currentTime = Math.min(position, audio.duration);
    if (playing && position < audio.duration) audio.play().catch(() => {});
    else if (position >= audio.duration) audio.pause();
  }
  paint(position);
});
audio.addEventListener("loadedmetadata", () => {
  if (!Number.isFinite(audio.duration)) return;
  total = Math.max(planned, audio.duration);
  seek.max = total;
  if (Math.abs(audio.duration - planned) > 0.25) addNote("提供的声轨与画面时间轴长度不同，请复核同步");
  paint(position);
});
audio.addEventListener("ended", () => { base = audio.currentTime; since = performance.now(); });
audio.addEventListener("error", () => { hasAudio = false; addNote("找不到可播放的声轨，已保留字幕"); });
still.addEventListener("error", () => { still.hidden = true; placeholder.hidden = false; });
paint(0);
</script></body></html>
"""

