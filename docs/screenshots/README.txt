截图说明 / Screenshots（v0.6.5 起的标准，v0.6.8 更新）

发版规矩：每个版本只出 **2 张**页面截图——
  main.png        主界面
  update-done.png 本版主打页（v0.6.8 = 「升级完成 + 换名说明」对话框；v0.6.6 = 自升级对话框；
                  v0.6.5 = 「合理性体检」）
README.md / README.zh-CN.md / 发布正文（docs/release_body_*.md）都只嵌这两张。

目录里其余 png 是 v0.6.1 及更早版本的界面存档：**历史 Release 正文仍在引用，不要删**；
它们不代表当前界面。近几版相对它们的差异：新增「合理性体检」页签与「让模型分析」按钮、
微批 -ub 字段、启动前显存预算弹窗、MoE 卸载预设（含计算过程行）、投机解码不可用方式置灰、
表格列宽可拖与路径中间省略、运行日志页「清屏 / 打开日志目录」、界面字号 Ctrl+滚轮缩放、
工具菜单二级化、更新页平台/后端多选与「打开 llama.cpp 下载页」。

规格：棕色主题（theme=brown），主界面 1280x1040。
脱敏：本机 IP 一律显示示例值 192.168.1.100；演示用 .bat 写在非用户目录；画面内不出现 C:\Users\<用户名>；
      模型目录 / 草稿路径等绝对路径一律换成 D:\... 示例值（截图脚本 sanitize() 会把残留盘符直接报错拦下）。

本版两张（v0.6.8）
- main.png        主界面：标题卡 v0.6.8 + 「检查启动器更新」徽章 + 检测到的 llama.cpp 版本；
                  主模型、视觉投影配对、投机解码草稿与 MoE 卸载档位保持演示状态；
                  模型目录与辅助文件路径均为示例值（D:\llama.cpp\...）
- update-done.png 本版主打：升级完成后的提示框。文案取自程序真实的
                  launcher_updater.result_text("ok_renamed")：告诉用户程序已改名为
                  LLama-Launcher.exe、请手动打开、旧版本在 backup\ 里；按钮为
                  「创建桌面快捷方式 / 稍后自己弄」，只在换名迁移这一次出现。
                  这张图讲清 v0.6.8 的两件事：**不再自动重启** 与 **换名迁移只发生一次**。

示例引用：
![主界面](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/screenshots/main.png)
![升级完成](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/screenshots/update-done.png)

历史存档（老版本 Release 正文引用，勿删）：
advanced.png / model_info.png / updater.png / download.png / agent.png / preview.png /
health.png / main_en.png / spec_order.png / aux_files.png / pill.png / language.png /
selfupdate.png
