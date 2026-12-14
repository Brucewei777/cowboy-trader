# legacy —— 旧版归档

- `v1/`：升级前的 V1 版本核心代码（撮合/账户/市场/UI/工具）与当时的运行数据。
  升级时 `src/` 里的同名文件已被 V2 重写，这里保留 V1 原文用于对照与回退。
  它对应分析报告 [../docs/PROJECT_ANALYSIS.md](../docs/PROJECT_ANALYSIS.md) 描述的状态。

## 关于 src/ 里的原型文件

`src/` 下仍然保留着 V1 时期的原型/实验文件：

| 文件 | 说明 |
|---|---|
| `CoreBusiness.py` / `CoreBusiness_core.py` | 早期 Tkinter + polygon/yfinance 原型（依赖未安装，不参与运行） |
| `PanKou_five.py` | akshare 实时五档盘口实验 |
| `test.py` / `test_intraday_alin.py` / `test_k_line.py` | 早期数据/绘图实验 |
| `data.csv` / `running_data.pkl` | V1 运行残留数据（新版本不再读写这些文件） |

这些文件不是运行入口，`MainUI.py` 只依赖 `config / DealMaker / TradingAccount / TradingMarket / Market / Tools`。
归档到本目录需要删除/移动文件，当前机器的文件权限不允许，因此暂时原位保留，不影响运行。
