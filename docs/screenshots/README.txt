截图说明 / Screenshots（v0.6.5 起的标准，v0.6.8 更新）

发版规矩：每个版本默认只出 **2 张**页面截图——
  main.png        主界面
  <主打页>.png    本版主打页（v0.6.8 = 「升级完成 + 换名说明」对话框；v0.6.6 = 自升级对话框；
                  v0.6.5 = 「合理性体检」）
例外：v0.7.0 用户指定 **4 张不漏**（main / stats / gen / advanced），发布正文四张全嵌。
v0.7.5：已打包发布 x64 两包（单文件 + 便携）；界面图沿用脱敏后的 main.png / advanced.png，
本版未单独重拍；目录中其余 png 仍为历史存档。
v0.8.0：已打包发布 x64 两包（单文件 + 便携）；界面图继续沿用脱敏后的 main.png / advanced.png，
本版未单独重拍；v0.8.0 新功能截图与实机验收证据保存在本地测试目录，不随仓库发布。
v0.8.2：已打包发布 x64 两包（单文件 + 便携）；界面图继续沿用脱敏后的 main.png / advanced.png，
本版未单独重拍；高级参数区新增 v1.3.0 参数说明见 参数说明.md 与 Release 正文。

目录里其余 png 是 v0.6.1 及更早版本的界面存档：**历史 Release 正文仍在引用，不要删**；
它们不代表当前界面。近几版相对它们的差异：新增「合理性体检」页签与「让模型分析」按钮、
微批 -ub 字段、启动前显存预算弹窗、MoE 卸载预设（含计算过程行）、投机解码不可用方式置灰、
表格列宽可拖与路径中间省略、运行日志页「清屏 / 打开日志目录」、界面字号 Ctrl+滚轮缩放、
工具菜单二级化、更新页平台/后端多选与「打开 llama.cpp 下载页」。

规格：棕色主题（theme=brown），主界面 1280x1040。
脱敏：本机 IP 一律显示示例值 192.168.1.100；演示用 .bat 写在非用户目录；画面内不出现 C:\Users\<用户名>；
      模型目录 / 草稿路径等绝对路径一律换成 D:\... 示例值（截图脚本 sanitize() 会把残留盘符直接报错拦下）。

本版四张（v0.7.0，用户指定不漏）
- main.png        主界面：标题卡 v0.7.0 + 棕色主题；底部状态统计面板可见（速度四行表 /
                  GPU / 内存 / 温度双曲线）；模型目录与路径均为示例值（D:\llama.cpp\...）
- stats.png       顶栏特写：状态统计面板 + 左缘 广告⇄统计 小图标按钮；温度块第二行
                  「GPU: x°, CPU: y°」一行双值（蓝=GPU 绿=CPU）
- gen.png         生成参数组特写：可折叠盒标题 + MoE 四控件行（第 3 行）+ 微批(-ub)（第 4 行）
- advanced.png    高级参数组展开：自定义对话模板多行框 + 附加参数兜底框（v0.7.0 新增控件）

示例引用：
![主界面](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/screenshots/main.png)
![状态统计面板](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/screenshots/stats.png)
![生成参数](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/screenshots/gen.png)
![高级参数](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/screenshots/advanced.png)

历史存档（老版本 Release 正文引用，勿删）：
advanced.png / model_info.png / updater.png / download.png / agent.png / preview.png /
health.png / main_en.png / spec_order.png / aux_files.png / pill.png / language.png /
selfupdate.png
