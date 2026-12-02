# 固定原cue起点：工具输入

用 `speaker_timing.py`，指定 `mode: "anchor_cue_start"`。
共用字段：`speed:5.2,grid_ms,video_end_ms,source,cues,turns,speaker_review`。
cue保留 `id,start_ms,end_ms,ru,zh` 及仅计数用的 `readings`。轮次证据格式见 `speaker-mode.md` 的“工具”部分；其旧计时条款不适用。

```json
{
  "mode": "anchor_cue_start",
  "source_markers": [{"id":"本次源红点稳定ID", "time_ms":12560}],
  "ignored_markers": []
}
```

- `source_markers`必须来自本次完整红点清单，无红点时提供空列表，不得预先漏掉无字幕的画面开端点。
- 自动映射`[start,end)`；空白、公共边界、片头选后cue；末尾无后cue报错。
- `ignored_markers:[{id,authorization}]`只用于真实用户授权；下面的已核实鼓掌默认排除另记规则依据，不伪造用户确认。新模式不接受旧`anchors`或`approved_anchor_shifts`，不反算词位置。
- 可选`groups:[{turn_id,cue_ids}]`必须覆盖全部原cue且选中cue位于组首；省略则工具先按固定边界再按90秒/句尾最少分组。自动结果仍需句意复核。
- 规划时长向上舍入`grid_ms`，固定起点保持原整数毫秒值，不为网格取整移动。按实际帧率选网格；非整数毫秒帧率使用1ms SRT精度并说明，不能套50fps。
- `forbidden_cut_after`与固定边界冲突则报告，不暗中破坏已审阅禁切边界。
- 用户对具体容量缺口明确取舍后，才可用 `approved_cue_start_exceptions:[{cue_id,shift_ms,authorization}]`。未授权时留空；不修改源cue时间，工具保留原cue起点与例外目标，报告不能称例外点仍按原起点对齐。

例：cue 1为10—12秒，cue 2为14—16秒。11秒红点选cue 1从10秒起；13秒红点选cue 2从14秒起；14秒红点也选cue 2，不重复分组。16秒后没有下一条则需处理，不自动选cue 2。

报告分开记录红点时刻、原cue起点、合并段实际起点；未发生顺延或明确例外时后两者相等，不计算句内俄语词偏差。

## 开场优先及分区（2026-11-26）

`turns`表示本次不可跨越的合并区间：轮次模式是实际讲话轮次，间隙模式须另在每个正字幕间隙处分开，并保留真实说话人归属。可另存`partition_mode`及`actual_speaker_turns`，不能把多个同人区间报告成多个人。

整区间没有红点时，工具从第一条源cue的精确整数毫秒起点向后连续排（`unanchored_turn_policy:prefer_source_turn_start_then_continue`），不从末端倒排。全局无重叠调度确有需要时可以整体移动，须报告偏移与原因；不为贴合原结束而移动。有红点则锚点和同区间连续性仍优先，首锚前贴合倒排；开头受此影响时明示，不能假称所有讲话开头均固定。

用户明确授权的具体末尾结束对齐须单独记录对应说话轮次、红点ID、目标结束毫秒及确认依据，重排后重新检查全局无重叠、尾界、全文和所有锚点。当前通用工具没有自动解析这类结束例外的入口，不可只在计划中填写一个未知字段就声称已生效；必须提供可验证的专用处理方法，不能依赖作者历史工程。

## 容量不足自动顺延

`anchor_start.delay_to_fit` 在无锚段调度前检查相邻优先起点之间的总时长。不足时将右侧锚点组延后恰好所缺毫秒数，前提是从该组到下一锚点之前的全部内容仍能放下。下一锚点保持不动，不连锁推移；末块须有 `video_end_ms` 才能验证。无空间则抛出缺口诊断，不导出。

结果 `automatic_anchor_start_delays` 逐条记录组号、原起点、新起点、移动量、下一边界及余量。`fixed_source_starts_verified` 在有移动时为false；验收改看 `fixed_starts_and_authorized_exceptions_verified` 及每条实际移动记录，不能把所有起点说成原样不动。

## 用户版唯一交付入口

默认使用 `merge_checked.py source.json plan.json 新输出目录 --mode speaker`。plan.mode=anchor_cue_start，partition_mode=speaker_turns。source_snapshot_sha256绑定独立提取来源，speaker_review绑定原cue及真实归属证据，video_end_ms必须核实。turns为本次不可跨越区间，转换器由下一条区间源起点导出各区间上界；最后区间以实际尾界为限。跨界或容量不足阻止导出，先报告而非伪造无冲突文件。max_duration_ms可显式覆盖90秒，extra_pause_ms仅支持0。旧词偏移算法保留用于旧记录测试，不是当前默认入口。

## 鼓掌参考点

默认 `applause_policy: "reference_only"`。完整源红点清单仍包括鼓掌，不能先从source_markers丢弃。只有经实际声音、画面和上下文核实的鼓掌才标为 `kind: "applause"`，并填写非空 `classification_evidence`（核查范围、来源和观察）；名称带“鼓掌”不能代替证据。未分类点照常映射，有歧义先报告。

```json
{"id":"reviewed-applause","time_ms":50000,"kind":"applause","classification_evidence":"本次实际回看和声音核查的来源与观察"}
```

工具将这类点记入 `marker_mapping`，状态ignored、reason=applause_reference_only，列明排除依据；既不要求后续cue，也不新增段首，不修改PR原标记。笑声、起立、鞠躬、合十、发言开场与画面开端不自动排除。其余忽略点仍须真实用户授权。

用户当次明确要求对齐鼓掌时，设 `applause_policy: "align"`，并在 `applause_alignment_authorization` 记录原要求，再按与其他点相同的cue起点规则核验。没有后cue时仍报告映射问题；该开关不会自动实现“让前句结束对齐掌声”的特殊算法。默认排除和本次覆盖均保留在报告，不将旧工程确认套入新工程。
