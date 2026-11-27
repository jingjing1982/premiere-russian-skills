# 统一转换与独立验收

## 先筛查跨speaker正文

```text
python scripts/srt_to_heygen_csv.py final.srt --template-xlsx export.xlsx --audit-speakers
```

只输出JSON，不生成CSV。`blocking_cues`非空时不得交付上传版；先核对这些条目的实际讲话归属，不用中点算法代替核查。可附已确认的分部参数。

复核文件`review.json`结构：`context`完整复制本次筛查报告的context（SRT摘要、Excel摘要、原始范围及offset_ms），`reviews`是逐条复核数组：

```json
{
  "context": {"source_sha256": "本次SRT摘要", "template_sha256": "本次Excel摘要", "source_start_ms": 0, "source_end_ms": null, "offset_ms": 0},
  "reviews": [{"cue": "2", "classification": "timing_only", "speaker": "speaker_1", "evidence": {"kind": "audio_review", "reference": "实际来源文件及核查时段", "observation": "实际核查结果，说明为何正文只有一个人而时段跨标签"}}]
}
```

只接受实际听审、画面与台词联合核查或用户明确确认，kind分别为`audio_review`、`visual_dialogue_review`、`user_confirmation`。`timing_only`或`excel_label_error`需有证据并指定Excel中存在的标签；`mixed_speakers`、`unresolved`明确阻断。没有候选的条目若另有两人混入证据，也可记录mixed_speakers并阻断，不能以Excel未报警为理由忽略。

转换与`--verify-only`都必须传同一`--speaker-review review.json`；分部清单可在各part写入`speaker_review`路径。程序先重新核实版本/偏移及speaker内容检查，再验证文字和时间。复核记录不是自动声纹识别，不能伪造确认或照抄示例当成已听审。

普通转换：

```text
python scripts/srt_to_heygen_csv.py final.srt upload.csv --template-xlsx export.xlsx
python scripts/srt_to_heygen_csv.py final.srt upload.csv --template-xlsx export.xlsx --verify-only
```

已确认的视频分份（不推测帧率、首末帧含义或分界）：清单路径相对于清单文件，或使用绝对路径；时间值均为整数毫秒。下面的10000仅为示例，不是任何项目的默认分界。

```json
{
  "source": "final.srt",
  "parts": [
    {"source_start_ms": 0, "source_end_ms": 10000, "offset_ms": 0,
     "template_xlsx": "part1.xlsx", "destination": "part1.csv"},
    {"source_start_ms": 10000, "source_end_ms": null, "offset_ms": 10000,
     "template_xlsx": "part2.xlsx", "destination": "part2.csv"}
  ]
}
```

```text
python scripts/srt_to_heygen_csv.py --parts-manifest parts.json
python scripts/srt_to_heygen_csv.py final.srt part1.csv --template-xlsx part1.xlsx --source-end-ms 10000 --verify-only
python scripts/srt_to_heygen_csv.py final.srt part2.csv --template-xlsx part2.xlsx --source-start-ms 10000 --offset-ms 10000 --verify-only
```

分部覆盖、正文和源时间以原SRT为准；Excel时段按该部视频的局部时间使用。每一部先通过验收，再发布输出。程序不覆盖已有文件；发现源cue跨界、分部漏项或重复时拒绝生成，不修改源文件。

“不重新分段”指不拆合cue、不重算句意或语速，不禁止按用户给定视频边界将完整cue分配到不同CSV。各CSV统一减本段视频入点；不要再减本段第一条字幕开始时间。帧时码只按该视频已核实帧率换算；明确是前段末帧时才取下一帧，不能把出点显示惯例无条件套在用户给定切分边界上。

`--verify-only`不修改任何文件，检查已落盘CSV，不相信生成器自己写的“通过”记录。空speaker、Excel没有的编号、Excel有但时段不符的编号、正文/时间/notes改变和行数改变均失败。

验收报告记录逐条speaker、情况4/5列表、来源摘要和偏移。格式校验通过不等于HeyGen接受上传，也不保证Excel的说话人识别正确。

## 同时交付原始逐句SRT参考稿

对每份演讲、问答等原始来源，找到对应的**原始逐句双语SRT**，先核实它与最终合并稿的全部中俄正文相符。**每个上传视频的CSV都配一份相同内容范围的逐句SRT**。原稿时间和上传视频时间不一致时仍保留原稿时间，文件名明确标注“原时间参考”；它用于查阅，不用于按上传视频直接贴字幕。第二部的CSV偏移不减到逐句原稿上。

```text
python scripts/companion_original_srt.py --merged-srt 演讲上传前.srt --original-srt 演讲原始逐句.srt --parts-manifest parts.json --part-output 演讲1_原始逐句_原时间参考.srt --part-output 演讲2_原始逐句_原时间参考.srt
python scripts/companion_original_srt.py --merged-srt 演讲上传前.srt --original-srt 演讲原始逐句.srt --parts-manifest parts.json --part-output 演讲1_原始逐句_原时间参考.srt --part-output 演讲2_原始逐句_原时间参考.srt --verify-only
```

单个视频的问答可使用`--output 问答_原始逐句_原时间参考.srt`，同样再执行`--verify-only`。脚本只忽略**比对时**的空白差异；分部时按中俄正文共同边界选取完整原cue，保持原编号、正文、时间和cue内部字节，并核验各部对原稿恰好覆盖一次。边界落在原cue内部或中俄实质文字不对应时停止该参考稿交付，不能从合并稿虚构逐句切分。

原稿仅多出本次上传未采用的片头／片尾，且用户要求按上传内容选取逐句稿时，可为上述生成和回读命令同时添加`--select-matching-content`。工具仅接受中俄两种正文共同唯一定位到一个连续完整原cue范围；报告`full_original_cues`、`source_cues_outside_upload_content`以及原稿/所选稿摘要。多个匹配、截断原cue或内部改删不能通过，不覆盖源稿。各上传分部对**所选上传内容范围**仍恰好覆盖一次，源稿之外的未上传内容列为排除项。
