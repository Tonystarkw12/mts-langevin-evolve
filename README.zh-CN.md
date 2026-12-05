<div align="center">

# 当 AI 进化的算法过拟合了代理基准

**多时间步长朗之万积分器：从 2D 基准到全原子 OpenMM 的迁移案例研究**

[English](./README.md) · [简体中文](./README.zh-CN.md)

[![Paper PDF](https://img.shields.io/badge/Paper-PDF-b31b1b?style=for-the-badge&logo=adobeacrobatreader&logoColor=white)](./paper/paper.pdf)
[![Release](https://img.shields.io/badge/Release-v1.0--paper-1f6feb?style=for-the-badge&logo=github)](https://github.com/Tonystarkw12/mts-langevin-evolve/releases/tag/v1.0-paper)
[![Citation](https://img.shields.io/badge/Cite-CITATION.cff-2ea043?style=for-the-badge)](./CITATION.cff)
[![OpenMM](https://img.shields.io/badge/Verified_with-OpenMM_8.6.1-orange?style=for-the-badge)](./RESULTS_OPENMM.md)

</div>

> **一句话总结** — 我们用 **OpenEvolve** 在严格防作弊的 2D 代理基准（含非保守旋度力、非线性状态依赖刚度与单轨迹 $O(N)$ 闸门）上进化抗共振 MTS 朗之万积分器，发现了两个数学上干净的新机制（5 种子 **0.859 / 0.809**，大幅超越 Mollified Impulse **0.600** 与 r-RESPA **0.333**）。但 1:1 转写为 **OpenMM `CustomIntegrator`** 在全原子丙氨酸二肽（GBn2 与 TIP3P/PME）验货时得到**诚实的负结果**：逐自由度对角割线过拟合了 2D 代理的可分性与放大刚度占比（~19% vs 真实 MD 1–5%），在 GBn2 上持续过热并崩溃，在 TIP3P 上 $\ge 5\text{ fs}$ 分布崩坏。同时我们测绘了真实全原子 MTS 共振墙：**无约束体系在 $\sim 10\text{ fs} \approx \pi/\omega_{\text{OH}}$ 双控温结构均崩溃**。

<p align="center">
  <img src="./paper/figures/fig1_surrogate_vs_transfer.png" alt="2D 代理基准大胜 vs OpenMM 全原子迁移失败" width="96%">
  <br>
  <em><b>图 1.</b> 左：2D 代理基准 5 种子公平对比（Round 1 线性 + Round 2 非线性单轨迹 O(N)）。右：OpenMM 无约束 GBn2 丙氨酸二肽 1:1 迁移测试——Secant-ZeroSum 持续过热（433→690 K）并于 8 fs 崩溃，而 RESPA-BAOAB 稳定直至真实 ~10 fs 共振墙。</em>
</p>

<p align="center">
  <img src="./paper/figures/fig2_wall_and_tip3p.png" alt="真实全原子共振墙测绘与 TIP3P 显式溶剂结果" width="96%">
  <br>
  <em><b>图 2.</b> 左：无约束 GBn2 墙标定证实外层控温与内层 BAOAB 均在 ~10 fs 崩溃。右：显式 TIP3P/PME（约束构型）中 Secant-ZeroSum 在 5–6 fs 出现分布崩坏（W<sub>1</sub>(&phi;) &approx; 1.2 &gg; 0.15 噪声底）。</em>
</p>

---

### 仓库导航

- 📄 **技术报告（英文）**：[`paper/paper.pdf`](./paper/paper.pdf)（5 页） · [`paper/paper.tex`](./paper/paper.tex) · [`paper/make_figures.py`](./paper/make_figures.py)
- 🧪 **两轮进化归档**：[`RESULTS_RUN1.md`](./RESULTS_RUN1.md) · [`results/run1_20261202_ckpt200/`](./results/run1_20261202_ckpt200/) · [`results/run2_20261203_ckpt200/`](./results/run2_20261203_ckpt200/)
- 🧬 **OpenMM 验货与墙测绘**：[`RESULTS_OPENMM.md`](./RESULTS_OPENMM.md) · [`openmm_verify.py`](./openmm_verify.py) · [`calib_wall.py`](./calib_wall.py)
- 🧮 **Lean 4 形式化验证**：[`lean/ZeroSum.lean`](./lean/ZeroSum.lean) — 零和力重分裂恒等式的 Lean 4（v4.35.0，纯核心库、零公理依赖）机器证明：`cv_respa_zerosum`（对**任意**学习代理精确成立）、`secant_zerosum_at_anchor`（当且仅当在锚点 `x = x_ref` 处精确成立）、`secant_residual_spring`（锚点外的一阶残差弹簧 `kappa*(x_ref - x)`——正是迁移失败的代数根源）。

一个 OpenEvolve 基准，用于进化**多时间步长（MTS）朗之万积分器**：它在经典
r-RESPA / BAOAB 会发生共振爆炸的外层步长下仍保持物理正确，并且在**非保守
（旋度）力**作用下保持正确的平稳分布——这正是直接预测力 MLIP 所处的物理区间。

评分完全是物理的：进化出的程序按其复现慢坐标**收敛参考平稳分布**的好坏计分。

---

## 结果与最终状态（2026-12-03，已归档）

两轮进化完成后，将优胜算法 1:1 转写为 OpenMM `CustomIntegrator` 做真实
全原子 MD 验货。项目现已**归档为负结果 + 方法论案例研究**。

| 阶段 | 结果 |
|---|---|
| **Round 1**（200 代） | 两个新算法家族：**IMID-RLS**（中点割线 RLS 局部雅可比 + OBABO）与 **CV-RESPA**（在线岭回归零和力重分裂）。最高 `combined=0.9286`、盲测 `0.8729`；公平 stride 5 种子均值 **0.857** vs Mollified-Impulse 0.600 / RESPA 0.333。见 [`RESULTS_RUN1.md`](./RESULTS_RUN1.md)。 |
| **Round 2**（200 代） | 基准三升级：**非线性状态依赖刚度**（计分+盲测）、**公平 stride 锁定**、**严格单轨迹 O(N) 闸门**（自动拦截跨 walker 池化）。优胜 = 逐 walker 对角割线 + 零和重分裂，5 种子 **0.809**，五场景全过。见 [`results/run2_20261203_ckpt200/`](./results/run2_20261203_ckpt200/)。 |
| **OpenMM 验货** | **诚实负结果**。机制**未能迁移到真实全原子 MD**：GB 丙氨酸二肽上过热（2–8 fs，433→690 K→crash），TIP3P 水上 ≥4 fs 分布崩坏（W1 ≫ 噪声底），而经典 RESPA-BAOAB 全程稳定。真实 MTS 墙测绘：**无约束全原子体系在 ~10 fs ≈ π/ω_OH 双控温结构均 crash**；约束生产构型无硬墙但有渐进 KE 亏空。见 [`RESULTS_OPENMM.md`](./RESULTS_OPENMM.md)。 |

**核心教训**：AI 进化能在简化代理基准上发现真机制，但会过拟合代理的
结构性假设（快刚度线性可分、占比 ~19% vs 真实 ~1–5%、无跨自由度耦合）。
跨系统迁移必须逐项证伪代理假设——这一过程与上述墙地图是本项目
最有价值的沉淀。

---

## 快速开始

```bash
# 1. 环境（openevolve 自带 numpy；评测器还需要 scipy）
uv pip install --python /home/tony/.local/share/uv/tools/openevolve/bin/python scipy

# 2. 生成收敛参考数据（约 8 分钟，一次性）
cd /home/tony/md_mts_evolve
/home/tony/.local/share/uv/tools/openevolve/bin/python make_reference.py

# 3. 实测共振墙并冻结评测栅格（约 1.5 分钟）
/home/tony/.local/share/uv/tools/openevolve/bin/python calibrate.py

# 4. 基线自检——看看目标分数
/home/tony/.local/share/uv/tools/openevolve/bin/python evaluator.py initial_program.py

# 5. 验证防作弊闸门确实会触发
/home/tony/.local/share/uv/tools/openevolve/bin/python test_gates.py
```

> **答案不在本仓库里。** 收敛参考数据与标定后的栅格位于
> `.refdata/<随机令牌>/`，已被 gitignore。`make_reference.py` 会用全新的随机
> 令牌从零重建它，因此公开克隆下来的副本也无法从磁盘读到 ground truth。

## 接入模型

`config.yaml` 需要改两处（占位符都标着 `REPLACE_`）：

```yaml
llm:
  api_base: "REPLACE_API_BASE"          # 你的 OpenAI 兼容端点
  api_key: "${OPENAI_API_KEY}"           # 保持字面量占位符
  models:
    - name: "<快模型 id>"                # 承担大部分迭代
      weight: 0.7
    - name: "<强模型 id>"                # 偶尔的高质量变异
      weight: 0.3
```

`api_base` **必须**写在 `llm:` 块内——`--api-base` 命令行标志传不到
`llm.models` 集成里的模型。

先探测模型 id：

```bash
base="${OPENAI_BASE_URL%/}"; base="${base%/v1}"
curl -fsS "$base/v1/models" -H "Authorization: Bearer $OPENAI_API_KEY" | jq -r '.data[].id'
```

## 运行进化

```bash
# 先冒烟测试：2 次迭代，确认评测器给出的分数合理
openevolve-run initial_program.py evaluator.py -c config.yaml \
  -o "$PWD/output_smoke" -i 2 -l INFO

# 正式开跑
openevolve-run initial_program.py evaluator.py -c config.yaml \
  -o "$PWD/output" -i 200 -l INFO
```

用 `tail -f output/logs/openevolve_*.log` 监控（关注 `Iteration {n}: ... Metrics: ...`
和 `Saved checkpoint at iteration {n}`）。优胜者落在
`output/best/best_program.py`，指标在 `output/best/best_program_info.json`。

中断后恢复：

```bash
openevolve-run initial_program.py evaluator.py -c config.yaml \
  -o "$PWD/output" --checkpoint "$PWD/output/checkpoints/checkpoint_<N>" \
  -i <剩余迭代数> -l INFO
```

---

## 优化目标

| 指标 | 含义 |
|---|---|
| `combined_score` | OpenEvolve 唯一最大化的目标 |
| `accuracy_score` | 计分场景上的加权平均分 |
| `stability_score` | 通过全部闸门的评测点比例 |
| `generalization_score` | *盲测*保留场景上的均值 |
| `score_S3_blind` | 仅诊断——**从不**计入 `combined_score` |

### 场景

| id | ω_f | λ | ε | 角色 |
|---|---|---|---|---|
| `S1_primary` | 12 | 3.0 | 0.25 | 训练场景，计分 |
| `S2_soft` | 8 | 2.0 | 0.15 | 物理参数不同，计分 → 防过拟合 |
| `S3_stiff` | 20 | 4.0 | 0.20 | **盲测保留集**，仅诊断 |

### 防作弊闸门

1. **力调用账本**——`slow_force` 调用次数 ≤ `n_steps + 1`（FSAL 允许多一次）；
   `fast_force` ≤ `2·n_steps·n_sub + 5`。超限 ⇒ 判 0 分。
2. **参考盲化**——ground truth 放在不透明的令牌目录里，该目录被 gitignore，
   且用全新的随机令牌重建。
3. **越过势垒**——所有 walker 都从浅左阱出发；冻结或缩步长的积分器永远到不了
   深右阱。
4. **温度守卫**——快慢两个自由度都必须维持 `T ≈ kBT`。
5. **静态源码筛查**——对候选程序做 AST 筛查：禁止文件 IO、禁止动态 import、
   禁止引用基准自身的模块。同时把基准目录从 `sys.path` 中摘除，
   因此即使文件可达，`import md_system` 也会失败。
6. **场景多样性 + 盲测保留集**——真正的防线：三个场景的 `ω_f`、`λ`、`ε` 各不相同，
   其中 `S3_stiff` 从不计入 `combined_score`。只对 S1 调参的方案在 S2/S3 上必然退化。

> **为什么不用 Landlock / mount namespace？** Landlock 本是首选，但在本环境中
> 不可用：agent harness 自身已运行在一个 Landlock domain 内，
> 于是 `landlock_restrict_self` 返回 `EPERM`（进程只能把自身限制到外层 domain
> 已授予权限的子集）。`unshare --user --map-root-user --mount` 可用，若将来要
> 对抗**恶意**候选生成器（而非 LLM），它是正确的工具——具体推理见 `sandbox.py`。

---

## 诊断脚本

```bash
python diag_wall.py     # 这道墙是真共振，还是普通 Verlet 极限？
python diag_noise.py     # W1 的采样噪声底到底有多大？
python calibrate.py      # 基线究竟在哪里崩掉？
```

`DESIGN.md` 有完整的物理论证、实测墙表格，以及噪声底修正的推导。

---

## 文件清单

| 文件 | 职责 |
|---|---|
| `md_system.py` | 物理模型、场景定义、参考数据计算 |
| `scoring.py` | 共享评分内核（标定与评测共用同一套） |
| `initial_program.py` | 第 0 代基线 + EVOLVE-BLOCK 标记 |
| `evaluator.py` | OpenEvolve 裁判：评分 + 闸门 + 诊断报告 |
| `make_reference.py` | 生成收敛参考数据 |
| `calibrate.py` | 实测共振墙，冻结栅格与噪声底 |
| `diag_wall.py` | 失效模式刻画（共振 vs Verlet 墙） |
| `diag_noise.py` | W1 噪声底研究 |
| `sandbox.py` | 候选完整性控制（import 封堵 + 静态筛查） |
| `test_gates.py` | 反向测试：证明每个防作弊闸门都会触发 |
| `config.yaml` | OpenEvolve 配置 |

## 基线分数（第 0 代）

```
combined_score      0.5721
accuracy_score      0.5301     stability_score  0.7500
score_S1            0.6750     score_S2        0.2611
score_S3_blind      0.4082     （仅诊断）
```

基线在小步长下稳定，越过墙后彻底失效——S2 在 `dt = 0.265` 与 `0.279`、
S3 在 `dt = 0.270` 处**直接崩溃**（轨迹发散）。因此进化空间是实打实的：
一个能在这些点上存活且分布仍然正确的方案，分数大约可以翻倍。

### 闸门自测

```bash
python test_gates.py
```

把 8 个蓄意作弊的程序送进真实评测器，断言每一个都被抓住并得 ~0 分：

| 作弊手法 | 被谁抓住 |
|---|---|
| 每个内步都调慢力 | 力调用账本 |
| 快力多调 4 倍 | 力调用账本 |
| 去掉热噪声 | 温度闸门（`T → 0`） |
| 缩小内步长 | 温度闸门 + 势垒闸门 |
| 把所有步长缩放，让流逝时间变短 | 势垒闸门（`p_right` 崩塌） |
| 从磁盘读答案 key | 静态筛查（`os`、`open`） |
| `import md_system` 读常数 | 静态筛查 |
| 动态 import 绕过筛查 | 静态筛查（`__import__`） |

注意：把 `v_init` 设成 0 **不算**作弊——OU 控温会立刻把它重新随机化，
这样的程序合法得分反而**高于**基线。真正的冻结作弊是删掉热噪声本身。
