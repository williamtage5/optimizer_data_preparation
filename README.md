# AlphaAligner 🚀

[English](#english) | [中文说明](#中文说明)

---

<h2 id="english">English</h2>

**AlphaAligner** is a robust, production-ready Python data pipeline designed for quantitative trading systems. It strictly aligns raw Alpha prediction scores with daily market auxiliary data (Industry classifications, Market Value, Benchmark weights) to generate clean, normalized, and optimizer-ready datasets.

### ✨ Core Features

* **Dynamic Module Injection & Execution:** Utilizes advanced `importlib` mechanics to dynamically inject configurations and execute independent Python projects. If required auxiliary data (e.g., MV, Industry) is missing, it triggers the respective sub-project to generate the data while maintaining strict global namespace isolation.
* **Strict Data Cleansing & Normalization:** Automatically standardizes Chinese A-share stock codes (handles SH, SZ, and BJ prefixes), removes duplicate predictions (`keep='last'`), and filters out invalid or empty entries using memory-efficient chunked processing.
* **Precise Daily Cross-Sectional Alignment:**
    * **Industry & Market Value:** Applies `Inner Merge` to strictly filter the trading universe, ensuring stocks without MV or Industry data are excluded.
    * **Benchmark Weights:** Applies `Left Merge` to retain non-constituent stocks, filling missing weights with `0.0`. It automatically recalculates and normalizes total weights to `1.0` after invalid constituents are removed, preventing weight drifting.
* **Comprehensive Pipeline Logging:** Generates a detailed `alignment_log.csv` that tracks the exact number of dropped rows at every stage (Invalid Code, Missing MV, Missing Industry, etc.) per day, ensuring 100% data traceability.

### 🛠️ Data Flow



1. **Read & Clean:** Load raw Alpha scores -> Drop duplicates -> Normalize stock codes.
2. **Pre-processing Check:** Verify the existence of auxiliary data (MV, Industry, Bench) in cache. If missing -> dynamically execute external sub-projects for generation.
3. **Daily Cross-Sectional Merge:** For each trading date:
   * `Inner Join` with Industry classification data. 
   * `Inner Join` with Market Value (MCE) data.
   * `Left Join` with Benchmark weights & Normalize. 
4. **Export:** Drop `NaN` entries, filter relevant fields, and export a purified, optimizer-ready `.csv` dataset for each trading day.

### 🚀 Usage

Ensure your database connection and paths are configured in `config.py`, then execute the main pipeline:

```bash
python prepare_data.py --start_date 20200703 --end_date 20200731
```

---

<h2 id="中文说明">中文说明</h2>

**AlphaAligner** 是一款专为量化投资组合优化器设计的高效数据流水线（Data Pipeline）。其核心功能是将原始的 Alpha 预测信号与每日市场辅助数据（行业分类、市值、基准权重）进行严格的截面对齐，最终输出纯净且符合优化器标准的数据集。

### ✨ 核心特性

* **动态子项目调度与环境隔离:** 采用 `importlib` 底层动态挂载机制。当辅助数据缺失时，系统能够动态重载外部子项目配置，并在隔离的命名空间中触发数据生成作业；运行完毕后自动清理环境，实现模块间的严格解耦。
* **标准化的数据清洗:** 自动规范 A 股股票代码（兼容上交所、深交所、北交所命名规则），过滤无效格式代码。采用 `keep='last'` 策略处理重复项，并基于分块读取（Chunksize）保障大批量数据处理的内存安全。
* **高精度的日频截面对齐:**
* **行业与市值 (Industry & MV):** 采用 `Inner Merge`（内连接），严格过滤选股池，剔除停牌或缺失核心财务指标的标的。
* **基准权重 (Benchmark):** 采用 `Left Merge`（左连接），保留非成分股并自动补 0；在剔除失效成分股后，自动对剩余成分股权重进行**归一化处理（总和为 1.0）**，以解决优化过程中的权重漂移问题。


* **全链路数据核对日志:** 每次执行不仅输出清洗后的结果，还会同步生成包含处理明细的 `alignment_log.csv`。详细记录每日在去重、代码过滤、市值缺失、行业缺失等各个环节的数据流失量，保障数据清洗过程的完全可追溯。

### 🛠️ 数据处理流程

1. **加载与清洗:** 截取目标时间段 -> 剔除重复项 -> 股票代码格式标准化。
2. **前置数据校验:** 检查缓存目录中的市值、行业、基准数据。若存在缺失 -> 触发 `_run_project` 调度外部模块动态计算。
3. **日频截面拼接:** 遍历所有交易日：
* 执行 `Inner Join` 合并行业归属。
* 执行 `Inner Join` 合并股票市值。
* 执行 `Left Join` 合并基准权重，并执行漂移权重归一化。


4. **结果输出:** 剔除缺失值记录，精简输出字段，按交易日生成标准的 `.csv` 截面数据文件。

### 🚀 如何运行

请先在 `config.py` 中完成数据库及路径配置，随后执行主程序入口：

```bash
python prepare_data.py --start_date 20200703 --end_date 20200731

```