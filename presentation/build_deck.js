const pptxgen = require('pptxgenjs');

const pptx = new pptxgen();
pptx.layout = 'LAYOUT_WIDE';
pptx.author = 'Zihang Zhou';
pptx.subject = 'AI-evolved MTS-Langevin integrators: surrogate success and real-MD transfer failure';
pptx.title = 'AI 进化 MTS-Langevin 积分器：代理高分为何无法迁移？';
pptx.lang = 'zh-CN';
pptx.theme = {
  headFontFace: 'Microsoft YaHei',
  bodyFontFace: 'Microsoft YaHei',
  lang: 'zh-CN',
};
pptx.defineSlideMaster({
  title: 'LIGHT',
  background: { color: 'F8FAFC' },
  objects: [
    { line: { x: 0.55, y: 1.16, w: 12.23, h: 0, line: { color: 'D8E1E8', width: 0.8 } } },
    { text: { text: 'MTS-LANGEVIN · GROUP MEETING', options: { x: 0.55, y: 0.26, w: 8, h: 0.25, fontFace: 'Microsoft YaHei', fontSize: 10, color: '52667A', charSpacing: 1.2, margin: 0 } } },
    { text: { text: '2026.12', options: { x: 11.75, y: 0.26, w: 1.03, h: 0.25, align: 'right', fontFace: 'Microsoft YaHei', fontSize: 10, color: '52667A', margin: 0 } } },
  ],
  slideNumber: { x: 12.38, y: 7.08, w: 0.4, h: 0.22, fontFace: 'Microsoft YaHei', fontSize: 10, color: '52667A', align: 'right', margin: 0 },
});

const C = {
  bg: 'F8FAFC', ink: '102A43', primary: '0F766E', primary2: '155E75',
  accent: 'C2413B', text: '243B53', muted: '52667A', line: 'D8E1E8',
  soft: 'E8F3F1', softBlue: 'E7EFF5', softRed: 'F9E8E6', white: 'FFFFFF',
  graybar: '9FB0BE', gold: 'A16207', dark: '0B1F33',
};
const FONT = 'Microsoft YaHei';
const W = 13.33, H = 7.5, M = 0.55;
let n = 0;

function txt(slide, text, x, y, w, h, opt = {}) {
  slide.addText(text, {
    x, y, w, h, fontFace: FONT, fontSize: opt.fontSize || 20,
    color: opt.color || C.text, bold: opt.bold || false,
    align: opt.align || 'left', valign: opt.valign || 'top',
    margin: opt.margin === undefined ? 0 : opt.margin,
    breakLine: false, fit: 'shrink', italic: opt.italic || false,
    paraSpaceAfterPt: opt.paraSpaceAfterPt || 0,
    bullet: opt.bullet, indent: opt.indent,
    transparency: opt.transparency,
    charSpacing: opt.charSpacing,
    isTextBox: true,
  });
}
function rect(slide, x, y, w, h, fill, line = fill, radius = false) {
  slide.addShape(radius ? pptx.ShapeType.roundRect : pptx.ShapeType.rect, {
    x, y, w, h, rectRadius: 0.08,
    fill: { color: fill }, line: { color: line, width: 0.8 },
  });
}
function line(slide, x, y, w, color = C.line, width = 1, dash = 'solid') {
  slide.addShape(pptx.ShapeType.line, { x, y, w, h: 0, line: { color, width, dashType: dash } });
}
function arrow(slide, x, y, w = 0.45, color = C.primary) {
  slide.addShape(pptx.ShapeType.chevron, { x, y, w, h: 0.34, fill: { color }, line: { color } });
}
function source(slide, text, dark = false) {
  txt(slide, text, M, 7.03, 11.3, 0.22, { fontSize: 10, color: dark ? 'AFC3D4' : C.muted });
}
function title(slide, text, kicker) {
  if (kicker) txt(slide, kicker, M, 1.35, 12.1, 0.24, { fontSize: 11, color: C.primary, bold: true, charSpacing: 1.1 });
  txt(slide, text, M, 1.65, 12.15, 0.55, { fontSize: 30, color: C.ink, bold: true });
}
function note(slide, text) { slide.addNotes(text); }
function stat(slide, value, label, x, y, w, color = C.ink, sub = '') {
  txt(slide, value, x, y, w, 0.82, { fontSize: 54, color, bold: true });
  txt(slide, label, x, y + 0.86, w, 0.42, { fontSize: 16, color: C.text, bold: true });
  if (sub) txt(slide, sub, x, y + 1.28, w, 0.55, { fontSize: 12, color: C.muted });
}
function metricRow(slide, label, value, x, y, w, color = C.ink) {
  txt(slide, label, x, y, w - 1.2, 0.36, { fontSize: 16, color: C.text });
  txt(slide, value, x + w - 1.2, y, 1.2, 0.36, { fontSize: 17, color, bold: true, align: 'right' });
  line(slide, x, y + 0.45, w);
}
function chartFrame(slide, x, y, w, h) {
  rect(slide, x, y, w, h, C.white, C.line);
}
function chartCommon(slide, x, y, w, h, opt = {}) {
  slide.addChart(pptx.ChartType.bar, opt.data, {
    x, y, w, h, barDir: 'col', barGrouping: 'clustered',
    chartColors: opt.colors, showValue: opt.showValue !== false,
    dataLabelPosition: 'outEnd', dataLabelColor: C.text,
    dataLabelFontFace: FONT, dataLabelFontSize: 11,
    catAxisLabelColor: C.muted, catAxisLabelFontFace: FONT, catAxisLabelFontSize: 12,
    valAxisLabelColor: C.muted, valAxisLabelFontFace: FONT, valAxisLabelFontSize: 10,
    valAxisMinVal: opt.min || 0, valAxisMaxVal: opt.max,
    valMajorUnit: opt.unit,
    valGridLine: { color: 'E5EBEF', size: 0.5 }, catGridLine: { style: 'none' },
    showLegend: !!opt.legend, legendPos: 'b', legendFontFace: FONT, legendFontSize: 11,
    legendColor: C.muted, chartArea: { fill: { color: C.white }, border: { color: C.line, pt: 0.5 } },
    plotArea: { fill: { color: C.white }, border: { noFill: true } },
    showTitle: false, gapWidth: 65,
  });
}
function lightSlide(kicker, heading) {
  const slide = pptx.addSlide('LIGHT');
  title(slide, heading, kicker);
  return slide;
}
function endDark() {
  const slide = pptx.addSlide();
  slide.background = { color: C.dark };
  n += 1;
  txt(slide, String(n).padStart(2, '0'), 11.95, 6.94, 0.82, 0.28, { fontSize: 11, color: '89A2B8', align: 'right' });
  return slide;
}

// 01 — Cover
{
  const s = endDark();
  txt(s, '科研组会 · 算法失败案例', 0.72, 0.72, 6.6, 0.34, { fontSize: 14, color: '7DD3C7', bold: true, charSpacing: 1.4 });
  txt(s, 'AI 进化 MTS-Langevin 积分器', 0.72, 1.54, 11.9, 0.82, { fontSize: 44, color: C.white, bold: true });
  txt(s, '代理高分，为何无法迁移到真实分子动力学？', 0.72, 2.48, 11.8, 0.7, { fontSize: 30, color: 'D7E5EF', bold: false });
  line(s, 0.72, 3.54, 11.88, '33546C', 1);
  txt(s, '2D 代理基准  →  OpenEvolve 两轮进化  →  全原子 OpenMM 验货  →  Lean 形式化边界', 0.72, 3.9, 11.9, 0.55, { fontSize: 19, color: 'AFC3D4' });
  rect(s, 0.72, 5.12, 5.7, 1.08, '132F47', '33546C');
  txt(s, '核心结论', 0.98, 5.34, 1.25, 0.28, { fontSize: 13, color: '7DD3C7', bold: true });
  txt(s, '没有可用的新积分器；保留可复现的负结果', 0.98, 5.69, 5.14, 0.32, { fontSize: 17, color: C.white, bold: true });
  txt(s, 'Zihang Zhou  ·  2026 年 12 月 8 日', 0.72, 6.82, 7.5, 0.3, { fontSize: 13, color: '89A2B8' });
  note(s, '开场直接说明：这不是一个算法成功报告，而是一个完整的失败案例。我们确实在 2D 代理上得到了明显高分，但真实 OpenMM 迁移没有展示优于经典 RESPA 的能力。报告重点讲清楚为什么高分会误导，以及哪些结果值得保留。');
}

// 02 — Executive conclusion
{
  const s = lightSlide('EXECUTIVE SUMMARY', '结论先行：迁移失败，但不是“没有收获”');
  stat(s, '0.809', 'Round 2 代理基准得分', 0.72, 2.55, 3.35, C.primary, '5 种子均值；五场景 100/100 通过');
  stat(s, '690 K', 'GBn2 上最高温度', 4.66, 2.55, 3.35, C.accent, '目标 300 K；8 fs 崩溃');
  stat(s, '1.20', 'TIP3P 分布误差 W1(φ)', 8.60, 2.55, 3.35, C.accent, '5–6 fs；噪声底约 0.15');
  line(s, 0.72, 4.68, 11.88);
  txt(s, '没有展示出真实 MD 优势', 0.72, 5.05, 3.45, 0.42, { fontSize: 22, color: C.accent, bold: true });
  txt(s, '没有新的数学定理', 4.68, 5.05, 3.45, 0.42, { fontSize: 22, color: C.ink, bold: true });
  txt(s, '有可复现的方法论资产', 8.62, 5.05, 3.75, 0.42, { fontSize: 22, color: C.primary, bold: true });
  txt(s, '全测试窗口均未优于 RESPA-BAOAB', 0.72, 5.62, 3.45, 0.78, { fontSize: 15, color: C.muted });
  txt(s, 'Lean 仅验证标准代数恒等式', 4.68, 5.62, 3.45, 0.78, { fontSize: 15, color: C.muted });
  txt(s, '代理假设、迁移协议、共振墙标定', 8.62, 5.62, 3.65, 0.78, { fontSize: 15, color: C.muted });
  source(s, '来源：README.md；RESULTS_OPENMM.md；paper/paper.tex。Round 2 得分为论文五种子汇总。');
  note(s, '三个数字对应三个层次。0.809 说明代理内的搜索确实有效；690 K 和 1.20 说明迁移失败不是采样噪声，而是系统性的温度与分布失真。需要强调：负结果不等于没有价值，但它的价值在实验设计和方法论，不在算法性能。');
}

// 03 — Background
{
  const s = lightSlide('BACKGROUND', '研究问题：大外步长与快模共振的矛盾');
  txt(s, 'MTS 目标', 0.72, 2.42, 2.1, 0.36, { fontSize: 19, color: C.primary, bold: true });
  txt(s, '慢力少算，快力多算；把外步长推过经典共振墙', 0.72, 2.9, 5.0, 0.8, { fontSize: 24, color: C.ink, bold: true });
  txt(s, '经典 r-RESPA 在 Δtₛ ≈ π/ωf 附近易发生参数共振；MLIP 直接力又可能破坏细致平衡。', 0.72, 3.86, 4.8, 1.05, { fontSize: 17, color: C.muted });
  rect(s, 6.03, 2.38, 6.55, 3.68, C.white, C.line);
  txt(s, '单坐标示意：快模响应', 6.35, 2.62, 5.7, 0.34, { fontSize: 15, color: C.muted, bold: true });
  const xs = [6.55, 7.4, 8.25, 9.1, 9.95, 10.8, 11.65];
  const ys = [4.7, 4.15, 3.8, 4.15, 4.7, 4.94, 4.5];
  const pxPerY = 0.30, baseY = 4.7;
  s.addShape(pptx.ShapeType.line, { x: 6.45, y: baseY, w: 5.6, h: 0, line: { color: C.graybar, width: 1 } });
  xs.forEach((x, i) => {
    const yy = baseY + (4.7 - ys[i]) * pxPerY;
    s.addShape(pptx.ShapeType.line, { x, y: Math.min(yy, baseY), w: 0, h: Math.abs(yy - baseY), line: { color: C.primary, width: 3 } });
    s.addShape(pptx.ShapeType.ellipse, { x: x - 0.045, y: yy - 0.045, w: 0.09, h: 0.09, fill: { color: C.primary }, line: { color: C.primary } });
  });
  txt(s, 'Δtₛ', 6.36, 5.42, 0.8, 0.3, { fontSize: 13, color: C.muted });
  txt(s, 'π/ωf', 9.92, 5.62, 1.25, 0.3, { fontSize: 13, color: C.accent, bold: true, align: 'center' });
  s.addShape(pptx.ShapeType.line, { x: 9.58, y: 3.45, w: 0, h: 2.1, line: { color: C.accent, width: 1.5, dashType: 'dash' } });
  txt(s, '共振区', 9.91, 3.53, 1.4, 0.3, { fontSize: 13, color: C.accent, bold: true });
  txt(s, '研究假设', 0.72, 5.48, 1.4, 0.32, { fontSize: 16, color: C.primary, bold: true });
  txt(s, '若把快通道隐藏刚度从外步冲击移到内层，是否可削弱共振？', 2.18, 5.46, 9.9, 0.42, { fontSize: 19, color: C.text });
  source(s, '背景：Tuckerman, Berne & Martyna, J. Chem. Phys. 97, 1990 (1992)。示意图为概念图，非仿真曲线。');
  note(s, '这里只讲核心矛盾：外步长越大，慢力调用越省，但快模在 π/ωf 附近会被外步冲击持续激发。我们的研究假设是重新分配快通道刚度，让外步不再看到隐藏快刚度。后面会看到，这个假设在低维代理中有效，但不够接近真实 MD。');
}

// 04 — Pipeline
{
  const s = lightSlide('EXPERIMENTAL DESIGN', '完整链路：不是“跑分”，而是“进化后必须验货”');
  const steps = [
    ['01', '构造 2D 代理', '有界曲率双阱\n旋度力 + 慢对快耦合'],
    ['02', '两轮 OpenEvolve', '每轮 200 代\n盲测 + 防作弊闸门'],
    ['03', '锁定公平评测', '5 个未见种子\n固定采样 stride'],
    ['04', '1:1 转写 OpenMM', 'GBn2 + TIP3P/PME\n200 ps 轨迹'],
    ['05', '独立形式化', 'Lean 4.35.0\n核查零和恒等式'],
  ];
  steps.forEach((it, i) => {
    const x = 0.72 + i * 2.42;
    rect(s, x, 2.55, 2.12, 2.58, i === 3 ? C.softRed : C.white, i === 3 ? 'E8B9B4' : C.line);
    txt(s, it[0], x + 0.18, 2.73, 1.0, 0.62, { fontSize: 34, color: i === 3 ? C.accent : C.primary, bold: true });
    txt(s, it[1], x + 0.18, 3.52, 1.8, 0.56, { fontSize: 17, color: C.ink, bold: true });
    txt(s, it[2], x + 0.18, 4.22, 1.8, 0.7, { fontSize: 13, color: C.muted });
    if (i < steps.length - 1) arrow(s, x + 2.16, 3.58, 0.2, C.graybar);
  });
  rect(s, 0.72, 5.62, 11.88, 0.86, C.softBlue, C.softBlue);
  txt(s, '判定标准', 0.94, 5.88, 1.28, 0.32, { fontSize: 15, color: C.primary2, bold: true });
  txt(s, '真实体系上的温度、分布与稳定性，而不是代理得分本身', 2.36, 5.84, 9.85, 0.38, { fontSize: 20, color: C.ink, bold: true });
  source(s, '来源：RESULTS_RUN1.md；RESULTS_OPENMM.md；lean/ZeroSum.lean。');
  note(s, '这条链路是项目最完整的地方。每一轮都保留了盲测、防作弊和复现信息；最后不是把代理分数当作成果，而是做了真实迁移。Step 4 是决定性环节：只有它才能判断算法是否解决了目标物理问题。');
}

// 05 — Benchmark
{
  const s = lightSlide('BENCHMARK', '代理基准：严格，但包含关键结构简化');
  txt(s, '评测闸门', 0.72, 2.45, 3.3, 0.38, { fontSize: 21, color: C.primary, bold: true });
  const gates = ['慢力 ≤ n_steps + 1；快力预算受限', '参考真值盲化，盲测不计入进化总分', '必须越过势垒，禁止冻结或缩步长', '温度、快模宽度、单轨迹 O(N) 检查'];
  gates.forEach((g, i) => {
    s.addShape(pptx.ShapeType.ellipse, { x: 0.75, y: 3.06 + i * 0.61, w: 0.12, h: 0.12, fill: { color: C.primary }, line: { color: C.primary } });
    txt(s, g, 1.05, 2.98 + i * 0.61, 5.08, 0.42, { fontSize: 16, color: C.text });
  });
  line(s, 6.42, 2.45, 0, C.line);
  s.addShape(pptx.ShapeType.line, { x: 6.42, y: 2.45, w: 0, h: 3.4, line: { color: C.line, width: 1 } });
  txt(s, '被简化的物理前提', 6.82, 2.45, 4.9, 0.38, { fontSize: 21, color: C.accent, bold: true });
  const assumptions = ['低维：仅慢/快两个坐标', '快刚度近似线性、可分', '代理中快/慢刚度比被放大至约 19%', '没有真实原子的跨 DOF 耦合'];
  assumptions.forEach((g, i) => {
    rect(s, 6.84, 3.00 + i * 0.61, 0.26, 0.26, C.softRed, 'E8B9B4');
    txt(s, g, 7.28, 2.98 + i * 0.61, 5.08, 0.42, { fontSize: 16, color: C.text });
  });
  txt(s, '严格防作弊 ≠ 物理真实性', 0.72, 6.0, 11.88, 0.5, { fontSize: 26, color: C.ink, bold: true, align: 'center' });
  source(s, '来源：README.md；paper/paper.tex；RESULTS_OPENMM.md。');
  note(s, '这一页是后面失败分析的伏笔。评测器确实很严格，能防答案泄露、偷算力和缩步长，但它无法自动识别模型本身遗漏了跨自由度耦合。防作弊保证的是公平，不是物理代表性。这是本案例最重要的方法论教训之一。');
}

// 06 — Mechanism
{
  const s = lightSlide('EVOLVED MECHANISM', '进化出的核心：标准“减出去、加回来”恒等式');
  txt(s, 'CV-RESPA', 0.72, 2.42, 2.2, 0.36, { fontSize: 20, color: C.primary, bold: true });
  rect(s, 0.72, 2.98, 5.55, 1.32, C.soft, C.soft);
  txt(s, '(Fₛ − F̂) + (F𝒻 + F̂) = Fₛ + F𝒻', 0.95, 3.05, 5.05, 0.36, { fontSize: 24, color: C.ink, bold: true, align: 'center' });
  txt(s, '总力 = 慢力 + 快力', 0.95, 3.53, 5.05, 0.32, { fontSize: 15, color: C.muted, align: 'center' });
  txt(s, '外步减去代理；内步每个子步加回。代理越差，总力仍然抵消，但分裂后的稳定性会变。', 0.72, 4.56, 5.5, 1.0, { fontSize: 17, color: C.muted });
  txt(s, 'Secant-ZeroSum', 6.88, 2.42, 3.6, 0.36, { fontSize: 20, color: C.primary, bold: true });
  rect(s, 6.88, 2.98, 5.7, 1.32, C.softBlue, C.softBlue);
  txt(s, '(Fₛ + kᵣₑ𝒻) + (−kₓ + F𝒻)', 7.08, 3.12, 5.25, 0.42, { fontSize: 22, color: C.ink, bold: true, align: 'center' });
  txt(s, '= Fₛ + F𝒻 + (kᵣₑ𝒻 − kₓ)', 7.08, 3.63, 5.25, 0.42, { fontSize: 22, color: C.ink, bold: true, align: 'center' });
  txt(s, '锚点 kₓ = kᵣₑ𝒻 时精确抵消；偏离锚点后留下残差弹簧。', 6.88, 4.56, 5.62, 0.7, { fontSize: 17, color: C.muted });
  line(s, 0.72, 5.68, 11.88);
  txt(s, '关键澄清', 0.72, 5.98, 1.35, 0.32, { fontSize: 15, color: C.accent, bold: true });
  txt(s, '瞬时力抵消 ≠ 离散轨迹无偏 ≠ 长时间稳定', 2.22, 5.92, 9.9, 0.42, { fontSize: 23, color: C.ink, bold: true });
  source(s, '代数结构：lean/ZeroSum.lean。标准力重分参见 Tuckerman et al. (1992)；Fu et al., arXiv:2310.13756。');
  note(s, '不要把这条恒等式讲成新定理。它等价于控制变量或参考力修正：减出去再加回来。真正需要研究的是代理质量、分裂方式和数值稳定性。尤其是第二式：锚点外会出现 k_ref 减 k_x 的残差弹簧，这在真实原子上可能被错误估计并注入能量。');
}

// 07 — Round 1
{
  const s = lightSlide('ROUND 1 · LINEAR 2D', '第一轮：代理内的提升显著，且不是采样伪影');
  txt(s, '5 种子公平评测 · 固定 stride = 25', 0.72, 2.38, 6.6, 0.35, { fontSize: 16, color: C.muted });
  chartFrame(s, 0.72, 2.88, 8.15, 3.54);
  chartCommon(s, 0.88, 3.0, 7.83, 3.25, {
    data: [{ name: 'combined score', labels: ['RESPA-BAOAB', 'Mollified-LA', 'IMID-RLS', 'CV-RESPA'], values: [0.3328, 0.5996, 0.8572, 0.8593] }],
    colors: [C.graybar, '6A8FA3', C.primary2, C.primary], max: 1.0, unit: 0.2,
  });
  txt(s, '进化程序', 9.3, 2.92, 2.9, 0.35, { fontSize: 18, color: C.primary, bold: true });
  metricRow(s, '相对 RESPA', '+158%', 9.3, 3.48, 3.0, C.primary);
  metricRow(s, '相对 Mollified', '+43%', 9.3, 4.13, 3.0, C.primary);
  metricRow(s, 'S3 盲测', '0.7874', 9.3, 4.78, 3.0, C.ink);
  txt(s, '但：依赖跨 walker 池化，强非线性下退化', 9.3, 5.52, 3.0, 0.85, { fontSize: 15, color: C.accent, bold: true });
  source(s, '来源：RESULTS_RUN1.md §4.1。分数为 5 个未见种子的 combined 均值。');
  note(s, '第一轮结果本身是正的：固定采样后，CV-RESPA 相对经典 RESPA 提升约 158%，盲测也没有崩。但审计同时暴露两个问题：第一，用了跨 walker 池化回归，真实单轨迹不能这样；第二，面对状态依赖刚度会退化。这两个问题直接推动了第二轮。');
}

// 08 — Round 2
{
  const s = lightSlide('ROUND 2 · NONLINEAR + SINGLE-TRAJECTORY', '第二轮：补齐代理短板，得分仍然很高');
  stat(s, '0.8092', 'Secant-ZeroSum 五种子均值', 0.72, 2.48, 4.1, C.primary, '对照组 RESPA：0.2970');
  stat(s, '100/100', '五场景检查点通过', 5.2, 2.48, 3.35, C.ink, '含非线性盲测 S5');
  stat(s, 'O(N)', '逐 walker 对角割线', 9.08, 2.48, 3.2, C.ink, '无跨 walker 池化');
  line(s, 0.72, 4.62, 11.88);
  txt(s, '这一轮解决了什么', 0.72, 4.94, 3.3, 0.38, { fontSize: 20, color: C.primary, bold: true });
  txt(s, '非线性状态依赖刚度  ·  单轨迹 O(N)  ·  公平采样', 0.72, 5.48, 6.5, 0.5, { fontSize: 20, color: C.text });
  txt(s, '没有解决什么', 7.76, 4.94, 3.5, 0.38, { fontSize: 20, color: C.accent, bold: true });
  txt(s, '真实原子坐标之间的强耦合', 7.76, 5.48, 4.7, 0.5, { fontSize: 20, color: C.text });
  source(s, '来源：paper/paper.tex；README.md。0.8092 为论文五种子汇总，非单 checkpoint 元数据。');
  note(s, '第二轮不是简单的调参，而是把第一轮暴露的两个代理问题修掉了：非线性刚度和单轨迹 O(N)。因此 0.8092 这个分数看起来更有说服力。但注意，它仍然没有引入真实多 DOF 耦合。后面的失败说明，这个遗漏是结构性的。');
}

// 09 — OpenMM protocol
{
  const s = lightSlide('REAL-MD TRANSFER', '验货协议：直接转写，不重新调参');
  const cols = [
    ['体系 A', 'GBn2 丙氨酸二肽', '22 原子 · 无约束\n保留 X–H 快振动'],
    ['体系 B', 'TIP3P/PME 水溶液', '715 原子 · 约束\n生产型构型'],
    ['统一协议', '200 ps / 方法', '20 ps burn-in\n1000 帧采样'],
    ['参考与对照', '0.5 fs / 1.0 fs', 'LangevinMiddle\n估计 W1 噪声底'],
  ];
  cols.forEach((it, i) => {
    const x = 0.72 + i * 3.05;
    rect(s, x, 2.58, 2.72, 2.58, C.white, C.line);
    txt(s, it[0], x + 0.2, 2.78, 2.3, 0.3, { fontSize: 13, color: C.primary, bold: true });
    txt(s, it[1], x + 0.2, 3.25, 2.3, 0.64, { fontSize: 20, color: C.ink, bold: true });
    txt(s, it[2], x + 0.2, 4.14, 2.3, 0.74, { fontSize: 14, color: C.muted });
  });
  txt(s, '力分组', 0.72, 5.6, 1.25, 0.34, { fontSize: 16, color: C.primary, bold: true });
  txt(s, 'fast：键 + 角     |     slow：二面角 + 非键 + 溶剂 / GB', 2.1, 5.56, 9.8, 0.4, { fontSize: 19, color: C.text });
  txt(s, '对照：经典 RESPA-BAOAB', 0.72, 6.18, 4.4, 0.35, { fontSize: 16, color: C.muted });
  txt(s, '指标：温度 T、Ramachandran W1、稳定性', 5.6, 6.18, 6.75, 0.35, { fontSize: 16, color: C.muted });
  source(s, '来源：RESULTS_OPENMM.md §1–5；paper/paper.tex §4。');
  note(s, '这一页强调实验公平性。优胜算法是 1:1 转写，没有为 OpenMM 重新调参；参考轨迹用 0.5 fs，再用 1.0 fs 估计采样和积分噪声底。两个体系分别对应无约束和约束生产构型，避免只在一个体系上下结论。');
}

// 10 — GB failure
{
  const s = lightSlide('RESULT 1 · GBn2', '无约束 GBn2：Secant-ZeroSum 系统性过热');
  chartFrame(s, 0.72, 2.48, 8.15, 3.98);
  chartCommon(s, 0.9, 2.65, 7.8, 3.6, {
    data: [
      { type: pptx.ChartType.bar, name: 'RESPA-BAOAB', labels: ['2 fs', '4 fs', '5 fs', '6 fs', '8 fs'], values: [284.4, 284.5, 287.5, 281.3, 286.9] },
      { type: pptx.ChartType.bar, name: 'Secant-ZeroSum', labels: ['2 fs', '4 fs', '5 fs', '6 fs', '8 fs'], values: [433.0, 586.4, 627.6, 690.2, null] },
    ],
    colors: [C.primary, C.accent], max: 800, unit: 200, legend: true, showValue: false,
  });
  txt(s, '目标 300 K', 9.24, 2.58, 2.8, 0.36, { fontSize: 16, color: C.muted });
  stat(s, '+130%', '6 fs 温度误差', 9.24, 3.18, 2.85, C.accent, '690.2 K vs 300 K');
  stat(s, 'CRASH', '8 fs 发散', 9.24, 5.0, 2.85, C.accent, '经典 RESPA 仍稳定');
  source(s, '来源：RESULTS_OPENMM.md §1。8 fs Secant-ZeroSum 无有效数值，图中不插值。');
  note(s, '这不是小偏差。2 fs 已经到 433 K，4 fs 到 586 K，6 fs 到 690 K，8 fs 崩溃；经典 RESPA 在 2–8 fs 基本稳定。说明问题来自算法本身注入或滞留能量，而不是外步长稍大导致的普通精度损失。');
}

// 11 — TIP3P failure
{
  const s = lightSlide('RESULT 2 · TIP3P/PME', '约束 TIP3P：温度占优一次，分布仍然更差');
  chartFrame(s, 0.72, 2.48, 8.15, 3.98);
  s.addChart(pptx.ChartType.line, [
    { name: 'RESPA-BAOAB', labels: ['2 fs', '4 fs', '5 fs', '6 fs', '8 fs'], values: [0.081, 0.417, 0.029, 0.151, 0.224] },
    { name: 'Secant-ZeroSum', labels: ['2 fs', '4 fs', '5 fs', '6 fs', '8 fs'], values: [0.373, 0.203, 1.141, 1.197, 0.245] },
    { name: 'W1 噪声底', labels: ['2 fs', '4 fs', '5 fs', '6 fs', '8 fs'], values: [0.151, 0.151, 0.151, 0.151, 0.151] },
  ], {
    x: 0.9, y: 2.65, w: 7.8, h: 3.6,
    chartColors: [C.primary, C.accent, C.graybar], lineSize: 2.5,
    showValue: false, dataLabelPosition: 't', dataLabelColor: C.text,
    dataLabelFontFace: FONT, dataLabelFontSize: 10,
    catAxisLabelColor: C.muted, catAxisLabelFontFace: FONT, catAxisLabelFontSize: 12,
    valAxisLabelColor: C.muted, valAxisLabelFontFace: FONT, valAxisLabelFontSize: 10,
    valAxisMinVal: 0, valAxisMaxVal: 1.4, valMajorUnit: 0.2,
    valGridLine: { color: 'E5EBEF', size: 0.5 }, catGridLine: { style: 'none' },
    showLegend: true, legendPos: 'b', legendFontFace: FONT, legendFontSize: 10,
    chartArea: { fill: { color: C.white }, border: { color: C.line, pt: 0.5 } },
    plotArea: { fill: { color: C.white }, border: { noFill: true } },
    showMarker: true, markerSize: 6, markerStyle: 'circle',
  });
  txt(s, 'W1(φ) · 越低越好', 9.24, 2.58, 3.0, 0.36, { fontSize: 16, color: C.muted });
  metricRow(s, '2 fs 温度', '299 K', 9.24, 3.2, 3.0, C.primary);
  metricRow(s, '2 fs 分布', '0.373', 9.24, 3.88, 3.0, C.accent);
  metricRow(s, '5–6 fs 分布', '≈1.2', 9.24, 4.56, 3.0, C.accent);
  txt(s, '2 fs 温控占优，但分布仍差于 RESPA 的 0.081。', 9.24, 5.4, 3.0, 0.9, { fontSize: 16, color: C.text, bold: true });
  source(s, '来源：RESULTS_OPENMM.md §5。噪声底 W1(φ)=0.151；W1(ψ)=0.114。');
  note(s, 'TIP3P 上有一个看似正面的点：2 fs 温度 299 K，比 RESPA 的 259 K 更接近目标。但分布误差 0.373，仍差于 RESPA 的 0.081。4 fs 以后全面劣化，5–6 fs 的 W1 约 1.2，是噪声底的八倍。因此不能挑温度一个指标宣布成功。');
}

// 12 — Wall map
{
  const s = lightSlide('RESULT 3 · RESONANCE WALL', '真实共振墙确实存在，但该机制没有解决它');
  txt(s, '无约束 GBn2 · 双控温结构标定', 0.72, 2.38, 5.6, 0.34, { fontSize: 16, color: C.muted });
  const xs = [0.95, 2.9, 4.85, 6.8, 8.75, 10.7];
  xs.forEach((x, i) => {
    const good = i < 4;
    rect(s, x, 2.98, 1.45, 1.08, good ? C.soft : C.softRed, good ? 'B8DCD5' : 'E8B9B4');
    txt(s, `${2 + i * 2} fs`, x, 3.16, 1.45, 0.32, { fontSize: 18, color: C.ink, bold: true, align: 'center' });
    txt(s, good ? '稳定' : 'CRASH', x, 3.58, 1.45, 0.28, { fontSize: 13, color: good ? C.primary : C.accent, bold: true, align: 'center' });
    if (i < xs.length - 1) arrow(s, x + 1.52, 3.35, 0.28, C.graybar);
  });
  txt(s, '≈ π / ωOH', 8.84, 4.27, 3.3, 0.5, { fontSize: 25, color: C.accent, bold: true, align: 'center' });
  line(s, 0.72, 5.05, 11.88);
  txt(s, '生态位判断', 0.72, 5.36, 1.55, 0.34, { fontSize: 16, color: C.primary, bold: true });
  txt(s, '2–8 fs：基线已稳定，没有需要救的墙', 2.44, 5.32, 4.65, 0.46, { fontSize: 19, color: C.text });
  txt(s, '8–12 fs：墙存在，但 Secant-ZeroSum 同样崩溃', 7.25, 5.32, 5.05, 0.62, { fontSize: 19, color: C.accent, bold: true });
  source(s, '来源：RESULTS_OPENMM.md §4；paper/paper.tex §4.2。约 10 fs 墙在 outer-OU 与 inner-BAOAB 两种结构中均观察到。');
  note(s, '这一页防止另一个误读：不能说真实 MD 没有共振墙。标定确实在约 10 fs 看到了双控温结构崩溃，符合 π/ωOH 的量级。但进化算法在墙到来时和基线一样崩溃，所以它没有占据任何可用生态位。');
}

// 13 — Root cause
{
  const s = lightSlide('FAILURE ANALYSIS', '根因不是“参数没调好”，而是代理结构错配');
  const items = [
    ['可分快刚度', '跨 DOF 慢力耦合', '对角割线采样到快振动主导噪声'],
    ['约 19% 刚度比', '真实体系约 1–5%', '人工弹簧相对物理刚度过强'],
    ['低维坐标', '3N 原子自由度', '轻氢上的局部估计不再可靠'],
  ];
  txt(s, '2D 代理假设', 0.82, 2.46, 3.45, 0.36, { fontSize: 18, color: C.primary, bold: true });
  txt(s, '真实 MD', 4.86, 2.46, 3.4, 0.36, { fontSize: 18, color: C.accent, bold: true });
  txt(s, '失效路径', 9.02, 2.46, 3.2, 0.36, { fontSize: 18, color: C.ink, bold: true });
  items.forEach((it, i) => {
    const y = 3.06 + i * 0.96;
    txt(s, it[0], 0.82, y, 3.4, 0.42, { fontSize: 19, color: C.text, bold: true });
    arrow(s, 4.22, y + 0.04, 0.34, C.graybar);
    txt(s, it[1], 4.86, y, 3.7, 0.54, { fontSize: 19, color: C.text, bold: true });
    arrow(s, 8.5, y + 0.04, 0.28, C.graybar);
    txt(s, it[2], 9.02, y, 3.28, 0.66, { fontSize: 16, color: C.muted });
    line(s, 0.82, y + 0.77, 11.5);
  });
  rect(s, 0.72, 6.18, 11.88, 0.52, C.softRed, C.softRed);
  txt(s, '结论：代理高分奖励了真实体系不成立的结构性假设', 0.92, 6.28, 11.48, 0.3, { fontSize: 18, color: C.accent, bold: true, align: 'center' });
  source(s, '来源：RESULTS_OPENMM.md §6；paper/paper.tex §4.2。根因分析基于温度、分布与算法结构的一致性。');
  note(s, '这条因果链是项目最有科学价值的观察。对角割线本来是为了避免跨 walker 池化，但它假设每个 DOF 可以独立估计局部刚度。真实慢力是耦合的，轻氢上的差分又容易被快振动淹没，于是估计器注入错误弹簧。不是多跑几轮或调学习率就能解决的问题。');
}

// 14 — Lean boundary
{
  const s = lightSlide('FORMAL VERIFICATION', 'Lean 形式化：证明可信，但命题是初等代数');
  txt(s, '实际证明', 0.72, 2.45, 3.0, 0.36, { fontSize: 20, color: C.primary, bold: true });
  const proved = ['CV-RESPA 总力恒等', '锚点 kₓ = kᵣₑ𝒻 时精确抵消', '一般形式：真总力 + 残差弹簧'];
  proved.forEach((p, i) => {
    s.addShape(pptx.ShapeType.ellipse, { x: 0.76, y: 3.08 + i * 0.59, w: 0.12, h: 0.12, fill: { color: C.primary }, line: { color: C.primary } });
    txt(s, p, 1.08, 3.0 + i * 0.59, 4.82, 0.42, { fontSize: 17, color: C.text });
  });
  s.addShape(pptx.ShapeType.line, { x: 6.12, y: 2.45, w: 0, h: 3.44, line: { color: C.line, width: 1 } });
  txt(s, '没有证明', 6.55, 2.45, 3.0, 0.36, { fontSize: 20, color: C.accent, bold: true });
  const notProved = ['积分器误差阶或收敛性', '长时间稳定性与平稳分布正确性', '真实 MD 迁移有效性或算法新颖性'];
  notProved.forEach((p, i) => {
    rect(s, 6.57, 3.05 + i * 0.59, 0.24, 0.24, C.softRed, 'E8B9B4');
    txt(s, p, 6.98, 3.0 + i * 0.59, 5.26, 0.42, { fontSize: 17, color: C.text });
  });
  rect(s, 0.72, 5.3, 11.88, 1.08, C.softBlue, C.softBlue);
  txt(s, 'Lean 4.35.0 实测', 0.95, 5.52, 2.2, 0.3, { fontSize: 14, color: C.primary2, bold: true });
  txt(s, '3 条定理均不依赖任何公理；无 sorry / admit', 3.02, 5.46, 8.95, 0.38, { fontSize: 21, color: C.ink, bold: true });
  txt(s, '但“iff”只证明正向；“一阶误差”实际是精确代数重排', 3.02, 5.92, 8.95, 0.28, { fontSize: 13, color: C.muted });
  source(s, '来源：lean/ZeroSum.lean:76, 97, 111；Lean 4.35.0 #print axioms 实测输出。');
  note(s, '形式化在这里的作用是消除代数笔误，而不是提升数学命题深度。我们重新编译后确认三条定理不依赖公理，说明证明干净；但 README 中“当且仅当”和“一阶误差”的措辞比实际 Lean 结论更强，汇报时应主动降级表述。');
}

// 15 — Takeaways
{
  const s = endDark();
  txt(s, 'TAKEAWAYS', 0.72, 0.64, 4.5, 0.28, { fontSize: 12, color: '7DD3C7', bold: true, charSpacing: 1.5 });
  txt(s, '这个项目留下了什么？', 0.72, 1.25, 11.8, 0.65, { fontSize: 38, color: C.white, bold: true });
  const takes = [
    ['01', '可用算法', '没有', '所有真实 MD 窗口均未优于经典 RESPA'],
    ['02', '科学结论', '有', '代理结构错配可导致稳定的“高分失败”'],
    ['03', '工程资产', '有', '盲测、防作弊、复现实验、墙标定'],
    ['04', '下一步', '换基准', '把跨 DOF 耦合与真实刚度比放进评测环'],
  ];
  takes.forEach((it, i) => {
    const y = 2.32 + i * 0.91;
    txt(s, it[0], 0.78, y, 0.7, 0.45, { fontSize: 23, color: '7DD3C7', bold: true });
    txt(s, it[1], 1.68, y + 0.02, 2.1, 0.36, { fontSize: 19, color: 'D7E5EF', bold: true });
    txt(s, it[2], 4.12, y, 1.35, 0.45, { fontSize: 23, color: it[2] === '没有' ? 'F3A6A0' : '7DD3C7', bold: true });
    txt(s, it[3], 5.68, y + 0.03, 6.7, 0.42, { fontSize: 16, color: 'AFC3D4' });
    line(s, 0.78, y + 0.68, 11.6, '24445D', 0.8);
  });
  txt(s, '推荐定位：AI-for-science 负结果 / 方法论案例，而非积分器成果', 0.72, 6.36, 11.88, 0.45, { fontSize: 21, color: C.white, bold: true, align: 'center' });
  txt(s, '讨论：如何让 benchmark 在进化前就暴露目标系统的结构假设？', 0.72, 6.96, 11.0, 0.28, { fontSize: 13, color: '89A2B8' });
  note(s, '收束时要明确：算法没有做成，但实验不是无效的。最值得继续的是 benchmark 设计——如何在昂贵的真实 MD 验货之前，用低成本测试暴露跨 DOF 耦合、刚度比和热化结构等关键假设。这样下一轮搜索才不会再次奖励错误结构。');
}

// 16 — References
{
  const s = lightSlide('REFERENCES & REPRODUCIBILITY', '参考与复现材料');
  const refs = [
    'Tuckerman, Berne & Martyna. Reversible Multiple Time Scale Molecular Dynamics. JCP 97, 1990 (1992).',
    'Fu et al. Learning Interatomic Potentials at Multiple Scales. arXiv:2310.13756 (2023).',
    'Garcia-Archilla & Sanz-Serna. Long-time-step Methods for Oscillatory Differential Equations. SIAM J. Sci. Comput. (1998).',
    'Izaguirre, Reich & Skeel. Longer Time Steps Molecular Dynamics. JCP 110 (1999).',
  ];
  refs.forEach((r, i) => txt(s, `[${i + 1}]  ${r}`, 0.72, 2.42 + i * 0.56, 11.88, 0.44, { fontSize: 14, color: C.text }));
  line(s, 0.72, 4.86, 11.88);
  txt(s, '仓库材料', 0.72, 5.12, 2.0, 0.34, { fontSize: 18, color: C.primary, bold: true });
  txt(s, 'README.md  ·  paper/paper.tex  ·  RESULTS_RUN1.md  ·  RESULTS_OPENMM.md  ·  lean/ZeroSum.lean', 0.72, 5.62, 11.88, 0.4, { fontSize: 16, color: C.text });
  txt(s, 'github.com/Tonystarkw12/mts-langevin-evolve', 0.72, 6.22, 11.88, 0.35, { fontSize: 15, color: C.primary2, hyperlink: { url: 'https://github.com/Tonystarkw12/mts-langevin-evolve' } });
  source(s, '汇报日期：2026-12-08。项目状态：archived as a negative-result / methodology case study。');
  note(s, '备用页。若有人问零和重分裂是否新，引用 Tuckerman 和 Fu；若问真实 MD 的数值细节，回到 RESULTS_OPENMM；若问 Lean 证明范围，展示 lean/ZeroSum.lean。');
}

pptx.writeFile({ fileName: '/home/tony/md_mts_evolve/presentation/MTS_Langevin_group_meeting.pptx' });
