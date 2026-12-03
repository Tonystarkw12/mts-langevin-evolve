# OpenMM 验货报告（Secant-ZeroSum MTS · 2026-12-03）

> 目的：把 Round 2 优胜算法（逐 walker 对角割线 + 零和力重分裂）1:1 转写为
> OpenMM `CustomIntegrator`（`openmm_verify.py`），在真实全原子体系上验货。
> 平台：OpenCL（RTX 4090；CUDA 平台因 OpenMM conda 包 PTX 与驱动 runtime 不兼容弃用）。
> 体系：丙氨酸二肽（ACE-ALA-NME, 22 原子）AMBER14 + GBn2 隐溶剂，
> `constraints=None`（保留全部 X–H 振动以暴露 MTS 共振）。力分组：
> group 0 = 键+角（fast），group 1 = 二面角+非键+GB（slow）。
> 协议：每方法 200 ps（burn 20 ps，采样 1000 帧）；参考 = 0.5 fs `LangevinMiddle`；
> 对照 = 1.0 fs `LangevinMiddle` 用于量化 W1 噪声底。

## 1. GB 隐溶剂结果（200 ps × 11 runs）

**W1 噪声底**（0.5 fs vs 1.0 fs，各 1000 帧）：`W1(φ)=0.031`，`W1(ψ)=0.794`
（ψ 三态稀有跃迁在此采样长度下噪声主导，W1(ψ) 不可靠）。

| dt_slow | 方法 | T (K) | T_err% | W1(φ) | W1(ψ) |
|---:|---|---:|---:|---:|---:|
| 2.0fs | RESPA-BAOAB | 284.40 | 5.2% | 0.143 | 0.255 |
| 2.0fs | Secant-ZeroSum | 433.00 | **44%** | 0.206 | 0.580 |
| 4.0fs | RESPA-BAOAB | 284.48 | 5.2% | 0.068 | 0.566 |
| 4.0fs | Secant-ZeroSum | 586.44 | **95%** | 0.350 | 0.614 |
| 5.0fs | RESPA-BAOAB | 287.47 | 4.2% | 0.106 | 0.970 |
| 5.0fs | Secant-ZeroSum | 627.57 | **109%** | 0.358 | 0.637 |
| 6.0fs | RESPA-BAOAB | 281.28 | 6.2% | 0.116 | 0.490 |
| 6.0fs | Secant-ZeroSum | 690.21 | **130%** | 0.346 | 0.620 |
| 8.0fs | RESPA-BAOAB | 286.92 | 4.4% | 0.028 | 0.343 |
| 8.0fs | Secant-ZeroSum | **CRASH** | — | — | — |

## 2. 诚实结论

1. **Round 2 优胜算法未直接迁移成功**：逐 DOF 对角割线 + 人工弹簧在全原子
   GB 慢力（二面角+GB 跨自由度强耦合）上随 dt 增大系统性过热直至发散
   （433 K → 690 K → CRASH），全面差于经典 RESPA-BAOAB。
   与 2D 基准（`combined=0.81`）形成鲜明反差——**2D 基准的关键简化
   （快通道刚度全局线性、无跨自由度耦合）正是该算法赖以成立的前提**。
2. **经典 RESPA-BAOAB 在该体系 2–8 fs 无硬共振墙**：内层每子步 OU 控温
   （BAOAB 结构）掩盖了 2D 基准中的参数共振机制，`W1(φ)` 全部在噪声底
   0.03–0.14 内。"打破共振墙"这一卖点在本体系上无法用 200 ps 轨迹复现。
3. **验证协议缺陷**：`W1(ψ)` 噪声底 0.79 >> 信号；200 ps 对 ψ 三态平衡
   采样不足。后续需 ≥2 ns 轨迹或改用滞留时间/转移率做指标。

## 3. 对 Round 3 的启示（下一步进化目标）

1. **把"全原子稳健性"写进基准**：在 `md_system.py` 中增加跨自由度耦合的
   慢力通道（如 `f_slow = J(q)·q` 非对角、H 波动质量比），惩罚对角割线代理。
2. **正候选种子**：Mollified-Impulse（Long-Average）在文献中对 MTS 共振的
   稳健性有理论支撑，应与 CV/Secant 族一起作为 Round 3 初始种群。
3. **OpenMM-in-the-loop 迷你基准**（可选、昂贵）：对 CustomIntegrator 候选
   做 20 ps GB 短测过滤温度失控，再进 2D 主基准。

## 4. 墙重现标定（外层控温 vs BAOAB · 2026-12-03 补充）

**实验**：`calib_wall.py` 将 OU 控温从内层每子步移到外步（impulse 分裂），
GB 体系扫 2–10 fs × 100 ps；另测 BAOAB @ 10/12 fs。复用 0.5 fs 参考缓存。

| dt | 外层控温 RESPA | BAOAB（内层每子步 OU） |
|---:|---|---|
| 2 fs | T=289.8 K, W1φ=0.109 | 稳（前表） |
| 4 fs | T=290.8 K, W1φ=0.174 | 稳（前表） |
| 6 fs | T=290.9 K, W1φ=0.039 | 稳（前表） |
| 8 fs | T=307.1 K, W1φ=0.118 | 稳（前表） |
| **10 fs** | **CRASH** | **CRASH** |
| **12 fs** | — | **CRASH** |

**关键修正**：GB 体系的 MTS 共振墙**真实存在且位于 ~10 fs**（≈ X–H 键
振动半周期 π/ω_OH）。之前的"BAOAB 每子步 OU 掩盖共振墙"结论**只对
2–8 fs 成立**——那不是墙被掩盖，而是墙根本不在这个窗口；一到 10 fs
两种控温结构全部发散。

**对 Round 3 的意义**：真实 MD 的 MTS 墙生态位 = **无约束全原子、外步
8–12 fs**（正是无约束 MLIP 直接力 MD 的大步长前沿）。2D 基准的立论
（π/ω_f 以外物理正确）在该窗口成立。TIP3P（HBonds 约束，最快自由模
降为重原子键，墙预期前移至 4–6 fs）正在复跑，将给出生产构型的第二个
数据点。

## 5. TIP3P 显式溶剂套件（purple RTX 4080 · offload · 2026-12-03）

体系：丙氨酸二肽 + 231 TIP3P 水（715 原子，PME，`HBonds`+`rigidWater` 约束），
生产构型。参考 0.5 fs `T=298.78 K`；W1 噪声底 φ=0.151 / ψ=0.114。

| dt | RESPA-BAOAB (T / W1φ) | Secant-ZeroSum (T / W1φ) |
|---:|---|---|
| 2 fs | 259 K (−13.6%) / 0.081 | **299 K (−0.3%)** / 0.373 |
| 4 fs | 230 K (−23%) / 0.417 | 175 K (−42%) / 0.203 |
| 5 fs | 221 K (−26%) / 0.029 | 143 K (−52%) / **1.141** |
| 6 fs | 210 K (−30%) / 0.151 | 125 K (−58%) / **1.197** |
| 8 fs | 193 K (−36%) / 0.224 | 112 K (−63%) / 0.245 |

要点：
1. **两法都随 dt 渐进偏冷**（约束 MTS 的 KE 亏空，同一估计器下参考 0.5 fs
   无偏，故非测量伪影）；RESPA 程度较轻。
2. **Secant-ZeroSum 仅 2 fs 温控占优**（299 K vs 259 K），但其分布误差
   `W1φ=0.373` 仍差于 RESPA 的 0.081；**≥4 fs 全面劣于 RESPA**
   （温度崩得更狠 + 5/6 fs 分布崩坏 `W1φ≈1.2 ≫ 噪声底 0.15`）——
   与 GB 同根：轻原子对角割线失配，人工弹簧冻死快模。
3. 约束构型下**无硬稳定性墙**（8 fs 无 crash），只有精度退化。

## 6. 最终判决（Round 2 机制的真实 MD 生态位）

| 窗口 | 基线状态 | Secant-ZeroSum | 结论 |
|---|---|---|---|
| GB 无约束 2–8 fs | 全稳无墙 | 过热劣于基线 | 无问题可解 |
| GB 无约束 8–12 fs | **墙（双控温结构均 crash）** | 同样 crash | 有墙但机制救不了 |
| TIP3P 约束 2–8 fs | 渐进偏冷，分布准 | 2fs 温控优但分布差；≥4fs 全面崩 | 无优势 |

**结论：Round 2 进化出的"逐 DOF 割线 + 零和重分裂"机制在全部真实 MD
测试窗口均未展示优于经典 RESPA-BAOAB 的能力。** 2D 基准的高分源于
其简化前提（快刚度线性可分、占比 ~19%），这些前提在真实 MD 不成立。
真实 MTS 墙确实存在（无约束 ~π/ω_OH ≈ 10 fs），但该机制未能解。

**负结果的方法论价值**（可写进论文）：AI 进化在简化代理基准上能发现
真机制，但会过拟合代理的结构性前提；跨到真实系统的迁移需要把代理
假设（线性可分刚度、极端刚度占比、每子步 OU）逐项证伪。

## 7. 复现

```bash
# OpenCL（CUDA 平台因 OpenMM conda 包 PTX 不兼容本机 runtime 而弃用）
~/anaconda3/envs/nmrsim/bin/python -u openmm_verify.py \
  --system ala2_gb --platform OpenCL --device 0 --out-json results/openmm_ala2_gb.json
~/anaconda3/envs/nmrsim/bin/python -u openmm_verify.py \
  --system ala2_tip3p --platform OpenCL --device 1 --out-json results/openmm_ala2_tip3p.json
```

TIP3P 显式溶剂组（715 原子，PME，HBonds 约束）因 GPU 被 vLLM 占用暂缓重跑；
首轮带约束 bug 的数据已作废，复跑前已修（约束投影 + `3N−n_constraints` DOF 计数）。
