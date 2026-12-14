import numpy as np
import matplotlib.pyplot as plt
from scipy import stats

# 参数设置
num_accounts = 10000      # 账户数量
alpha = 1.5               # 幂律指数（典型值1.5~2.5，值越小尾部越胖、不平等越严重）
min_shares = 1            # 最小持股量（至少1股）

# 生成幂律分布的持股数量（Pareto分布）
shares = min_shares * np.random.pareto(alpha, size=num_accounts)

# 四舍五入为整数股（实际持股为整数）
shares = np.round(shares).astype(int)
shares[shares < 1] = 1    # 确保至少1股

# 计算统计指标
total_shares = shares.sum()
sorted_shares = np.sort(shares)[::-1]  # 降序排序

top1 = sorted_shares[:int(0.01 * num_accounts)].sum() / total_shares * 100
top10 = sorted_shares[:int(0.1 * num_accounts)].sum() / total_shares * 100
top50 = sorted_shares[:int(0.5 * num_accounts)].sum() / total_shares * 100

print(f"总股份数量: {total_shares:,}")
print(f"前1%账户（{int(0.01*num_accounts)}个）持股比例: {top1:.2f}%")
print(f"前10%账户（{int(0.1*num_accounts)}个）持股比例: {top10:.2f}%")
print(f"前50%账户（{int(0.5*num_accounts)}个）持股比例: {top50:.2f}%")
print(f"最大持股: {shares.max()} 股")
print(f"最小持股: {shares.min()} 股")
print(f"平均持股: {shares.mean():.2f} 股")
print(f"持股中位数: {np.median(shares):.0f} 股")
print("\n前10大账户持股数量:")
print(sorted_shares[:10])

# 可视化（双对数坐标下应接近直线，证明幂律）
plt.figure(figsize=(10, 6))
plt.hist(shares, bins=200, density=True, log=True, alpha=0.7, color='skyblue')
plt.title("持股数量分布直方图（对数坐标）")
plt.xlabel("持股数量 (股)")
plt.ylabel("密度 (对数刻度)")
plt.grid(True, which="both", ls="--")
plt.show()

# 排位-持股量图（经典幂律表现：长尾直线下降）
plt.figure(figsize=(10, 6))
plt.loglog(range(1, num_accounts+1), sorted_shares, marker='o', markersize=2, linestyle='none')
plt.title("shares rank（双对数坐标，Zipf/Power Law）")
plt.xlabel("account rank (从小到大持股)")
plt.ylabel("shares")
plt.grid(True, which="both", ls="--")
plt.show()