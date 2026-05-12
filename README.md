# 运营自动化助手（Python + PyWebView）

本项目是给运营团队使用的本地自动化桌面软件：
- 不依赖浏览器（PyWebView 打包本地窗口）
- 数据存本地 JSON 文件
- 支持数据整理、可视化看板、导出 CSV/Excel、发布计划提醒
- 当前运营平台：**小红书、抖音、视频号**

## 核心模块

1. 📊 **数据看板**
   - 汇总播放、点赞、涨粉、互动率
   - 自动计算最佳内容（按互动率）
   - 按平台筛选
   - 一键导出 CSV/Excel

2. ⏰ **定时发布**
   - 管理待发布内容与发布时间
   - 本地提醒（默认提前 5 分钟）
   - 含实际限制说明：多数平台仍需人工确认或官方 API 权限

3. 📋 **数据导入**
   - 粘贴平台后台导出的 CSV/TSV 文本
   - 自动解析成结构化表格并计算互动率

## 快速开始

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python run.py
```

## 数据与导出目录

- `data/records.json`：导入的数据
- `data/plans.json`：发布计划
- `exports/`：导出的 CSV / Excel 文件

## 打包建议

可使用 `pyinstaller` 打包：

```bash
pip install pyinstaller
pyinstaller --noconfirm --windowed --name ops_assistant run.py
```

> 打包后请将 `app/static/index.html` 一并纳入发布目录（或改成内嵌资源方式）。
