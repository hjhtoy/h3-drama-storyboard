---
name: h3-drama-storyboard
description: "End-to-end pipeline that turns a novel or script into a MiniMax H3 short-drama package: first adapt the source into a screenplay beat blueprint (scene goals, conflict, state changes, narration allocation), then break down characters, scenes and props into A/E/P numbered assets with visual anchors, lock one visual baseline, generate costume portraits, turnaround sheets, scene plates and prop plates, then produce a director treatment that aligns performance and blocking with subtext, choreographs action and camera movement, and locks composition, lighting, color and continuity decisions, before writing Ref2VA storyboard prompts that obey the H3 full-reference spec and validate timeline, dialogue coverage and structure with bundled scripts. Original dialogue stays verbatim; new dialogue and narration may be added where the story or video expression needs it; narration has no fixed percentage cap, and an owned inner monologue matches that character's gender and age in voice. Aspect ratio (16:9 landscape or 9:16 portrait) is chosen by the user before asset production. Use when the user wants H3 short drama, AI drama storyboard, novel-to-video adaptation, character turnarounds, or 'storyboard prompts per the H3 spec'. Triggers: H3, MiniMax, short drama, storyboard, 分镜, 分镜提示词, Ref2VA, 定妆照, 四视图, 小说改编, 剧本改编, 导演工作台本, 场面调度, AI 短剧."
agent_created: true
---
# H3 Drama Storyboard Pipeline

Turn a written work into **production-ready visual assets plus per-clip prompts that can be fed to MiniMax H3 one at a time**. Two beliefs drive everything here: consistency comes from numbering and anchors, not from adjectives; deliverability comes from script validation, not from eyeballing. Narration serves story completeness rather than a fixed ratio; an owned inner monologue matches that character's gender and age in voice.

## When to use

- A novel, script or synopsis must become a short drama, storyboard, or AI video
- Costume portraits, three-view or four-view turnaround sheets, scene plates, prop plates are needed
- Storyboard prompts must follow the MiniMax H3 official spec, or an existing storyboard must be rewritten to it

## Hard constraints (audit checklist)

这十七条是交付前的硬门槛，每条都能在文件里找到落实位置：


| #  | 要求                                                                                                                                                                                                                       | 落在哪                                                  | 机器可查                                                      |
| -- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------- | ------------------------------------------------------------- |
| 1  | 保持原有剧情与对白；画幅由用户选定（16:9 横屏 / 9:16 竖屏）并写入视觉基准；每镜列齐八项                                                                                                                                     | Phase 2 画幅拍板；Phase 3 列头；Phase 4 台词逐字；`02_视觉基准.md` 画幅栏 | 台词覆盖率由 `check_prompts.py --source` 强制；画幅人工核对基准栏 |
| 2  | 专业拆镜与调度，禁怼脸说话、禁直视镜头特写                                                                                                                                                                                 | Phase 3 硬规则 1 + 拆镜语法；`references/03` 第 4 节    | `check_prompts.py` 扫忌讳机位措辞                             |
| 3  | 按场景图走位，不新增不移动固定物                                                                                                                                                                                           | Phase 1 场景条目"不可移动"；Phase 3 硬规则 2            | 人工比对 E 系列图与走位表                                     |
| 4  | 镜头数量与时长按叙事需要，给足动作/对白/反应时间                                                                                                                                                                           | Phase 3 计时公式；`references/04` 反应镜表              | `plan_segments.py` 输出时间轴                                 |
| 5  | 动作不得跨两条视频；每段收在已完成动作上                                                                                                                                                                                   | Phase 3 硬规则 3；结束状态定义                          | 人工核对相邻段首尾                                            |
| 6  | **参考图只在 `subject_definitions` 里引用一次**（文件名 + `<Picture N>` 同处，按定义顺序 1..k 编号）；正文（本段环境、各镜）一律只用 `<Subject N>`，可加短描述，**不重复文件名、不重复 Picture 号**；`<Picture N>` 只在该图确实是某镜帧锚点（首帧/关键帧/尾帧/构图锚）时才写进镜头
| 7  | 视觉基准与图像资产须依据剧情、时代、国家、民族、习俗、服饰，可联网                                                                                                                                                         | Phase 1B；Phase 2 依据表                                | 人工核对 `01B_考据笔记.md` 每条是否有"影响了什么"             |
| 8  | **每段提示词都必须挂场景资产并写场景段落**：`subject_definitions` 里至少一条 E 系列场景 Subject，`detailed_description` 里必有「本段环境」段，且每一镜都有背景/地面交代                                                    | Phase 2 场景板；Phase 4 场景规则                        | `check_prompts.py --require-scene` 强制                       |
| 9  | **机位写到哪里，场景板就要出到哪里，而且每一镜都要点名自己那块板**：分镜里出现"机位在门西侧""机位在人圈东北"这类绝对方位，就必须有一张同方位的取景板；每镜场景句写清机位方位、画左画右、脚下材质与光位，并点明所取板文件名。**机位还要收口**：成稿里每镜机位一律写成「机位同 Exx 板（该板朝向）＋取景关系（过谁的肩、取谁）」，同族内只许改高度、景别、越肩遮挡与焦段，**不改朝向**；要加反打或新朝向，先补板、再改分镜，禁止在分镜里写没有板支撑的绝对方位（否则文字的画左画右与参考图的画左画右互相打架） | Phase 2 的 2B；Phase 4 场景规则                         | `check_prompts.py --require-scene` 检查每镜是否点名本镜场景板 |
| 10 | **提示词文件名必须带本段视频时长（整数秒）**：`Sxx_标题_NNs.txt`，NN 与末镜收束句“镜头保持到本片 X.XX 秒处结束”一致                                                                                                      | Phase 4 命名规则；`references/01` 第 5 节               | `check_prompts.py` 比对文件名秒数与收束句时间码               |
| 11 | **剧本先行**：先出改编蓝图（每场人物目标、冲突点、入场→出场状态变化），再拆资产与分镜；**原著对白逐字不改不删**；可按剧情需要与视频表达新增对白、旁白，但不得违背人物性格、时代阶层与原著立场                                              | Phase 0；`references/06` 第 1、6、7 节                  | 人工核对 `00_改编蓝图.md` 场次表；新增内容逐条对照原著立场     |
| 12 | **旁白与声线**：背景优先演出；旁白为故事完整性服务，**不设硬性字数占比上限**，每条必须配可见动作；归属某角色的内心独白/回忆旁白，声线必须与该角色性别、年龄一致；全知旁白性别不限，但须在蓝图写明归属与声线                                              | Phase 0；`references/06` 第 3 节                        | 人工核对旁白表归属/声线列；`plan_segments.py` 仅统计占比作参考 |
| 13 | **表演与调度对齐**：每条关键台词有潜台词—眼神—微表情—身体动作—情绪转折对齐；站位说出人物关系与权力，不并排站桩                                                                                                         | Phase 2C；`references/07` 第 2 节                       | 人工核对台词-表演对齐表                                       |
| 14 | **动作编排与视觉决策**：动作场有地理图与蓄力—命中—恢复节奏；构图/光线/色彩/焦距落到具体画面；连续性（轴线、动作/视线匹配、状态交接、跨段一致）过清单                                                                     | Phase 2C；`references/07` 第 3、4、5 节                 | 人工核对连续性清单                                            |
| 15 | **素材文件名对账**：清单每条 A/E/P 登记落盘精确文件名；提示词在 `subject_definitions` 里照抄完整文件名（每张图一次，与 `<Picture N>` 同处），正文只用 `<Subject N>`，禁止按中文短名缩写重建；引用的 PNG 必须在 `assets/` 目录真实存在                                                                          | Phase 1 清单；Phase 4 引用规则；`references/01` 第 5 节 | `check_prompts.py` 对账 assets/ 目录，缺文件即报错            |
| 16 | **分场剧本必须落盘**：交付 `04_分场剧本.md`——13 场连续剧本，每场写场头（时空 / 在场 / 目标—冲突—状态变化）＋动作行＋逐字对白＋`〔Sxx〕` 段标；对白与提示词同源，不另写一份 | Phase 3；`04_分场剧本.md` | 与 `check_prompts.py --source` 的覆盖率互为校验；台词条数须与原文引号数对得上 |
| 17 | **时间轴骨架必须落盘**：交付 `05_时间轴骨架.md`——段级与镜级两套表（起止时间码 / 时长 / 台词字数与留白 / 25 秒上限余量 / 段间交接），数值与提示词 `At MM:SS.mmm`、文件名秒数同源 | Phase 3–4；`05_时间轴骨架.md` | 与 `prompts/Sxx_…_NNs.txt` 收束句逐段比对；总时长＝各段之和 |
| 18 | **生图提示词必须落盘**：每张 A/E/P 出图时把**发给模型的原文**逐字写入 `01C_资产生图提示词.md`（编号／落盘文件名／尺寸／参考图与 input_fidelity／完整提示词／废弃重出原因），与 `assets/` 一一对应；换版不覆盖旧提示词，成品图移入 `_备选/`。**用了参考图的条目另写三段**：参考图落盘文件＋`input_fidelity`、**参考图作用**（锁死哪些固定物/形制）、**本条只改**（机位搬到哪、朝哪看）、**本条不采信参考图**（哪些元素不许照搬进来——反打/贴墙机位必写，否则模型会把该留在摄影机背后的东西画进画面） | Phase 2 出图；`references/02` 第 5.5 节 | `check_assets.py` 对账 01C 与 assets/，并检查参考图三段说明 |

## Phases (do not skip or reorder)

### Phase 0 · 剧本改编蓝图（小说 → 场次）

拆资产之前先把戏立住：通读原文，产出 `00_改编蓝图.md`——核心设定（一句话故事、主题、叙述视角、人物弧光）、人物小传与关系网、场次序列表（戏剧功能 / 地点 / 在场人物 / 人物目标 / 冲突点 / 入场→出场状态 / 信息交代方式）、旁白分配表。

规则要点：

- **原著对话一字不改、不删不润色**；叙述、描写、心理、议论按四类散文规则转成动作、对手戏、反应、道具或旁白（`references/06` 第 2 节）。按剧情需要与视频表达，可以新增连接性对白、反应对白与旁白，但不得违背人物性格、时代阶层与原著立场（`references/06` 第 6 节）。
- **旁白为完整性服务，不设占比上限**：能演出的先演出；旁白承担时间跨度、私人判断、不可重演的回溯与画面交代不清的背景，每条配可见动作；归属某角色的内心独白/回忆旁白，声线与该角色性别、年龄一致（`references/06` 第 3 节）。
- **旁白强度先拍板（两种模式，布线完全不同）**：开工前问一句"旁白要兜底还是要交代"。
  - **兜底式**（默认）：能演的全演，旁白只补时间跨度、私人判断、不可回溯的往事，占比通常 10–20%。
  - **交代式**（用户要求"把背景、人物关系、前因后果讲清楚"时）：旁白成为主要交代通道，占比可到 30–35%；规则是**一段只讲一件事**（家境／前史／某封信／某桩婚事）、**旁白压在可见动作上**（不配空镜）、**交代完立刻演一镜**（旁白说"把他送上商船"，下一镜就是提箱子的背影）、**旁白只给事实不给结论**（"他赚了点钱"，不说"这家人真势利"）。
  - 交代式会让片长涨 10–15%、段数多出 2–4 段（每多一件要说清的事，就要多一个"交代段"），**动笔前把新片长与新段数报给用户**，别做完 35 条才发现他只想要 8 分钟。详见 `references/06` 第 3.6 节。
- 背景信息随冲突分次给出，不集中倾倒；每场有人物互动与 business，禁止并排站桩（`references/06` 第 4、5 节）。
- 蓝图经用户确认场次与人物关系后，再进 Phase 1；分镜阶段不临时加戏。

Method: `references/06-screenplay-adaptation.md`.

### Phase 1 · Text breakdown and asset inventory

Read the full text once, then produce `01_资产清单.md`:

1. **Characters**: start each entry with an **identity coordinate** (ethnicity / religion / class / language and accent / age / sex), then bone structure and complexion derived from it, then age, sex, build, hair, facial features (never drop a defining trait such as a wound, blindness, a missing eye), costume (researched to the period and class, never invented), carried objects, and behavioural rules (personal distance, whether eye contact with superiors is allowed).
2. **Scenes**: fixed objects (gate, wall, post, woodpile, shopfront) plus the **spatial layout** (who stands where, which way the gate opens, how many people fit). Mark fixed objects as immovable.
3. **Props**: any object that is picked up, handed over, displayed or damaged in the story becomes its own entry.
4. Number everything: `A01…` characters, `E01…` scenes, `P01…` props, each with 3–6 **visual anchors** that all later images and prompts must cite verbatim; each entry also carries a **落盘文件** field for the exact PNG basename, filled once the board is rendered.
5. Build a **blocking map**: define a main action axis (e.g. square ↔ gateway) and write each character's habitual position and facing.
6. **Filename reconciliation**: once assets are rendered, backfill the exact basenames into the inventory; Phase 4 prompts copy that name verbatim — never rebuild a shortened filename from the Chinese label. The checker reconciles every referenced PNG against `assets/`.

人物、场景、道具一律从 Phase 0 蓝图的场次表提取；走位坐标依据场次关系张力设计。Method: `references/01-asset-breakdown.md`；改编规则见 `references/06-screenplay-adaptation.md`.

### Phase 1B · 时代考据（必须联网检索）

**基准不能凭印象定，必须从文本里推导出来。** 从正文提取时间、地域、国家、民族、阶层、信仰、职业，逐项检索后写成 `01B_考据笔记.md`，再据此反推视觉基准。

必查项（含**照明与电气化**一条，见下）：


| 项             | 查什么                                                   | 例                                        |
| -------------- | -------------------------------------------------------- | ----------------------------------------- |
| 年代与政权     | 具体年份区间、当时的行政/警察/军制                       | 1880s 俄国地方警察的制服色与帽徽          |
| 地域气候       | 纬度、季节、日照角度、尘土/雨雪/湿度                     | 正午顶光 vs 阴天散射，直接决定布光        |
| 民族与阶层     | 主体民族、少数族群、贫富差、城乡差                       | 小市民 vs 农民 vs 公务员的衣着分层        |
| 服饰形制       | 领型、扣位、长度、鞋型、头饰，**附带"当时还没有什么"**   | 俄式偏领衣 vs 西装衬衫；无拉链、无尼龙    |
| 器物建筑       | 材质、工艺、门窗、屋顶、车具                             | 原木墙体与雕花窗框，而非西部式店铺前廊    |
| **照明与电气化** | **当时用什么光源、有没有电、燃料是什么**；国家与城市差极大，必须查到"这类人家在**这一年、这个阶层**用不用得上电灯" | 1883 年法国勒阿弗尔小职员家：煤油灯；电灯要到 1900s 后进普通住宅 |
| 习俗禁忌       | 称谓、礼节、身体语言、何物不可出现                       | 脱帽礼节、当面划十字、不能跨门槛          |
| 影像传统       | 该题材/该地域有哪些经典影片的影像语言可参照              | 苏联 1970s 电影厂胶片感、东欧新浪潮的灰调 |
| 族群形貌       | 骨相、肤色、发质、眼型、体毛，用于统一全组人物的面部基调 | 东斯拉夫：颧骨高、眼窝深、浅褐发          |
| 语言与口音     | 语速、句长、称谓、阶层用词差异                           | 官腔短句 vs 市井长句抢话                  |
| 礼节与身体语言 | 站距、鞠躬、能否对视、手势                               | 下级不直视上级；见面划十字                |
| 色彩与符号禁忌 | 服色、丧喜用色、宗教符号能否作装饰                       | 白为丧色不可作喜服；十字架不可当花纹      |

检索用 `WebSearch`，需要细节（制服条例、农具图样、建筑细部）时用 `WebFetch` 打开具体页面或博物馆/档案馆条目。检索词建议用**当地语言 + 年代**（如 `1880-е полицейский мундир`、`1880s Russian izba interior`），命中率远高于中文转译。

**判定标准**：每条考据都要能回答"这条信息改了我的哪张图、哪个细节"。答不出来的，说明它不是考据而是背景资料，别记录。

**照明专条（最容易穿帮）**：年代早于 1900s 的题材，先答三个问题——
1. 这个国家/城市这一年有电灯吗？电灯是**展场、剧院、大道、豪宅**的稀罕物，还是进了普通住宅？（法国：1878 巴黎世博弧光灯、1889 世博大规模亮相，家庭普及要到 1900s–1920s）
2. 这户人家的**阶层**用得起什么？煤油灯（1860s 后在平民家普及）、煤气灯（要接市政管道按表收费，小职员家常常不装）、蜡烛。
3. 灯具的**形制**是什么？油灯必须有油壶、玻璃烟囱与**扁平上尖的火焰**；电灯的灯泡、灯口、电线、拉线开关、插座、天花接线盒一律不许出现。

判定口径：**灯罩里必须能看见一片火焰，而不是一个发光的球**——"形制是油灯、光源像灯泡"是最常见的一种穿帮，图像与提示词两头都要卡。

### Phase 2 · Visual baseline and image assets

**基准是考据的结论，不是审美偏好。** `02_视觉基准.md` 的每一项都要能指向 `01B_考据笔记.md` 里的依据：

**画幅先拍板（进 Phase 2 的前置决定）**：由用户在 **16:9 横屏** 与 **9:16 竖屏** 之间选定，写入 `02_视觉基准.md` 画幅栏；画幅未定，不开始出图。画幅决定构图取向、人物板与场景板的画幅尺寸，全片锁定，不在中途改。横屏按 1536×1024 类横向构图，竖屏按 1024×1536 类纵向构图；道具板仍为竖幅抠图用。


| 基准项       | 依据来源                                               |
| ------------ | ------------------------------------------------------ |
| 影调与色偏   | 地域气候（黄尘/湿冷/雪原）+ 该题材的影像传统           |
| 片基与颗粒   | 时代对应的胶片工艺与后期习惯                           |
| 布光         | 纬度与季节决定的日照角度、室内开窗方式                 |
| 服装主色     | 当时染料与阶层用色规定（很多颜色是身份标志，不能乱给） |
| 画幅与镜头感 | 参照影片的常用焦段与构图习惯                           |

定完基准再出图，之后每张图复用、不逐张改调。


| Asset                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     | Count           | Frame                                   | Mandatory constraints                                                                                                                                                                                                                                                                                                                                                                         |
| ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------- | --------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Character sheet（人物设定板）**——人物只出这一张，**不再出单独的定妆照**                                                                                                                                                                                                                                                                                                                                                                                                                                                               | 1 per character | 按基准画幅：横屏 1536×1024（实得 1881×1254）／竖屏 1024×1536 | 左 1/3 一张超大高清**正面**面部特写（脸正对镜头、不侧脸不偏头、鼻梁居中、双耳对称、双眼平视，不看镜头以外的勾引性姿态）；**完整头部入画**：帽顶/发顶到下颌、含颈与领口，四周留空，绝不裁切帽顶、帽檐、耳朵、下巴；右 2/3 并排三张**完整全身**站姿视图：Front / Profile / Back，等高、肩线齐平、脚底同一水平线、头顶到鞋底不裁切；**九头身**；三视图的扣位、领章镶边、帽徽、伤口、配饰完全一致 |
| **场景板的环境密度要求（缺了必退化成纯色壁纸）**：一张合格场景板必须同时具备五类固定物——① **一栋实建筑**（木屋/铺面/仓房的横板牆、屋檐、门窗、护窗板，占画面一侧或中景）；② **可读的纵深**（成排铺面走道、土路车辙、巷道消失点，不是一片空场）；③ **近景杂物**（木桶、柳条筐、麻袋、破木车轮、柴堆、陶罐，至少两样，压住画面一角）；④ **一株植被**（歪脖老榆树或白桦）；⑤ **地面痕迹**（车辙、水洼、踩踏泥泞、干草木屑）与**远景地标**（教堂钟楼、烟囱、矮屋天际线）。只有地面＋天空、四周什么都没有的"空旷广场"直接判不合格重出。 |                 |                                         |                                                                                                                                                                                                                                                                                                                                                                                               |

| Scene plate | **两级，缺一不可**：① 定场板 1 per 实际演出场地，不是 1 per 地点名（同一地点里地面、背景、光位不同的区域要分开出图，如门外土场人圈、门口本体、院内柴垛、广场空场）；② **机位取景板 1 per 机位方位族**（同一片实景的每个机位/朝向各出一张，见 2B） | 按基准画幅：横屏 1536×1024／竖屏 1024×1536 | 无人物、无动物、固定物不动、无现代物件；且信息量要够当背景用：**地面材质与纹理、背景固定物、画面左/右各是什么、纵深层次、天空占比、光位与影长短**，缺一样就退化成壁纸 |
| Prop plate | 1 per prop | 1536×2304 portrait | Neutral seamless backdrop for easy cut-out |

Generation order: **produce one lead-character sheet → get user sign-off → then batch**. When batching, pass the approved sheet（或该角色已通过的参考图）as `image1` to anchor colour, costume and face; consistency improves markedly.

**人物设定板的固定写法**（实测最稳，缺一条版面就跑偏）：

1. 版面用「左侧三分之一 / 右侧三分之二」两个分区说清楚，并加一句"不要把画面拼成四张同样的图"——否则模型会把整张图复制成四张。
2. 左 1/3 特写要写"**完全正面、头部端正、鼻梁居中、双耳对称、双眼平视**，脸占满这三分之一的高度，但**完整头部（帽顶/发顶到下颌含颈部与领口）必须全部进画、四周留白、不得裁切**"，并要求皮肤纹理、胡茬、眼袋、疤痕清楚。**侧脸、仰头、裁掉帽顶或下巴一律退回重出**——四视图的面部特写是给后续生成当"正脸锚"用的，必须是正视图。
3. 右 2/3 写"并排三张、等高、肩线齐平、脚底落在同一条水平线上、从头顶到鞋底完整进画不裁切"，三张分别是 front / profile / back。
4. 比例写"九头身：头高只占全身高度九分之一、颈与腿拉长、肩宽约两个头高"——不写数字，模型会画成七头身的写实比例。
5. 服装与不可丢失特征逐项列全（大衣色、领章镶边、帽徽、伤口、配饰），并加"三张全身图的扣位/镶边/帽徽/伤口必须完全一致。"
6. 背景统一为**灰白无缝影棚底**（浅灰白到近白，`#E8E8E8`–`#F2F2F2`，不许带青、绿、蓝倾向），脚下极淡接地投影；禁忌写全：无文字、无标注、无分栏线、无边框、不多出第四个人、不裁掉头顶或鞋底。

### 2B · 场景板先于提示词（最重要的一条执行顺序）

成片出现"一圈人站在纯色底前"这类事故，根因几乎永远是**场景板没出齐、或出了却没挂进提示词**。因为人物设定板、道具板全是灰白无缝影棚底，模型看不到实景时会拿那块底当背景；而 H3 每段独立生成、不带上下文，上一段的环境信息一点也带不过来。

所以顺序是死的：**先把每段的演出场地都出好场景板 → 再写提示词 → 每段都把场景板挂上**。五条落地要求：

1. 场景板按"实际演出场地"切，不按地点名切。一个广场可以拆成：空场全景、门外人圈近景、门口本体、院内柴垛、风起时的空场——地面和光位不同就得分开出。
2. 场景板的信息量要够撑住背景：地面材质与纹理、背景固定物及其方位、纵深层次、天空占比、光位与影长，五样齐全，缺一样渲染出来就是一块壁纸。
3. 人物定妆照只负责人物，永远不要指望它提供背景。
4. **机位族也要各出一张取景板。** 定场板只交代"这地方长什么样"，不交代"这一镜画左画右是什么"；分镜里一旦写了绝对方位（"机位在木柴场门西侧""机位在人圈东北"），就说明这一镜的视线方向与定场板不同，必须有一张同方位的板。做法：把全片镜头的机位逐条抽出来，按方位聚族（例：门口东侧朝西 / 门口西侧朝东 / 人圈南缘朝北 / 人圈东缘朝西 / 人圈西南朝东北 / 人圈北缘朝南 / 人圈东北朝西南 / 广场西南角沿主轴 / 广场东侧高位俯拍），一族一张，编号接在定场板之后（E06、E07…）。
5. 取景板的生成提示词固定五段式，一张只搬机位、不动固定物：**同一处实景 + 只把机位搬到 X、镜头朝 Y 看 + 逐项列举必须保持的固定物 + 新视角应有的内容（画左是什么、画右是什么、纵深几层、光位与影长朝哪压）+ 画幅禁忌（横幅、无人物、无动物、无现代物件、无文字、无水印）**。以定场板为参考图（走支持参考图入参的图生图/参考生成通道；纯文生图不带参考图，不能用于母板派生），同批生成后逐张比对：栅栏条径、门扇外撇角度、门柱柱头凿痕、地面车辙位置必须一致，不一致就重出那一张，不要凑合。

7. **边出边记提示词。** 每出一张，就把发给模型的原文抄进 `01C_资产生图提示词.md` 对应条目——包括负面清单、尺寸、参考图与 fidelity。**不要等图全出完再凭记忆补**：禁忌句和光位句最容易漏，而恰恰是它们决定了下一版会不会重犯。重出时旧条款原样留着、只加"废弃原因"，成品移入 `_备选/`。

6. **机位写"族内偏移"，不写新方位。** 定场板与取景板出齐之后，分镜里的机位一律写成「机位同 Exx 板（朝向与画左画右照该板）＋本镜只改高度/景别/越肩」。实测教训：一旦某镜写了与板不同的朝向（例：板是"摊子西侧朝东"，镜头写"在他右后方朝西北"），提示词的画左画右就和参考图相反，模型只能二选一，背景必然漂。确实需要反打，就回上一步补一张同方位板。落地做法：写分镜时给每镜只留三个自由度——高度、景别、谁挡前景；朝向由板决定。

More: `references/02-image-pipeline.md` 第 4 节反例表。

Prompt skeletons, derivation cases for different eras/regions, a counter-example blacklist and acceptance criteria: `references/02-image-pipeline.md`.

### Phase 2C · 导演工作台本（剧本 → 视听决策）

蓝图、基准与场景板齐备后，进入导演层：产出 `02C_导演工作台本.md`，把剧本拆成可执行的视听决策——表演与调度对齐、动作编排与运镜、视觉语言与连续性。**Phase 3 分镜只执行本层决策，不在分镜阶段临时发明视听设计。**

规则要点：

- **定调先行**：全片视听姿态、五锚点（主情绪 / 视觉母题 / 锚点道具 / 转折 / 收尾画面）、运镜方言一次锁定，场次不偏离。
- **台词-表演对齐**：每条关键台词填潜台词、眼神、微表情、身体动作、情绪转折；微表演先建立完整情绪再压住八成，只从肩颈僵硬、半拍停顿、伸手又收回里漏出来。
- **调度即欲望编排**：靠近/退开、环绕、跨越边界、静与动；站位在台词之前说出冲突与权力关系。
- **动作场先画地理图**：主角位置、威胁方向、退路、决断方向；按蓄力—命中—恢复编排，3–8 个动作为一组、组间留 reset；空间关系剪影可读。
- **镜头职责与细节**：每镜占三职责（改情绪 / 推进动作 / 加压）至少一项；三细节（环境压力 / 身体微动作 / 母题锚点）齐备；运镜必须回答"这一刻什么变了"。
- **连续性清单**：180° 轴线、动作/视线/出入画匹配、段间状态交接（服装、伤妆、手中物、站位）、跨段色彩光线一致。

Method: `references/07-directing.md`.

### Phase 3 · Director's storyboard (Chinese first, prompts later)

**画幅按 Phase 2 拍板结果执行**：16:9 横屏或 9:16 竖屏，构图、景别取舍与人物板/场景板画幅与之对齐，不混用；具体比例与交付分辨率以 `02_视觉基准.md` 画幅栏为准。

每场先按 Phase 0 蓝图填戏剧功能与人物目标，再拆镜头；动作列只写蓝图里已有的 business，不在分镜阶段临时加戏。

逐镜列九项，顺序与名称固定，不得增删改名：

`# / 景别 / 机位 / 角色与场景资产编号 / 起始位置 / 动作 / 对白 / 预计时长 / 结束状态`


| 列                 | 写法要求                                                                                                                                                                                                           |
| ------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 景别               | 远景 / 全景 / 中全景 / 中景 / 中近景 / 近景 / 特写（特写仅限道具与手部，不给人脸）                                                                                                                                 |
| 机位               | 越肩 / 侧 90° / 侧 45° / 侧背 / 俯拍 / ‌推/拉镜头‌/摇镜头‌/移镜/跟镜头‌/升降/悬空镜头‌/仰拍 + 高度 + **绝对方位与朝向**（"机位在门口东侧、与门柱齐平，朝西偏北"）＋视线与光轴夹角；末尾标出本镜取哪块机位板 |
| 角色与场景资产编号 | `A01 · A03 · E02` 这样引用，只用清单里已定义的编号                                                                                                                                                               |
| 起始位置           | 必须落在走位坐标表上（哪个方位、离谁几步、面朝哪）                                                                                                                                                                 |
| 动作               | 可拍的具体行为，不写心理活动                                                                                                                                                                                       |
| 对白               | 原文一字不改；无台词写 `—`                                                                                                                                                                                        |
| 预计时长           | 按下方公式算出的秒数                                                                                                                                                                                               |
| 结束状态           | 本镜收在一个可见的完成状态上（手已放下、门已关、人已转身）                                                                                                                                                         |

**三条硬规则**：

1. **禁怼脸、禁正对镜头说话、禁直视镜头的面部特写。** 机位只用越肩、侧 90°、侧 45°、侧背，并标注视线与光轴夹角 ≥20°。需要正面信息时改拍手部、道具、脚下、背影。（此禁令只管**视频分镜机位**；人物设定板是静止资产，其左格面部特写必须是正视图，两者不冲突。）
2. **按场景图走位。** 走位坐标表必须从 E 系列的实景图推导（谁在东、门朝哪开、几步能走到），不得新增或移动固定物；每个镜头的"起始位置"都要能在这张坐标表上指出落点。
3. **动作不得跨段。** 每段收在一个已完成的动作上，下一段从同一站位切镜；禁止"前半段扑过去、后半段手已在狗腿上"这种切法。

**拆镜语法**（避免全片正反打）：每个叙事节拍按"主镜 + 反应镜 + 插入镜"配比，而不是一句台词一个正反打。


| 镜型   | 作用                           | 例                               |
| ------ | ------------------------------ | -------------------------------- |
| 主镜   | 交代动作与空间关系             | 侧 90° 中景，赫留金扑倒扣住狗腿 |
| 反应镜 | 给听者的脸或身体反应，推动情绪 | 越肩中近景，警官眉尾动了一下     |
| 插入镜 | 用物件替人物说话               | 微距特写血指、铜扣、靴底         |

同一段里连续两个以上主镜，中间必须插一个反应镜或插入镜；连续三句以上台词，至少换一次景别或角度。

**时长**：台词时长 = `字数 ÷ 语速 + 1.2`，中文 4.3–5.0 字/秒，最短 2 秒；无台词镜头按表演需要 2–6 秒。**每段至少给反应留 3 秒**——说完一句话立刻切走，观众来不及反应。单段上限默认 **25 秒**，按剧情与对话的自然断点切分，不追平均。

**拆段补拍**：一段台词/旁白实在压不进上限时，可把话拆到独立补拍段，后期剪辑接在一起；拆点落在句末或动作完成处，不劈半句台词、不劈进行中的动作。两段必须像同一台机器连续拍出：复用同一套人物板（A）、场景板（E）、道具板（P）编号与锚点，人物外形、场景光位与天气、道具状态、机位景别与声线连续一致；补拍段标注"接续段"，起幅匹配主段结束状态（详见 `references/04-duration-planning.md` 第 3.1 节）。

Details: `references/04-duration-planning.md`.

### 3.5 · 分场剧本与时间轴骨架（与分镜表同一数据源）

分镜表定稿后，从**同一份镜头数据**再渲染两份可执行文档，不另写第二份真相：

- **`04_分场剧本.md`**：按场次连续的剧本正文。每场一个场头——场号 + 时空（内/外景、地点、时间）+ 在场人物 + 场次功能 / 冲突点 / 状态变化；正文用动作行（取自分镜的「动作 / 结束状态」）＋逐字对白，每个生成单元的起头插 `〔Sxx · 标题〕（时长／镜数）` 段标，便于对词、配音与剪辑按段核对。对白直接取自分镜数据，不重抄、不润色。
- **`05_时间轴骨架.md`**：段级表（段号 / 标题 / 全片起止时间码 / 时长 / 镜数 / 台词字数 / 台词估算 / 无台词留白）＋镜级表（镜号 / 起止 / 时长 / 景别 / 台词字数 / 动作）＋上限余量表＋段间交接表。时间码由逐镜时长累计，与提示词 `At MM:SS.mmm`、文件名的 `NNs` 完全同源。

落实要求：
1. 三份文档（03 表 / 04 剧本 / 05 骨架）与 `prompts/` 由同一份镜头数据渲染；任何改动先改数据源再重渲染，禁止手改其中一份。
2. 04 的台词条数按镜头内发声计；与原文引号条数的差异（长台词拆镜）要在 04 里注明。
3. 05 的总时长必须等于各段时长之和，也等于最后一条提示词的收束句时间码。

### Phase 4 · H3 prompts (Ref2VA six sections) plus validation

**正文一律写中文**，便于用户直接校对与修改。只有技术记号保留英文，因为它们必须是固定字面值：


| 保留英文的部分                           | 原因                                                                                                                           |
| ---------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| 六个字段名                               | H3 按字面值解析字段                                                                                                            |
| `<Subject N>` `<Picture N>` `<d>` `</d>` | 标签是记号，不是文字                                                                                                           |
| 保留度取值 `fully_preserved` 等          | 规范固定枚举                                                                                                                   |
| 切点 `At MM:SS.mmm,`                     | 时间码格式由机器读取                                                                                                           |
| 风格首句与环境声段                       | 英文识别率高于中文，且供校验器使用；按官方 `ref-en.txt`，`overall_soundscape` 整段用 1–4 句英文，只写环境声/物理声/非语言人声 |

One file per clip, fixed section order: `subject_definitions` → `summary` → `retention_analysis` → `detailed_description` → `overall_soundscape` → `non_diegetic_music`.

Non-negotiables:

- Define `<Subject N>` before use and name the source image file
- **人物参考只挂设定板一张**：每个角色 `subject_definitions` 里只出现一张 `A0x_…_四视图.png`（不再有单独的定妆照）；状态变化（脱大衣、搭大衣等）才另挂一张状态图。同一段里一个角色出现两次同一张图，沿用同一 `<Picture N>`，复述时在文件名后补回同一标签
- **图片标签（口径 A：定义处一次，正文只用 `<Subject N>`）**：文件名与 `<Picture N>` 只在 `subject_definitions` 那条定义里出现一次，按定义顺序从 1 递增；正文（「本段环境」、各镜）**一律只写 `<Subject N>`**，可加短描述（`<Subject 2>（父亲）`），不再重复文件名与 Picture 号。理由是官方 §2.2 只要求在定义里引用出处、§5.3 要求后续镜头沿用标签不再重述，而 `<Picture N>` 的语义是**帧锚点**——撒在每句复述里会被当成"这张图是这一镜的锚帧"。只有该图真是首帧/关键帧/尾帧时才在镜头里写 `the shot begins from <Picture 1>`
- `[Shot 1]` carries no timestamp; later shots use `[Shot N] At MM:SS.mmm,`, strictly increasing and within duration
- Dialogue always `<d>[Chinese] verbatim text</d>`, punctuation normalised only; newly added dialogue follows the character's voice and the baseline setting
- **旁白声线写进提示词**：每条旁白/画外音在 `detailed_description` 里先标明归属与声线（性别、年龄段、音色，如"男性少年，清亮偏细的少年音"）；归属某角色的内心独白必须用该角色的性别年龄声线，全知旁白按蓝图选定的声线，不让模型自由配声
- **每段必须有场景资产**：`subject_definitions` 里至少一条 `<Subject N> 是场景（E0x …）`，紧跟对应 `Exx_*.png` 与 `<Picture N>`，并把该场景的空间、固定物、地面材质、光位、天空占比写全；该条目末尾固定加一句「人物条目只提供人物形貌与服装，背景一律取本场景条目，不得保留任何灰白影棚无缝底」
- **每段必须有场景段落**：`detailed_description` 在风格句之后、「[Shot 1]」之前插入一段「本段环境：…」，写清本段所处场地、本段用了哪几块机位板（文件名＋`<Subject N>`）、这一套固定物有哪些、切换镜头只换机位不改固定物与光位；同一段内环境不变，就不要在每镜重复整段描述
- **每一镜都要点名本镜场景板并写清取景关系**：镜头正文末尾写一句「本镜场景取 `Exx_….png`（`<Subject N>`）：机位在 <绝对方位与朝向>；画面左侧…，右侧…，中景…；脚下…；<光位与影长>。」——四个要素缺一不可：① 板文件名与 Subject，② 机位方位与朝向，③ 画左/画右/中景各是什么，④ 地面材质与光位。只写一句通用的"背景是栅栏与门洞，脚下土黄"不算数：那句话对任何机位都成立，模型只能自己编背景
- **画面左/右要跟着机位方位变**：同一段里机位从南缘移到西南角，画左画右的内容必须跟着换（南缘朝北时栅栏横贯背景、画右是门东侧门柱；西南朝东北时门与栅栏斜切入画右）。全段共用一句"人物身后是栅栏与门洞"是失败信号
- **Kill the score**: set `non_diegetic_music` to `N/A` plus the English exclusion sentence (official uses `N/A` for no-music cases); keep `overall_soundscape` purely ambience — do not park the exclusion sentence there
- **文件名带时长**：每条提示词存为 `Sxx_标题_NNs.txt`，`NN` 是本段视频时长取整秒（由末镜收束句的时间码四舍五入得出，如 `S03_护窗板推开_12s.txt`）。改名时连同时长核对，文件名与收束句不一致按校验失败处理
- Close the last shot with `镜头保持到本片 X.XX 秒处结束。`

Chinese writing template, field-by-field wording and the optional English version: `references/03-h3-prompt-spec.md`.

**官方口径优先**：字段名（`subject_definitions` / `summary` / `retention_analysis` / `detailed_description` / `overall_soundscape` / `non_diegetic_music`）、参考标签规则（`<Picture N>` / `<Video N>` / `<Audio N>` 的一致性）与 Ref2VA 的六段式重写格式，以 MiniMax 官方 skill **`h3-prompt-writing`** 为准——它装在同级目录 `h3-prompt-writing/`（`SKILL.md`，配套 `references/ref-en.txt` 为全能参考六段式全文、`references/base-en.txt` 为文生/图生/首尾帧结构）。本 skill 只补短剧层面的东西（拆镜、时长公式、资产、场景板），两者冲突时以 h3-prompt-writing 的字段与标签规则为准。

## Scripts

```bash
# Scaffold a project (folders + inventory, blocking and baseline templates)
python3 scripts/init_story_project.py <project-dir>

# Pack a beat sheet into clips under the duration ceiling
# 节拍类型：台=人物对白，旁=旁白，动=动作；脚本统计旁白占比作参考，不设默认上限
python3 scripts/plan_segments.py <beats.tsv> --max 25 --rate 4.3

# Validate a prompt folder: section order, timeline, dialogue coverage, scene paragraph,
# per-shot scene plate + left/right framing, no-score, no on-axis delivery,
# speaker-ID order, dialogue-fits-shot, electric-light anachronism
python3 scripts/check_prompts.py <prompt-dir> --source <novel.txt> --max 25 --require-scene
# 语速基准默认 5.0 字/秒；沉郁表演给 4.3，念信/快嘴给 5.4
python3 scripts/check_prompts.py <prompt-dir> --rate 4.3 --require-full --strict

# Reconcile 01C_资产生图提示词.md with assets/: every shipped image needs a prompt entry
python3 scripts/check_assets.py <project-dir>
```

`check_prompts.py` 同时认中文末镜收束句与英文 `holds through to the end`，两种正文都能校验；它比对原文每一条引号台词，**缺一句即报错**，这是"不删改原著"的唯一可靠保障。

它现在还会查四件容易漏的事：

| 检查 | 触发 | 修法 |
|---|---|---|
| 说话人编号 | `（Sx）` 未按首次发声顺序 1..n 递增 | 不要手写编号，让渲染脚本按声源自排 |
| 单镜台词超长 | 本镜 `<d>` 字数按语速算出的时长超过镜长 1.5 秒以上 | 加镜长，或把这句拆到下一镜 |
| 电灯穿帮 | 出现"电灯/灯泡/白炽灯"且上文没有否定词 | 改成煤油灯并写明火焰形制，或注明年代依据 |
| 场景板/画左画右 | 每镜必须点名本镜取景板，并写清画左画右 | 按机位族重写该镜场景句 |

`check_assets.py` 管另一半：`assets/` 里每张成品图（不含 `_备选/`）都要在 `01C_资产生图提示词.md` 有条目，条目里要有落盘文件名、尺寸、参考图、**非空提示词正文**；`01_资产清单.md` 提到的每个 `.png` 也要真实存在（废稿放 `_备选/` 视为正常）。它抓的就是"图出了、提示词没记"这种事后无法补救的漏。

### 单源渲染（避免"两份手写真相"）

03 分镜表 / 04 分场剧本 / 05 时间轴 / prompts 必须从**同一份镜头数据**渲染，禁止手改其中任何一份。实测最省事的结构：

```
<project>/
├── _build/
│   ├── registry.py     # A/E/P 编号 → 唯一文件名 + 定义句 + 保留度短句
│   ├── seg_a.py …      # 每段：标题/场次/环境/摘要/环境声/镜头数组（含时长与 <d> 正文）
│   └── build.py        # 校验 → 规范化机位 → 自动编号 → 渲染四处产物
```

改片长、改台词、加旁白、对调段序，全在 `_build/` 里改一次再重跑；四处产物与文件名里的秒数会一起变。手改任何一处，下一次重渲染就会被覆盖——这正是它该有的行为。

## Deliverables

```
<project>/
├── 00_改编蓝图.md          核心设定 / 人物小传与关系网 / 场次序列表 / 旁白分配表（含归属与声线）
├── 01_资产清单.md          characters / scenes / props + numbers + anchors + blocking
├── 01B_考据笔记.md         年代/地域/民族/服饰/器物/习俗/影像传统 + 每条改动了什么
├── 01C_资产生图提示词.md   每张 A/E/P 的逐字出图提示词（尺寸/参考图/fidelity/废弃重出记录），与 assets/ 文件名一一对应
├── 02_视觉基准.md          baseline derived from the research notes, never re-tuned
├── 02C_导演工作台本.md     定调 / 台词-表演对齐表 / 动作编排 / 视觉决策 / 连续性清单
├── 03_导演分镜表.md        nine-column shot table（只执行工作台本决策）
├── 04_分场剧本.md          13 场连续剧本：场头（时空/在场/目标—冲突—状态）+ 动作行 + 逐字对白 + 〔Sxx〕段标
├── 05_时间轴骨架.md        段级与镜级起止时间码、时长、台词字数与留白、25 s 余量、段间交接
├── assets/                 A/E/P named images
├── prompts/                S01_标题_11s.txt … Sxx_标题_17s.txt，一段一个文件（中文正文），文件名必须带本段时长秒数
├── _build/                 （可选，推荐）镜头数据 + 渲染脚本，03/04/05/prompts 由它一次生成
└── 原文_校对.txt            （可选）按段落归一、引号完整的原文，供 --source 逐句比对
```

**段号约定**：正段用 `S01…Sxx`；**插入段或拆段**用后缀 `S01b`、`S04b`，插在被插段的后面、后续段号不动——这样分镜表、导演台本、资产清单里已有的段号引用不会全盘作废。后缀段与主段共用同一套 A/E/P 板，并在提示词里注明"接续/插入"关系。

## Common failure modes

- Costume colour drifts between portrait and turnaround → anchor with the portrait as `image1` and forbid the grade from touching the garment
- Scene plate comes out as a narrow street between buildings → state "open space, sky occupies the upper third"
- Finished clips carry background music → check whether instruments were written into `non_diegetic_music`
- **成片背景是一块纯色/灰白影棚底，人物像站在幕布前** → 段内没挂 E 系列场景图，或挂了但人物设定板的灰白底权重压过它：先补齐该场地的场景板，把场景 Subject 写进 `subject_definitions` 并加「背景一律取本场景条目」，在「本段环境」首句写"背景为实景，不得出现纯色无缝底"；仍不行就把场景图提到 `<Picture 1>` 位置
- 场景板只有一张"大门正面"就够用了 → 不够，而且要分成两级：定场板按实际演出场地出（门外土场、门口本体、院内、风起后的空场各一张），机位取景板按机位方位族出（门东侧朝西、门西侧朝东、圈南朝北、圈东朝西、圈西南朝东北、圈北朝南、圈东北朝西南、广场主轴、高位俯拍各一张）
- 分镜里写着"机位在木柴场门西侧"，素材里却没有门西侧的板 → 这一镜的取景关系无图可依，模型只能凭空造背景。凡是分镜写出的绝对方位，都要有对应的取景板；没有就先补板，再写提示词
- 每镜的背景句都是同一句"人物身后是栅栏与门洞，脚下土黄带浮土" → 这是通稿，对南缘、东缘、西南角、反向机位全都成立，等于没写。必须按机位族分写画左画右，并把本镜所取的板文件名写进句子
- 取景板与原定场板固定物对不上（门扇外撇角度变了、柴垛位置挪了）→ 这些板会被当成不同场地，剪在一起就穿帮；重出不对的那张，不要靠文字去"修"
- **分镜里的朝向与取景板的朝向打架**（板是"摊子西侧朝东"，镜头写"在他右后方朝西北"）→ 提示词写的画左画右与参考图相反，模型只能二选一，背景必漂。修法不是改文字，而是**把机位收口**：每镜只留高度/景别/越肩三个自由度，朝向照板；真要反打就补板
- **插入/对调段之后时序倒了**（例：先念了第二封信、后讲第一封信）→ 加旁白、拆段、换顺序时，把全片旁白按播放顺序通读一遍，专查"因果链"：前史→第一封信→第二封信→十年→婚事→出行，不能只看单段通不通
- **手写的说话人编号在插入旁白后串号**（旁白和母亲都占 S1）→ 不要手写 `(S1)(S2)`；由渲染脚本按"旁白/内心独白算一个声源、每个角色各一个"在本段内按首次发声顺序自动生成，`check_prompts.py` 会查编号是否按 1..n 递增
- **一镜的台词塞不进这一镜的时长**（4.5 秒的镜头里放了两句共 6 秒的话）→ 每镜台词按 `字数÷语速+余量` 单独核一遍，超了就加时长或把这句拆到下一镜；不要靠"整段没超 25 秒"蒙过去
- **图出了却没记提示词** → 想改一处颜色只能重写一条，脸就变了；或换模型后无法判断差异来自哪。出图当次就抄进 `01C`，不要事后补
- **只记"精简版"提示词**（省掉负面清单与尺寸）→ 重出时把已经修掉的老毛病又放回来（例：19 世纪室内出现电灯）
- Dialogue silently trimmed → run the coverage check instead of trusting a read-through
- **分场剧本与分镜表对不上、时间轴与提示词时长不一致** → 出现了第二份手写真相。03/04/05 与 prompts 必须从同一份镜头数据渲染，改数据源后整体重出
- **旁白配成了与叙述者相反性别的声音** → 蓝图旁白表漏填归属与声线；第一人称回忆体必须登记为视角人物本人的性别年龄声线，提示词旁白句先标声线再写台词
- **画幅临时在横屏竖屏之间摇摆** → Phase 2 未先拍板；先让用户选定 16:9 / 9:16 并写进视觉基准，再出图
- 基准靠"看着像"定出来 → 回头查 `01B_考据笔记.md`，答不出依据的项就是瞎猜
- 服饰出现当时还不存在的东西（拉链、尼龙、机缝明线）→ 考据时先查"当时没有什么"
- 一群人长相像同一个模子刻的 → 缺"族群形貌"统一项；反过来，把族群特征画成漫画也是错的，用骨相与发质，不用夸张五官
- **背景全靠旁白倾倒，观众看不懂人物处境与关系** → 跳过了 Phase 0 蓝图；先把家境、往事、欲望拆成可演出的对手戏与道具，旁白只补画面说不出的部分（`references/06` 第 3、4 节）
- **人物并排站桩、没有互动和手中活计** → 场次表里缺人物目标、冲突点与 business；回到蓝图补每场的动作/反应一来一回，禁止站成横排念白
- **小说心理/叙述/描写/议论在改编中丢失** → 蓝图没给每类材料派去处；按散文转剧本规则逐条落到动作、反应、道具或旁白（`references/06` 第 2 节）
- **整场戏看完人物状态没变** → 该场只有活动没有转折；检验开场价值与结尾价值，无变化的场景要么补冲突节拍，要么并入他场（`references/06` 第 1.6 节）
- **台词说完脸就切走，观众看不到反应** → 缺表演对齐；回到工作台本补听者反应镜、眼神落点与微表情节拍（`references/07` 第 2 节）
- **动作场打成一团，看不清谁在哪、往哪退** → 缺地理图与蓄力—命中—恢复循环；先补空间关系、reset 节拍与景别分工（`references/07` 第 3 节）
- **构图光线色彩全是"电影感/氛围感/紧张感"形容词** → 视觉决策没落具体画面；按 `references/07` 第 4 节落到机位、光质、三锚色、焦距与环境压力
- **相邻段人物站位、手中物、服色对不上** → 连续性状态交接缺失；按 `references/07` 第 5 节补段首尾交接清单
- **运镜无目的推拉晃** → 每个运动都要回答"什么变了"；答不上来改固定机位（`references/07` 第 3.5 节）
- 中文正文写成 `在 00:05.000 处切至` → 时间码记号被破坏，校验失败；必须写成 `[Shot 2] At 00:05.000, 切至……`

More traps and fixes: `references/05-pitfalls.md`.
