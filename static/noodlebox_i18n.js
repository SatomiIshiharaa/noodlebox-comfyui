/* NoodleBox · ComfyUI Desktop — Complete Chinese / English i18n Dictionary & Live Switcher */
(function () {
  const EN_EXACT = {
    // Brand & Navigation
    "面条盒": "NoodleBox",
    "生图工作台": "NoodleBox",
    "快速生图": "Generate",
    "节点画布": "Node Canvas",
    "我的工作流": "Workflows",
    "工作流管理": "Workflows",
    "模型开关": "Models",
    "本地模型": "Models",
    "模型管理": "Models",
    "最近出图": "Gallery",
    "成图画廊": "Gallery",
    "历史成图": "Gallery",
    "我的收藏": "Favorites",
    "历史记录": "History",
    "提示词历史": "Prompt History",
    "图像反推": "Image Tagger",
    "提示词润色": "Prompt Polish",
    "保存提示词": "Saved Prompts",
    "常用词库": "Saved Prompts",
    "系统设置": "Settings",
    "软件设置": "Settings",
    "设置": "Settings",
    "快捷目录": "Quick Folders",
    "本地目录": "Local Folder",
    "未配置本地目录": "Local Path Not Set",
    "本机 ComfyUI": "Local ComfyUI",

    // Topbar & Engine Status
    "检测引擎中…": "Checking engine...",
    "引擎未启动": "Engine Stopped",
    "引擎运行中": "Engine Running",
    "启动": "Start",
    "停止": "Stop",
    "任务": "Tasks",
    "撤回": "Undo",
    "撤销": "Undo",
    "释放显存": "Free VRAM",
    "开始生图": "Generate",
    "启动并载入内嵌画布": "Start & Load Canvas",
    "刷新": "Refresh",
    "按住按钮上下拖动": "Drag buttons up/down",
    "完成": "Done",

    // Generate Panel
    "选择工作流": "Workflow",
    "正在加载工作流…": "Loading workflows...",
    "+ 添加": "+ Add",
    "添加": "Add",
    "添加工作流": "Add Workflow",
    "提示词快捷操作": "Prompt Quick Actions",
    "一键复制全套提示词": "Copy All Prompts",
    "一键粘贴全套提示词": "Paste All Prompts",
    "替换提示词": "Replace Prompt",
    "本地英译": "Local Translate",
    "填入": "Apply",
    "复制": "Copy",
    "收起": "Collapse",
    "一键开启模型": "Enable Model",
    "使用这组参数去生图": "Use These Params",
    "删除": "Delete",
    "在图像反推页打开": "Open in Tagger",
    "复制本类": "Copy Category",
    "正+反向填入生图": "Fill Pos+Neg",
    "直接填入当前目标框": "Insert into Active Box",
    "2K 高清放大 (2560)": "2K Upscale (2560)",
    "4K 高清放大 (3840)": "4K Upscale (3840)",
    "英文回译原语言（核对语义）": "Back-translate to verify meaning",
    "英文回译原语言（悬停同步高亮对照）": "Back-translation (hover to highlight)",
    "翻译正向词": "Translate Positive",
    "翻译反向词": "Translate Negative",
    "翻译外观词": "Translate Appearance",
    "复制正向": "Copy Pos",
    "复制反向": "Copy Neg",
    "复制外观": "Copy App.",
    "复制 LoRA": "Copy LoRA",
    "词库": "Lexicon",
    "画幅比例": "Aspect Ratio",
    "16:9 横屏 · 1360×768": "16:9 Landscape · 1360×768",
    "9:16 竖屏 · 768×1360": "9:16 Portrait · 768×1360",
    "1:1 正方 · 1024×1024": "1:1 Square · 1024×1024",
    "4:3 横图 · 1152×896": "4:3 Landscape · 1152×896",
    "3:4 竖图 · 896×1152": "3:4 Portrait · 896×1152",
    "SeedVR2 高清放大": "SeedVR2 Upscale",
    "仅生原图（最快）": "Original Only (Fastest)",
    "不放大": "None",
    "生图 + 2K 放大": "Generate + 2K Upscale",
    "生图 + 4K 放大": "Generate + 4K Upscale",
    "采样步数 (Steps)": "Steps",
    "引导强度 (CFG)": "CFG Scale",
    "随机种子 (0 = 随机)": "Seed (0 = Random)",
    "固定": "Lock",
    "出图数量": "Batch Count",
    "保存前缀": "Save Prefix",
    "恢复默认": "Reset Defaults",
    "准备就绪": "Ready",
    "就绪 · 左键成图可缩放查看，右键可打开菜单": "Ready · Left-click to zoom, right-click for menu",
    "打开文件位置": "Show in Folder",

    // Models & Gallery & Favorites & History
    "关闭模型会将其无损移入": "Disabling moves models safely to",
    "隔离目录（绝不删除），随时可重新开启；切换后在节点画布按": "quarantine folder (never deleted); press",
    "刷新生效。": "in Node Canvas to refresh.",
    "打开目录": "Open Folder",
    "全部开启": "Enable All",
    "全部关闭": "Disable All",
    "最近生成的图片与视频": "Recent Images & Videos",
    "打开 output 总目录": "Open Output Folder",
    "批量选择": "Batch Select",
    "查看已隐藏": "Show Hidden",
    "已选 0 张": "0 Selected",
    "按住鼠标左键在图片上滑动即可连续多选": "Hold left-click & drag across images to multi-select",
    "全选": "Select All",
    "取消全选": "Deselect All",
    "不在此处显示": "Hide Here",
    "收藏所选": "Favorite Selected",
    "删除所选": "Delete Selected",
    "取消收藏所选": "Unfavorite Selected",
    "提示词记录": "Prompt History",
    "反推记录": "Tagger History",
    "反推记录 →": "Tagger History →",
    "在左侧选择一条历史记录，即可查看详情": "Select a history entry on the left to view details",
    "暂无匹配的提示词记录": "No matching prompt history",

    // Image Tagger
    "上传参考图片": "Upload Reference Image",
    "点击选择图片，或直接拖拽到页面中": "Click to select an image, or drag & drop here",
    "也支持在本页直接按 Ctrl+V 粘贴剪贴板截图": "Or press Ctrl+V anywhere on this page to paste",
    "反推模型切换": "Tagger Model",
    "+ 导入/配置模型": "+ Import / Setup Model",
    "反推引擎模式": "Tagger Engine Mode",
    "写实描述": "Photorealistic Prose",
    "Qwen2.5-VL 自然语言": "Qwen2.5-VL Natural Language",
    "极速标签": "Fast Tags",
    "WD14 v3 · 0.6秒": "WD14 v3 · 0.6s",
    "双引擎融合": "Dual-Engine Combo",
    "WD14 + Qwen 最强": "WD14 + Qwen Best",
    "反推详细度": "Detail Level",
    "超详细（强化肢体动作与人物外形）": "Ultra Detailed (pose, clothing & appearance)",
    "标准精炼（更快）": "Standard (Faster)",
    "仅提取人物外观描写（JoyCaption 专用）": "Appearance Only (JoyCaption)",
    "WD14 标签置信阈值：": "WD14 Tag Threshold:",
    "反推完成后自动用本地词典翻译中文核对": "Auto-translate result with local dictionary",
    "选择图片": "Select Image",
    "清空": "Clear",
    "开始反推": "Start Tagging",
    "反推结果（英文提示词）": "Tagging Result (English Prompt)",
    "反推结果 (英文提示词)": "Tagging Result (English Prompt)",
    "中英对照核对（鼠标悬停同步高亮 · 点击定位到上方输入框）": "Bilingual Sync (hover to highlight · click to locate)",
    "英文分段": "English Segments",
    "中文对照": "Chinese Translation",
    "WD14 同步提取细节标签（参考）": "WD14 Detail Tags (Reference)",
    "复制标签": "Copy Tags",
    "一键发送到「快速生图」": "Send to Generate",
    "复制英文": "Copy English",
    "填入人物外观框": "Fill Appearance",
    "追加到正向框": "Append Positive",
    "仅填正向框": "Fill Positive",
    "填入正+反向并去生图": "Fill Pos + Neg & Generate",

    // Prompt Polish
    "本地无审查提示词润色": "Prompt Polish Studio",
    "按需加载 · 出图自动释放显存": "On-demand · Auto-frees VRAM on generate",
    "选择润色模型": "Polish Model",
    "+ 配置模型 / API": "+ Setup Model / API",
    "润色模式": "Polish Mode",
    "写实细节精修（保留原意，提升英文质感与镜头感）": "Photorealistic Enhancement (richer lighting & lens)",
    "忠实直译去歧义（零脑补、零漏词）": "Strict Faithful Translation (zero omissions)",
    "人物外观描写扩写（五官/发型/身材/穿搭）": "Character Appearance Expansion",
    "仅润色反向提示词（不含多余限制词）": "Negative Prompt Refinement",
    "自由对话（无额外限制）": "Free Instruction",
    "Qwen3 关闭思考过程（秒出结果）": "Qwen3 Disable Thinking (instant output)",
    "输入原始提示词（Qwen3-14B 支持中英文；NemoMix-12B 推荐英文）": "Enter source prompt",
    "开始润色": "Start Polish",
    "润色结果": "Polished Result",
    "就绪 · 选好模型并输入提示词后点击「开始润色」": "Ready · Pick a model, enter prompt & click Start Polish",
    "复制结果": "Copy Result",
    "填入反向框": "Fill Negative",
    "填入正向框并去生图": "Fill Positive & Generate",

    // Saved Prompts
    "全部": "All",
    "多选导入": "Multi-Select",
    "+ 新建正向词": "+ New Positive",
    "+ 新建外观词": "+ New Appearance",
    "+ 新建反向词": "+ New Negative",
    "多选模式 · 已选": "Multi-select · Selected",
    "条": "items",
    "全选当前": "Select All",
    "清空已选": "Clear Selection",
    "加入到快速生图对应框": "Append to Generate",
    "覆盖快速生图对应框": "Replace in Generate",

    // Context Menus & Modals
    "打开词库分类": "Prompt Categories",
    "查看提示词分类（动作/表情/外貌...）": "Prompt Categories (Pose/Face/Look...)",
    "查看提示词分类（动作/表情/外貌…）": "Prompt Categories (Pose/Face/Look...)",
    "查看提示词分类 (动作/表情/外貌...)": "Prompt Categories (Pose/Face/Look...)",
    "查看提示词分类 (动作/表情/外貌…)": "Prompt Categories (Pose/Face/Look...)",
    "提示词分类拆解": "Prompt Category Breakdown",
    "点击任意词条可单独复制": "Click any tag to copy",
    "保存为正向提示词": "Save as Positive Prompt",
    "保存为外观提示词": "Save as Appearance Prompt",
    "保存为反向提示词": "Save as Negative Prompt",
    "复制选中文本": "Copy Selected",
    "复制全部文本": "Copy All Text",
    "粘贴到当前框": "Paste Here",
    "一键复制全部": "Copy All",
    "一键剪切全部": "Cut All",
    "一键清空": "Clear All",
    "松开鼠标识别并导入 .json 工作流或 ComfyUI .png 原图": "Drop .json workflow or ComfyUI .png to import",
    "关闭面条盒 · NoodleBox": "Close NoodleBox",
    "请选择点击窗口关闭按钮时的操作：": "Choose what happens when closing the window:",
    "最小化软件": "Minimize",
    "收起到任务栏，保持后台随时秒开": "Minimize to taskbar for instant reopen",
    "关闭软件": "Exit App",
    "完全退出生图工作台窗口": "Exit NoodleBox completely",
    "记住我的选择": "Remember my choice",
    "识别并添加工作流": "Analyze & Import Workflow",
    "点击选择或把工作流文件拖到这里": "Click or drag workflow file here",
    "自动识别 ComfyUI": "Auto-detect ComfyUI",
    "工作流，或直接拖入 ComfyUI 生成的": "workflow, or drop a ComfyUI",
    "原图提取内嵌工作流": "PNG to extract embedded workflow",
    "或者：直接粘贴工作流 JSON 文本 ▾": "Or paste workflow JSON text ▾",
    "正在识别分析…": "Analyzing...",
    "识别这段 JSON": "Analyze JSON",
    "工作流名称（保存为 .json）": "Workflow Filename (.json)",
    "已存在同名工作流，直接加入将覆盖原文件（可修改上方名称另存）": "A workflow with this name exists; importing will overwrite it",
    "依赖模型体检": "Model Dependency Check",
    "加入时顺便开启已关闭的依赖模型": "Auto-enable disabled required models",
    "节点兼容性": "Node Compatibility",
    "仅加入列表": "Import Only",
    "加入并立即使用": "Import & Use Now",
    "图片预览": "Image Preview",
    "放大": "Zoom In",
    "缩小": "Zoom Out",
    "打开位置": "Open Folder",
    "送去 4K 放大": "Send to 4K Upscale",
    "智能替换同类词（无则追加）": "Smart Replace (or append)",
    "精准拖动替换提示词…": "Drag to Replace Prompt...",
    "直接追加到对应框": "Append to Target Box",
    "复制原文": "Copy Text",
    "删除此条": "Delete Entry",
    "精准拖动替换": "Drag & Replace",
    "按住金色词条向下拖到目标词上松手替换": "Drag the gold tag onto a target tag to replace",
    "目标：正向提示词框": "Target: Positive Prompt",
    "目标：人物外观描写框": "Target: Character Appearance",
    "目标：反向提示词框": "Target: Negative Prompt",
    "已更新提示词": "Prompt Updated",
    "（）内为本次变动，直接编辑实时同步（自动去掉（））": "Changes shown in (), edit directly to sync",
    "5s 后自动关闭": "Auto-closes in 5s",
    "保存到「保存提示词」": "Save to Saved Prompts",
    "备注名称（可选，留空自动截取开头）": "Label (optional)",
    "保存类型": "Category",
    "外观提示词": "Appearance Prompt",
    "提示词内容": "Prompt Text",
    "确认保存": "Save",
    "查看大图（滚轮缩放）": "View Full Image (scroll to zoom)",
    "复制图片": "Copy Image",
    "使用这张图的参数": "Use Image Parameters",
    "反推此图提示词（本地离线）": "Send to Image Tagger",
    "打开图片所在位置": "Show Image in Folder",
    "用系统看图器打开": "Open in System Viewer",
    "发送到工作流": "Send to Workflow",
    "Seed：无记录": "Seed: None",
    "复制完整文件路径": "Copy Full File Path",
    "不在此处显示图片": "Hide Image",
    "删除图片（移入回收站）": "Delete Image (Trash)",
    "当前任务状态": "Current Tasks",
    "（右键任务可操作）": "(Right-click for actions)",
    "进行中": "Running",
    "已完成": "Completed",
    "清空排队": "Clear Queue",
    "暂无任务": "No tasks",
    "取消任务": "Cancel Task",
    "清空全部排队任务": "Clear All Queued",
    "查看成图大图": "View Output Image",
    "打开文件所在位置": "Show in Folder",
    "复制任务提示词": "Copy Task Prompt",
    "从记录列表移除": "Remove from List",
    "上移一位": "Move Up",
    "下移一位": "Move Down",
    "移到最前": "Move to Top",
    "移到最后": "Move to Bottom",
    "开启自由拖拽排序": "Enable Drag Reorder",
    "恢复默认顺序": "Reset Order",
    "正向优先": "Positive First",
    "外观优先": "Appearance First",
    "仅反向": "Negative Only",
    "智能替换": "Smart Replace",

    // Legacy Settings Modal Fallback Strings
    "窗口与关闭行为": "Window & Close Behavior",
    "点击右上角关闭按钮时": "When clicking window close (X)",
    "控制是否弹窗询问、直接最小化或直接退出": "Ask, minimize, or quit directly",
    "每次询问": "Ask each time",
    "最小化窗口": "Minimize",
    "直接关闭软件": "Quit app",
    "出图时自动英译提示词": "Auto-translate prompts on generate",
    "开启": "Enabled",
    "提示词翻译引擎": "Prompt Translation Engine",
    "本地极速组合（断网可用 · 推荐）": "Local Fast Combo (Offline · Recommended)",
    "本地优先 + 谷歌兜底": "Local First + Google Fallback",
    "仅谷歌在线翻译": "Google Online Only",
    "启动引擎时自动打开浏览器（Chrome）": "Auto-open browser when starting engine",
    "默认关闭；仅在需要用外部浏览器访问 ComfyUI 时开启": "Off by default",
    "关闭软件时自动停止 ComfyUI 引擎": "Stop owned ComfyUI on exit",
    "启动时默认打开页面": "Default startup tab",
    "可固定打开某一页，或自动还原上次关闭时的页面": "Pin a tab or restore last session",
    "记住上次页面": "Remember last tab",
    "出图位置与自动分类": "Output Directory & Archiving",
    "自定义出图保存位置": "Custom output folder",
    "选择目录": "Browse",
    "默认": "Default",
    "目录内自动分类规则": "Auto-classification mode",
    "类型 + 日期（推荐）": "Category + Date",
    "仅按类型分类": "Category Only",
    "仅按日期分类": "Date Only",
    "关闭自动分类": "Disabled",
    "打开当前出图目录": "Open Active Output Folder",
    "立即整理当前目录已有图片": "Organize Existing Outputs Now",
    "外观与性能": "Appearance & Performance",
    "界面主题风格": "UI Theme",
    "即时切换配色，自动保存": "Switches immediately",
    "暗房暖黑（默认）": "Darkroom (Default)",
    "冷灰工程": "Slate Dark",
    "柔和亮色": "Soft Light",
    "状态与显存刷新间隔": "Telemetry Refresh Interval",
    "降低频率可进一步减少后台占用": "Lower frequency reduces overhead",
    "每 3 秒": "Every 3s",
    "每 5 秒（推荐）": "Every 5s (Recommended)",
    "每 10 秒": "Every 10s",
    "数据与操作": "Data & Actions",
    "打开 NoodleBox 设置中心": "Open NoodleBox Settings",
    "重置全部记忆设置": "Reset All Preferences",
    "彻底退出软件": "Quit App",
    "所有修改自动保存": "Changes save automatically",

    // NoodleBox 5-Tab Settings & Common
    "连接与目录": "Connections & Paths",
    "界面与习惯": "UI & Habits",
    "翻译与润色": "Translate & Polish",
    "向导与更新": "Wizard & Updates",
    "保存设置": "Save Settings",
    "关闭": "Close",
    "取消": "Cancel",
    "前往设置": "Open Settings",
    "检查更新": "Check Updates",
    "重新运行向导": "Run Setup Wizard",
    "导出老手 AI 导览": "Export Veteran AI Guide",
    "导出新手 Agent 部署文件": "Export Beginner Agent Setup",
    "关闭按钮：每次询问": "Close button: Ask each time",
    "关闭按钮：最小化": "Close button: Minimize",
    "关闭按钮：直接退出": "Close button: Quit",
    "文生图": "Text2Img",
    "图生图与编辑": "Img2Img & Edit",
    "视频生成": "Video",
    "高清放大": "Upscale",
  };

  // Ordered longest-first so compound phrases translate cleanly before shorter terms
  const ZH_TO_EN_SUBSTR = [
    ["不自动翻译，出图时自动拼到正向提示词最前面", "Not translated; prepended to Positive Prompt"],
    ["出图时自动按当前翻译方式英译，并拼到正向提示词开头", "Auto-translated & prepended to Positive Prompt"],
    ["支持中英混写与权重语法如", "Mixed CN/EN & weights like"],
    ["支持中英混写，本地极速英译不连句", "Mixed CN/EN, fast comma-wise translation"],
    ["本地极速英译不连句", "fast comma-wise translation"],
    ["本地极速英译：已开启", "Local Fast Translate: ON"],
    ["本地极速英译：已关闭", "Local Fast Translate: OFF"],
    ["本地极速英译", "Local Fast Translate"],
    ["按逗号独立翻译 · 断网可用", "Comma-wise · Offline ready"],
    ["出图自动置于正向开头 · 跟随翻译设置", "Prepended to Positive · Follows translator setting"],
    ["右下角或面板右边可拖动放大", "Drag edge to resize"],
    ["支持右键选词库", "Right-click for lexicon"],
    ["支持中英混写", "Mixed CN/EN supported"],
    ["JoyCaption GPU 加速 · 生图时自动释放显存", "JoyCaption GPU · Auto-unloads VRAM on generate"],
    ["就绪 · 选图或粘贴截图后点击「开始反推」", "Ready · Pick or paste an image, then click Start Tagging"],
    ["配套反向提示词（自动按画面特征生成，不含多余屏蔽词）", "Auto Negative Prompt (matched to image features)"],
    ["配套反向提示词", "Auto Negative Prompt"],
    ["自动按画面特征生成，不含多余屏蔽词", "matched to image features"],
    ["无审查强化细节版 · GPU 加速", "Detailed Edition · GPU"],
    ["忠实原图版 · 官方句式低温防脑补", "Faithful Edition · Low Temp"],
    ["真人写实转译版 · 强制摄影画风", "Photorealistic Edition"],
    ["内置 CPU 反推模型（Qwen2.5-VL / WD14 · 0 显存）", "Built-in CPU Tagger (Qwen2.5-VL / WD14 · 0 VRAM)"],
    ["在线视觉 API（需在「设置 > 图像反推」配置）", "Online Vision API (configure in Settings > Image Tagger)"],
    ["在线 OpenAI 兼容 API（DeepSeek / 硅基流动 / Ollama）", "OpenAI-Compatible API (DeepSeek / SiliconFlow / Ollama)"],
    ["中文精修与镜头视角", "CN Refinement & Camera"],
    ["英文细节描写天花板", "EN High-Detail Prose"],
    ["查看提示词分类", "Prompt Categories"],
    ["动作/表情/外貌", "Pose/Face/Look"],
    ["当前工作流：", "Workflow: "],
    ["人物外观描写", "Character Appearance"],
    ["LoRA 提示词 / 触发词", "LoRA Prompt / Triggers"],
    ["正向提示词 (", "Positive ("],
    ["外观提示词 (", "Appearance ("],
    ["反向提示词 (", "Negative ("],
    ["正向提示词", "Positive Prompt"],
    ["反向提示词", "Negative Prompt"],
    ["图生图与编辑", "Img2Img & Edit"],
    ["文生图", "Text2Img"],
    ["图生图", "Img2Img"],
    ["生图引擎尚未启动", "ComfyUI engine is not running"],
    ["选择工作流并输入提示词或上传参考图，点击「开始生图」即可在暗房预览区查看成图。", "Pick a workflow, enter prompts or upload a reference image, then click Generate."],
    ["关闭按钮：每次询问", "Close button: Ask"],
    ["已开启", "ON"],
    ["已关闭", "OFF"],
    ["（", " ("],
    ["）", ")"],
    ["；", "; "],
    ["，", ", "],
  ];

  const ATTR_MAP = {
    "搜索工作流名称…": "Search workflows...",
    "搜索模型文件名…": "Search models...",
    "搜索提示词或工作流…": "Search prompts or workflows...",
    "搜索已保存的提示词或备注…": "Search saved prompts or notes...",
    "反推生成的英文提示词将显示在这里，支持直接修改后再填入快速生图...": "Generated English prompt will appear here; edit freely before sending to Generate...",
    "反推生成的英文提示词将显示在这里，支持直接修改后再填入快速生图…": "Generated English prompt will appear here; edit freely before sending to Generate...",
    "反推完成后自动生成针对当前画面的反向提示词...": "Auto-generated negative prompt for this image will appear here...",
    "反推完成后自动生成针对当前画面的反向提示词…": "Auto-generated negative prompt for this image will appear here...",
    "润色后的提示词会显示在这里，支持修改后直接一键填入快速生图...": "Polished prompt will appear here; edit freely before sending to Generate...",
    "润色后的提示词会显示在这里，支持修改后直接一键填入快速生图…": "Polished prompt will appear here; edit freely before sending to Generate...",
    "查看当前任务队列状态（右键任务可取消）": "View current task queue (right-click to cancel)",
    "识别并添加新工作流（支持 .json 或 ComfyUI 原图 .png）": "Import workflow (.json or ComfyUI .png)",
    "同时复制人物外观描写、正向、反向与LoRA提示词": "Copy Appearance, Positive, Negative & LoRA prompts",
    "一键替换为复制的人物外观描写、正向、反向与LoRA提示词": "Paste copied prompts into all fields",
    "描述你想生成的画面、光影、镜头、人物与风格…": "Describe scene, lighting, camera, subject & style...",
    "点击前往设置调整自动翻译开关与翻译引擎": "Open Settings to configure translation",
    "勾选后批量生成全程固定同一个种子（不递增；种子为 0 时固定第 1 张随机种子）": "Lock seed across entire batch",
    "左右拖动放大或缩小提示词面板（双击恢复默认宽度）": "Drag to resize panel (double-click to reset)",
    "恢复提示词面板与输入框为默认大小": "Reset panel & input sizes",
    "点击将该种子填入左侧「随机种子」框并复制": "Click to apply & copy seed",
    "ComfyUI 节点画布": "ComfyUI Node Canvas",
    "刷新": "Refresh",
    "输入你想润色、精修或扩写的画面/人物/反向提示词…": "Enter prompt to polish or expand...",
    "立即停止本地大模型进程并释放全部显存": "Stop local LLM & free VRAM",
    "默认：当前 ComfyUI output 目录": "Default: ComfyUI output folder",
    "恢复默认出图目录": "Reset to default output folder",
    "粘贴完整的 ComfyUI 工作流 JSON…": "Paste full ComfyUI workflow JSON...",
    "输入工作流名称…": "Enter workflow name...",
    "关闭大图 (Esc)": "Close preview (Esc)",
    "按住并向下拖动到下方任意提示词上松手即可替换": "Drag down onto any prompt tag to replace",
    "可直接在此修改，实时同步到目标提示词框": "Edit directly to sync with target box",
    "例如：夕阳窗边光影 / 甜美韩系外观": "e.g. Golden Hour Lighting / Portrait Preset",
    "输入或核对要保存的提示词内容…": "Enter prompt content to save...",
    "输入新提示词，如 black hair。同类词会被替换，无匹配时追加。": "Enter new tag (e.g. black hair) to replace or append",
    "正向和外观会互相查找，反向单独匹配": "Matches across Positive/Appearance; Negative matches separately",
  };

  let currentLang = "zh";
  const originalTextMap = new WeakMap();

  function shouldSkipNode(p) {
    if (!p) return true;
    if (p.tagName === "SCRIPT" || p.tagName === "STYLE" || p.tagName === "TEXTAREA" || p.tagName === "INPUT") return true;
    if (p.closest && p.closest('[translate="no"]')) return true;
    return false;
  }

  function translateTextNode(node, toEn) {
    if (!node || node.nodeType !== 3) return;
    if (!originalTextMap.has(node)) {
      originalTextMap.set(node, node.nodeValue);
    }
    const orig = originalTextMap.get(node);
    if (!toEn) {
      if (node.nodeValue !== orig) node.nodeValue = orig;
      return;
    }
    const trimmed = orig.trim();
    if (!trimmed) return;
    if (/[A-Za-z]:\\/.test(trimmed) || /\.json$/i.test(trimmed)) return;
    if (EN_EXACT[trimmed]) {
      node.nodeValue = orig.replace(trimmed, EN_EXACT[trimmed]);
      return;
    }
    let out = orig;
    let changed = false;
    for (const [zh, en] of ZH_TO_EN_SUBSTR) {
      if (out.includes(zh)) {
        out = out.split(zh).join(en);
        changed = true;
      }
    }
    if (changed) node.nodeValue = out;
  }

  function applyAttributes(toEn) {
    const map = {
      genPos: toEn
        ? "Describe what you want to generate (mixed CN/EN supported; right-click for lexicon / clear / cut)"
        : "输入你想生成的画面内容（支持中英混写；框内右键可呼出词库分类 / 清空 / 剪切）",
      genNeg: toEn
        ? "Elements to avoid, e.g. lowres, blurry, bad hands, watermark (optional)"
        : "输入不希望出现的画面元素，例如：模糊、畸形手、水印、低画质（留空则不限制）",
      genAppearance: toEn
        ? "Content entered here will be automatically prepended to the Positive Prompt (leave blank to skip)"
        : "本框输入的内容会自动并入正向提示词（留空则不拼接）",
      genLoraPrompt: toEn
        ? "LoRA trigger words entered here will be prepended to the Positive Prompt without translation"
        : "本框输入的 LoRA 触发词不经翻译，直接拼到正向提示词最前面（留空则不拼接）",
    };
    Object.keys(map).forEach((id) => {
      const el = document.getElementById(id);
      if (el) el.setAttribute("placeholder", map[id]);
    });

    document.querySelectorAll("input[placeholder], textarea[placeholder]").forEach((el) => {
      if (map[el.id]) return;
      if (!el.dataset.nbOrigPh) el.dataset.nbOrigPh = el.getAttribute("placeholder") || "";
      const orig = el.dataset.nbOrigPh;
      if (ATTR_MAP[orig]) el.setAttribute("placeholder", toEn ? ATTR_MAP[orig] : orig);
    });

    document.querySelectorAll("[title]").forEach((el) => {
      if (!el.dataset.nbOrigTitle) el.dataset.nbOrigTitle = el.getAttribute("title") || "";
      const orig = el.dataset.nbOrigTitle;
      if (ATTR_MAP[orig]) el.setAttribute("title", toEn ? ATTR_MAP[orig] : orig);
    });
  }

  function applyLanguage(lang) {
    currentLang = lang === "en" ? "en" : "zh";
    const toEn = currentLang === "en";
    document.documentElement.lang = toEn ? "en" : "zh-CN";
    document.title = toEn ? "NoodleBox · ComfyUI Desktop" : "面条盒 · ComfyUI 桌面工作台";

    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, null);
    let n;
    while ((n = walker.nextNode())) {
      if (shouldSkipNode(n.parentElement)) continue;
      translateTextNode(n, toEn);
    }

    document.querySelectorAll("[data-nb-zh][data-nb-en]").forEach((el) => {
      el.textContent = toEn ? el.getAttribute("data-nb-en") : el.getAttribute("data-nb-zh");
    });

    applyAttributes(toEn);
    window.dispatchEvent(new CustomEvent("noodlebox:lang-changed", { detail: { lang: currentLang } }));
  }

  let _obsScheduled = false;
  const _observer = new MutationObserver(() => {
    if (currentLang !== "en" || _obsScheduled) return;
    _obsScheduled = true;
    requestAnimationFrame(() => {
      _obsScheduled = false;
      if (currentLang !== "en") return;
      const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, null);
      let n;
      while ((n = walker.nextNode())) {
        if (shouldSkipNode(n.parentElement)) continue;
        translateTextNode(n, true);
      }
    });
  });
  if (document.body) {
    _observer.observe(document.body, { childList: true, subtree: true });
  } else {
    document.addEventListener("DOMContentLoaded", () => _observer.observe(document.body, { childList: true, subtree: true }));
  }

  window.NoodleI18n = {
    apply: applyLanguage,
    getLang: () => currentLang,
    t: (zh, en) => (currentLang === "en" ? en : zh),
  };
})();
