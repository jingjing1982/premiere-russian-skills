# 批量添加、恢复与核验（v3事件用途）

工具只生成或检查本地文件，不自动连接PR，不识别手势。Python 3.11+，标准库；模拟JSX测试另需Node。不能通过磁盘改写打开的工程。

## 1. 最新来源和备份

核对工程完整路径、序列UID/名称/timebase、实际媒体与剪辑映射、字幕摘要及保存状态。连接准备不得保存、关闭或重启PR。仅磁盘复制不是未保存内容的备份。

原序列写入前必须取得包含最新内容的可恢复备份。若原生接口能证明最新状态已保存，记录依据、时间和文件摘要；若有未保存内容，先用当前获准且确实支持的原生方式保存可恢复副本；不能取得最新状态时，继续独立分析，只询问这一实质缺项。不得无依据填写 `source_state=saved_live_verified`。操作前副本字节摘要必须与已核实的来源版本一致。

## 2. 台账和覆盖

持久任务目录包含：identity.json、state.json、候选与审核台账、coverage记录、抽帧证据索引、分批journal.jsonl、原生回执、备份和保护核验报告。记录源版本，不复制历史工程作为运行依赖。

identity至少记录工程完整路径、序列UID/timebase、媒体摘要、剪辑映射摘要、字幕摘要。旧台账必须匹配这些身份和内容；有变化时保留旧记录、核实映射，不能直接按旧帧重放。人工删除/拒绝状态跨续跑保留，不用新候选ID恢复同一旧事件。

`python scripts/marker_state.py state.json decisions.json`（脚本解析为安装目录绝对路径，输出不得覆盖已有文件）。state输入：

```json
{"identity":{"project_path":"明确的工程路径","version":"映射/媒体/字幕摘要"},"sequences":[{"uid":"序列UID","timebase":"5080320000","end_frame":1000,"candidates":[],"live_markers":[],"ledger":{},"journal":[],"coverage":[]}]}
```

每个candidate必有：稳定 `id`、`kind`（gesture/interaction_response/speaker_opening/ppt_start/insert_video_start）、整数 `frame`、`name/comments`、`range:[事件起点,终点]`、`review_range:[起点,终点]`、`evidence:[证据ID]`、`reviewed:true`、`basis`。非画面开端需speaker/meaning；画面开端需basis=visual_boundary、boundary_checked=true。这些字段必须由真实检查支持，不是让程序替代观看。

**新写入统一使用schema_version=3**，另需event_description（画面事件）、sync_reason（什么内容需要与什么事件同步）、selection_reason（为何保留而非普通动作）、alignment_role。非插入画面还需actor（动作执行者，可与speaker不同）、target_text（对应的原字幕文本，不改写）、speech_range（相关话语的帧范围）、speech_timing_basis（caption_interval或audio_verified）。review_range须覆盖事件与相关话语，speech_range可以在事件之前，不要求红点位于该句之内。字幕整句范围不能当成精确词音范围。

| kind | alignment_role | 额外证据 |
| --- | --- | --- |
| gesture | word / phrase / action_core | basis为word_audio_visual或sentence_visual |
| interaction_response | reaction_onset / response_core | trigger_relation写明指令执行、致谢回应、笑点引发反应等关系；basis为sentence_visual或word_audio_visual |
| speaker_opening | speech_onset | basis必须为speech_onset_audio_visual，speech_timing_basis必须为audio_verified |
| ppt_start / insert_video_start | visual_start | visual_boundary及boundary_checked |

word_audio_visual、speech_onset_audio_visual和audio_verified均需audio_checked=true及audio_evidence证据索引。只看听众笑容时可描述可见反应，不能写成“已听到笑声”。精确笑声起点也需要实际听审证据。gesture的word角色若只有sentence_visual，只表示拟对齐词，不表示已确认该词发音帧。

示例（帧数仅示意，不用于任何真实工程）：

```json
{"schema_version":3,"id":"response-example","kind":"interaction_response","frame":500,"name":"互动回应｜听众反应","comments":"前一句结束后的可见回应；未听审","range":[490,550],"review_range":[400,570],"evidence":["visual-01","caption-01"],"reviewed":true,"basis":"sentence_visual","speaker":"讲者A","actor":"听众","meaning":"前一句引发的反应","target_text":"此处填写对应的完整原话","speech_range":[420,480],"speech_timing_basis":"caption_interval","event_description":"听众由平静转为明显发笑","sync_reason":"对应内容讲完后再衔接听众反应","selection_reason":"有明确触发话语，非普通观众切镜","alignment_role":"reaction_onset","trigger_relation":"前一句引发听众反应","audio_checked":false}
```

分析台账另保存全部初筛候选及source_route、decision（retain/exclude/pending）、decision_reason、evidence；排除和待核查项目不送入写入生成器，不为满足校验捏造精确帧或音频依据。写入状态台账与语义筛选结论是两层记录，不能用ready表示“判断正确”，也不能用已写入点数代替扫描覆盖。

旧v2候选可用于读取和续跑状态核对；marker_plan拒绝未经复核补全的旧候选进入新写入。不得批量自动填充v3证据字段。marker_state输出ledger保存完整candidate和历史快照history；移动或部分修改标记时置intent_review_required=true。该标志只在重新核实当前用途并记录审核依据后人工清除，脚本不替用户认定新意义。稳定ID随事件延续，不因移动或改用途绕过删除保护；只有确为另一事件才另建关联记录。

ledger以候选ID索引，保存status、guid、observed（原生标记全部字段）及人工审核记录。journal是该序列所有已执行批次的JSON行记录，不能只读最后一批。coverage每项有start/end（半开区间）、status（reviewed/not_observable/unreviewed）、method、evidence；sampled需interval_seconds，不可观察需reason。工具汇总未检查区间，“都有记录”不等于全部可观察或逐帧观看。

续跑必须提供ledger_identity并与当前identity一致，序列journal只包含该UID；输出附带合并后的ledger和ledger_identity，下一次使用此最新台账并保留历史文件。ID字段内不得嵌入个人路径或凭据。

只将decisions中的ready候选放入下一批。existing/recovered/user_modified保留现状；deleted/rejected不补回；partial_or_modified保留并报告；conflict不写该点、继续其他可确认候选。blocked表示辅助区间缺少有效父定位点或其人工修改尚未核实，不写该区间。uncertain表示开始写入却没有可靠创建回执，先检查原生状态，不能盲重试。

工具不能凭空判断是谁删点：已知GUID消失视为不应自动恢复；记录为“缺失，按删除保护”，不宣称证实用户亲自删除。

## 3. 只读基线与写入

`python scripts/marker_plan.py plan.json batch-directory`。

plan保留project_path及sequences:[{uid,name,timebase,markers:[]}]. 先用空候选生成read.jsx，通过获准桥梁只读执行。回执包括所选序列baseline_markers、baseline_rows，以及所有序列all_markers。

实际写入计划增加：backup_path、backup_sha256、source_state=saved_live_verified、绝对journal_path（每批新路径），baseline_all_markers（来自all_markers）；各序列增加两项baseline字段和已复核的ready候选。ticks字符串不得替换为帧数。生成前备份与源文件逐字节比较；写入前重新核对磁盘来源及实时基线，无未保存新变化才执行。

生成器向comments附加 `[anchor-id:稳定ID] [kind:类型]`；不改已有备注。PR中的定位点为红色零时长点，辅助区间为红色正持续时间标记；运行时已有同帧标记跳过并回报，唯独已核对的父定位点与对应辅助区间可同帧。不删除或移动原标记。所有目标序列先预检，再添加；其他序列标记也保留基线核对。

写每个候选时向本批journal依次追加begin、created（GUID）、done，关闭文件后才继续下一步。journal位置仅限任务目录；精确桥梁许可应包括该路径，不为日志放宽任意文件写入权限。日志失败停止当前批。

中断后先回读并合并日志：有GUID的候选按当前实际状态登记；只有begin没有GUID的列uncertain；未出现过begin且无人工拒绝/删除记录的才可继续。生成下一批必须使用新鲜基线、新日志路径，不能重放旧write.jsx。成功回执后将当前observed和GUID写入持久台账，更新状态；保留此前审核记录和暂时未列入候选的条目。

## 4. 核验和保存

实时脚本核对全部已有标记、目标序列音视频源映射/轨道/入出点，以及新标记GUID、名称、备注、颜色及预期起止帧（定位点零时长、区间正时长）。它不声称已实时读取字幕样式、全部链接和效果；这部分通过保存前后的文件保护核验补足。

`python scripts/protected_audit.py BEFORE.prproj AFTER.prproj report.json`：只读解析已保存工程，按引用图比较所有序列及可达的轨道、字幕、链接、效果、参数；仅忽略对象引用编号和明确的Node/ID运行时身份，不忽略整个Node。目标序列标记允许新增，原生回读负责逐点校验。未知属性或结构差异失败时列出具体差异，不扩大忽略规则来求通过。序列标记如果经其他引用路径进入保护图导致差异，需核实格式适配，不能把失败称通过。

保存成功回执、落盘文件变更、保护图通过和已保存标记字段核对是分别的证据。还必须通过本环境已验证的保存文件标记解析器，或经授权重新读取已保存工程，确认新增点已落盘；本工具不提供跨PR版本通用的标记存储解析器，缺此证据时交付“实时已写入，落盘标记未独立验证”。不为验收擅自关闭/重启PR。

完整验收至少覆盖：新增与原标记、所有目标/非目标序列、字幕文字/样式/时间、音视频源覆盖/轨道/链接/效果、素材在线和保存状态。缺少任一证据不得声称全量验证通过。API回读、保存文件核验、画面取样、连续观看与实际听审分开汇报。

## 5. 高效执行与交付

离线摘要计算、联系表及候选证据复用；只有源版本变化或结论不足才重读。分批执行，阶段回读，最终集中完整验收；错误只重查受影响范围。简报只回传数量、阶段、失败差异和路径，不重复输出完整字幕/日志。记录分析、写入、核验实测时间；没有可读用量时不估称token节省比例。

交付逐点表包含候选ID、类型、序列、帧/tick/时码、讲话者、动作/画面说明、词意（画面开端可为空）、定位依据、动作范围、回看范围、证据、审核状态；另交覆盖/未检查区间、冲突与缺失点、备份与核验记录。只做标记，不自动分轨、合并字幕或生成HeyGen文件。


## 6. 可选区间：计划、恢复及下游接口

显式选择point_and_range后，准备已核实的非插入事件点候选列表，运行 `python scripts/marker_ranges.py candidates.json paired.json`。该工具仅输出新文件，不连接PR。原点ID不变；区间ID固定为原ID加`__range`，超80字符时报告，不能随机换ID绕过历史。不要对已展开的列表再次展开。

区间候选字段：`marker_role=range`、`frame=range[0]`、`end_frame=range[1]`、`alignment_frame=原点frame`、`companion_of=原点id`，其他事件证据保持。range按半开边界，末帧为end_frame-1。point候选省略marker_role时默认point，end_frame必须等于frame。range的alignment_frame而非起点用于说明语义；关联点才是后续时间计算依据。

配对列表先经过marker_state，原点与区间分别按GUID、日志及台账恢复，只将ready项送入marker_plan。已存在父点可只添加区间；新计划的父点和区间允许同起始帧，其余同帧冲突保留报告。父点删除、拒绝、移动待核实或缺失时，不补写区间。已经存在的孤立区间不擅自删除，列明待核查。台账分别记录两者的删除/移动；界面计数不等于事件数。

写入计划的序列对象提供已核实的整数end_frame（序列结束边界），区间不得超出。生成器要求区间恰有一个位置匹配的父点，来自本批候选或实时基线；不能同时重复提供两份父点。范围名称为“事件范围｜…”。备注包含`[role:range] [parent-id:…] [alignment-frame:…]`，定位点为`[role:point]`，两个对象各有独立anchor-id。

ExtendScript写入先createMarker(startFrame/fps)，再设置`marker.end = endFrame/fps`，这是结束的绝对秒数，不是持续时长，也不传Time对象。方式参照[Adobe CEP官方示例](https://github.com/Adobe-CEP/Samples/blob/master/TypeScript/PProPanel-vscode/dom_app/src/Premiere.jsx)。颜色均为红色。实际环境首次验证需在获准独立测试副本完成，记录PR/桥梁版本及成功回执；模拟器通过不能替代此项。

若createMarker成功而end设置失败，created日志仍保存GUID；回读列为partial_or_modified，不重建或把零时长对象称为区间。父点与区间不是原子操作，可能只成功一个；先核实实际成功部分再补未完成项，不能重复执行整批。

交付表增加marker_role、parent_id、start_frame/end_frame、alignment_frame及各GUID。下游忽略role:range，只按父定位点最新实时位置对齐；旧点无role且start=end可按既有点规则读取，未知非零时长标记须核查。区间备注的alignment_frame是生成时快照，用户移动父点后不得沿用。该skill不修改其他字幕技能；下游不支持此约定时只能使用已过滤的定位点清单，不能直接消费所有红点。
