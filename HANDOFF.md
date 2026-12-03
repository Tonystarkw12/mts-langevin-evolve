# MTS-Langevin 进化任务 — 交接说明

**接手人直接读这一份即可开始干活。** 工作目录：`/home/tony/md_mts_evolve`
（git 仓库，已同步到私有 GitHub `Tonystarkw12/mts-langevin-evolve`）。

---

## 1. 任务一句话

用 OpenEvolve 进化一个**多时间步长（MTS）朗之万积分器**，让它在经典
r-RESPA/BAOAB 共振爆炸的外层步长下仍物理正确，且在**非保守（旋度）力**
下保持正确的平稳分布。评分完全是物理的：候选程序必须复现慢坐标的
**收敛参考平稳分布**。

这是 2026 年应用数学 / MLIP 交叉口的切入点，目标是产出一个可发表的新
积分格式（写预印本 / 发 GitHub / OpenMM 真实分子验货）。

---

## 2. 当前状态（截至 2026-12-02）

| 项 | 状态 |
|---|---|
| 物理模型 + 评测/标定/沙箱修复 | ✅ 已完成（有界曲率双阱 + 真慢对快共振耦合 $\kappa_c$，切断 S3 盲测泄露，修复 `1.25×wall_dt` 截断与 `w1_self` 漏洞） |
| 参考数据 + 标定栅格 | ✅ 已按修复后物理重建（`.refdata/<token>/`，已 gitignore） |
| 基线（第 0 代）自检 | ✅ `combined_score = 0.3065`（S1=0.2204 pass=0.50, S2=0.2293 pass=0.50, S3盲=0.2259 pass=0.50）；6 行黑盒 Long-Average Mollified Impulse 金丝雀达 `0.5755`（pass=1.00/1.00/1.00，S3盲=0.4787） |
| 防作弊闸门 | ✅ 10 个负向测试 + `__future__` 正向测试 + S3 零泄露断言全过（`python test_gates.py`） |
| 模型接线 + 200 代 Round 1 进化 | ✅ **已完成并归档**（`stepcode/step-5` 80% + `copilot/gpt-4.1` 20%，56 分钟完成 200 代；最高 `combined=0.9286`, `S3_blind=0.8729`；5 种子公平 `stride=25` 下 `Isl1_CV=0.8593` / `Isl3_IMID=0.8572` 均大幅超越 Mollified `0.5996` 与 RESPA `0.3328`）。详见 [`RESULTS_RUN1.md`](./RESULTS_RUN1.md) 与 [`results/run1_20261202_ckpt200/`](./results/run1_20261202_ckpt200/) |
| Round 2 攻关（非线性刚度 + 单轨迹 + OpenMM） | ✅ **已完成并归档**（2026-12-03：非线性场景 + 公平 stride + O(N) 闸门，5 种子 0.8092，见 `results/run2_20261202_ckpt200/` → `run2_20261203_ckpt200/`） |
| OpenMM 真实 MD 验货 | ✅ **已完成，负结果定案**（GB 墙在 ~10fs 双控温结构均 crash；Secant 机制不迁移；TIP3P 约束构型无硬墙但渐冷。见 [`RESULTS_OPENMM.md`](./RESULTS_OPENMM.md)） |
| **项目状态** | 🗄️ **已归档**（2026-12-03 tony 定案：定位为数学方法探索 + 负结果案例，仅存 GitHub，不投论文、不再开 Round 3） |

**本次会话最大成果**：选定了可用的模型并验证了预算。推理模型
（spark-x2.6、deepseek-v4.1-flash）**全部不可用**，`deepseek-v4-flash` +
`max_tokens=8000` 是当前已验证可用的配置。详见第 4 节。

---

## 3. 环境与工具

**OpenEvolve venv**（唯一要用的解释器，numpy 已装，scipy 已补装）：

```bash
PY=/home/tony/.local/share/uv/tools/openevolve/bin/python
```

**magpie 网关**（本机 `http://127.0.0.1:3425/v1`），key 在环境变量
`NEWAPI_API_KEY`。OpenEvolve 只对 `api_key` 做 `${VAR}` 插值，所以 config
里写 `api_key: "${NEWAPI_API_KEY}"`，运行时 `export NEWAPI_API_KEY=<key>`。

**模型列表**：`curl -s http://127.0.0.1:3425/v1/models -H "Authorization: Bearer $NEWAPI_API_KEY"`
（约 600 个模型，带 `reasoning` 标志 / context_window / max_output_tokens）。

**GPU**：4×RTX 4090 当前被占用。**本任务不需要 GPU**——evaluator 是纯
NumPy，模型走 magpie 云端，本地 CPU 即可。

**OpenEvolve CLI**：`openevolve-run`（已在 PATH，底层是上面那个 venv）。

---

## 4. ⚠️ 模型选择：这是本次最大的坑，务必先读

### 结论

**必须用非推理模型。当前定的是 `deepseek-v4-flash`。**

### 为什么推理模型全废

推理模型的输出预算 = **推理 token + 内容 token**。OpenEvolve 的真实 prompt
下，推理 token **没有上界**，会把整个 `max_tokens` 吃光，`content` 为空 →
OpenEvolve 报 `LLM returned None response`，**一个候选都产不出来**。

实测（全部跑真实 OpenEvolve prompt 验证）：

| 模型 | reasoning_tokens | 结果 |
|---|---|---|
| `spark-x2.6`（裸名） | 吃满 8000 / 16000 | `content` 空，`finish=length` ❌ |
| `spark-x2.6` @32000 | 推理时间爆表 | 900s 超时 ❌ |
| `spark-x2.6` 低温度 0.4/0.6 | 仍吃满 24000 | `content` 空 ❌ |
| `spark-x2.6` + `reasoning_effort=none` | 短 prompt 有效，**完整 prompt 失效** | `content` 空 ❌ |
| `spark/spark-x2.6`（列表标 reasoning:False） | 实际仍推理，1999→4001 涨 | `content` 空 ❌ |
| `deepseek-v4.1-flash` | 16000 吃满 | `content` 空 ❌ |
| `stepfun-ai/step-5-preview` | — | 502 Bad Gateway ❌ |
| `qwen3.8-flash` / `glm-5.3-flash` | — | 超时 ❌ |
| **`deepseek-v4-flash`** | **0** | **✅ 干净 SEARCH/REPLACE diff，精确匹配代码** |

**一个好消息**：推理模型的 `reasoning_content` 和 `content` 是**独立字段**，
推理散文不会污染 diff 提取——所以只要推理能结束、给内容留出空间，diff 是干净的。
坏消息是推理无上界，在进化任务复杂度下必然爆。

### 深挖一步：`max_tokens` 还要给足

`deepseek-v4-flash` 是**非推理模型**（reasoning=0），`max_tokens` 是纯输出
预算，不和推理争。但它有个次级坑：

- `max_tokens=4000` → `completion_tokens=4000` **正好顶满**，diff 在写
  REPLACE 块中途被截断，`>>>>>>> REPLACE` 结尾没写出来 → OpenEvolve 报
  `No valid diffs found`（4 个迭代全废）。
- 根因：真实 OpenEvolve prompt 比手工测试的更长，模型输出的改动也更长。

**当前定 `max_tokens: 8000`**（比 4000 的截断值留了余量）。**接手后第一件事
就是确认 8000 不再截断**——看冒烟日志里 `completion_tokens` 是否远小于
8000（说明没被截断），且出现 `Iteration N: Program ... completed`。

如果 8000 还截断，就往上加（非推理模型加预算不会像推理模型那样被吃光，
只是 token 多花钱）；如果冒出新的 `No valid diffs`，看是截断还是格式问题。

### config.yaml 里 llm 块的当前值

```yaml
llm:
  api_base: "http://127.0.0.1:3425/v1"
  api_key: "${NEWAPI_API_KEY}"
  models:
    - name: "deepseek-v4-flash"
      weight: 1.0
  temperature: 0.8
  max_tokens: 8000
  timeout: 300
  retries: 3
```

`api_base` **必须写在 `llm:` 块内**——ensemble 模型从它继承，`--api-base`
命令行标志传不进 `llm.models` 列表里的模型。

---

## 5. 跑法

```bash
cd /home/tony/md_mts_evolve
export NEWAPI_API_KEY=<你的 magpie key>

# 先冒烟（2~6 代），确认产候选、看分数走势
openevolve-run initial_program.py evaluator.py -c config.yaml \
  -o "$PWD/output_smoke" -i 6 -l INFO

# 确认无误后正式开跑
openevolve-run initial_program.py evaluator.py -c config.yaml \
  -o "$PWD/output" -i 200 -l INFO
```

**监控**：`tail -f output/logs/openevolve_*.log`，看 `Iteration {n}: ... Metrics: ...`
和 `Saved checkpoint at iteration {n}`。

**中断恢复**：

```bash
openevolve-run initial_program.py evaluator.py -c config.yaml \
  -o "$PWD/output" --checkpoint "$PWD/output/checkpoints/checkpoint_<N>" \
  -i <剩余迭代数> -l INFO
```

**优胜者**：`output/best/best_program.py`，指标在
`output/best/best_program_info.json`。

**注意**：后台跑时用 `run_in_background` 或正确的 nohup 脱离，别让父 shell
退出连带杀死子进程（本次会话踩过：`nohup &` 没真正脱离，4 个 worker 采样到
模型后 670ms 就被 SIGTERM）。

---

## 6. 评测指标含义

| 指标 | 含义 |
|---|---|
| `combined_score` | OpenEvolve 唯一最大化的目标 |
| `accuracy_score` | 计分场景加权平均 |
| `stability_score` | 通过全部闸门的评测点比例 |
| `generalization_score` | 盲测保留集均值 |
| `score_S3_blind` | 仅诊断，**从不进 combined_score** |

### 场景

| id | ω_f | λ | ε | 角色 |
|---|---|---|---|---|
| S1_primary | 12 | 3.0 | 0.25 | 训练，计分 |
| S2_soft | 8 | 2.0 | 0.15 | 物理参数不同，计分 → 防过拟合 |
| S3_stiff | 20 | 4.0 | 0.20 | **盲测保留集**，仅诊断 |

### 基线表现（进化靶子）

`combined_score=0.3065`，S1=0.2204 (pass=0.50)，S2=0.2293 (pass=0.50)，S3盲=0.2259 (pass=0.50)。
三场景共振墙均精确跟随 $\pi/\omega_f$，且 `lam=kappa_c=0` 解耦基线 100% 稳定。
6 行黑盒 Long-Average Mollified Impulse 金丝雀已验证可推到 `0.5755`（12/12 全过），
向 `0.85–0.95` 仍有 ~3 倍进化空间。

---

## 7. 防作弊闸门（已全部实测有效）

`python test_gates.py` 跑 8 个蓄意作弊程序，断言全部被抓、得分 ~0：

1. **力调用账本** — `slow_force` ≤ `n_steps+1`（FSAL 多 1 次）；
   `fast_force` ≤ `2·n_steps·n_sub+5`。超限 → 0 分 + `cheat_detected`。
2. **参考盲化** — ground truth 在 gitignore 的随机令牌目录，从 git clone
   拿不到，须自己跑 `make_reference.py` 重建。
3. **越过势垒** — 所有 walker 从浅左阱出发，冻结/缩步长到不了深右阱。
4. **温度守卫** — 快慢两自由度都要维持 `T ≈ kBT`。
5. **静态源码筛查** — AST 筛查：禁文件 IO、动态 import、引用基准自身模块；
   基准目录从 `sys.path` 摘掉，`import md_system` 直接失败。
6. **场景多样性 + 盲测保留集** — 真正防线：S3 不计入总分，只对 S1 调参的
   方案在 S2/S3 必退化。

> **注**：Landlock 进程级沙箱在本机**不可用**（agent harness 已在外层
> Landlock domain，`restrict_self` 返 EPERM）。所以用「AST 筛查 + sys.path
> 封堵 + 盲测场景」的组合，详见 `sandbox.py`。

**反直觉点**：把 `v_init=0` **不算**作弊——OU 控温立刻重新随机化，这种程序
合法得分反而**高于**基线。真正的冻结作弊是删掉热噪声（`c2=0`）。

---

## 8. 文件清单

| 文件 | 职责 |
|---|---|
| `md_system.py` | 物理、场景、参考计算、dt 标定 |
| `scoring.py` | 共享评分内核（标定与评测同一套，防漂移） |
| `initial_program.py` | 第 0 代基线（RESPA-BAOAB）+ EVOLVE-BLOCK 标记 |
| `evaluator.py` | OpenEvolve 裁判：评分 + 闸门 + 诊断 |
| `make_reference.py` | 生成收敛参考数据（不透明随机令牌目录） |
| `calibrate.py` | 实测共振墙，冻结栅格 + 噪声底 |
| `diag_wall.py` | 失效模式刻画（共振 vs Verlet 墙） |
| `diag_noise.py` | W1 噪声底研究 |
| `sandbox.py` | 候选完整性控制（import 封堵 + 静态筛查） |
| `test_gates.py` | 防作弊负向测试 |
| `config.yaml` | OpenEvolve 配置（已接 magpie + deepseek-v4-flash） |
| `README.md` / `README.zh-CN.md` | 双语上手说明 |
| `DESIGN.md` / `DESIGN.zh-CN.md` | 双语深度物理设计笔记 |

---

## 9. 标准启动前检查清单

1. 确认 magpie 在跑：`magpie status --json` → `running: true`，url 3425。
2. 确认模型可用：探 `deepseek-v4-flash` 的 `/v1/chat/completions`（非推理，
   reasoning_tokens 应为 0）。
3. 确认 `.refdata/` 存在且 `grid.json` 就位（没有就跑 `make_reference.py`
   再 `calibrate.py`，约 10 分钟）。
4. 冒烟测试：`-i 6`，**重点看**：
   - 有没有 `Iteration N: Program ... completed`（说明产出了候选）
   - `completion_tokens` 是否远小于 `max_tokens`（说明 diff 没被截断）
   - 有没有 `No valid diffs` / `LLM returned None response`（有就回到第 4 节调模型/预算）
5. 冒烟分数若 > 0.5721 或出现候选改进，再开 200 代正式跑。

---

## 10. 接手里待办

1. **冒烟已验证通过**（2026-12-02，6 代）：`deepseek-v4-flash` +
   `max_tokens=8000` 不截断（`completion_tokens` 1385–2633，远小于 8000），
   能产出有效候选，防作弊闸门正常。**可直接开正式跑。**
2. **后台开 200 代正式进化**（`output` 目录，带 checkpoint）：

   ```bash
   cd /home/tony/md_mts_evolve
   export NEWAPI_API_KEY=<key>
   openevolve-run initial_program.py evaluator.py -c config.yaml \
     -o "$PWD/output" -i 200 -l INFO
   ```

   单代约 6 分钟（LLM 调用慢），200 代 ≈ 20 小时。用 `run_in_background`
   或真正的 nohup 脱离。
3. 每 20 代看一次 `combined_score` 走势和 `diagnostic_report` artifact，
   判断 AI 的脑洞（是否发明了新的分裂结构 / 记忆核 / 自适应阻尼）。
   冒烟里有候选到 0.5690（接近基线），说明改动能保持物理正确，但还没
   超过基线——需要更多代累积。
4. **偶发现象**：冒烟出现 3 次 `LLM generation failed:`（空错误），
   是 magpie/模型侧偶发，`retries: 3` 会重试，正式跑若频繁出现可查
   magpie 侧状态。
5. 跑完后解剖前 3 名候选代码，看 AI 发明了什么数学结构。
6. 后续路线（**当前未做，留给接手人或下一轮**）：
   - OOD 盲考：改 ω_f 到 8/20/35、换 3D 耦合势、换更强的旋度场，看是否
     全面吊打 RESPA-BAOAB 和标准 Mollified Impulse。
   - OpenMM 验货：把进化出的更新公式翻译成 OpenMM `CustomIntegrator`，在
     丙氨酸二肽 / TIP3P 水盒子把步长从 2fs 推到 4–6fs，比拉氏图自由能误差。
     这一步站住就是实打实的新计算数学算法。

---

## 11. 关键经验（避免重蹈覆辙）

- **换模型前先测 `reasoning_tokens`**：有 `reasoning_content` 字段的模型
  在 OpenEvolve 进化任务下大概率不可用，推理吃满预算致 `content` 空。
- **非推理模型的 `max_tokens` 也要留足**：截断 diff 会报 `No valid diffs`，
  和推理模型的 `None response` 是两种不同的失败，别搞混。
- **`api_base` 必须在 `llm:` 块内**，命令行 `--api-base` 传不进 ensemble。
- **后台跑要用正确机制脱离**，`nohup &` 在本环境会连带被杀。
- **参考数据是答案，别 commit**，`.refdata/` 已 gitignore。
