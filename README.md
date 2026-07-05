# 📈 Desktop Stock Ticker

一个 Windows 桌面股票滚动条小部件，实时显示 A 股、美股、港股行情。  
透明背景、涨跌红绿分色、可吸附任务栏、支持开机自启。
<img width="1306" height="422" alt="image" src="https://github.com/user-attachments/assets/9374cec8-c1f7-4f5c-8da9-a939947dd18b" />

## ✨ 功能特点

- 🟢 **实时行情**：使用腾讯财经接口，覆盖沪深、美股、港股
- 🎨 **外观自定义**：透明背景 / 纯色背景、字体颜色、涨跌颜色自由搭配
- 🔄 **无缝循环滚动**：股票信息首尾相接，如传送带般平滑移动
- 📌 **任务栏贴靠**：自动检测任务栏位置，吸附在边缘上方
- 🚀 **开机自启**：一键设置随 Windows 启动
- 🖱️ **右键菜单**：方便调整股票代码、颜色、背景等

## 🚀 快速开始

### 环境要求
- Windows 7/10/11
- Python 3.7+ （仅运行源码时需要）

### 下载与运行

#### 方式一：直接运行（无需 Python）
下载仓库中 [Releases](https://github.com/你的用户名/仓库名/releases) 页面提供的 `StockWidget.exe`，双击即可运行。

#### 方式二：从源码运行
```bash
git clone https://github.com/你的用户名/仓库名.git
cd 仓库名
pip install -r requirements.txt
python stock_widget.py
