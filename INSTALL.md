# 安装与更新（给Codex及用户）

## 全部安装

用户将README的全部安装指令交给有本地文件/网络权限的Codex。助手先读取package-manifest.json，安装其中全部10项；不要只安装仓库根目录，也不要自行从本机旧列表猜名称。

有内置skill-installer时，使用其install-skill-from-github.py，--repo jingjing1982/premiere-russian-skills，--path后依次提供清单中的skills/名称（支持多个路径）。只有明确已知main时使用该ref，或用当前验证发布提交固定版本。这个入口按每个目录独立安装；包内资源均相对路径。

或者下载/克隆仓库后，在仓库根目录运行：

```text
python install.py --all
```

## 单独安装

把链接`https://github.com/jingjing1982/premiere-russian-skills/tree/main/skills/技能名称`交给Codex的skill-installer；或在下载仓库根目录运行：

```text
python install.py --skills heygen-bilingual-upload
```

可一次列多个名称。名称见README表格。独立目录包含运行资源，不需要安装其他技能。安装器默认目标是CODEX_HOME/skills；未设置时为当前用户的~/.codex/skills。经用户确认的其他本地技能目录可用--destination指定；不能据此保证其他agent自动发现技能。

## 已装同名与更新

安装器检查所选文件摘要和目标目录，完全同版跳过，不同版本整体预检失败且不覆盖任何已选目标。更新请求不是取消自定义保护：助手先将新版放到任务检查目录，比较已装规则、assets配置和脚本，备份需替换的旧版并保留自定义；实质冲突说明差别再处理。不要删除整个用户skills目录，不强制覆盖不认识的个人文件。内置安装器同样不覆盖现有目录。

## 安装后

逐项运行scripts/preflight.py，按该项requirements.txt检查/安装所需Python依赖；音频等另查FFmpeg/FFprobe。说明本次安装版本、实际位置、缺少项。下一轮即可尝试$技能名称；若列表仍未刷新，重新打开聊天/应用后核对。安装不会执行工程任务，不自动安装PR桥梁或取得写入权限。真正操作前仍需当前工程与接口能力检查。

本仓库不包含个人路径、媒体、私有桥梁或历史许可。涉及PR的单项安装成功不能承诺用户电脑已有PR可控能力。网页聊天若不能访问本地文件，无法替用户装入本机。
