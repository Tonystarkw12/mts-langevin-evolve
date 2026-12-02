# MTS-Langevin 第一轮进化归档报告（Run 1 · 2026-12-02 · ckpt200）

> 归档范围：代码与物理基准修复（`ceeffc5`、`380f7ea`、`bcba3e0`）+ 200 代正式进化（`output/checkpoints/checkpoint_200`）+ 5 种子公平消融 + 5 场景独立 OOD 盲考。
> 优胜程序源码已归档至 [`results/run1_20261202_ckpt200/`](./results/run1_20261202_ckpt200/)（原始完整进化目录 `output/` 与参考真值 `.refdata/` 按约定保持 gitignore）。

---

## 1. 运行溯源（Provenance）

| 项 | 值 |
|---|---|
| 进化运行基线提交 | `bcba3e0`（物理与评测修复 `380f7ea` + 模型配置 `bcba3e0`） |
| 运行时间 | `2026-12-02 18:38:11` – `19:35:04`（壁钟 **56 分钟**） |
| 模型集成 | `stepcode/step-5` (`low`, `weight=0.55`, `max_tokens=16000`) + `stepcode/step-5` (`medium`, `weight=0.25`, `max_tokens=24000`) + `copilot/gpt-4.1` (`weight=0.20`, `max_tokens=8000`) |
| 并发与随机种子 | `parallel_evaluations=2`, `num_islands=4`, `checkpoint_interval=20`, OpenEvolve `seed=42`, 评测 `seed=4242` |
| 总 LLM 调用与 Token | 200 次调用；`total_tokens=2,919,102`（prompt `2,459,183` / completion `459,919`）；入库程序 `158` 个 |
| 参考数据目录（本地） | `.refdata/ref_afcb95328db8c031`（S1/S2/S3 收敛参考 + 3-seed 标定 `grid.json`） |

### 关键文件 SHA-256

| 文件 | SHA-256 |
|---|---|
| `md_system.py` | `a668c5bae820e01f8f748aebab68d864502d733ba0991d9863e948f17a2f47e8` |
| `scoring.py` | `58cb437c626dd13273f617f59d7c8057eb349012c4a062d811645af0a1aa9705` |
| `evaluator.py` | `2828de65d944d1d89a83635a12607672f59ce846caf85b9fe1b3a3819f22bdb1` |
| `calibrate.py` | `3901844cec39414368e4cc9f6a7191d45f02afadef754c1140b8292229d733a5` |
| `config.yaml` | `e064c94091f5001857061d306efad165efad32a6fee7517bfa99f6ab7ac98e9c` |
| `initial_program.py` | `073f4a42c2239efdc963fcbec291063ab8ce731faa92d7e3ab38ad7d4955c445` |
| `results/run1_20261202_ckpt200/island3_imid_rls_000315af.py` | `1f79d721a2c1bf4e70a6cf449fb01d02c7d498725067f7c513fb7b888e310ffb` |
| `results/run1_20261202_ckpt200/island2_cv_respa_917d8579.py` | `da4159badac9ed43a16d01647481b178c71cbdb21554ca677ae7e07651c850a7` |
| `results/run1_20261202_ckpt200/island1_cv_respa_3457d9e1.py` | `ec675b6e17323acd7b61ad521eba724bcc42e5d4f848f3494d8ca310c2bd9b86` |

---

## 2. 进化前关键缺陷修复记录

在正式进化前通过代码审查 + 物理消融发现并修复了 9 处关键问题（详见提交 `ceeffc5`、`380f7ea`、`bcba3e0`）：

1. **物理模型修复（P0）**：原四次双阱 $k(q_s^2-1)^2$ 在尾部无全局曲率上界，经 `lam=0` 消融实证原崩溃墙是慢势四次项 Verlet 爆炸（`dt≈0.26–0.28`，与 $\omega_f,\lambda$ 无关）而非 MTS 共振。已改用有界曲率双阱 $U_s(q_s)=\frac{1}{2}aq_s^2+h\,\text{sech}^2(bq_s)-\text{tilt}\cdot q_s$（全局慢 Verlet 上限 `0.8218`，解耦 `lam=kappa_c=0` 100% 稳定），并在 `slow_force` 中补入真实慢对快残余刚度 $-\kappa_c q_f - \lambda q_s$（$\kappa_c/\omega_f \approx 2.4 > \gamma$）。修复后三场景实测共振墙精确随 $\pi/\omega_f$ 缩放：`S2=0.2161 (0.55π/ω_f)`、`S1=0.1592 (0.61π/ω_f)`、`S3=0.1168 (0.74π/ω_f)`；旋度偏置达到噪声底的 15×–39×。
2. **切断盲测泄露（P0）**：原 `evaluator.py` 将 `acc_s3` 以 5% 权重计入 `combined_score` 且把 `S3_stiff` 全量明细注入 `diagnostic_report` 喂给 LLM。已改为 `combined_score = 0.70*accuracy + 0.30*stability`，`S3_stiff` 完全不进总分且从 LLM 可见 artifacts 彻底移除。
3. **标定截断与跨带修复（P0）**：修 `calibrate.py` 中 `min(f*upper, upper)` 把 `1.25×wall_dt` 错压成 `1.05×wall_dt` 的 bug；改为检测到第 1 共振带首个物理失稳点即停止，防止跳过第 1 共振带进入共振间隙；`floor` 改为 3 种子平均。
4. **评分漏洞与沙箱加固（P1）**：移除可被漂移/非平稳轨迹利用的 `w1_self` 无界加分与负 `expected_perfect` 误罚，改 `excess = max(W1 - floor, 0)`；补齐 `q_traj.shape[1] == N_WALKERS` 与 `n_samples >= 10` 校验；`sandbox.py` 放行 `__future__` 并禁用反射原语；`test_gates.py` 扩至 10 负向测试 + `__future__` 正向测试 + S3 零泄露断言，全部通过。
5. **模型吞吐修复（P2）**：`deepseek-v4-flash` 在 4 并发下超时 50% 且 2 并发下 diff 质量差（4 代无一过基线）；切换为 `stepcode/step-5`（80%，有界 `reasoning_effort=low/medium`）+ `copilot/gpt-4.1`（20%），单代提速 >20× 至 ~17 秒且 200 代零崩盘跑通。

---

## 3. 第一轮 200 代进化结果

### 3.1 四岛优胜与标准评测分（评测种子 `seed=4242`）

| 方案 | `combined_score` | `accuracy_score` | `stability_score` | `score_S1` | `score_S2` | **`score_S3_blind`（盲测）** | 通过率 S1/S2/S3 |
|---|---:|---:|---:|---:|---:|---:|---|
| 第 0 代基线 `RESPA-BAOAB` | `0.3065` | `0.2236` | `0.5000` | `0.2204` | `0.2293` | `0.2259` | 0.50 / 0.50 / 0.50 |
| 6 行标准 `Long-Average Mollified` | `0.5755` | `0.3936` | `1.0000` | `0.3792` | `0.4202` | `0.4787` | 1.00 / 1.00 / 1.00 |
| Island 0 (`06ddccd7`) | `0.8776` | — | `1.0000` | `0.8375` | `0.8023` | `0.8349` | 1.00 / 1.00 / 1.00 |
| Island 1 (`3457d9e1`, `stride=25`) | `0.9015` | — | `1.0000` | `0.9063` | `0.7719` | `0.8446` | 1.00 / 1.00 / 1.00 |
| Island 2 (`917d8579`, `stride=1`) | `0.9101` | — | `1.0000` | `0.9252` | `0.7721` | `0.8711` | 1.00 / 1.00 / 1.00 |
| **Island 3 (`000315af`, `stride=1`)** | **`0.9286`** | **`0.8981`** | **`1.0000`** | **`0.8950`** | **`0.9037`** | **`0.8729`** | **1.00 / 1.00 / 1.00** |

### 3.2 进化出的两大核心算法家族

两套算法均**100% 合法、无硬编码物理常数、严格守 `n_steps+1` 慢力预算、并自主修正为双通道精确物理摩擦 `1*gamma`**（外层 `v[:,0]` 对称半步 OU `c1s` + 内层仅对 `v[:,1]` 做 `c1`）：

1. **中点割线 RLS 局部代理 + 解耦 OBABO/BAOAB（`IMID-RLS`，Island 3 `000315af`）**
   - 慢通道外层对称分裂：`O(dt/2) → 内层前一半 → B_slow(dt, q_mid) → 内层后一半 → O(dt/2)`。
   - 在随机中点 $q_{\text{mid}}$ 评估一次昂贵力 `slow_force_fn(q_mid)`，用相邻中点割线 $(\Delta q, \Delta F_{\text{slow},f})$ 做指数遗忘 RLS（$\lambda=0.95$）在线估计残余雅可比 $J$，在内层每步施加 $r(q)=F_{\text{slow},f}(q_{\text{ref}})+(q-q_{\text{ref}})J$。
2. **零和力重分裂 / 控制变量 MTS（`CV-RESPA-OBABO`，Island 1 `3457d9e1` / Island 2 `917d8579`）**
   - 用带遗忘因子（$0.98$）的在线岭回归拟合快通道仿射代理 $\hat{F}_f(q)=b_0 + J q_f + L q_s$。
   - 外层慢踢**减去** $\hat{F}_f(q)$，内层每步 BAOAB **加回** $\hat{F}_f(q)$，保证总力恒等 $F_{\text{slow}}^{\text{eff}}(q)+F_{\text{fast}}^{\text{eff}}(q) \equiv F_{\text{slow}}(q)+F_{\text{fast}}(q)$（精确零和无偏），既剥离外层共振刚度又保留非线性残差校正。

---

## 4. 独立科学审计与 OOD 盲考结果

### 4.1 5 组未见随机种子 + 公平 `stride=25` 消融

为剥离 `stride=1` 密采样带来的方差缩减，统一锁定与基线相同的 `stride = max(1, (n_steps - burn_in) // 25)`，在 5 组未见种子 `(101, 202, 303, 404, 505)` 上复测：

| 方法 | `combined` (5-seed) | `S1` (pass) | `S2` (pass) | **`S3_blind`** (pass) |
|---|---:|---:|---:|---:|
| `RESPA_base` | `0.3328` | `0.2678` (0.50) | `0.2486` (0.50) | `0.2460` (0.50) |
| `Mollified_LA` | `0.5996` | `0.4430` (1.00) | `0.4001` (1.00) | `0.5392` (1.00) |
| `Isl3_IMID` (`stride=1`) | `0.8671` | `0.8152` (1.00) | `0.8010` (1.00) | `0.7697` (1.00) |
| `Isl3_IMID` (**公平 `stride=25`**) | **`0.8572`** | `0.7967` (1.00) | `0.7948` (1.00) | `0.7727` (1.00) |
| **`Isl1_CV`（公平 `stride=25`）** | **`0.8593`** | `0.7914` (1.00) | `0.8130` (1.00) | **`0.7874`** (1.00) |

- **结论**：`stride=1` 仅贡献 `~0.01`；算法本身在公平采样下较 `RESPA` 提升 **+158%**、较标准 `Mollified_LA` 提升 **+43%**，且 `Isl1_CV` 在 5 种子均值与 `S3_blind` 上微幅反超 `Isl3_IMID`。

### 4.2 5 组冻结独立 OOD 盲考（全部公平 `stride=25`，测试 $0.90\pi/\omega_f$ 与 $1.05\pi/\omega_f$）

| OOD 场景 | `RESPA_base` | `Mollified_LA` | `Isl3_IMID` | `Isl1_CV` |
|---|---|---|---|---|
| **OOD1 极端刚性** ($\omega_f=35, \kappa_c=85$) | `t_err=0.37–0.53`, `fast_err=0.36` | `t_err=0.07–0.08`, `fast_err=0.02–0.03` | **`W1=0.008–0.010, t_err=0.04–0.05, fast_err=0.003`** | **`W1=0.006–0.032, t_err=0.06, fast_err=0.001`** |
| **OOD3 强旋度 $\varepsilon=0.6, \gamma=0.5$** | `CRASH` / `Tf=2.51` | `t_err=0.13–0.17`, `fast_err=0.10` | **`t_err=0.05, fast_err=0.000–0.007`** | **`t_err=0.04–0.05, fast_err=0.003–0.013`** |
| **OOD3 强旋度 $\varepsilon=0.6, \gamma=2.5$** | `Tf=7.77` / `1.92` | `t_err=0.07–0.08`, `fast_err=0.06` | **`W1=0.014, t_err=0.05–0.06, fast_err=0.000–0.009`** | `W1=0.030–0.039, t_err=0.05–0.06, fast_err=0.000–0.007` |
| **OOD4 小样本** (`N_walkers=16`) | `CRASH` / `Tf=2.24` | `W1=0.12–0.17` | `W1=0.12–0.13` | **`W1=0.058–0.077, t_err=0.09–0.23`** |
| **OOD2 强非线性状态依赖耦合** ($-\kappa_c q_f(1+0.6\tanh q_s)-80q_f^3-\lambda\sin q_s$) | `CRASH` / `Tf=2.71` | **稳 (`t_err=0.15, fast_err=0.14`)** | ❌ **CRASH** | ⚠️ **存活，但 `0.90π/ω_f` 过热 `Tf=2.60`**（`1.05π/ω_f` 达 `t_err=0.012`） |

---

## 5. 诚实局限性与第二轮攻关计划

### 当前暴露的边界（审计结论）
1. **非线性状态依赖刚度失效（核心短板）**：因第一轮基准 `f_slow[:,1] = -kappa_c*q_f - lam*q_s` 是全局线性的，两族算法都学到了**全局线性代理**；在 `OOD2_nonlinear` 中左右双阱快刚度相差近 3 倍（$0.54\kappa_c$ vs $1.46\kappa_c$），全局单一 $J$ 无法同时消除两阱刚度，导致 `Isl3_IMID` 崩溃、`Isl1_CV` 在共振中心过热。
2. **跨 walker 池化依赖**：两族优胜均对 1024 个 walker 做池化最小二乘；虽在 `N_walkers=16` 下仍有效，但在单轨迹分子动力学（`N_walkers=1`）与高维原子体系（$3N$ 自由度）中需要改为**单轨迹局部/对角（$O(N)$）估计**，避免 $O(d^2)$ 矩阵求逆。
3. **采样密度未锁定**：`evaluator.py` 允许 `stride=1` 获取约 `0.01` 的微小采样红利，下一轮应在评估框架内统一采样窗口或固定下采样。

### 下一阶段路线图
1. **Round 2 基准升级 + 进化**：在 `md_system.py` 中纳入**非线性状态依赖慢对快耦合**场景（并保留一个非线性 OOD 盲测场景），锁定公平采样步频，从 `Isl1_CV` + `Mollified_LA` 出发进化「**局部/状态依赖零和力重分裂 + 缓和非线性余项**」混合格式，要求同时碾压线性与非线性 OOD。
2. **高维 $O(N)$ 向量化推广**：将算法改写为逐自由度/逐键对角局部割线刚度估计 + 零和重分裂，支持单轨迹 `N_walkers=1` 与 3D 耦合多模态测试。
3. **OpenMM 真实分子验货**：转写为 OpenMM `CustomIntegrator`，在丙氨酸二肽 / TIP3P 水盒测试 4–6 fs 外步长下的温度守恒与拉氏图自由能误差。
