截图说明 / Screenshots（v0.6.5 起的标准）

发版规矩：每个版本只出 **2 张**页面截图——
  main.png        主界面
  selfupdate.png  本版主打页（v0.6.6 = 「关于 → 检查启动器更新…」；v0.6.5 = 「合理性体检」）
README.md / README.zh-CN.md / 发布正文（docs/release_body_*.md）都只嵌这两张。

目录里其余 png 是 v0.6.1 及更早版本的界面存档：**历史 Release 正文仍在引用，不要删**；
它们不代表当前界面。近几版相对它们的差异：新增「合理性体检」页签与「让模型分析」按钮、
微批 -ub 字段、启动前显存预算弹窗、MoE 卸载预设（含计算过程行）、投机解码不可用方式置灰、
表格列宽可拖与路径中间省略、运行日志页「清屏 / 打开日志目录」、界面字号 Ctrl+滚轮缩放、
工具菜单二级化、更新页平台/后端多选与「打开 llama.cpp 下载页」。

规格：棕色主题（theme=brown），主界面 1280x1040。
脱敏：本机 IP 一律显示示例值 192.168.1.100；演示用 .bat 写在非用户目录；画面内不出现 C:\Users\<用户名>；
      模型目录 / 草稿路径等绝对路径一律换成 D:\... 示例值（截图脚本 sanitize() 会把残留盘符直接报错拦下）。

本版两张
- main.png        主界面：标题卡 v0.6.6 + 「检查启动器更新」徽章 + 检测到的 llama.cpp 版本（1.1.0-dev b12810）；
                  主模型 Inkling-2-Mini-UD-IQ3_XXS.gguf (10.9 GB) 已选中，视觉投影自动配对
                  mmproj-f16.gguf (609.7 MB)，投机解码 DSpark 已找到配套草稿；MoE 卸载档位已选
                  「前 N 层放 CPU」；模型目录与辅助文件路径均为示例值（D:\llama.cpp\...）
- selfupdate.png  本版主打：启动器自升级对话框。右上角徽章写明会给当前安装形态下载哪个包
                  （LLama-Launcher-v0.6.5-win-x64-portable.zip）；「安装形态: 便携目录版（exe + _internal）」
                  带悬停说明；中间是该 Release 的真实版本说明。
                  ⚠ 这是**演示图**：Release 数据与资产名取自真实 GitHub，而图中「当前版本 v0.6.4」
                  与「便携目录版」形态是模拟值，用来拍出「发现新版本 → 点下载并安装」那一档。
                  v0.6.6 修的正是这条链路的收尾：程序真的退出 → 替换 → 自动重启。

示例引用：
![主界面](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/screenshots/main.png)
![启动器自升级](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/screenshots/selfupdate.png)

历史存档（老版本 Release 正文引用，勿删）：
advanced.png / model_info.png / updater.png / download.png / agent.png / preview.png /
health.png / main_en.png / spec_order.png / aux_files.png / pill.png / language.png
