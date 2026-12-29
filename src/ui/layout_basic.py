# -*- coding: utf-8 -*-
"""界面构建：基础设置页与 GPU 分配页（高级参数页拆到 layout_advanced.py）。"""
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


from .layout_advanced import LayoutAdvancedMixin


class LayoutBasicMixin(LayoutAdvancedMixin):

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
