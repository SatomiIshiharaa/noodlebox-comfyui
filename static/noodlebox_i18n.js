/* NoodleBox · ComfyUI Desktop — Chinese / English i18n Dictionary & Live Switcher */
(function () {
  const EN_EXACT = {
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
    "本机 ComfyUI": "Local ComfyUI",
    "上传参考图片": "Upload Reference Image",
    "点击选择图片，或直接拖拽到页面中": "Click to select an image, or drag & drop here",
    "也支持在本页直接按 Ctrl+V 粘贴剪贴板截图": "Or press Ctrl+V to paste a screenshot from clipboard",
    "反推模型切换": "Tagger Model",
    "反推详细度": "Detail Level",
    "反推完成后自动用本地词典翻译中文核对": "Auto-translate result with local dictionary",
    "选择图片": "Select Image",
    "清空": "Clear",
    "开始反推": "Start Tagging",
    "反推结果（英文提示词）": "Tagging Result (English Prompt)",
    "反推结果 (英文提示词)": "Tagging Result (English Prompt)",
    "反推记录 →": "Tagger History →",
    "一键发送到「快速生图」": "Send to Generate",
    "复制英文": "Copy English",
    "填入人物外观框": "Fill Appearance",
    "追加到正向框": "Append Positive",
    "仅填正向框": "Fill Positive",
    "填入正+反向并去生图": "Fill Pos + Neg & Generate",
    "填入正向框并去生图": "Fill Positive & Generate",
    "加入到快速生图对应框": "Append to Generate",
    "覆盖快速生图对应框": "Replace in Generate",
    "准备就绪": "Ready",
    "未配置本地目录": "Local Path Not Set",
    "开始润色": "Start Polish",
    "系统设置": "Settings",
    "设置": "Settings",
    "引擎未启动": "Engine Stopped",
    "引擎运行中": "Engine Running",
    "启动": "Start",
    "停止": "Stop",
    "任务": "Tasks",
    "撤回": "Undo",
    "释放显存": "Free VRAM",
    "+ 导入/配置模型": "+ Import / Setup Model",
    "+ 配置模型 / API": "+ Setup Model / API",
    "选择润色模型": "Polish Model",
    "开始生图": "Generate",
    "选择工作流": "Workflow",
    "+ 添加": "+ Add",
    "添加": "Add",
    "提示词快捷操作": "Prompt Quick Actions",
    "一键复制全套提示词": "Copy All Prompts",
    "一键粘贴全套提示词": "Paste All Prompts",
    "替换提示词": "Replace Prompt",
    "画幅比例": "Aspect Ratio",
    "采样步数 (Steps)": "Steps",
    "引导强度 (CFG)": "CFG Scale",
    "随机种子 (0 = 随机)": "Seed (0 = Random)",
    "出图数量": "Batch Count",
    "保存前缀": "Save Prefix",
    "SeedVR2 高清放大": "SeedVR2 Upscale",
    "不放大": "None",
    "生图 + 2K 放大": "Generate + 2K Upscale",
    "生图 + 4K 放大": "Generate + 4K Upscale",
    "翻译正向词": "Translate Positive",
    "翻译反向词": "Translate Negative",
    "翻译外观词": "Translate Appearance",
    "复制正向": "Copy Pos",
    "复制反向": "Copy Neg",
    "复制外观": "Copy App.",
    "复制 LoRA": "Copy LoRA",
    "词库": "Lexicon",
    "打开词库分类": "Prompt Categories",
    "一键复制全部": "Copy All",
    "复制全部文本": "Copy All Text",
    "复制选中文本": "Copy Selected",
    "粘贴到当前框": "Paste Here",
    "保存为正向提示词": "Save as Positive Prompt",
    "保存为外观提示词": "Save as Appearance Prompt",
    "保存为反向提示词": "Save as Negative Prompt",
    "查看提示词分类（动作/表情/外貌...）": "Prompt Categories (Pose/Face/Look...)",
    "查看提示词分类（动作/表情/外貌…）": "Prompt Categories (Pose/Face/Look...)",
    "查看提示词分类 (动作/表情/外貌...)": "Prompt Categories (Pose/Face/Look...)",
    "查看提示词分类 (动作/表情/外貌…)": "Prompt Categories (Pose/Face/Look...)",
    "提示词分类拆解": "Prompt Category Breakdown",
    "点击任意词条可单独复制": "Click any tag to copy",
    "一键剪切全部": "Cut All",
    "一键清空": "Clear All",
    "快捷目录": "Quick Folders",
    "本地目录": "Local Folder",
    "反推记录": "Tagger History",
    "文生图": "Text2Img",
    "图生图与编辑": "Img2Img & Edit",
    "视频生成": "Video",
    "高清放大": "Upscale",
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
    "关闭面条盒 · NoodleBox": "Close NoodleBox",
    "完全退出生图工作台窗口": "Exit NoodleBox completely",
    "打开 output 总目录": "Open Output Folder",
    "暂无匹配的提示词记录": "No matching prompt history",
    "无审查强化细节版": "Detailed Vision Model",
    "内置 CPU 反推模型": "Built-in CPU Tagger",
  };

  // Ordered longest-first so compound phrases translate cleanly before shorter terms
  const ZH_TO_EN_SUBSTR = [
    ["JoyCaption GPU 加速 · 生图时自动释放显存", "JoyCaption GPU · Auto-unloads VRAM on generate"],
    ["就绪 · 选图或粘贴截图后点击「开始反推」", "Ready · Pick or paste an image, then click Start Tagging"],
    ["配套反向提示词（自动按画面特征生成，不含多余屏蔽词）", "Auto Negative Prompt (matched to image features)"],
    ["配套反向提示词", "Auto Negative Prompt"],
    ["自动按画面特征生成，不含多余屏蔽词", "matched to image features"],
    ["超详细（强化肢体动作与人物外形）", "Ultra Detailed (pose, clothing & appearance)"],
    ["超详细", "Ultra Detailed"],
    ["标准详细", "Standard"],
    ["简洁标签", "Concise Tags"],
    ["无审查强化细节版 · GPU 加速", "Detailed Edition · GPU"],
    ["忠实原图版 · 官方句式低温防脑补", "Faithful Edition · Low Temp"],
    ["真人写实转译版 · 强制摄影画风", "Photorealistic Edition"],
    ["在线视觉 API（需在「设置 > 图像反推」配置）", "Online Vision API (configure in Settings > Image Tagger)"],
    ["在线 OpenAI 兼容 API（DeepSeek / 硅基流动 / Ollama）", "OpenAI-Compatible API (DeepSeek / SiliconFlow / Ollama)"],
    ["中文精修与镜头视角", "CN Refinement & Camera"],
    ["英文细节描写天花板", "EN High-Detail Prose"],
    ["当前工作流：", "Current Workflow: "],
    ["当前工作流:", "Current Workflow: "],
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
    ["一键复制全套提示词", "Copy All Prompts"],
    ["一键粘贴全套提示词", "Paste All Prompts"],
    ["提示词快捷操作", "Prompt Quick Actions"],
    ["查看提示词分类", "Prompt Categories"],
    ["动作/表情/外貌", "Pose/Face/Look"],
    ["人物外观描写", "Character Appearance"],
    ["LoRA 提示词 / 触发词", "LoRA Prompt / Triggers"],
    ["正向提示词", "Positive Prompt"],
    ["反向提示词", "Negative Prompt"],
    ["替换提示词", "Replace Prompt"],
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
    // P2-02: Never alter file paths or user workflow filenames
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

  const PLACEHOLDER_MAP = {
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
  };

  function applyPlaceholders(toEn) {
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
    // P2-01: Translate search input & textarea placeholders as well
    document.querySelectorAll("input[placeholder], textarea[placeholder]").forEach((inp) => {
      if (!inp.dataset.nbOrigPh) inp.dataset.nbOrigPh = inp.getAttribute("placeholder") || "";
      const origPh = inp.dataset.nbOrigPh;
      if (PLACEHOLDER_MAP[origPh]) {
        inp.setAttribute("placeholder", toEn ? PLACEHOLDER_MAP[origPh] : origPh);
      }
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

    applyPlaceholders(toEn);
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
