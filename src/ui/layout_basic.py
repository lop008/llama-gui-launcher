# -*- coding: utf-8 -*-
"""界面构建：基础设置页、高级参数页、GPU 分配页（控件与默认值）。"""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QPlainTextEdit, QPushButton, QSpinBox, QVBoxLayout, QWidget,
)
from ..cmd_builder import KV_CACHE_TYPES, SPLIT_MODES
from ..i18n import t
from ..moe_advisor import PRESETS as MOE_PRESETS
from ..presets import PRESETS, SAMPLING_PRESETS
from .kit import NumberCombo
from .widgets import CollapsibleBox


class LayoutBasicMixin:

    def _build_basic(self, lay):
        # ---- A4: 「生成参数」分组（先创建；控件由 basic/advanced 两处添加进来）----
        # v0.7.0 用户要求：生成参数区可折叠，与基本/高级/多显卡同款折叠交互。
        # 默认展开保持旧行为；属性名沿用 group_gen，测试与外部引用零改动。
        self.group_gen = CollapsibleBox(t('生成参数'))
        self._gen_grid = QGridLayout()
        self.group_gen.layout().addLayout(self._gen_grid)
        self._gen_grid.setContentsMargins(8, 2, 8, 6)
        self._gen_grid.setHorizontalSpacing(10)
        self._gen_grid.setVerticalSpacing(6)
        # 标签列不伸缩、控件列平均伸缩：四组「标签+控件」均匀铺满整行，标签完整可见
        for _c in (0, 2, 4, 6):
            self._gen_grid.setColumnStretch(_c, 0)
        for _c in (1, 3, 5, 7):
            self._gen_grid.setColumnStretch(_c, 1)

        grid = QGridLayout()
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(4)
        # 标签列/按钮列不伸缩；监听地址(1)与 API Key(5) 两列平分多余宽度
        grid.setColumnStretch(0, 0)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(2, 0)
        grid.setColumnStretch(3, 0)
        grid.setColumnStretch(4, 0)
        grid.setColumnStretch(5, 1)
        for _c in (6, 7, 8):
            grid.setColumnStretch(_c, 0)

        # ---- 目录类设置（模型 / 启动器 / 数据）并排一行，充分利用横向宽度 ----
        self.edit_dir = QLineEdit()
        self.edit_dir.setPlaceholderText(t('扫描模型的根目录'))
        self.edit_dir.setToolTip(t('模型扫描根目录。程序会在此目录的 2~3 级子目录内扫描 .gguf 模型（自动跳过 .venv/.git 等无关目录）。'))
        btn_dir = QPushButton(t('浏览…'))
        btn_dir.clicked.connect(self._browse_dir)
        btn_dir.setToolTip(t('选择模型扫描目录'))
        self.btn_refresh = QPushButton(t('刷新模型'))
        self.btn_refresh.clicked.connect(lambda: self.refresh_models())
        self.btn_refresh.setToolTip(t('重新扫描模型目录下的所有 GGUF 模型文件'))

        self.edit_launcher = QLineEdit()
        self.edit_launcher.setPlaceholderText(t('留空 = 模型目录\\llama-server.exe'))
        self.edit_launcher.setToolTip(
            t('启动服务时使用的可执行文件（默认 llama-server.exe）。\n若将来 llama 改名字或路径不同，可在此直接用文件选择器指定新文件。\n留空 = 自动回退到 模型目录\\llama-server.exe'))
        btn_launcher = QPushButton(t('浏览…'))
        btn_launcher.clicked.connect(self._browse_launcher)
        btn_launcher.setToolTip(t('选择启动器可执行文件（*.exe）'))
        btn_launcher_clear = QPushButton(t('清除'))
        btn_launcher_clear.clicked.connect(self._clear_launcher)
        btn_launcher_clear.setToolTip(t('清除自定义启动器文件，恢复为自动查找'))

        self.edit_data_dir = QLineEdit()
        self.edit_data_dir.setPlaceholderText(t('留空 = 程序所在目录'))
        # A3: tooltip 按实际行为撰写（redirect_data_dir 只迁移 config.json，不复制旧统计/日志）
        self.edit_data_dir.setToolTip(
            t('存放本地数据：config.json 权威副本、使用统计 stats.json、运行日志 logs/、联网查询缓存 hf_model_cache.json。\n留空 = 程序所在目录。切换后新产生的数据写入新目录，并在程序目录留下指向文件（已有的统计/日志文件不会自动迁移）。'))
        btn_data_dir = QPushButton(t('浏览…'))
        btn_data_dir.clicked.connect(self._browse_data_dir)
        btn_data_dir.setToolTip(t('选择数据存储目录'))
        btn_data_reset = QPushButton(t('恢复默认'))
        btn_data_reset.clicked.connect(self._reset_data_dir)
        btn_data_reset.setToolTip(t('恢复为程序所在目录'))

        def _path_group(label_text, edit, *buttons):
            box = QWidget()
            h = QHBoxLayout(box)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(4)
            h.addWidget(QLabel(label_text))
            h.addWidget(edit, 1)
            for b in buttons:
                h.addWidget(b)
            return box

        dir_row = QWidget()
        dir_lay = QHBoxLayout(dir_row)
        dir_lay.setContentsMargins(0, 0, 0, 0)
        dir_lay.setSpacing(10)
        dir_lay.addWidget(_path_group(t('模型目录:'), self.edit_dir, btn_dir, self.btn_refresh), 1)
        dir_lay.addWidget(_path_group(t('启动器文件:'), self.edit_launcher, btn_launcher, btn_launcher_clear), 1)
        dir_lay.addWidget(_path_group(t('数据目录:'), self.edit_data_dir, btn_data_dir, btn_data_reset), 1)
        grid.addWidget(dir_row, 0, 0, 1, 9)

        # ---- A2: 排序方式移到「主模型」行末尾（功能 1）----
        self.combo_sort = QComboBox()
        for name in (t('目录+文件名'), t('大小降序'), t('名称')):
            self.combo_sort.addItem(name)
        self.combo_sort.setToolTip(
            t('模型列表排序方式：\n· 目录+文件名 = 先按所在目录、再按文件名从小到大（自然排序，默认）；\n· 大小降序 = 大文件在前；\n· 名称 = 仅按文件名从小到大。'))
        self.combo_sort.setMinimumWidth(118)

        # ---- 功能 5：主模型 / 视觉模型 / 排序 并排一行（功能不变）----
        self.combo_model = QComboBox()
        self.combo_model.setToolTip(t('选择要加载的 GGUF 主模型（自动扫描目录得到）'))
        self.combo_mmproj = QComboBox()
        self.combo_mmproj.setToolTip(t('视觉模型（mmproj）文件，负责把图像编码成模型能理解的向量。\n只列出与主模型同一目录下的 mmproj（保证配套一致），或选择「（不使用）」以纯文本模式运行。\n鼠标悬停可查看完整路径。'))
        self.combo_mmproj.addItem(t('（不使用）'), None)
        self.label_mmproj_warn = QLabel("")
        self.label_mmproj_warn.setStyleSheet("color: #ff6a6a;")
        self.label_mmproj_warn.setWordWrap(True)

        model_row = QWidget()
        mrow = QHBoxLayout(model_row)
        mrow.setContentsMargins(0, 0, 0, 0)
        mrow.setSpacing(6)
        mrow.addWidget(QLabel(t('主模型:')))
        mrow.addWidget(self.combo_model, 4)
        mrow.addWidget(QLabel(t('视觉模型:')))
        mrow.addWidget(self.combo_mmproj, 4)
        mrow.addWidget(QLabel(t('排序:')))
        mrow.addWidget(self.combo_sort, 1)
        mrow.addWidget(self.label_mmproj_warn, 2)

        # ---- v0.5.15：投机解码（方式 + 「自动」优先级 + 草稿 + 长度）+ 辅助文件摘要 ----
        self.combo_spec = QComboBox()
        self.combo_spec.setMinimumWidth(150)
        self.combo_spec.setToolTip(
            t('投机解码：先由草稿「猜」出若干 token，再交给主模型一次性验证，猜中即加速，输出结果不变。\n'
              '· 自动 = 按「排序」里设定的顺序，挑第一个当前可用的方式；\n'
              '· 不启用 = 不下发 --spec-type；\n'
              '· MTP = 用模型自带的 MTP 头，不需要额外文件；\n'
              '· DFlash / DSpark / LiliCorr / EAGLE-3 / 小模型草稿 = 需要下载对应的草稿模型；\n'
              '· n-gram 系列 = 不需要任何草稿文件，遇到重复片段时加速，几乎所有模型都能用。\n'
              '灰色条目 = 本机 llama-server 不认这种方式，更新 llama.cpp 后可用。'))
        self.label_spec_status = QLabel("")
        self.label_spec_status.setStyleSheet("color: #8fd0ff;")
        self.label_spec_status.setToolTip(
            t('当前投机方式的状态：绿色=可用，橙色=缺草稿文件或没检测到，红色=本机 llama.cpp 不支持。悬停看具体原因。'))
        self.combo_draft = QComboBox()
        self.combo_draft.setMinimumWidth(200)
        self.combo_draft.setToolTip(
            t('草稿模型文件。默认「（自动配对）」= 使用与主模型同一目录、命名配套的草稿头；\n'
              '需要草稿的方式找不到配套文件时会提示下载。悬停可查看完整路径。'))
        self.btn_spec_download = QPushButton(t('下载草稿'))
        self.btn_spec_download.setAutoDefault(False)
        self.btn_spec_download.setToolTip(
            t('在 HuggingFace 上找与当前模型配套的草稿模型：官方 GGUF 仓库优先（可直接下载）；\n'
              '第三方仓库需要自己转换格式，列表里会标注说明。'))
        self.spin_spec_n = QSpinBox()
        self.spin_spec_n.setRange(0, 32)
        self.spin_spec_n.setValue(0)
        self.spin_spec_n.setSpecialValueText(t('引擎默认(3)'))
        self.spin_spec_n.setToolTip(
            t('--spec-draft-n-max：一次让草稿猜多少个 token 再交给主模型验证（引擎默认 3）。\n'
              '不是越大越快：猜错的部分要回退重算，显存也会多占一些。0 = 不传该参数，用引擎默认。'))

        self.btn_spec_order = QPushButton(t('排序'))
        self.btn_spec_order.setToolTip(
            t('调整「自动」的优先级：排在上面的方式先尝试。\n'
              '打开后可以按住条目上下拖动，也可以用 ▲▼ / Alt+↑↓。'))

        spec_row = QWidget()
        sp_row = QHBoxLayout(spec_row)
        sp_row.setContentsMargins(0, 0, 0, 0)
        sp_row.setSpacing(6)
        sp_row.addWidget(QLabel(t('投机解码:')))
        sp_row.addWidget(self.combo_spec, 3)
        sp_row.addWidget(self.btn_spec_order)
        sp_row.addWidget(self.label_spec_status, 5)
        sp_row.addWidget(QLabel(t('草稿模型:')))
        sp_row.addWidget(self.combo_draft, 4)
        sp_row.addWidget(self.btn_spec_download)
        sp_row.addWidget(QLabel(t('草稿长度:')))
        sp_row.addWidget(self.spin_spec_n)

        self.btn_aux = QPushButton("")
        self.btn_aux.setFlat(True)
        self.btn_aux.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_aux.setStyleSheet("border: none; text-align: left; color: #8a8a8a;")
        self.btn_aux.setToolTip(
            t('这些文件不是独立模型，所以不出现在主模型列表里：\n'
              '· 视觉投影（mmproj）= 负责把图片编码成模型能读懂的向量；\n'
              '· 投机草稿头 = MTP / DFlash / DSpark 等加速用的小文件；\n'
              '· 量化标定文件（imatrix）= 制作量化模型时用，运行不需要。\n'
              '点击查看清单、所在目录与它对应的主模型。'))
        self.label_spec_hint = QLabel(t('（点「排序」调整「自动」的尝试顺序）'))
        self.label_spec_hint.setStyleSheet("color: #8a8a8a;")

        aux_row = QWidget()
        ax_row = QHBoxLayout(aux_row)
        ax_row.setContentsMargins(0, 0, 0, 0)
        ax_row.setSpacing(6)
        ax_row.addWidget(self.btn_aux)
        ax_row.addWidget(self.label_spec_hint)
        ax_row.addStretch(1)

        # 三行合成一块，仍然占网格第 1 行：下面的监听地址/端口等行号全部不用动
        model_block = QWidget()
        mb_lay = QVBoxLayout(model_block)
        mb_lay.setContentsMargins(0, 0, 0, 0)
        mb_lay.setSpacing(4)
        mb_lay.addWidget(model_row)
        mb_lay.addWidget(spec_row)
        mb_lay.addWidget(aux_row)
        grid.addWidget(model_block, 1, 0, 1, 9)
        self._rebuild_spec_combo()
        self._update_aux_summary()

        grid.addWidget(QLabel(t('监听地址:')), 2, 0)
        self.edit_host = QLineEdit()
        self.edit_host.setToolTip(t('服务监听的地址（Host）。\n127.0.0.1 = 仅本机访问；0.0.0.0 = 局域网内其他设备也能访问。'))
        grid.addWidget(self.edit_host, 2, 1)

        grid.addWidget(QLabel(t('端口:')), 2, 2)
        self.spin_port = QSpinBox()
        self.spin_port.setRange(1, 65535)
        self.spin_port.setValue(8080)
        self.spin_port.setToolTip(t('服务监听的端口（默认 8080）。\nOpenAI 兼容接口地址为 http(s)://监听地址:端口/v1'))
        grid.addWidget(self.spin_port, 2, 3)

        # ---- API Key：从高级参数移到此处（端口之后、局域网共享之前）----
        grid.addWidget(QLabel("API Key:"), 2, 4)
        self.edit_apikey = QLineEdit()
        self.edit_apikey.setEchoMode(QLineEdit.EchoMode.Password)
        self.edit_apikey.setToolTip(t('API 密钥（--api-key）。\n设置后客户端调用接口必须携带此 Key，否则会被拒绝。\n留空 = 不设密钥，任何人都能访问。'))
        grid.addWidget(self.edit_apikey, 2, 5)

        # ---- 局域网共享 / HTTPS / 本机 IP：与监听地址同一行，紧凑排布 ----
        self.check_lan = QCheckBox(t('局域网共享'))
        self.check_lan.setToolTip(
            t('勾选后监听地址自动设为 0.0.0.0，局域网内其他电脑可通过「本机IP:端口」访问本服务。\n取消勾选恢复为 127.0.0.1（仅本机可访问）。'))
        grid.addWidget(self.check_lan, 2, 6)

        self.check_ssl = QCheckBox(t('启用 HTTPS'))
        self.check_ssl.setToolTip(
            t('勾选后以 HTTPS 协议提供服务，并自动生成自签名证书。\n若数据目录含中文等非 ASCII 字符，证书会改放到英文目录（避免 llama-server 无法读取）。\n浏览器首次访问会提示「不安全」，手动信任即可；对外正式使用建议换成受信任证书。'))
        grid.addWidget(self.check_ssl, 2, 7)

        self.label_local_ip = QLabel("")
        self.label_local_ip.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.label_local_ip.setToolTip(t('本机在局域网中的访问地址，可直接复制给其他设备使用。'))
        grid.addWidget(self.label_local_ip, 2, 8)

        # GPU层数(-ngl) 已移入「生成参数」分组（见 _build_advanced）

        lay.addLayout(grid)

        # ---- A4: 上下文预设 / 上下文长度 / 预测Token → 「生成参数」分组 ----
        self._gen_grid.addWidget(QLabel(t('上下文预设:')), 0, 0)
        self.combo_preset = QComboBox()
        for name, _ctx in PRESETS:
            self.combo_preset.addItem(name)
        self.combo_preset.setToolTip(t('根据显卡显存大小，一键应用推荐的「上下文长度」（只修改「上下文长度」参数）。\n点选后「上下文长度」会同步更新为该档位；手动修改「上下文长度」后此下拉会自动回显对应档位或「自定义」。\n例：24GB 显存推荐 512K 上下文。\n\n注意：这只按显存档位给上下文，**不代表一定能跑起来**——权重 + KV + 批处理峰值（微批 × 上下文）合计仍可能超显存，\n尤其关掉 Flash Attention 或把「微批(-ub)」设大时。要下结论请用「工具 → 启动文件 → 校验启动文件 → 合理性体检」。'))
        self._gen_grid.addWidget(self.combo_preset, 0, 1)

        self._gen_grid.addWidget(QLabel(t('上下文长度:')), 0, 2)
        self.spin_ctx = QSpinBox()
        self.spin_ctx.setRange(256, 1048576)
        self.spin_ctx.setSingleStep(1024)
        self.spin_ctx.setValue(32768)
        self.spin_ctx.setToolTip(t('上下文长度（token），即模型一次会话最多能「记住」的对话量。\n这是真正传给 llama-server 的参数（-c），可自由设为任意值。\n越大越占显存/内存，也越慢。建议 ≤ 模型的训练上下文。\n可参考「模型信息」页显示的模型训练上下文。'))
        self._gen_grid.addWidget(self.spin_ctx, 0, 3)

        self._gen_grid.addWidget(QLabel(t('预测Token:')), 0, 4)
        # 下拉是常用档位，也能直接敲数字（NumberCombo：value()/setValue() 与 QSpinBox 同形）
        self.spin_np = NumberCombo(-1, 1000000, [
            (t('-1 = 无限输出'), -1), ("1024", 1024), ("2048", 2048), ("4096", 4096),
            ("8192", 8192), ("16384", 16384), ("32768", 32768), ("65536", 65536),
        ])
        self.spin_np.setValue(8192)
        self.spin_np.setToolTip(t('每次回答最多生成的 token 数（-n）。\n-1 = 不限制，直到模型输出结束符为止；\n若模型「停不下来/无限复读」，可调小此值限制回答长度。\n下拉里是常用档位，也可以直接敲任意数字。'))
        self._gen_grid.addWidget(self.spin_np, 0, 5)

        lay.addWidget(self.group_gen)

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

        # ---- 第 9/10 行：自定义对话模板 + 附加参数（v0.7.0）----
        # 两个都是「兜底通道」：模板救模型没带模板/模板坏了的急，附加参数覆盖
        # 界面还没收录的所有 llama.cpp 参数。多行文本框独占整行宽度。
        grid.addWidget(QLabel(t('自定义对话模板:')), 9, 0, 1, 8)
        self.edit_chat_tpl = QPlainTextEdit()
        self.edit_chat_tpl.setPlaceholderText(t('留空 = 使用模型内置模板'))
        self.edit_chat_tpl.setMaximumHeight(76)
        self.edit_chat_tpl.setToolTip(
            t('自定义 Jinja 对话模板（--chat-template）：模型没带模板、或自带模板坏了时的救急通道，\n'
              '整段覆盖模型 GGUF 里的 tokenizer.chat_template。\n'
              '留空 = 不传该参数（用模型内置模板）。\n'
              '导出 .bat 时模板会自动写成 bat 同目录的随附 .jinja 文件（--chat-template-file），\n'
              '双击启动不受模板里的换行/引号影响。'))
        grid.addWidget(self.edit_chat_tpl, 10, 0, 1, 8)

        grid.addWidget(QLabel(t('附加参数:')), 11, 0, 1, 8)
        self.edit_extra_args = QPlainTextEdit()
        self.edit_extra_args.setPlaceholderText(t('例如: --seed 42 --min-p 0.05'))
        self.edit_extra_args.setMaximumHeight(56)
        self.edit_extra_args.setToolTip(
            t('界面还没收录的 llama.cpp 参数都写在这里，原样追加到启动命令末尾（兜底通道）。\n'
              '按 shell 规则拆分：含空格的值用引号包住。\n'
              '例如：--seed 42 --min-p 0.05 --no-webui\n'
              '引号不配对时整段忽略，避免把半截参数传给 llama-server。'))
        grid.addWidget(self.edit_extra_args, 12, 0, 1, 8)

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

        lay.addLayout(grid)

    def _build_gpu(self, lay):
        """多显卡设置面板（功能 3）。"""
        row0 = QHBoxLayout()
        self.btn_detect_gpus = QPushButton(t('检测 GPU'))
        self.btn_detect_gpus.setToolTip(
            t('运行 llama-server --list-devices 列出本机可用设备（CUDA0/CUDA1…），\n勾选要参与计算的显卡；只勾一张 = 指定只用该卡，多张 = 拆分到多卡。'))
        row0.addWidget(self.btn_detect_gpus)
        self.label_gpus = QLabel(t('尚未检测'))
        self.label_gpus.setStyleSheet("color: #8fd0ff;")
        row0.addWidget(self.label_gpus, 1)
        lay.addLayout(row0)

        # GPU 复选框容器（检测后动态填充）
        self.gpu_panel = QWidget()
        self.gpu_layout = QHBoxLayout(self.gpu_panel)
        self.gpu_layout.setContentsMargins(4, 2, 4, 2)
        self.gpu_checks = []   # [QCheckBox]，data = 设备名（如 CUDA0）
        lay.addWidget(self.gpu_panel)

        # ---- A5: 每卡权重分配（检测后动态生成；row 0 为自动分配按钮）----
        self.gpu_ratio_panel = QWidget()
        self.gpu_ratio_layout = QGridLayout(self.gpu_ratio_panel)
        self.gpu_ratio_layout.setHorizontalSpacing(8)
        self.gpu_ratio_layout.setVerticalSpacing(6)
        self.gpu_ratio_spins = []     # [QDoubleSpinBox]，每张检测到的卡一个
        self._gpu_ratio_labels = []   # 对应的 QLabel（重建时清理用）
        self.btn_auto_split = QPushButton(t('按显存自动分配'))
        self.btn_auto_split.setEnabled(False)
        self.btn_auto_split.setToolTip(
            t('检测 GPU（≥2 张且可用 nvidia-smi）后可用：\n查询每张卡总显存，按比例换算成整数权重填入 tensor-split。'))
        self.btn_auto_split.clicked.connect(self._auto_split_by_vram)
        self.gpu_ratio_layout.addWidget(self.btn_auto_split, 0, 0)
        self.gpu_ratio_panel.setVisible(False)
        lay.addWidget(self.gpu_ratio_panel)

        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(6)
        grid.addWidget(QLabel(t('拆分模式:')), 0, 0)
        self.combo_split_mode = QComboBox()
        for m in SPLIT_MODES:
            self.combo_split_mode.addItem(m)
        self.combo_split_mode.setCurrentText("layer")
        self.combo_split_mode.setToolTip(
            t('多卡拆分方式（-sm）：\n· layer = 按层切分（默认，KV 也跨卡）；\n· row = 按行并行切分权重；\n· tensor = 张量级切分（实验性）；\n· none = 只用单卡。'))
        grid.addWidget(self.combo_split_mode, 0, 1)

        grid.addWidget(QLabel("tensor-split:"), 0, 2)
        self.edit_tensor_split = QLineEdit()
        self.edit_tensor_split.setPlaceholderText(t('如 3,1（留空=均分）'))
        self.edit_tensor_split.setToolTip(
            t('各 GPU 的算力权重比例（-ts），逗号分隔，例如两张卡写 3,1。\n显存差异大时建议按显存比例填写；留空 = llama.cpp 自动均分。'))
        grid.addWidget(self.edit_tensor_split, 0, 3)

        grid.addWidget(QLabel(t('主GPU:')), 0, 4)
        self.spin_main_gpu = QSpinBox()
        self.spin_main_gpu.setRange(0, 63)
        self.spin_main_gpu.setValue(0)
        self.spin_main_gpu.setToolTip(
            t('主 GPU 索引（-mg）：中间结果/KV 的归属卡，一般保持 0。'))
        grid.addWidget(self.spin_main_gpu, 0, 5)

        tip = QLabel(
            t('提示：勾选 ≥2 张显卡后才会添加 -dev/-sm/-ts 参数；单卡/不勾选 = 行为与原来一致（自动选卡）。\nGPU层数(-ngl)与多显卡部署不冲突：-ngl 决定总共卸载多少层到显存，\n-ts(tensor-split)/-sm(拆分模式) 再决定这些层如何在多张卡之间分配；-ngl all = 全部放卡上。'))
        tip.setStyleSheet("color: #888;")
        tip.setWordWrap(True)
        lay.addWidget(tip)
        lay.addLayout(grid)
