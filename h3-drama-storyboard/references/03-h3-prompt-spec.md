# 阶段 4 · H3 提示词规范（Ref2VA 全参考）

来源：MiniMax H3 官方提示词指南（base-en / ref-en）。项目实测后补充了可变时长、关配乐、忌正对镜头等约定。

**默认输出中文正文**。字段名、标签、保留度取值、时间码记号保留英文（它们必须是固定字面值），其余全部中文，便于用户直接校对。英文版写法见第 8 节。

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

**声线属性四件套**（缺一不可）：**性别 ＋ 年龄 ＋ 音色 ＋ 语速**。项目里最省事的做法是**每段声明一次、逐句只带身份**：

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



**为什么不再默认中文正文**：中文字面能过我们自己的校验器，但官方校验脚本按 ASCII 词数统计，中文正文必然报 `W-DD-SHORT`（误报），且模型对英文结构词的跟随更稳。代价是人工校对要靠对照轨。

## 0. 中文正文模板（照这个填）

```text
subject_definitions:
<Subject 1> 是警官奥丘美洛夫，见 A01_奥丘美洛夫_定妆照.png <Picture 1> 与 A01_奥丘美洛夫_四视图.png <Picture 2>：四十五岁上下，体格壮实，深色短发两侧压平，浓眉，上唇蓄短髭；穿深绿呢料双排六扣长大衣，立领，胸前带扣挡风片，肩部军阶肩章；深色带帽檐制帽，黄铜椭圆帽徽；黑色长筒皮靴。
<Subject 2> 是警察叶尔德林，见 A02_叶尔德林_定妆照.png <Picture 3>：三十五岁，瘦削，棕红色短发，高颧骨、眼裂窄；灰绿及髂短外套，宽黑皮带挂两个方形弹药袋与短刀鞘。

summary:
[reference generation] 目标视频开场于空荡的市集广场：<Subject 1> 自东侧穿过空场，<Subject 2> 落后半步端着柳条箩跟在后面；他停步抹过胡须，两人同时转向木柴场方向扬起的尘土。

retention_analysis:
<Subject 1> (出现于 [Shot 1], [Shot 2]): fully_preserved - 保留其壮实体格、两侧压平的短发、短髭、深绿双排六扣大衣、肩章、带黄铜帽徽的制帽与黑长靴。
<Subject 2> (出现于 [Shot 2]): fully_preserved - 保留其瘦削体型、棕红短发、灰绿短外套、宽黑皮带与两个弹药袋。

detailed_description:
Live-action, cinematic, 35mm film grain, cold cyan-grey grade, flat overcast light. 目标视频为实拍电影质感，按 1970 年代苏联电影厂历史片的拍法：35mm 胶片颗粒，阴影偏青、中间调灰绿的冷青灰影调，低饱和、轻微褪色，阴天散射柔光。
[Shot 1] 固定机位远景，自广场西南角沿主轴向东取景。踩白的穷土上浮着一层薄尘，风一过便成片推过去；小铺撑起的护窗板投下短而软的影，两处酒店门洞呈近黑的色块。
[Shot 2] At 00:05.000, 切至低角度中景，镜头向右横移，幅度小、速度慢。<Subject 1> 自画面右缘走入，深绿大衣下摆随步幅摆动，铜扣只吃住一条极窄的高光；<Subject 2> 落后半步，端着柳条箩，醋栗与箩沿齐平以下。他用平直、尽责的中音说（S1）：<d>[Chinese] 好像出乱子了，官长！……</d> 他读完这句把嘴闭紧，肩线仍朝着院门方向。镜头保持到本片 11.00 秒处结束。

overall_soundscape: A dry hot wind pushes low across the empty square and the shutters rattle loosely on their iron hooks, with a rooster crowing far off. Boots sink into loose dust and a wicker basket creaks faintly under its weight.

non_diegetic_music: N/A. No score, no music, and no musical instrument is audible anywhere in the video.
```

**中文正文里必须保留的英文记号**（写成中文会校验失败）：

| 记号 | 正确 | 错误 |
|---|---|---|
| 切点 | `At 00:05.000, 切至……` | `在 00:05.000 处切至……` |
| 保留度 | `<Subject 1> (appears in [Shot 1], [Shot 3]): fully_preserved - ……` | `（出现于 [Shot 1]）：完全保留 - ……` |
| 末镜收束 | `镜头保持到本片 11.00 秒处结束。` | `镜头一直持续到结尾。` |
| 画外 | `（画外，S1）说：` | 直接写"旁白" |

## 0.5 保留度标记怎么选（别一律 fully_preserved）

官方给视觉四档、音频四档，各有各的意思，**不是同义词**：

| 标记 | 什么时候用 | 本项目例子 |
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

overall_soundscape: <1–4 句英文：只写环境声、物理动作声、非语言人声>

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

**② 台词跨切点用 `<scenetrans>`。** 同一句台词被剪点切开时，在**两段连接处**都写 `<scenetrans>`，并用一句说明声音跨切点连续（`continues seamlessly across the cut` / `carries over from the previous shot`）。句尾被片长截断用 `<cutoff>`。**注意**：本项目每句台词都收在单镜内，所以全片为零——这是正常的，不要为了"用上标记"硬拆句子。

**④ 旁白的声源词必须带身份。** `the voiceover` / `画外音` 单独出现时，模型只收到"有个声音"，性别年龄全靠猜。改法见第 0.0 节第 5 条。**内心独白同样要写**（`the same adolescent male voice, lighter and closer`），否则独白会被配成另一个人的声音——这是最刺眼的一种穿帮，因为观众会以为换了叙述者。

**③ 听不清的音节用 `[unclear]`**，不要猜写、不要改写。只用于参考音频里确实含混的片段。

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

## 4. 忌正对镜头（本项目硬规则）

`detailed_description` 里每个说话镜头必须给出取景关系，例如：

```
A medium-close shot frames <Subject 1> from his right rear three-quarters,
so that his profile stands at roughly thirty-five degrees to the lens.
```

四类安全机位：

1. **越肩**：前景背身占画面 1/4–1/3，被摄者侧脸
2. **侧 90°**：双人侧面同框，适合对峙与问答
3. **侧 45°**：前侧方，人物视线偏轴
4. **侧背**：自后侧方取景，只露侧脸轮廓

需要在正面取景时，改拍**手部、道具、脚下、背影**，不拍脸。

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

## 8. 英文版写法（可选，用户要求英文时用）

默认交付中文版（见第 0 节）。若用户明确要英文正文，按官方指南写，注意：

- 英文正文按官方 `ref-en.txt` 的措辞写，`[Shot N] At MM:SS.mmm, the shot cuts to ...`
- 末镜写 `The shot holds through to the end of the video at X.00 seconds.`
- 环境声末尾同样保留反配乐句

注意：官方自带的 `h3_prompt.py` 按 ASCII 词数统计，中文正文必然报 `W-DD-SHORT`，属误报；本技能自带的 `check_prompts.py` 不做词数检查，中英文都能过。

## 9. 时长口径

- **官方指南标注单条 4–15 秒**；本项目按用户要求放宽到 **≤25 秒**
- 超过 15 秒时先与用户确认平台实际限制；若平台只吃 15 秒，按 15 秒重新切分
- 单条内镜头时长不固定，按台词量 + 表演需要分配（见 `04-duration-planning.md`）
- 单条装不下时，旁白/对白可拆到独立补拍段后期拼接；两段必须复用同一人物/场景/道具板编号与锚点，人物外形、场景光位、道具状态、机位景别与声线连续一致，补拍段标注"接续段"并写明起幅匹配主段结束状态（见 `04-duration-planning.md` 第 3.1 节）
