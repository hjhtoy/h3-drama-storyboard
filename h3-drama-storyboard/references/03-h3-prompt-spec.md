# 阶段 4 · H3 提示词规范（Ref2VA 全参考）

来源：MiniMax H3 官方提示词指南（base-en / ref-en）。项目实测后补充了可变时长、关配乐、忌正对镜头等约定。

**正本一律英文**（官方 `ref-en.txt` 第 5、217 行明写 `Write the body in English`），另出中文对照轨供人校对（第 0.0 节）。字段名、标签、保留度取值、时间码记号保留英文固定字面值，其余叙述部分写英文；台词在两条轨里都保持原文语言。英文模板见第 0 节，中文对照轨模板见第 8 节。

## 0.0 双轨交付：英文正文 + 中文对照

**官方 `ref-en.txt` 两处明写 `Write the body in English`（第 5、217 行）。** 所以正文按官方写英文，同时保留中文对照供人校对——两条轨分开落盘，不混在一个文件里：

```
<project>/
├── prompts/      英文正文（投喂 H3 用；字段名、标签、保留度、时间码仍为固定英文记号）
└── prompts_cn/   中文对照（同一份数据的译文，逐字对齐，供人校对与改稿）
```

规矩：

1. **两份必须同源渲染**，文件名完全相同（`S14_怎么怎么像于勒_20s.txt`），改数据两侧一起变；**禁止只改一侧**。
2. **台词在两侧都保持原文语言**：`<d>[Chinese] …</d>` 里的字不动，英文轨只翻译叙述部分。
3. **中文轨不是"简化版"**：它是英文轨的对照译文，信息量必须一致（同一镜同一动作、同一光位、同一画左画右）。缺信息就等于两份真相。
4. 交付时以 `prompts/` 为正本，`prompts_cn/` 随附；两者都不进 `assets/`。
5. **声线属性两轨都要写全，且英文不得出现裸的声源词。** 这是双轨最容易失守的一条：中文写「少年叙述者的画外音（S3）」，语义里自带性别与年龄；英文若压成 `The voiceover says: …`，**性别和年龄就全丢了**，模型会给任意声音，跨段还可能换人。英文必须写成 `the boy narrator's voiceover says` 或 `the voiceover says, in a boy's voice, clear and light`。

**声线属性四件套**（缺一不可）：**性别 ＋ 年龄 ＋ 音色 ＋ 语速**。写法是**每段一次总声明 ＋ 每句台词前一短句自带身份**（逐句的短句不得省成"同上"，见本节第 6 条）：

```text
（一段一次，放在环境句后）
Narration in this segment is the boy narrator's: Joseph, fifteen years old, a clear and slightly thin
adolescent male voice, unhurried, each sentence ending short. He is not on screen in this segment.
The inner monologue uses the same adolescent male voice, lighter and closer, with a little breath in it.

（逐句）
The boy narrator's voiceover says: (S3) <d>[Chinese] …</d>
```

中文轨同构：`本段旁白出自十五岁的若瑟夫（叙述者本人）：少年声、清亮偏细、语速偏慢、每句句末略收；他不出现在画面里。`

**为什么不能只在"人物定义"里写一次**：`<Subject N>` 定义的是**画面形象**，不是**声音**。一个从不出镜的叙述者根本没有 Subject 可依附，声音只能靠正文写。反过来说，只要旁白是画外音，它就必须在正文里自带身份——这是"看不见的说话人"唯一的挂号方式。

6. **说话人必须和台词写在同一行，旁白用官方的 `An off-screen voiceover says` 句式。** 官方 `ref-en.txt` §5.4 的口径是：`(Sx)` 标识真正的发声源，声音描述后面紧跟 `(Sx)`，台词 `<d>` 紧接其后、同属一句；发声源没有对应 `<Subject N>` 时（叙述者、门外喊话的人），就写一段**稳定的声音描述 + `(Sx)`**。：

   ```text
   An off-screen voiceover says, in a boy's voice, clear and light, unhurried, (S1) <d>[Chinese] 我小时候，家在法国北边的海港哈佛尔。</d>
   ```

   中文轨同构：`画外音由少年声念出，清亮偏细、不紧不慢，（S1） <d>…</d>`。

   **为什么不能把编号写在上一行的动作句里、`<d>` 另起一行**：提示词是按行读的，`<d>` 行自身只有 `[Chinese]`，模型只能按最近一行的在场角色配声——上一行写「掌柜抬手」，紧接的旁白就会被掌柜念（《孔乙己》S02 实测翻车：旁白「几天后掌柜说我干不了…」被配成掌柜自述，语义全反）。`(Sx)` 与声音描述必须和 `<d>` 同处一行，才算挂上了号。

   对白同构（画面内人物发声）：

   ```text
   <Subject 3> (S2) says, in a thick low-pitched male voice with a nasal edge, fifty-two years old, quick delivery, <d>[Chinese] 孔乙己，你脸上又添上新伤疤了！</d>
   ```

   旁白四件套＝**性别＋年龄＋音色＋语速**，且必须出现「voiceover／画外音」字样，否则模型当普通画外音随意配；同一段里第二句起可写 `The same off-screen voiceover says, in the same voice, …`，但四件套仍要全。

   落地：渲染后跑 `scripts/inline_speakers.py <项目> --voices _build/voices.json`（把段末子句并进 `<d>` 行，可重复运行）；校验口径：`check_prompts.py` 要求 `<d>` **所在行内**同时有 `(Sx)` 与人称动词（says / voiceover / 旁白 / 开口）；若该句是 `00S_场景稿.md` 的旁白行，还要求同一行内有声音描述与语速（`字/秒` 或 `characters per second`）。

**为什么正本用英文**：中文字面能过我们自己的校验器，但官方校验脚本按 ASCII 词数统计，中文正文必然报 `W-DD-SHORT`（误报），且模型对英文结构词的跟随更稳。代价是人工校对要靠对照轨——这不是可选项，交付时必须带 `prompts_cn/`。

## 0. 英文正本模板（照这个填；中文对照轨同构，见第 8 节）

```text
subject_definitions:
<Subject 1> is Officer Ochumelov, see A01_奥丘美洛夫_四视图.png <Picture 1>: a heavy-set man of about forty-five, short dark hair flattened at the sides, thick brows, a short moustache; a dark-green woollen double-breasted greatcoat with six brass buttons, stand collar, a buttoned storm flap across the chest, military shoulder boards; a dark peaked cap with an oval brass cockade; black leather boots.
<Subject 2> is the policeman Yeldyrin, see A02_叶尔德林_四视图.png <Picture 2>: thirty-five, lean, reddish-brown short hair, high cheekbones, narrow eye slits; a grey-green hip-length jacket, a wide black belt carrying two square cartridge pouches and a short sabre.
<Subject 3> is the market square at midday, see E01_市集广场_空场.png <Picture 3>: a broad open ground of trodden pale dust, two rows of shuttered stalls along the north side, two dark tavern doorways as near-black blocks, rutted wheel tracks running east to west, no figures and no animals. Human entries give the figure and the costume only; the background always comes from this scene entry, and no grey studio seamless may remain.

summary:
[reference generation] The target video opens on an empty market square at midday: <Subject 1> crosses the open ground from the east, <Subject 2> half a step behind him carrying a wicker basket; he stops to wipe his moustache and both turn toward the dust rising by the wood yard.

retention_analysis:
<Subject 1> (appears in [Shot 1], [Shot 2]): fully_preserved - keep the heavy build, the flattened short hair, the moustache, the dark-green six-button greatcoat, the shoulder boards, the peaked cap with brass cockade and the black boots.
<Subject 2> (appears in [Shot 2]): partially_preserved - only the lean silhouette, the grey-green jacket and the two pouches are needed here; his face is not in this shot.
<Subject 3> (appears in [Shot 1], [Shot 2]): fully_preserved - keep every fixed object, the ground material, the light direction and the sky share.

detailed_description:
Live-action, cinematic, 35mm film grain, cold cyan-grey grade, flat overcast light. Shot in the manner of a 1970s Soviet studio historical film: fine film grain, shadows pushed cyan, mid-tones grey-green, low saturation, slight fade, soft diffuse daylight.
Environment for this segment: the open market square under hard midday sun, beneath it trodden pale dust carrying a thin layer of floating dust; along the north side shuttered stalls whose boards cast short soft shadows, two tavern doorways reading as near-black blocks. Camera plates used in this segment: E01 (the camera at the south-west corner looking east along the main axis). Fixtures do not move between shots; only the camera height and framing change.
What this segment must show: the constable's authority moves from display to collapse, and the proof is his coat going from half-off his shoulders to fully buttoned.
[Shot 1] Static wide shot from the south-west corner along the main axis: the square empty in the foreground, dust drifting across it in sheets; from frame right <Subject 1> walks in, the dark greatcoat hem swinging with his stride, one narrow highlight catching the brass buttons. Plate for this shot: <Subject 3> (E01 plate) - camera at the south-west corner facing east; left of frame the shuttered stalls, right of frame the two dark doorways, mid-ground the rutted dust, with short hard shadows falling north.
[Shot 2] At 00:05.000, the shot cuts to a low-angle medium shot, the camera trucks right with small amplitude at slow speed: <Subject 2> (the policeman) enters from frame right half a step behind, carrying the wicker basket with the gooseberries sitting below the rim. He says in a flat, dutiful mid-range male voice (S1): <d>[Chinese] 好像出乱子了，官长！……</d> He closes his mouth at the end of the line and keeps his shoulder line turned toward the yard gate. Plate for this shot: <Subject 3> (E01 plate) - camera at the south-west corner facing east; left of frame the stalls and the west end of the square, right of frame the yard gate and its posts, the ground dust pressed into wheel tracks underfoot, the light still falling from the south with short shadows.
The shot holds through to the end of the video at 11.00 seconds.

overall_soundscape: A dry hot wind pushes low across the empty square and the shutters rattle loosely on their iron hooks, with a rooster crowing far off. Boots sink into loose dust and a wicker basket creaks faintly under its weight.

non_diegetic_music: N/A. No score, no music, and no musical instrument is audible anywhere in the video.
```

**两条轨里都必须保留的英文记号**（写成中文化即校验失败）：

| 记号 | 正确 | 错误 |
|---|---|---|
| 切点 | `At 00:05.000, the shot cuts to…` / `At 00:05.000, 切至……` | `在 00:05.000 处切至……` |
| 保留度 | `<Subject 1> (appears in [Shot 1], [Shot 3]): fully_preserved - …` | `（出现于 [Shot 1]）：完全保留 - …` |
| 末镜收束 | `The shot holds through to the end of the video at 11.00 seconds.` / `镜头保持到本片 11.00 秒处结束。` | `镜头一直持续到结尾。` |
| 画外 | `says in an off-screen voiceover` / `（画外，S1）说：` | 只写 "voiceover" / "旁白" |

## 0.5 保留度标记怎么选（别一律 fully_preserved）

官方给视觉四档、音频四档，各有各的意思，**不是同义词**：

| 标记 | 什么时候用 | 常见例子 |
|---|---|---|
| `fully_preserved` | 整个资产都要照原样保留（人物全套形貌、场景全部固定物） | 父亲在近景里，衣领、表链、眼袋都要在 |
| `partially_preserved` | **只需要其中一部分**（该镜只见手、只露背影、群像里只要一个人） | S30 该镜只见搭在栏杆上的一只手 |
| `attribute_transfer` | 只要它的**属性**（配色、材质、风格），不要它的内容 | 只借参考图的调色与颗粒，不借构图 |
| `weak_reference` | 只是松散的灵感来源 | 气氛参考 |

**判定口径**：问一句"这一镜如果只画出了它的三分之一，算不算交付合格"。算 → 用 `partially_preserved`；不算 → `fully_preserved`。全片清一色 `fully_preserved` 通常说明没认真分辨，模型也就收不到"这张只要局部"的信号。

音频四档（`fully_copy` / `partially_copy` / `reference` / `weak_reference`）同此逻辑：**复制**与**参考**不能混为一谈。

## 1. 六段式（顺序固定，字段名英文不可译）

```
subject_definitions:
<Subject 1> is <是什么、来自哪张图、主要特征>。
<Picture 1> is <帧锚点：首帧/关键帧/尾帧，映射到哪个 [Shot]>。

summary:
[<task type>] <一段话，描述目标视频与各参考项的作用>

retention_analysis:
<Subject 1> (appears in [Shot 1], [Shot 3]): fully_preserved - <保留了哪些特征>
<Audio 1>: reference - <音频关系>

detailed_description:
<1–2 句风格与光色，写在 [Shot 1] 之前>
[Shot 1] <构图、主体、环境、动作、运镜、声音；标签首次出现处插入>
[Shot 2] At 00:03.500, <新信息>

overall_soundscape: <1–4 句英文，分三层写：底噪（一直在的）＋前景（本段的动作声）＋事件（突发的）；只写环境声、物理动作声、非语言人声>
                     <可选末句：Silence: 哪一刻、剩什么声、持续多久>

non_diegetic_music: <1–3 句英文；无配乐写 `N/A`>
```

**task type 取值**：`keyframe completion` / `reference generation` / `video editing` / `video continuation` / `audio reuse` / `audio reference`，多个用 ` + ` 连接。仅用参考图做角色、场景、风格指导时写 `[reference generation]`。

**保留度标记**（视觉）：`fully_preserved` / `partially_preserved` / `attribute_transfer` / `weak_reference`
**保留度标记**（音频）：`fully_copy` / `partially_copy` / `reference` / `weak_reference`

## 1.5 三件容易写错的措辞

**① 不写否定式静态。** H3 没有否定通道，"什么都不动""一动不动"这类句子会外溢到整镜，该动的地方也不动（有实测对照：同一镜只改这一句，表情节拍全部消失）。改法：

- 物件：写**正面状态**——"笔与桌面的距离从第一格到最后一格都一样"，不写"笔不要动"；
- 人：写**他在做的小事**——呼吸、眨眼、重心微沉，不写"他不动"；
- 摄影机：只写一句 `static, on a tripod`，**多写反而会把剪点带漂**。

**② 先排足发声时间，再标连续切点。** 优先让整句在单镜内说完。确需跨同一视频内的镜头时，在相邻镜两侧都用 `<scenetrans>`，并说明同一声源跨切点连续（`continues seamlessly across the cut` / `carries over from the previous shot`）。单条视频装不下时，在自然停顿处逐字续到接续段。`<cutoff>` 仅标记定稿本身安排的发声截断。

**独立视频段按首尾状态对接。** 对照上一段的最后一镜与本段首镜，写清动作结果、人物位置与反应、道具的持有和状态、相应场景板及光位。用本段自己的 Subject 标签指向同一 A/E/P 资产及状态。换时空时把辨认线索写进首镜，转出音画线索与下段的接法一起核对。

**③ 听不清的音节用 `[unclear]`**，不要猜写、不要改写。只用于参考音频里确实含混的片段；本流程若不是"音频复用/参考"任务（纯文生或纯图生），一般用不到这条。

**④ 旁白的声源词必须带身份。** `the voiceover` / `画外音` 单独出现时，模型只收到"有个声音"，性别年龄全靠猜。改法见第 0.0 节第 5 条。**内心独白同样要写**（`the same adolescent male voice, lighter and closer`），否则独白会被配成另一个人的声音——这是最刺眼的一种穿帮，因为观众会以为换了叙述者。

## 1.6 声音：三层 + 一个静场点

`soundscape` 最常见的写法是"一句有海浪声"——这等于把声音设计交给了模型。至少要分三层：

| 层 | 写什么 | 例 |
|---|---|---|
| 底噪 | 一直在、可以被忽略的 | 海、引擎、风、灯芯的呼呼声 |
| 前景 | 本段动作产生的声音 | 拆线刀刮布、铜子落在桌面、刀磕壳 |
| 事件 | 突发的、推动叙事的 | 门闩一响、壳落进海里、椅子拖动 |

再加**一条静场点**（全片 3–5 个就够，多了变单调），写在 `overall_soundscape` 末尾：

```text
overall_soundscape: The stern wake hisses without a break. A pencil rolls half a turn on the chart, a coat shifts, and the wind presses at the funnel stays overhead. Silence: one and a half seconds of sea and engine only after the line, the father's breathing inaudible.
```

中文轨同构：「静场：船长说完那句话之后 1.5 秒只有海声与引擎。」

**为什么值得写**：沉默是最便宜也最有效的表演。判决说完之后那 1.5 秒的空，比任何配乐都重；而模型默认会一直铺满声音——你不写，它就不会停。

**判定**：整段只有"环境声"三个字的，视为没做声音设计；静场句必须写清**哪一刻 / 剩什么 / 多久**，只写"安静一下"不算。

## 1.7 环境句里的生活层（活人感、人间烟火、万物生机）

环境句常见的失效写法是"背景是一条石板街，对街是白墙"——固定物全对，但没有一个人，生成出来像布景。硬约束 32 要求「本段环境」与逐镜句都带生活层：

- **环境段**：固定物 + 光位之后，再写一项活的背景（"背景有一个挑夫沿街走远，檐下两个小孩蹲着看地上"）；
- **逐镜句**：每镜各写一条，不要全段复述同一句（"更远处一个挎竹篮的妇人从白墙前横过"）；
- **固定写法**：`in the middle distance, soft, back-turned, no eye contact with the lens, height no more than a quarter of the frame, not blocking the fixed elements`（中文轨对应"中景之后、柔焦、背向、不看镜头、身高不超过画面 1/4、不遮挡固定物"）；
- **人数**：公共空间 1–3 人，群戏场 3–5 人；不要写"熙熙攘攘"（模型会堆满前景，把主角挤出画面）；
- **禁写**：`empty street` / `no one in frame` / `街面空无一人`。确需空场写 `only the traces of someone who just left: footprints, leaves, the warmth still in the bowl`（"只剩刚走的人的痕迹：脚印、落叶、碗底的余温"）；
- **室内**：用生活痕迹替代背景人（灯焰、炉灰、碗筷、账页、窗台日影），同样不许"空房间"。

**为什么不能靠后期加人**：H3 每段独立生成，没有跨段上下文；一张板是空场，十段都会是空场。生活层必须在板上、在提示词里、在分镜动作句里三处同时存在，缺一处就漏。

## 1.8 画面句的美：论点句、感官细节与预算

提示词的"漂亮"不是辞藻，是**决策密度**。写法细则与 20 组 before/after 样板见 `09-prose-craft.md`；本节只给落进提示词的硬口径。

**① 视觉论点句（每段一句，环境段末尾，固定引导语）**

```text
本段要让观众看见：<谁的状态/关系/信息> 从 <A> 变成 <B>，证据是 <哪一个物或动作>。
What this segment must show: <X> moves from <A> to <B>, and the proof is <a visible object or action>.
```

- 它由渲染器从 `03_导演分镜表.md` 的 `**视觉论点**` 行自动追加，`_build/en` 不要另写一份；改论点只改 03。
- 不许写"本段营造紧张气氛""表现人物内心崩溃"——那是概括，不是可见证据。
- 论点句允许点名一次抽象赌注（"体面""穷"），但必须紧跟证据，否则这句话会扩散到整段。

**② 感官细节（每段 ≥1，逐镜不重复）**

- 从五感里挑：触（温度/粗糙/重量）、听（材质摩擦/器具磕碰）、视（纹理/湿痕/影落点）、嗅（油/烟/霉）、本体感（重心/憋气）。
- 优先选**只有这个空间才有的**：油灯的烟、门槛的木棱、船板缝的盐渍、锅底剩的汤。
- 同一句细节不许出现在两镜（复用即通稿）。

**③ 预算（超了就是滑回形容词堆叠）**

| 项 | 上限 | 说明 |
|---|---|---|
| 空词 | 0 | `cinematic / atmospheric / moody / dramatic / a sense of …`、`电影感 / 氛围感 / 高级感 / 张力十足` |
| 评价性形容词 | 每镜句 ≤1 | 且要落在可比对的具体上（"下摆湿了四指宽"） |
| 抽象名词 | 每段 ≤2 | 有物承载才允许（论点句可占 1 个） |
| 程度副词 | 每段 ≤1 | very / quite / extremely / 很 / 非常 / 极其 |
| 单句长度 | 英文 ≤45 词 / 中文 ≤55 字 | 超了就拆句，不是删信息 |
| 连续同构句 | ≤2 句 | ≥3 句同开头即改一句的起句方式 |

**④ 精简空泛措辞**

用可见、可听的细节替换空泛修饰。剧情、背景、对白、旁白和衔接所需的动作与状态都要写足；单条放不下时增加接续段。

**⑤ 通稿句禁令**

换到另一块机位板上还成立的场景句，就是通稿。判定：把"人物身后是栅栏与门洞，脚下土黄"换到反打机位，仍然成立 → 退回按该机位重写画左画右。

**⑥ 机器体检**

`python3 scripts/check_prose.py <项目> --strict` 查上面可量化项（空词/副词/形容词/抽象/长句/同构/论点缺失/感官密度/跨段通稿）。它不判美丑，只防滑回模板腔；**不达标改句子，不改阈值**。

## 2. 镜头与切点

- `[Shot 1]` **不带时间戳**
- 后续 `[Shot N] At MM:SS.mmm,`：毫秒三位，严格递增，且 ≤ 视频时长
- 末镜写明 `The shot holds through to the end of the video at X.00 seconds.`
- 镜头数按叙事需要，不追求平均；一条 10 秒的片段 2–4 个镜头是正常的

## 3. 运镜写法

「运动类型 + 幅度 + 速度」写进句子里，不堆标签：

```
The camera trucks right with small amplitude at slow speed as ...
The camera pushes in with small amplitude at slow speed toward ...
The camera holds a static shot as ...
```

可用类型：`Zoom In/Out`、`Push In / Pull Out`、`Pan Left/Right`、`Truck Left/Right`、`Tilt Up/Down`、`Pedestal Up/Down`、`Arc Shot`、`Tracking Shot`、`Static Shot`、`Shake Slightly/Strongly`、`POV`、`Roll Clockwise/Counterclockwise`。

**禁用**：甩镜、剧烈震动、急速变焦、全速环绕——H3 会把它们理解成画面崩坏。

## 4. 机位口径（按片型分两套）

`detailed_description` 里每个说话镜头必须给出取景关系，例如：

```
A medium-close shot frames <Subject 1> from his right rear three-quarters,
so that his profile stands at roughly thirty-five degrees to the lens.
```

**叙事片（cinematic）** 四类安全机位，全部要求视线偏轴 ≥20°：

1. **越肩**：前景背身占画面 1/4–1/3，被摄者侧脸
2. **侧 90°**：双人侧面同框，适合对峙与问答
3. **侧 45°**：前侧方，人物视线偏轴
4. **侧背**：自后侧方取景，只露侧脸轮廓

需要正面信息时改拍**手部、道具、脚下、背影**，不给正脸。

**竖屏短剧（short）** 放宽正面机位——竖屏的观众要看脸，全片侧脸会让表演失效：

1. 允许**正面近景、正面特写**（脸占画面高 ≥1/3），但**视线必须偏离镜头 ≥10°**，眼焦落在对手或画外某点
2. 允许"正面 + 轻微仰俯"表达强弱，不允许镜头轴线垂直于脸（那会变成证件照）
3. 禁止的只有一件事：**看镜头**（`looks into the lens` / `直视镜头` / 对镜头说话）
4. 若一集里连续多镜都是正面近景，插一个越肩或插入镜换气

`check_prompts.py --profile short` 只扫"看镜头"措辞；`--profile cinematic` 连同正面特写一起扫。

## 5. 台词

```
<Subject 2> (S1) says in a flat official baritone with clipped consonants,
<d>[Chinese] 你在这儿干什么？你干吗竖起手指头？……是谁在嚷？</d>
```

- 说话人按本条视频内**发声顺序**编号 `(S1)(S2)`，跨镜复用，不发声的角色不给 ID
- **声线先标性别年龄再写台词**：每条人物台词与旁白/画外音，先写明归属与声线（性别、年龄段、音色）。归属某角色的内心独白/回忆旁白，声线必须与该角色一致；全知旁白按蓝图选定的声线。示例：
  - 人物台词：`<Subject 2> (S1), a middle-aged man in a flat official baritone, says …`
  - 第一人称少年旁白：`The boy narrator, a clear thin teenage male voice, says in an off-screen voiceover …`（画面内人物嘴唇保持闭合）
- 画外说话：`marks off-screen`，或用 `says in an off-screen voiceover` + `while his lips remain completely closed`（针对画面内闭嘴的角色）
- **逐字保留原文**，只做标点规范化；省略号保留原样；新增对白按人物身份与基准音色写，不替原著下判断
- **`<d>` 里只放被说出的字**：说话人、`(S1)` 编号、声线描述一律写在 `<d>` 之外。混进去会被一起念出来（例：`<d>[Chinese] 母亲：你去把账付了。</d>` 会念「母亲」两个字）。旁白同理——它是被念出来的话，进 `<d>`，但声源句在 `<d>` 前面
- 跨镜连续台词用 `<scenetrans>` 并在两侧都注明音频延续

## 6. 关闭配乐（实测教训）

`non_diegetic_music` 的本义是"角色听不到、只有观众听到的配乐"。**在这个字段里写任何乐器，成片就会带配乐。**

正确写法（按官方 `h3-prompt-writing/references/ref-en.txt` §6 与 `base-en.txt` §4.6/4.7）：

```
overall_soundscape: 1–4 句英文，只写贯穿全片的环境声、物理动作声与非语言人声（风、脚步、布料摩擦、
撞击、喘息、笑）。对白、歌唱、与某一镜同步的具体声音事件，一律留在 detailed_description，不在此复述。

non_diegetic_music: N/A. No score, no music, and no musical instrument is audible anywhere in the video.
```

- `overall_soundscape` 只承载"环境+物理+非语言人声"这一层，禁止把排除配乐句塞进这一节（会把两个听觉层混在一起）
- `non_diegetic_music` 以官方规定的 `N/A` 开头表示无观众独听配乐；紧随其后的英文排除句是防模型自行加乐的保险，允许保留
- 台词不在这两节重复；两节都不写 `(Sx)`

若仍有配乐，按优先级：把排除句提到 `overall_soundscape` 首句 → 改用 T2VA 模式生成（参考图不参与音频层）→ 后期静音配乐轨。

## 7. 参考图怎么引用（口径 A：定义处一次，正文只用标签）

1. **每张参考图在 `subject_definitions` 里只出现一次**，文件名与 `<Picture N>` 贴在同一条定义里：
   `<Subject 2> 是菲利普（父亲），见 A02_菲利普_四视图.png <Picture 2>：法兰西西北部骨相…`
2. **正文（summary / 本段环境 / 各镜）只用 `<Subject N>`**，不重复文件名，不重复 `<Picture N>`。需要给读者一点提示时加**短描述**、不加路径：`<Subject 2>（父亲）`、`<Subject 4>（船长，仍在罗经柜后）`。
3. `<Picture N>` 只在一种情况下出现在镜头里：**这张图确实是该镜的帧锚点**（首帧/关键帧/尾帧/构图锚），写法按官方自然句式——`the shot begins from <Picture 1>`、`the shot's keyframe corresponds to <Picture 2>`。仅作参考图编号的，一律留在定义里。
4. 编号按**定义顺序**（即首次出现顺序）1..k 递增、不跳号；同一张图出现在多段时，每段各从 1 开始，不跨段沿用。
5. 场景板在镜头里点名写成「**本镜场景取 `<Subject 5>`（E09 板）：机位…；画面左…**」。板号（E09）是给人看的，`<Subject N>` 是给模型看的，**不写文件名**。

**为什么是口径 A（改自旧的"口径 B：复述必贴"）**：

- 官方 §2.2：只用于定义人物、场景、服装、风格的图，**不要单独建 Picture 条目**，出处写进对应的 `<Subject N>` 定义即可；
- 官方 §5.3：后续镜头**沿用同一标签、不再重述**它代表什么；
- `<Picture N>` 的官方语义是**帧锚点**，不是"引用编号"。把 `<Picture N>` 撒进每一句复述，等于逐镜宣称"这张图是这一镜的锚帧"，模型可能真的拿设定板/场景板当该镜起始画面；同一张图在一段里出现十几次，也会冲淡真正需要注意的 `<Subject N>`；
- 旧的"复述必贴"是为防"模型把无编号的场景图当自由背景"自造的规则，代价大于收益：场景板用不用得上，靠的是**定义里指到那张图** + 「本段环境」写明"背景一律取本场景条目"，不靠复述文件名。

**自检**：`detailed_description` 里若出现 `<Picture N>`，它前面必须有"首帧/关键帧/尾帧/构图锚"之类的锚点语义，否则就是漏改的复述——`check_prompts.py` 会对这种情况报 WARN。

## 8. 中文对照轨写法（`prompts_cn/`）

提示词正本是英文（第 0 节），中文轨是同一份数据的逐句译文，供人校对，不是简化版。写法：

- 字段名、标签、保留度取值、时间码记号**原样保留英文**；其余叙述翻成中文，信息量与英文轨逐项对齐（同一镜、同一动作、同一画左画右、同一光位）
- 台词保持原文：`<d>[Chinese] …</d>` 不动，只翻镜头描述
- 末镜写 `镜头保持到本片 X.00 秒处结束。`；切点写 `At 00:05.000, 切至……`（时间码不能写成"在 5 秒处"）
- 旁白句先标归属与声线：`少年叙述者的画外音（S3）：……`

```text
subject_definitions:
<Subject 1> 是警官奥丘美洛夫，见 A01_奥丘美洛夫_四视图.png <Picture 1>：四十五岁上下，体格壮实，深色短发两侧压平，浓眉，上唇蓄短髭；深绿呢料双排六扣长大衣，立领，胸前带扣挡风片，军阶肩章；带帽檐制帽，黄铜椭圆帽徽；黑色长筒皮靴。
...
detailed_description:
实拍电影质感，35mm 胶片颗粒，冷青灰影调，阴天散射柔光。
本段环境：正午硬光下的市集广场，脚下踩实的浮土带一层薄尘；北侧成排护窗板小铺投下短而软的影，两处酒店门洞呈近黑色块。本段所用机位板：E01（机位在广场西南角、沿主轴朝东）。段内固定物不动，只改机位高度与景别。
[Shot 1] 固定机位远景，自广场西南角沿主轴向东取景……
[Shot 2] At 00:05.000, 切至低角度中景，镜头向右横移，幅度小、速度慢……
```

注意：官方自带的 `h3_prompt.py` 按 ASCII 词数统计，中文轨必然报 `W-DD-SHORT`，属误报；本技能自带的 `check_prompts.py` 不做纯词数检查，但会比对两轨的镜数、说话人编号、台词正文与声线属性——**中文轨少了信息就算失败**（`--pair prompts_cn`）。

## 9. 时长口径（按片型）

- **官方指南标注单条 4–15 秒**；需超过 15 秒时先与用户确认平台实际限制，平台只吃 15 秒就按 15 秒重切
- **叙事片**：**≤15 秒**（H3 官方硬上限，4–15 秒仅支持整数，超过无法一次生成），按剧情与对白自然断点切分，不追平均
- **竖屏短剧**：单段 **8–15 秒**（钩子密度优先），超过 15 秒按句末或动作完成处拆段；插入/续接段用 `Sxxb`
- 单条内镜头时长不固定，按台词量 + 表演需要分配（见 `04-duration-planning.md`）
- 单条装不下时增加独立接续段，完整保留定稿剧情、背景、对白和旁白。接续段标注承来的动作或信息，复用人物、场景、道具的对应资产与锚点，照前段结束状态写起幅（见 `04-duration-planning.md` 第 3.1 节）。
