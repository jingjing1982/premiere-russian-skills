# 说话人复核格式（旧词偏移算法仅供历史兼容）

当前计时与合并规则以[anchor-cue-start.md](anchor-cue-start.md)为准。下列保留输入字段与证据格式，不采用旧首锚词偏移或末端倒排默认。

## 工具

两种合并模式都必须提供`speaker_review`。先完成音视频/用户确认的独立归属，再填写计划，不凭字幕词义或最终分组伪造证据。`speaker_guard.cue_fingerprint(cues)`计算绑定源cue编号、时间和中俄文字的摘要；任一变化后重新核对。结构：

```json
{
  "speaker_review": {
    "cue_sha256": "由当前源cues计算的SHA256",
    "evidence": [
      {"id": "ev1", "kind": "audio_review", "reference": "实际来源路径及核查起止时间", "observation": "实际听到的讲话者及交接台词"}
    ],
    "attribution": [
      {"cue_id": 1, "turn_id": "turn1", "status": "confirmed", "evidence_id": "ev1"},
      {"cue_id": 2, "turn_id": "turn2", "status": "confirmed", "evidence_id": "ev1"}
    ],
    "boundaries": [
      {"before_cue": 1, "after_cue": 2, "translation_status": "separable", "evidence_id": "ev1"}
    ]
  }
}
```

`kind`支持`audio_review`（实际听审）、`visual_dialogue_review`（画面与台词联合核查）、`user_confirmation`（用户明确确认）。文字猜测和机器标签不能填成这些证据。引用应具体到文件/片段和时间，或可定位的用户确认内容。连续讲话可共用证据记录，无需每条重复听审，但每个可疑交接点必须检查。

`attribution`按原顺序逐条覆盖，轮次ID须与`turns`一致且连续。`boundaries`覆盖每个轮次交接；`separable`表示已核实能按原cue分开而不改字。未决或混入两人的cue仍保留在原文件和问题记录中，不得伪装confirmed让程序通过。跨人的俄语整句不得靠合并解决；需要重新翻译或拆cue时，另行说明必要变更并取得授权。

## 计划字段

当前计时字段见[anchor-cue-start.md](anchor-cue-start.md)。mode=anchor_cue_start；source_markers保存完整定位点清单。turns=[{id,speaker,cue_ids}]按顺序覆盖全部cue一次；间隙模式在实际换人以外还按每个正间隙细分turns作为不可跨区间，speaker仍保留真实身份。speaker_review的turn_id与这些区间一致。可提供已审阅groups和forbidden_cut_after，但不能跨锚点或区间。

少分组的程序依据源跨度、音节时长及句尾标点；语义完整须另行审阅。数字/拉丁缩写以readings展开供计数，不改输出正文。公开交付必须经merge_checked独立来源比对，不能直接运行旧词偏移导出器。
