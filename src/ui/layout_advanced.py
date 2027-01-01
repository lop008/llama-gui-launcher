# -*- coding: utf-8 -*-
"""高级参数页构建 Mixin（从 layout_basic.py 拆出）。"""
"""界面构建：基础设置页、高级参数页、GPU 分配页（控件与默认值）。"""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QSpinBox, QVBoxLayout, QWidget,
)
from ..cmd_builder import KV_CACHE_TYPES, SPLIT_MODES
from ..i18n import t
from ..moe_advisor import PRESETS as MOE_PRESETS
from ..presets import PRESETS, SAMPLING_PRESETS
from .kit import NumberCombo
from .widgets import CollapsibleBox



class LayoutAdvancedMixin:
    def _build_advanced(self, lay):
        grid = QGridLayout()
        grid.setContentsMargins(8, 2, 8, 6)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(6)
        # 标签列不伸缩、控件列平均伸缩：CPU线程/API Key 不再独占宽度，
        # 右侧 KV 缓存 V(-ctv) 等控件同样获得均等宽度。
        for _c in (0, 2, 4, 6):
            grid.setColumnStretch(_c, 0)
        for _c in (1, 3, 5, 7):
            grid.setColumnStretch(_c, 1)

        # ---- 第 0 行：计算 / 服务（CPU线程 / 闪存注意力 / 超时 / 自动打开浏览器）----
        grid.addWidget(QLabel(t('CPU线程:')), 0, 0)
        self.spin_threads = QSpinBox()
        self.spin_threads.setRange(-1, 256)
        self.spin_threads.setValue(-1)
        self.spin_threads.setSpecialValueText(t('-1 = 自动'))
        self.spin_threads.setToolTip(t('用于计算的 CPU 线程数（-t）。\n-1 = 自动（使用全部逻辑核心）。'))
        grid.addWidget(self.spin_threads, 0, 1)

        grid.addWidget(QLabel(t('闪存注意力:')), 0, 2)
        self.combo_fa = QComboBox()
        self.combo_fa.addItems(["on", "off", "auto"])
        self.combo_fa.setToolTip(t('Flash Attention 闪存注意力（-fa）。\non = 开启，省显存且更快（N 卡 / 新架构推荐）；\noff = 关闭，兼容性更好。'))
        grid.addWidget(self.combo_fa, 0, 3)

        grid.addWidget(QLabel(t('超时(秒):')), 0, 4)
        self.spin_timeout = QSpinBox()
        self.spin_timeout.setRange(30, 86400)
        self.spin_timeout.setValue(3600)
        self.spin_timeout.setToolTip(t('服务读写超时（--timeout）。\n单个请求超过该秒数会被强制断开，默认 3600。'))
        grid.addWidget(self.spin_timeout, 0, 5)

        self.check_browser = QCheckBox(t('启动成功后自动打开浏览器'))
        self.check_browser.setChecked(True)
        self.check_browser.setToolTip(t('服务就绪后自动用默认浏览器打开 Web 界面。'))
        grid.addWidget(self.check_browser, 0, 6, 1, 2)

        # ---- 功能 6/7：连续批处理 / 加载模式（v0.7.5：原来的 mlock/禁用 mmap 两勾选框合并为
        # 「加载模式」下拉，新增 auto/none/mmap/mlock/mmap+mlock/dio 六档，与 -lm/--load-mode 对齐）----
        self.check_cont = QCheckBox(t('连续批处理'))
        self.check_cont.setChecked(True)
        self.check_cont.setToolTip(
            t('连续批处理（--cont-batching）：\n多个客户端并发请求时，新请求可以在解码过程中随时插入当前批次，不必等整批全部生成完才处理下一个，显著提升总吞吐量、降低等待。\nllama.cpp 默认开启；取消勾选会发送 --no-cont-batching。\n多客户端场景推荐开启；单客户端使用时无影响。'))
        grid.addWidget(self.check_cont, 1, 0, 1, 2)
        grid.addWidget(QLabel(t('加载模式:')), 1, 2)
        self.combo_load_mode = QComboBox()
        self.combo_load_mode.addItem(t('默认（不传参数）'), "")
        self.combo_load_mode.addItem(t('auto（默认自动）'), "auto")
        self.combo_load_mode.addItem(t('none（不使用 mmap）'), "none")
        self.combo_load_mode.addItem(t('mmap（内存映射）'), "mmap")
        self.combo_load_mode.addItem(t('mlock（锁定内存）'), "mlock")
        self.combo_load_mode.addItem(t('mmap+mlock（映射并锁定）'), "mmap+mlock")
        self.combo_load_mode.addItem(t('dio（DirectIO 直读）'), "dio")
        self.combo_load_mode.setToolTip(
            t('模型加载方式（-lm / --load-mode）：\n'
              '· auto：有 mmap 就用（引擎默认）；none：不用 mmap；mmap：内存映射；\n'
              '· mlock：强制把模型留在内存不换出；mmap+mlock：内存映射并锁定；dio：DirectIO 直读。\n'
              '旧版 llama.cpp 不认识 -lm，会自动翻译成 --mlock / --no-mmap / --direct-io 旧写法。'))
        grid.addWidget(self.combo_load_mode, 1, 3)

        # ---- 第 2 行：对话模板（Jinja 模板 / 思考模式 / 思考强度）----
        self.check_jinja = QCheckBox(t('启用 Jinja 模板'))
        self.check_jinja.setToolTip(
            t('启用模型自带的 Jinja 对话模板（--jinja / --no-jinja）。\n'
              'llama.cpp 现在默认就启用 Jinja（--jinja 是默认值）；取消勾选会发送 --no-jinja，改用内置的硬编码模板。\n'
              '开启后使用模型 GGUF 元数据里的 tokenizer.chat_template，能正确套用新版模型（Qwen3.x 等）自己的对话格式，\n'
              '并且是「思考模式 / 思考强度」生效的前提。'))
        grid.addWidget(self.check_jinja, 2, 0, 1, 2)

        grid.addWidget(QLabel(t('思考模式:')), 2, 2)
        self.combo_thinking = QComboBox()
        for _name, _val in ((t('自动 (auto)'), "auto"), (t('开启思考 (on)'), "on"),
                            (t('关闭思考 (off)'), "off")):
            self.combo_thinking.addItem(_name, _val)
        self.combo_thinking.setToolTip(
            t('对应 llama-server 的 --reasoning：on=强制思考，off=关闭思考，auto=按模板/请求决定。\n'
              '只有模板里包含 enable_thinking / thinking / reasoning 时可用；\n'
              '它控制「想不想」，不控制「想多深」——深度由右侧思考强度决定。'))
        grid.addWidget(self.combo_thinking, 2, 3)

        grid.addWidget(QLabel(t('思考强度:')), 2, 4)
        self.combo_reasoning = QComboBox()
        for _name, _val in ((t('不设置'), ""), (t('低 (low)'), "low"),
                            (t('中 (medium)'), "medium"), (t('高 (high)'), "high")):
            self.combo_reasoning.addItem(_name, _val)
        self.combo_reasoning.setToolTip(
            t('传给对话模板的 reasoning_effort 变量（新引擎用原生 --reasoning-effort，旧引擎回退 --chat-template-kwargs）。\n'
              '只有模板里真的包含 reasoning_effort 时可用；档位会按模型实际支持的取值重建。\n'
              '「不设置」= 不传该参数（使用模板默认）。'))
        grid.addWidget(self.combo_reasoning, 2, 5)
        self.label_chat_status = QLabel("")
        self.label_chat_status.setStyleSheet("color: #8fd0ff;")
        self.label_chat_status.setToolTip(t('对话模板检测结果（读取模型 GGUF 的 tokenizer.chat_template）：绿色=支持，橙色=不支持/无法检测'))
        grid.addWidget(self.label_chat_status, 2, 6, 1, 2)

        # ---- 第 3 行：推理预算 + 启动行为 ----
        grid.addWidget(QLabel(t('推理预算:')), 3, 0)
        self.spin_reasoning_budget = QSpinBox()
        self.spin_reasoning_budget.setRange(-1, 1000000)
        self.spin_reasoning_budget.setValue(-1)
        self.spin_reasoning_budget.setSpecialValueText(t('-1 = 不限制'))
        self.spin_reasoning_budget.setToolTip(
            t('思考段最多能消耗的 token 数（--reasoning-budget）。\n模型在 reasoning/thinking 里用完这么多 token 后会被强制收尾、输出正式答案。\n-1 = 不限制（默认）。与「思考强度」是两套机制：一个是软引导，一个是硬上限。'))
        grid.addWidget(self.spin_reasoning_budget, 3, 1)
        self.check_residual = QCheckBox(t('启动时检测残留进程'))
        self.check_residual.setToolTip(
            t('启动时扫描系统中残留的 llama-server 进程并询问是否清理。\n若在弹窗中勾选了「不再提示」，可在此重新开启。'))
        grid.addWidget(self.check_residual, 3, 2, 1, 3)
        self.check_port_hint = QCheckBox(t('端口被占用时建议更换端口'))
        self.check_port_hint.setToolTip(
            t('启动时若发现配置的端口已被占用，则建议一个可用端口，\n确认后自动更新主界面的端口号。'))
        grid.addWidget(self.check_port_hint, 3, 5, 1, 3)

        # ---- 第 4 行：悬浮小窗 ----
        self.check_hover_pill = QCheckBox(t('缩到托盘时显示悬浮小窗'))
        self.check_hover_pill.setToolTip(
            t('点 X 收起主窗口后，屏幕右下角显示一个小胶囊：状态圆点 + 实时输出速度(tok/s)。\n鼠标停留展开数据卡片：速度 / CPU / 内存 / GPU 负载 / 显存 / API 接入数 / 模型名；\n单击=展开或收起，拖动=移动位置，双击=返回主界面，右键=菜单（打开主界面/启动模型/停止模型/隐藏图标/退出），✕=停用（可再勾选恢复）。'))
        grid.addWidget(self.check_hover_pill, 4, 0, 1, 4)
        self.check_launcher_update = QCheckBox(t('启动时检查启动器更新'))
        self.check_launcher_update.setToolTip(
            t('启动后静默检查 GitHub 是否有新版启动器；有新版时只在标题栏/状态栏提示，\n'
              '不会自动下载。可在「关于 → 检查启动器更新…」里手动升级。'))
        grid.addWidget(self.check_launcher_update, 4, 4, 1, 4)

        # ---- 第 5 行（v0.7.5）：缓存 / 上下文增强参数 ----
        grid.addWidget(QLabel(t('上下文检查点:')), 5, 0)
        self.spin_ctxcp = QSpinBox()
        self.spin_ctxcp.setRange(0, 1024)
        self.spin_ctxcp.setValue(0)
        self.spin_ctxcp.setSpecialValueText(t('0 = 不设置'))
        self.spin_ctxcp.setToolTip(
            t('每个 slot 最多保留多少个上下文检查点（--ctx-checkpoints N，0 = 不设置，用引擎默认）。\n'
              '检查点用于多轮长对话时快速回退/复用中间状态；设得越大越吃内存。'))
        grid.addWidget(self.spin_ctxcp, 5, 1)

        grid.addWidget(QLabel(t('KV缓存复用:')), 5, 2)
        self.spin_cache_reuse = QSpinBox()
        self.spin_cache_reuse.setRange(0, 65536)
        self.spin_cache_reuse.setValue(0)
        self.spin_cache_reuse.setSpecialValueText(t('0 = 不设置'))
        self.spin_cache_reuse.setToolTip(
            t('复用缓存时的最小块大小（--cache-reuse N，0 = 不设置/关闭）。\n'
              '命中前面内容时通过 KV 移位复用缓存，减少重复预填充，长对话提速明显。'))
        grid.addWidget(self.spin_cache_reuse, 5, 3)

        grid.addWidget(QLabel(t('槽位相似度:')), 5, 4)
        self.spin_sps = QDoubleSpinBox()
        self.spin_sps.setRange(-1.0, 1.0)
        self.spin_sps.setSingleStep(0.05)
        self.spin_sps.setDecimals(2)
        self.spin_sps.setValue(-1.0)
        self.spin_sps.setSpecialValueText(t('-1 = 不设置'))
        self.spin_sps.setToolTip(
            t('请求与某个 slot 历史提示词的最低相似度（--slot-prompt-similarity，取值 0~1，-1 = 不设置/引擎默认 0.1）。\n'
              '达到阈值才复用该 slot 已缓存的提示词，提高缓存命中；0 = 关闭。'))
        grid.addWidget(self.spin_sps, 5, 5)

        grid.addWidget(QLabel(t('统一KV缓存:')), 5, 6)
        self.combo_kv_unified = QComboBox()
        self.combo_kv_unified.addItem(t('默认（不传参数）'), "")
        self.combo_kv_unified.addItem(t('开启 (--kv-unified)'), "on")
        self.combo_kv_unified.addItem(t('关闭 (--no-kv-unified)'), "off")
        self.combo_kv_unified.setToolTip(
            t('所有并行 slot 是否共用一个统一 KV 缓冲（--kv-unified / --no-kv-unified）。\n'
              '默认不传：llama.cpp 在并行 slots 为自动时启用统一缓存，显式指定 slots 时关闭。\n'
              '统一后内存利用率更高，但各 slot 的上下文会互相挤占。'))
        grid.addWidget(self.combo_kv_unified, 5, 7)

        # ---- 第 6 行（v0.7.5）：服务端行为开关 ----
        self.check_tools = QCheckBox(t('启用内置工具(all)'))
        self.check_tools.setToolTip(
            t('开启实验性的内置 Agent 工具（--tools all：读文件/写文件/搜索/执行命令等）。\n'
              '⚠ 仅用于可信的本机环境：开启后模型可读写文件、执行 shell 命令；为安全会限制 CORS 到 localhost。\n'
              '需要白名单可在「附加参数」自行写 --tools read_file,get_info（不要同时勾选本项）。'))
        grid.addWidget(self.check_tools, 6, 0, 1, 2)

        self.check_no_webui = QCheckBox(t('禁用内置聊天界面'))
        self.check_no_webui.setToolTip(
            t('关闭 llama-server 自带的 Llama Chat 网页界面（--no-webui）。\n'
              '只提供 API 时勾选更省资源；勾选后「自动打开浏览器」会打开空页面，建议同时取消。'))
        grid.addWidget(self.check_no_webui, 6, 2, 1, 2)

        self.check_no_chat_special = QCheckBox(t('禁止解析输入特殊token'))
        self.check_no_chat_special.setToolTip(
            t('禁止把用户输入里的 special token 当特殊标记解析（--no-chat-input-special，llama.cpp v1.2.0+）。\n'
              '默认 llama.cpp 会解析输入中的 <|im_start|> 等标记；勾选后按普通文本处理，可防止提示词注入/越权切换角色。\n'
              '需要较新的引擎才支持，旧版引擎会自动忽略此勾选。'))
        grid.addWidget(self.check_no_chat_special, 6, 4, 1, 2)

        self.check_mmproj_gpu = QCheckBox(t('视觉投影器放 GPU'))
        self.check_mmproj_gpu.setChecked(True)
        self.check_mmproj_gpu.setToolTip(
            t('视觉投影器（mmproj）是否放到 GPU（默认开启）。\n'
              '取消勾选会发送 --no-mmproj-offload，把视觉编码器留在 CPU：省显存，但读图明显变慢。'))
        grid.addWidget(self.check_mmproj_gpu, 6, 6, 1, 2)

        # ---- 第 7 行（v0.7.5）：稠密 FFN 卸载 / 张量覆盖 ----
        grid.addWidget(QLabel(t('FFN层放CPU:')), 7, 0)
        self.spin_n_cpu_ffn = QSpinBox()
        self.spin_n_cpu_ffn.setRange(0, 512)
        self.spin_n_cpu_ffn.setValue(0)
        self.spin_n_cpu_ffn.setSpecialValueText(t('0 = 不设置'))
        self.spin_n_cpu_ffn.setToolTip(
            t('把前 N 层稠密 FFN 权重放到 CPU（--n-cpu-ffn N，0 = 不设置）。\n'
              '只对稠密模型有效（MoE 专家请用 --n-cpu-moe）；显存不够时比整层放 CPU 更细粒度。'))
        grid.addWidget(self.spin_n_cpu_ffn, 7, 1)

        grid.addWidget(QLabel(t('张量覆盖(-ot):')), 7, 2)
        self.edit_override_tensor = QLineEdit()
        self.edit_override_tensor.setPlaceholderText(t('例如: blk\\.0\\.ffn_.*=CPU'))
        self.edit_override_tensor.setToolTip(
            t('手动指定某类张量放到哪种设备（--override-tensor pattern=type,...）。\n'
              '例：blk\\.0\\.ffn_.*=CPU 把第 0 层 FFN 放 CPU；高级用法，不确定别填。'))
        grid.addWidget(self.edit_override_tensor, 7, 3, 1, 5)

        # ---- 第 8-10 行（v0.8.2）：llama.cpp v1.3.0 新增服务端参数 ----
        grid.addWidget(QLabel(t('激活类型:')), 8, 0)
        self.combo_act_type = QComboBox()
        self.combo_act_type.addItem(t('默认（不传参数，f32）'), "")
        self.combo_act_type.addItem("f32", "f32")
        self.combo_act_type.addItem("bf16", "bf16")
        self.combo_act_type.setToolTip(
            t('激活值数据类型（--act-type，llama.cpp v1.3.0 新增）。\n'
              'f32 = 默认；bf16 = 模型与设备支持时用 BF16 激活，减少激活显存占用，不支持会自动回退 f32。\n'
              '旧版引擎不支持时会自动忽略，不会导致启动失败。'))
        grid.addWidget(self.combo_act_type, 8, 1)

        grid.addWidget(QLabel(t('工具选择提示:')), 8, 2)
        self.combo_prompt_hints = QComboBox()
        self.combo_prompt_hints.addItem(t('默认（不传参数）'), "")
        self.combo_prompt_hints.addItem(t('开启 (--prompt-hints on)'), "on")
        self.combo_prompt_hints.addItem(t('关闭 (--prompt-hints off)'), "off")
        self.combo_prompt_hints.setToolTip(
            t('是否在对话提示词里加入工具选择提示（--prompt-hints on|off，v1.3.0 新增，引擎默认 on）。\n'
              '开启后帮助模型更稳定地判断何时调用工具；不使用工具时无需改动。'))
        grid.addWidget(self.combo_prompt_hints, 8, 3)

        grid.addWidget(QLabel(t('统一KV满时抢占:')), 8, 4)
        self.combo_kv_preempt = QComboBox()
        self.combo_kv_preempt.addItem(t('默认（不传参数）'), "")
        self.combo_kv_preempt.addItem(t('开启 (--kv-unified-preempt)'), "on")
        self.combo_kv_preempt.addItem(t('关闭 (--no-kv-unified-preempt)'), "off")
        self.combo_kv_preempt.setToolTip(
            t('统一 KV 缓存满时的抢占调度（--kv-unified-preempt / --no-kv-unified-preempt，v1.3.0 新增）。\n'
              '开启（引擎默认）：缓存满时暂停最新请求，腾出空间后再重算，而不是直接失败；\n'
              '关闭后缓存满时新请求会直接报错。仅在启用统一 KV 缓存时有意义。'))
        grid.addWidget(self.combo_kv_preempt, 8, 5)

        grid.addWidget(QLabel(t('提示词缓存RAM(MiB):')), 9, 0)
        self.spin_cache_ram = QSpinBox()
        self.spin_cache_ram.setRange(-2, 1048576)
        self.spin_cache_ram.setSingleStep(512)
        self.spin_cache_ram.setValue(-2)
        self.spin_cache_ram.setSpecialValueText(t('-2 = 不设置（引擎默认 8192）'))
        self.spin_cache_ram.setToolTip(
            t('提示词内存缓存上限（--cache-ram N，单位 MiB）。\n'
              '-2 = 不传，使用引擎默认 8192 MiB；-1 = 不限制；0 = 关闭提示词缓存。\n'
              '它是磁盘提示词缓存（--cache-disk）的前提，设为 0 时磁盘缓存不会生效。'))
        grid.addWidget(self.spin_cache_ram, 9, 1)

        grid.addWidget(QLabel(t('磁盘提示词缓存目录:')), 9, 2)
        self.edit_cache_disk = QLineEdit()
        self.edit_cache_disk.setPlaceholderText(t('留空 = 不启用；例如 D:\\llama-cache-disk'))
        self.edit_cache_disk.setToolTip(
            t('持久化磁盘提示词缓存目录（--cache-disk，v1.3.0 新增，实验性）。\n'
              '从内存缓存淘汰的提示词会保存在这里，服务重启后仍可复用；留空 = 不启用。\n'
              '需要提示词缓存未关闭；旧版引擎不支持时会自动忽略。'))
        grid.addWidget(self.edit_cache_disk, 9, 3, 1, 5)

        grid.addWidget(QLabel(t('磁盘缓存上限(MiB):')), 10, 0)
        self.spin_cache_disk_max = QSpinBox()
        self.spin_cache_disk_max.setRange(-1, 1048576)
        self.spin_cache_disk_max.setSingleStep(512)
        self.spin_cache_disk_max.setValue(-1)
        self.spin_cache_disk_max.setSpecialValueText(t('-1 = 不限制'))
        self.spin_cache_disk_max.setToolTip(
            t('磁盘提示词缓存目录的最大占用（--cache-disk-max-size，单位 MiB）。\n'
              '超出上限时优先删除最旧的文件；-1 = 不传，不限制大小。'))
        grid.addWidget(self.spin_cache_disk_max, 10, 1)

        grid.addWidget(QLabel(t('磁盘缓存最小Token:')), 10, 2)
        self.spin_cache_disk_min = QSpinBox()
        self.spin_cache_disk_min.setRange(0, 1048576)
        self.spin_cache_disk_min.setSingleStep(256)
        self.spin_cache_disk_min.setValue(0)
        self.spin_cache_disk_min.setSpecialValueText(t('0 = 不设置（引擎默认 1024）'))
        self.spin_cache_disk_min.setToolTip(
            t('写入或读取磁盘提示词缓存的最小 token 数（--cache-disk-min-tokens）。\n'
              '太短的提示词重新计算更快，默认 1024；0 = 不传，使用引擎默认值。'))
        grid.addWidget(self.spin_cache_disk_min, 10, 3)

        # ---- 第 11/12 行：自定义对话模板 + 附加参数（v0.7.0）----
        # 两个都是「兜底通道」：模板救模型没带模板/模板坏了的急，附加参数覆盖
        # 界面还没收录的所有 llama.cpp 参数。多行文本框独占整行宽度。
        grid.addWidget(QLabel(t('自定义对话模板:')), 11, 0, 1, 8)
        self.edit_chat_tpl = QPlainTextEdit()
        self.edit_chat_tpl.setPlaceholderText(t('留空 = 使用模型内置模板'))
        self.edit_chat_tpl.setMaximumHeight(76)
        self.edit_chat_tpl.setToolTip(
            t('自定义 Jinja 对话模板（--chat-template）：模型没带模板、或自带模板坏了时的救急通道，\n'
              '整段覆盖模型 GGUF 里的 tokenizer.chat_template。\n'
              '留空 = 不传该参数（用模型内置模板）。\n'
              '导出 .bat 时模板会自动写成 bat 同目录的随附 .jinja 文件（--chat-template-file），\n'
              '双击启动不受模板里的换行/引号影响。'))
        grid.addWidget(self.edit_chat_tpl, 12, 0, 1, 8)

        grid.addWidget(QLabel(t('附加参数:')), 13, 0, 1, 8)
        self.edit_extra_args = QPlainTextEdit()
        self.edit_extra_args.setPlaceholderText(t('例如: --seed 42 --min-p 0.05'))
        self.edit_extra_args.setMaximumHeight(56)
        self.edit_extra_args.setToolTip(
            t('界面还没收录的 llama.cpp 参数都写在这里，原样追加到启动命令末尾（兜底通道）。\n'
              '按 shell 规则拆分：含空格的值用引号包住。\n'
              '例如：--seed 42 --min-p 0.05 --no-webui\n'
              '引号不配对时整段忽略，避免把半截参数传给 llama-server。'))
        grid.addWidget(self.edit_extra_args, 14, 0, 1, 8)

        # ---- 「生成参数」分组：每行 4 组 ----
        # 第 0 行末尾：批大小（前三组 上下文预设/上下文长度/预测Token 在 _build_basic）
        self._gen_grid.addWidget(QLabel(t('批大小:')), 0, 6)
        self.spin_batch = NumberCombo(1, 16384, [
            ("256", 256), ("512", 512), ("1024", 1024), ("2048", 2048),
            ("4096", 4096), ("8192", 8192),
        ])
        self.spin_batch.setValue(2048)
        self.spin_batch.setToolTip(t('逻辑批大小（-b），影响 prompt 处理速度。默认 2048 即可。\n下拉里是常用档位，也可以直接敲任意数字；\n调大可加快长提示词的预处理，但更占显存/内存。'))
        self._gen_grid.addWidget(self.spin_batch, 0, 7)

        # 第 1 行：并行slots / 采样预设 / 温度 / Top-P
        self._gen_grid.addWidget(QLabel(t('并行slots:')), 1, 0)
        self.spin_slots = QSpinBox()
        self.spin_slots.setRange(-1, 64)
        self.spin_slots.setValue(-1)
        self.spin_slots.setSpecialValueText(t('-1 = 自动'))
        self.spin_slots.setToolTip(t('同时处理的并发请求数（-np）。\n多个客户端同时使用时建议 ≥2；每个 slot 会额外占用上下文内存。\n-1 = 自动。'))
        self._gen_grid.addWidget(self.spin_slots, 1, 1)

        self._gen_grid.addWidget(QLabel(t('采样预设:')), 1, 2)
        self.combo_sampling = QComboBox()
        for name, _v in SAMPLING_PRESETS:
            self.combo_sampling.addItem(name)
        self.combo_sampling.setToolTip(
            t('一键应用一组采样参数（温度/Top-P/Top-K/重复惩罚）。\n严谨=低温度适合写代码/翻译；均衡=日常对话；创意=高温度适合写作/脑洞。\n手动修改任一采样参数后会自动回到「自定义」。'))
        self._gen_grid.addWidget(self.combo_sampling, 1, 3)

        self._gen_grid.addWidget(QLabel(t('温度:')), 1, 4)
        self.spin_temp = QDoubleSpinBox()
        self.spin_temp.setRange(0.0, 2.0)
        self.spin_temp.setSingleStep(0.05)
        self.spin_temp.setValue(0.8)
        self.spin_temp.setToolTip(t('温度（--temp）：控制随机性/创造力。\n越低越保守严谨（0 = 每次都选最可能的词，趋于复读）；\n越高越发散创意（可能胡言乱语）。\n建议 0.3~1.2。'))
        self._gen_grid.addWidget(self.spin_temp, 1, 5)

        self._gen_grid.addWidget(QLabel("Top-P:"), 1, 6)
        self.spin_topp = QDoubleSpinBox()
        self.spin_topp.setRange(0.0, 1.0)
        self.spin_topp.setSingleStep(0.05)
        self.spin_topp.setValue(0.95)
        self.spin_topp.setToolTip(t('核采样（--top-p）：只从累计概率达到该值的候选词中选。\n0.95 = 默认；1.0 = 关闭；越小越保守。'))
        self._gen_grid.addWidget(self.spin_topp, 1, 7)

        # 第 2 行：Top-K / 重复惩罚 / GPU层数 / KV缓存(K/V)
        self._gen_grid.addWidget(QLabel("Top-K:"), 2, 0)
        self.spin_topk = QSpinBox()
        self.spin_topk.setRange(0, 200)
        self.spin_topk.setValue(40)
        self.spin_topk.setSpecialValueText(t('0 = 默认'))
        self.spin_topk.setToolTip(t('（--top-k）：只从概率最高的前 K 个候选词中选。\n40 = 默认；0 = 关闭；越小越保守。'))
        self._gen_grid.addWidget(self.spin_topk, 2, 1)

        self._gen_grid.addWidget(QLabel(t('重复惩罚:')), 2, 2)
        self.spin_rp = QDoubleSpinBox()
        self.spin_rp.setRange(0.0, 2.0)
        self.spin_rp.setSingleStep(0.1)
        self.spin_rp.setValue(1.0)
        self.spin_rp.setSpecialValueText(t('0 = 默认'))
        self.spin_rp.setToolTip(t('重复惩罚（--repeat-penalty）。\n>1 抑制重复输出，有助于缓解「无限复读/幻觉循环」；\n1.0 = 关闭；建议 1.0~1.3。'))
        self._gen_grid.addWidget(self.spin_rp, 2, 3)

        self._gen_grid.addWidget(QLabel(t('GPU层数:')), 2, 4)
        self.combo_ngl = QComboBox()
        self.combo_ngl.setEditable(True)
        self.combo_ngl.addItems(["all", "auto", "0", "1", "10", "20", "32", "40", "64"])
        self.combo_ngl.setToolTip(
            t('卸载到 GPU 显存中的层数（-ngl）。\nall = 尽可能全部放入显存；auto = 自动判断；0 = 纯 CPU 运行；也可填具体层数。\n与多显卡部署不冲突：ngl 决定总共卸载多少层，\n-ts/-sm（多显卡区）再决定这些层如何在多张卡之间分配。'))
        self._gen_grid.addWidget(self.combo_ngl, 2, 5)

        # ---- 第 3 行：MoE 专家卸载（12-09 用户要求从「高级参数」移入「生成参数」）----
        # 解决 -ngl all 把全部专家塞进显存；与生成参数同区便于对照显存预算调档
        self._gen_grid.addWidget(QLabel(t('MoE 专家:')), 3, 0)
        self.combo_moe = QComboBox()
        self.combo_moe.addItem(t('不额外处理（-ngl 决定）'), "off")
        self.combo_moe.addItem(t('全部放 CPU（--cpu-moe）'), "cpu")
        self.combo_moe.addItem(t('前 N 层放 CPU（--n-cpu-moe）'), "n")
        self.combo_moe.setToolTip(
            t('MoE 模型的专家权重默认跟着 -ngl 一起进显存。\n'
              '显存不够时：全部放 CPU = --cpu-moe（最省显存、最慢）；\n'
              '前 N 层放 CPU = --n-cpu-moe N（MoE 最常用，按显存试 N）。\n'
              '稠密模型此设置无效。'))
        self._gen_grid.addWidget(self.combo_moe, 3, 1)
        self._gen_grid.addWidget(QLabel(t('专家层数 N:')), 3, 2)
        self.spin_moe_layers = QSpinBox()
        self.spin_moe_layers.setRange(0, 512)
        self.spin_moe_layers.setValue(0)
        self.spin_moe_layers.setSpecialValueText(t('0 = 不启用'))
        self.spin_moe_layers.setToolTip(
            t('--n-cpu-moe N：把前 N 层的专家权重放 CPU，其余层仍在 GPU。\n'
              '从 1 开始逐层加，直到显存够用；N 越大越省显存、越慢。'))
        self._gen_grid.addWidget(self.spin_moe_layers, 3, 3)
        self._gen_grid.addWidget(QLabel(t('专家缓存(MiB):')), 3, 4)
        self.spin_moe_cache = QSpinBox()
        self.spin_moe_cache.setRange(0, 65536)
        self.spin_moe_cache.setValue(0)
        self.spin_moe_cache.setSpecialValueText(t('0 = 不设置'))
        self.spin_moe_cache.setToolTip(
            t('--moe-cache-mib N：CPU 专家权重的 GPU 缓存大小。\n'
              '0 = 不传该参数；显存有富余时可设 256~2048 提升 MoE 速度。'))
        self._gen_grid.addWidget(self.spin_moe_cache, 3, 5)
        self._gen_grid.addWidget(QLabel(t('卸载预设:')), 3, 6)
        # 档位是「目标」，不是显存×内存的静态组合表：同一档在不同模型、不同显存下算出的
        # N 完全不同，所以交给 moe_advisor 按每层专家的真实字节数现算，提示行把过程摆出来。
        self.combo_moe_preset = QComboBox()
        self.combo_moe_preset.addItem(t('（手动设置，不套用）'), "")
        for _p in MOE_PRESETS:
            self.combo_moe_preset.addItem(_p["label"], _p["key"])
        self.combo_moe_preset.setToolTip(
            t('选一个目标，启动器按本机显存/内存 + 这个模型每层专家的实际大小，\n'
              '算出该卸载几层（--n-cpu-moe N）与专家缓存（--moe-cache-mib）。\n'
              '换模型或改上下文长度后再选一次即可重算；提示行写明计算过程。'))
        self._gen_grid.addWidget(self.combo_moe_preset, 3, 7)

        # ---- 第 4 行（v0.7.5）：MoE 自动适配 / host 内存缓存层（对应 v1.2.0 之后 nightly 新参数）----
        self.check_moe_cache_fit = QCheckBox(t('MoE缓存自动适配'))
        self.check_moe_cache_fit.setToolTip(
            t('让引擎按空闲显存/内存自动挑选 MoE 缓存参数（--moe-cache-fit，v1.2.0 之后的 nightly 才有）：\n'
              '自动补全 --n-cpu-moe、--moe-cache-mib、--moe-cache-host-mib、--load-mode、线程、批大小等未显式设置的参数。\n'
              '显式填写的项优先，不会被覆盖；旧版引擎会自动忽略本项。'))
        self._gen_grid.addWidget(self.check_moe_cache_fit, 5, 0, 1, 2)
        self._gen_grid.addWidget(QLabel(t('Host缓存(MiB):')), 5, 2)
        self.spin_moe_cache_host = QSpinBox()
        self.spin_moe_cache_host.setRange(0, 1048576)
        self.spin_moe_cache_host.setValue(0)
        self.spin_moe_cache_host.setSpecialValueText(t('0 = 不设置'))
        self.spin_moe_cache_host.setToolTip(
            t('MoE 缓存的 host 内存层大小（--moe-cache-host-mib N，0 = 不设置）。\n'
              '用于模型连内存都放不下时，在 MoE 缓存与模型文件之间加一层 host RAM 缓冲；\n'
              '需配合 --moe-cache-mib 或 --moe-cache-fit。仅 v1.2.0 之后的 nightly 引擎支持。'))
        self._gen_grid.addWidget(self.spin_moe_cache_host, 5, 3)
        self._gen_grid.addWidget(QLabel(t('CPU计算占比:')), 5, 4)
        self.spin_moe_cpu_share = QDoubleSpinBox()
        self.spin_moe_cpu_share.setRange(0.0, 1.0)
        self.spin_moe_cpu_share.setSingleStep(0.05)
        self.spin_moe_cpu_share.setDecimals(2)
        self.spin_moe_cpu_share.setValue(0.0)
        self.spin_moe_cpu_share.setSpecialValueText(t('0 = 不设置'))
        self.spin_moe_cpu_share.setToolTip(
            t('MoE 缓存已满时，未命中的专家改为由 CPU 从 host 缓存直接计算的比例（--moe-cache-cpu-share，0~1）。\n'
              '0 = 不传（默认，未命中时上传给 GPU 计算）；调高可减少 GPU 上传开销，但会占用 CPU 算力。\n'
              '仅 MoE 模型且开启专家缓存时有效，旧版引擎会自动忽略。'))
        self._gen_grid.addWidget(self.spin_moe_cpu_share, 5, 5)

        self.label_moe_hint = QLabel(t('MoE 模型显存不足时优先用「前 N 层放 CPU」'))
        self.label_moe_hint.setStyleSheet("color: #8a8a8a;")
        self.label_moe_hint.setWordWrap(True)
        self._gen_grid.addWidget(self.label_moe_hint, 6, 2, 1, 6)

        # 第 4 行：微批（-ub）。它和「批大小」不是一回事：
        #   （12-09 用户要求下移一行：给 MoE 行让位）
        #   -b   是逻辑批（一次处理多少个 token 组成一批）
        #   -ub  是**物理微批**：一次真正进 GPU 计算的 token 数上限
        # 关掉 Flash Attention 时，注意力分数矩阵按 ub × 上下文 物化，
        # 这是「小模型 + 大 batch 也炸显存」的主要来源（见显存预估里的「批处理峰值」）。
        self._gen_grid.addWidget(QLabel(t('微批(-ub):')), 4, 0)
        self.spin_ub = NumberCombo(1, 8192, [
            ("64", 64), ("128", 128), ("256", 256), ("512", 512),
            ("1024", 1024), ("2048", 2048),
        ])
        self.spin_ub.setValue(512)
        self.spin_ub.setToolTip(
            t('物理微批大小（-ub），llama.cpp 默认 512，一般不用改。\n'
              '它是「一次真正进 GPU 计算的 token 数」上限：关掉 Flash Attention（-fa off）时，\n'
              '注意力分数矩阵按 微批 × 上下文长度 分配显存，微批越大、上下文越长，峰值越高。\n'
              '长上下文（≥32K）建议保持 256~512；调成 2048 这类值容易在启动时报显存分配失败。\n'
              '不会超过「批大小(-b)」：超过时按批大小下发。'))
        self._gen_grid.addWidget(self.spin_ub, 4, 1)

        # ---- KV 缓存 K/V：从「高级参数」移入「生成参数」----
        self.combo_kvc_k = QComboBox()
        self.combo_kvc_k.addItems(KV_CACHE_TYPES)
        self.combo_kvc_k.setCurrentText("f16")
        self.combo_kvc_k.setToolTip(
            t('KV 缓存 K（Key）部分的量化类型，对应参数 -ctk，可与 V 独立设置。\nf16 = 默认质量好；q8_0/q4_0 = 更省显存但精度略降；f32 = 最占显存。'))
        self.combo_kvc_v = QComboBox()
        self.combo_kvc_v.addItems(KV_CACHE_TYPES)
        self.combo_kvc_v.setCurrentText("f16")
        self.combo_kvc_v.setToolTip(
            t('KV 缓存 V（Value）部分的量化类型，对应参数 -ctv，可与 K 独立设置。\nK/V 可分别选不同精度；常见做法：K 用 q8_0、V 用 f16，兼顾精度与显存。'))
        kv_box = QWidget()
        kv_lay = QHBoxLayout(kv_box)
        kv_lay.setContentsMargins(0, 0, 0, 0)
        kv_lay.setSpacing(4)
        kv_lay.addWidget(self.combo_kvc_k, 1)
        kv_lay.addWidget(self.combo_kvc_v, 1)
        kv_label = QLabel(t('KV缓存K/V:'))
        kv_label.setToolTip(t('KV 缓存量化类型（K=-ctk / V=-ctv），可分别设置；\n常见做法：K 用 q8_0、V 用 f16，兼顾精度与显存。'))
        self._gen_grid.addWidget(kv_label, 2, 6)
        self._gen_grid.addWidget(kv_box, 2, 7)

        # 高级参数行数较多（v0.8.2 再增 3 行）：放进纵向滚动区，窗口高度受限时
        # 可滚动查看全部控件，避免折叠面板被压缩后多行叠在一起。
        advanced_host = QWidget()
        advanced_host.setLayout(grid)
        # 横向忽略内容的 sizeHint：8 列网格和跨列多行文本框自然宽度很大，
        # 交给滚动区按视口宽度收缩，避免出现横向滚动条。
        advanced_host.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        advanced_scroll = QScrollArea()
        advanced_scroll.setObjectName('advanced_scroll')
        advanced_scroll.setWidgetResizable(True)
        advanced_scroll.setFrameShape(QFrame.Shape.NoFrame)
        advanced_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        advanced_scroll.setMinimumHeight(60)
        advanced_scroll.setWidget(advanced_host)
        lay.addWidget(advanced_scroll)
