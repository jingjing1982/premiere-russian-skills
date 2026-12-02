# 俄语视频制作技能 / Russian Video Skills

当前发布 **1.5.0 · 2026-12-02**，共 **10个可单独安装的技能**。本次核对9个本机技能：合并的两种模式分别发布，共10个用户版。已同步变化，没有实质更新的执行工具保持原有实现。名称保持向后兼容，安装后使用下表的**用户版调用名**。

## 一句话安装

全部安装，复制给能访问本地文件的Codex：

```text
请按照 https://github.com/jingjing1982/premiere-russian-skills 的 INSTALL.md，
将 package-manifest.json 中的全部技能安装到我的本地Codex。
已有同名技能先比较，保留我的自定义配置，不盲目覆盖；检查依赖并逐项报告可用状态。
这次只安装技能，不操作Premiere、不上传视频。
```

只安装一个，例如上传表：

```text
请安装 https://github.com/jingjing1982/premiere-russian-skills/tree/main/skills/heygen-bilingual-upload
到我的本地Codex。检查已有版本和依赖，不盲目覆盖我的修改；只安装，不操作PR或上传文件。
```

更换最后的技能文件夹名称即可安装其他单项。安装和更新的具体命令见[INSTALL.md](INSTALL.md)。已有技能不会因仓库更新自动升级。安装器不会自动安装PR桥梁、修改其权限或运行制作任务。

## 技能目录

|功能|用户版调用名/单项入口|本机自用版对应名|
|---|---|---|
|观众/翻译分轨|[`$premiere-lecture-track-sort`](skills/premiere-lecture-track-sort/SKILL.md)|premiere-lecture-track-sort|
|语义动作、互动及插入画面打点|[`$premiere-semantic-gesture-markers`](skills/premiere-semantic-gesture-markers/SKILL.md)|premiere-semantic-gesture-markers|
|按字幕间隙合并|[`$ru-srt-merge-by-gaps`](skills/ru-srt-merge-by-gaps/SKILL.md)|premiere-ru-gesture-srt（间隙模式）|
|按说话轮次合并|[`$ru-srt-merge-by-speaker`](skills/ru-srt-merge-by-speaker/SKILL.md)|premiere-ru-gesture-srt（轮次模式）|
|HeyGen CSV及分部逐句参考SRT|[`$heygen-bilingual-upload`](skills/heygen-bilingual-upload/SKILL.md)|heygen-ru-upload-csv|
|上传前长空白缩至10秒|[`$premiere-cap-subtitle-gaps`](skills/premiere-cap-subtitle-gaps/SKILL.md)|premiere-merged-gap-cap|
|成片自然气口整理|[`$premiere-natural-pause-trim`](skills/premiere-natural-pause-trim/SKILL.md)|premiere-caption-gap-trim|
|俄语屏幕字幕换行|[`$premiere-ru-caption-layout`](skills/premiere-ru-caption-layout/SKILL.md)|premiere-russian-caption-reflow|
|讲话音量平衡|[`$premiere-speech-level-balance`](skills/premiere-speech-level-balance/SKILL.md)|premiere-speech-level-balance|
|中文佛法字幕翻译|[`$buddhist-ru-subtitles`](skills/buddhist-ru-subtitles/SKILL.md)|buddhist-ru-subtitles|

每个技能自带所需脚本和参考文件，单独安装不依赖其他技能的安装路径。两种合并模式除**区间划分**不同，其余锚点、计时、保真和无重叠规则相同。

## 制作顺序与时间版本

翻译逐句字幕 → 如需分轨 → 候选打点并人工审核 → 选一种合并方式 → 审核定位并调整视频 → 如需压缩长空白 → **获取剪后最新SRT及对应视频** → 上传视频至HeyGen并下载各视频Excel → 生成CSV及每部原始逐句参考SRT。

CSV使用每个视频的局部时间；原始逐句参考SRT按对应上传内容分部，保留原稿编号和时间，仅供查阅。不要将参考稿当成已与剪后视频同步的字幕。生成后的实际音视频可整理自然气口、平衡讲话音量；屏幕逐句字幕再处理换行。只请求某阶段就只做该阶段。

## 默认值与自定义

俄语计时默认5.2音节/秒、每条最多90秒，不另加停顿；这是估算模型，不保证实际配音逐词同步。已核实鼓掌点默认仅作画面参考；其他有效红点对应原cue作为段首，优先原cue开始，间隙中取后条。无锚区间优先讲话开头；不足仅允许有限顺延且报告，不能跨区间/人声边界、连锁挪点、超尾或输出重叠。

固定空白默认10秒、内部两端各5秒；片尾10秒、片头不动。该技能保留本批全部最终预览，资源允许时全部打开。零间隙、改剪片头和特殊慢速试验不自动成为默认，必须明确提出并验证相应执行能力。自然气口不套0.78秒，优先本片已确认接缝，其次正常句末较短参考并听审。换行默认最多两行、尾行优先3词，不缩字体；讲话音量默认balance模式、-20 LUFS作为可调起点。各技能assets/defaults.json及执行说明列出可支持值。

可直接在任务中说“本次速度改为5.0、每条上限80秒，其他规则保持”。助手必须记录实际值，仅使用已实现参数；永久默认改动须明确提出。保真、不跨说话人、无重叠和原文件不覆盖等交付要求不能悄悄取消。升级先比较个人配置。

## 环境与真实支持范围

Python 3.11+，各项requirements.txt声明Python依赖；CSV需openpyxl，字体测量需Pillow。音视频分析及音量处理需FFmpeg/FFprobe；标记模拟测试及部分分轨测试需Node。请在当前助手可用的环境安装依赖；运行preflight只检查离线条件。

PR任务需当前电脑已有可用控制连接。仓库不分发作者的桥梁、令牌、私人工程或媒体。未知结构必须先核查，不通过放宽保护硬做。分轨执行器仅支持其文档列出的25/50fps、1倍速、标准文件、一对一链接等结构；剪空白适配器限制简单连续V1/A1结构。标记依赖可用ExtendScript原生接口；区间写入须在当前PR/桥梁组合首次验证。其他结构可只交分析，不能宣称已执行。

本次为离线回归、真实合成文件转换和隔离安装验证，**没有在其他电脑执行PR剪辑、打点、渲染或试听验收**。字体拟合不等于PR显示通过，数字声音检测不等于听感通过。详细范围见[验证与兼容性](验证与兼容性.md)及[本版记录](validation/release-1.5.0.json)。

[使用说明](先读这里.md) · [更新说明](CHANGELOG.md) · [安装说明](INSTALL.md)

本版佛法翻译采用最小必要标点：普通讲述默认不额外加引号、引语冒号、括号或破折号；真实书名、实际引用及必要语法按上下文处理，不机械删除。
