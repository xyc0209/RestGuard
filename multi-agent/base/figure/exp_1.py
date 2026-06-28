import json
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
import pandas as pd

# 读取 JSONL 文件并提取数据
def read_jsonl(file_path):
    data = []
    with open(file_path, 'r', encoding='utf-8') as file:
        for line in file:
            data.append(json.loads(line.strip()))
    return data


# 需求1：提取并计算指标的最小值、平均值、最大值
def calculate_statistics(data):
    metrics = ["Completeness", "Conciseness", "Correctness", "Security", "Readability",
               "avg_halstead_change", "mccabe_change", "Linting", "codeBLEU"]

    results = {}
    for metric in metrics:
        values = [sample['Metric_Changes'].get(metric) for sample in data if
                  sample['Metric_Changes'].get(metric) is not None]
        if values:
            min_val = np.min(values)
            avg_val = np.mean(values)
            max_val = np.max(values)
            results[metric] = {'min': min_val, 'avg': avg_val, 'max': max_val}

    return results


# 需求2：提取 before 和 refactored 的平均值，并绘制折线图
def plot_before_vs_refactored(data):
    before_metrics = ["Completeness_before", "Conciseness_before", "Correctness_before",
                      "Security_before", "Readability_before"]
    refactored_metrics = ["Completeness_refactored", "Conciseness_refactored", "Correctness_refactored",
                          "Security_refactored", "Readability_refactored"]

    before_values = [np.mean(
        [sample['Metric_Changes'].get(metric) for sample in data if sample['Metric_Changes'].get(metric) is not None])
                     for metric in before_metrics]
    refactored_values = [np.mean(
        [sample['Metric_Changes'].get(metric) for sample in data if sample['Metric_Changes'].get(metric) is not None])
                         for metric in refactored_metrics]

    # 绘制折线图
    plt.figure(figsize=(10, 6))
    plt.plot(before_metrics, before_values, label='Before', marker='o')
    plt.plot(refactored_metrics, refactored_values, label='Refactored', marker='o')
    plt.xlabel('Metrics')
    plt.ylabel('Average Value')
    plt.title('Comparison of Before and Refactored Values')
    plt.legend()
    plt.xticks(rotation=45)
    plt.tight_layout()
    plt.show()


def plot_lines(data, save_path):
    # 定义before和refactored的指标
    before_metrics = ["Completeness_before", "Conciseness_before", "Correctness_before", "Security_before",
                      "Readability_before"]
    refactored_metrics = ["Completeness_refactored", "Conciseness_refactored", "Correctness_refactored",
                          "Security_refactored", "Readability_refactored"]

    # 提取before和refactored的数据并计算平均值
    before_values = [
        np.mean([sample['Metric_Changes'].get(metric) for sample in data if
                 sample['Metric_Changes'].get(metric) is not None])
        for metric in before_metrics]

    refactored_values = [
        np.mean([sample['Metric_Changes'].get(metric) for sample in data if
                 sample['Metric_Changes'].get(metric) is not None])
        for metric in refactored_metrics]

    # 创建图形
    categories = ['Completeness', 'Conciseness', 'Correctness', 'Security', 'Readability']

    # 设置更温和的颜色
    before_color = '#6fa3ef'  # 温和的蓝色
    refactored_color = '#f28d9a'  # 温和的红色

    plt.figure(figsize=(8, 6))
    print(before_values)
    print("-AFTER----")
    print(refactored_values)

    # 绘制before和refactored的折线图，设置加粗线条
    plt.plot(categories, before_values, label='Before', marker='o', linestyle='-', color=before_color, linewidth=3)
    plt.plot(categories, refactored_values, label='Refactored', marker='o', linestyle='-', color=refactored_color,
             linewidth=3)

    # 添加标签和标题
    plt.xlabel('Metrics', fontsize=12, fontweight='bold')  # 加粗横轴标签
    plt.ylabel('Average Score', fontsize=12, fontweight='bold')  # 加粗纵轴标签
    # plt.title('Comparison of Before and Refactored Values for Each Metric', fontsize=14, fontweight='bold')  # 加粗标题

    # 显示网格线，帮助数据的对比
    plt.grid(True, linestyle='--', alpha=0.7)

    # 显示图例
    plt.legend()

    # 调整图形布局
    plt.xticks(rotation=45, fontsize=10, fontweight='bold')  # 旋转横轴标签并加粗字体
    plt.tight_layout()  # 调整布局使标签不重叠


    if save_path:
        plt.savefig(save_path, format='png', dpi=400)  # 设置 dpi 为 400
        print(f"图表已保存到 {save_path}")
    # 展示图形
    plt.show()
# def plot_lines(data, save_path):
#     # 定义before和refactored的指标
#     before_metrics = ["Completeness_before", "Conciseness_before", "Correctness_before", "Security_before",
#                       "Readability_before"]
#     refactored_metrics = ["Completeness_refactored", "Conciseness_refactored", "Correctness_refactored",
#                           "Security_refactored", "Readability_refactored"]
#
#     # 提取before和refactored的数据并计算平均值
#     before_values = [
#         np.mean([sample['Metric_Changes'].get(metric) for sample in data if
#                  sample['Metric_Changes'].get(metric) is not None])
#         for metric in before_metrics]
#
#     refactored_values = [
#         np.mean([sample['Metric_Changes'].get(metric) for sample in data if
#                  sample['Metric_Changes'].get(metric) is not None])
#         for metric in refactored_metrics]
#
#     # 创建图形
#     categories = ['Completeness', 'Conciseness', 'Correctness', 'Security', 'Readability']
#
#     # 设置更温和的颜色
#     before_color = '#6fa3ef'  # 温和的蓝色
#     refactored_color = '#f28d9a'  # 温和的红色
#     before_shadow = '#6fa3ef'  # 蓝色阴影
#     refactored_shadow = '#f28d9a'  # 红色阴影
#
#     plt.figure(figsize=(10, 6))
#
#     # 绘制before和refactored的折线图，设置加粗线条
#     plt.plot(categories, before_values, label='Before', marker='o', linestyle='-', color=before_color, linewidth=3)
#     plt.plot(categories, refactored_values, label='Refactored', marker='o', linestyle='-', color=refactored_color,
#              linewidth=3)
#
#     # 添加阴影填充效果
#     plt.fill_between(categories, before_values, color=before_shadow, alpha=0.3)  # 添加before的阴影
#     plt.fill_between(categories, refactored_values, color=refactored_shadow, alpha=0.3)  # 添加refactored的阴影
#
#     # 添加标签和标题
#     plt.xlabel('Metrics', fontsize=12, fontweight='bold')  # 加粗横轴标签
#     plt.ylabel('Average Score', fontsize=12, fontweight='bold')  # 加粗纵轴标签
#     plt.title('Comparison of Before and Refactored Values for Each Metric', fontsize=14, fontweight='bold')  # 加粗标题
#
#     # 显示网格线，帮助数据的对比
#     plt.grid(True, linestyle='--', alpha=0.7)
#
#     # 显示图例
#     plt.legend()
#
#     # 调整图形布局
#     plt.xticks(rotation=45, fontsize=10, fontweight='bold')  # 旋转横轴标签并加粗字体
#     plt.tight_layout()  # 调整布局使标签不重叠
#
#     # 如果保存路径存在，则保存图片
#     if save_path:
#         plt.savefig(save_path, format='png', dpi=400)  # 设置 dpi 为 400
#         print(f"图表已保存到 {save_path}")
#     # 展示图形
#     plt.show()

def plot_lines_with_range(data, save_path):
    # 定义before和refactored的指标
    before_metrics = ["Completeness_before", "Conciseness_before", "Correctness_before", "Security_before",
                      "Readability_before"]
    refactored_metrics = ["Completeness_refactored", "Conciseness_refactored", "Correctness_refactored",
                          "Security_refactored", "Readability_refactored"]

    # 提取before和refactored的数据并计算平均值、最大值和最小值
    before_values = [
        np.mean([sample['Metric_Changes'].get(metric) for sample in data if
                 sample['Metric_Changes'].get(metric) is not None])
        for metric in before_metrics]

    refactored_values = [
        np.mean([sample['Metric_Changes'].get(metric) for sample in data if
                 sample['Metric_Changes'].get(metric) is not None])
        for metric in refactored_metrics]

    # 计算最大值和最小值
    before_max = [
        np.max([sample['Metric_Changes'].get(metric) for sample in data if
                sample['Metric_Changes'].get(metric) is not None])
        for metric in before_metrics]

    before_min = [
        np.min([sample['Metric_Changes'].get(metric) for sample in data if
                sample['Metric_Changes'].get(metric) is not None])
        for metric in before_metrics]

    refactored_max = [
        np.max([sample['Metric_Changes'].get(metric) for sample in data if
                sample['Metric_Changes'].get(metric) is not None])
        for metric in refactored_metrics]

    refactored_min = [
        np.min([sample['Metric_Changes'].get(metric) for sample in data if
                sample['Metric_Changes'].get(metric) is not None])
        for metric in refactored_metrics]

    # 创建图形
    categories = ['Completeness', 'Conciseness', 'Correctness', 'Security', 'Readability']

    # 设置颜色
    before_color = '#6fa3ef'  # 温和的蓝色
    refactored_color = '#f28d9a'  # 温和的红色
    before_shadow = '#6fa3ef'  # 蓝色阴影
    refactored_shadow = '#f28d9a'  # 红色阴影

    plt.figure(figsize=(10, 6))

    # 绘制before和refactored的折线图，设置加粗线条
    plt.plot(categories, before_values, label='Before', marker='o', linestyle='-', color=before_color, linewidth=3)
    plt.plot(categories, refactored_values, label='Refactored', marker='o', linestyle='-', color=refactored_color,
             linewidth=3)

    # 添加最大值和最小值之间的阴影填充效果（上下有阴影）
    plt.fill_between(categories, before_min, before_max, color=before_shadow, alpha=0.3)
    plt.fill_between(categories, refactored_min, refactored_max, color=refactored_shadow, alpha=0.3)

    # 添加标签和标题
    plt.xlabel('Metrics', fontsize=12, fontweight='bold')  # 加粗横轴标签
    plt.ylabel('Average Score', fontsize=12, fontweight='bold')  # 加粗纵轴标签
    plt.title('Comparison of Before and Refactored Values for Each Metric with Range', fontsize=14, fontweight='bold')  # 加粗标题

    # 显示网格线，帮助数据的对比
    plt.grid(True, linestyle='--', alpha=0.7)

    # 显示图例
    plt.legend()

    # 调整图形布局
    plt.xticks(rotation=45, fontsize=10, fontweight='bold')  # 旋转横轴标签并加粗字体
    plt.tight_layout()  # 调整布局使标签不重叠

    # 如果保存路径存在，则保存图片
    if save_path:
        plt.savefig(save_path, format='png', dpi=400)  # 设置 dpi 为 400
        print(f"图表已保存到 {save_path}")
    # 展示图形
    plt.show()

# 需求3：提取数据并绘制箱线图
def plot_boxplot(data, save_path):
    # 定义 before 和 refactored 的指标
    before_metrics = ["Completeness_before", "Conciseness_before", "Correctness_before",
                      "Security_before", "Readability_before"]
    refactored_metrics = ["Completeness_refactored", "Conciseness_refactored", "Correctness_refactored",
                          "Security_refactored", "Readability_refactored"]

    # 设置横坐标标签
    labels = ['Completeness', 'Conciseness', 'Correctness', 'Security', 'Readability']

    # 提取 before 和 refactored 的数据，并格式化为适合 Seaborn 的数据格式
    records = []
    for i, metric in enumerate(before_metrics):
        before_values = [
            {"Metric": labels[i], "Value": sample['Metric_Changes'].get(metric), "Type": 'Before'}
            for sample in data if sample['Metric_Changes'].get(metric) is not None
        ]
        refactored_values = [
            {"Metric": labels[i], "Value": sample['Metric_Changes'].get(refactored_metrics[i]), "Type": 'Refactored'}
            for sample in data if sample['Metric_Changes'].get(refactored_metrics[i]) is not None
        ]
        records.extend(before_values + refactored_values)

    # 转换为 DataFrame
    df = pd.DataFrame(records)

    # 创建图形
    plt.figure(figsize=(6, 6))

    # 设置箱线图的样式和颜色，选择柔和的颜色
    sns.boxplot(x='Metric', y='Value', hue='Type', data=df, palette='pastel', width=0.6,
                flierprops=dict(marker='o', color='r', markersize=1))  # 设置异常值（flier）的大小

    # 美化箱线图
    # plt.title('Comparison of Before and Refactored Values for Each Metric', fontsize=16, fontweight='bold')
    plt.xlabel('Metric', fontsize=14, fontweight='bold')
    plt.ylabel('Score', fontsize=14, fontweight='bold')

    # 设置图例的位置
    plt.legend(title='Type', title_fontsize='13', loc='lower right', fontsize='11')

    # 设置网格线
    plt.grid(True, linestyle='--', alpha=0.7)

    # 旋转横坐标标签，避免重叠
    plt.xticks(rotation=45, fontsize=12, fontweight='bold')

    # 调整布局，使图表更加紧凑
    plt.tight_layout()

    if save_path:
        plt.savefig(save_path, format='png', dpi=800)  # 设置 dpi 为 400
        print(f"图表已保存到 {save_path}")

    # 展示图形
    plt.show()
# 主程序
def main():
    # 文件路径
    file_path = 'processed_metrics_tp_reduced_crud.jsonl'  # 这里替换为实际的文件路径

    # 读取数据
    data = read_jsonl(file_path)

    # 需求1：计算最小值、平均值和最大值
    stats = calculate_statistics(data)
    print("统计结果：", stats)

    # # 需求2：绘制折线图
    plot_lines(data, save_path="exp-1_line_chart_crud.png")
    #
    # 需求3：绘制箱线图
    plot_boxplot(data, save_path="exp-1_boxplot_comparison_crud.png")


if __name__ == "__main__":
    main()