import tkinter as tk
from tkinter import messagebox, colorchooser, scrolledtext
import requests
import json
import os
import sys
import re
import threading
import subprocess
import ctypes
from ctypes import wintypes
from dataclasses import dataclass
from typing import List, Optional

# ------------------ 配置文件 ------------------
CONFIG_FILE = 'stock_widget_config.json'
DEFAULT_CONFIG = {
    'stocks': ['sh600036', 'sz000001', 'usAAPL', 'hk00700'],
    'font_color': '#FFFFFF',
    'up_color': '#FF0000',
    'down_color': '#00FF00',
    'flat_color': '#888888',
    'bg_color': '#000000',
    'transparent': True,
    'font_size': 14,
    'scroll_speed': 2,
    'refresh_interval': 10,
    'window_size': (900, 30),
    'window_pos': (100, 100),
    'item_gap': 30,
    'dock_taskbar': False,
    'scroll_direction': 'horizontal',
    'window_offset': 2
}

def load_config():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                config = json.load(f)
                for k, v in DEFAULT_CONFIG.items():
                    config.setdefault(k, v)
                return config
        except:
            pass
    return DEFAULT_CONFIG.copy()

def save_config(config):
    with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
        json.dump(config, f, ensure_ascii=False, indent=2)

# ------------------ 腾讯数据接口 ------------------
def safe_float(s):
    try: return float(s)
    except: return 0.0

@dataclass
class StockInfo:
    name: str
    price: float
    change_pct: float

def fetch_single_stock(t_code) -> StockInfo:
    url = f'http://qt.gtimg.cn/q={t_code}'
    try:
        resp = requests.get(url, timeout=5)
        resp.encoding = 'gbk'
        text = resp.text
        match = re.search(r'="([^"]*)"', text)
        if not match:
            return None
        data = match.group(1).split('~')
        if len(data) < 5:
            return None
        name = data[1] if data[1] else '未知'
        current = safe_float(data[3])
        pre_close = safe_float(data[4])
        if pre_close != 0.0 and current != 0.0:
            change_pct = (current - pre_close) / pre_close * 100
        else:
            change_pct = 0.0
        return StockInfo(name, current, change_pct)
    except:
        return None

def get_all_stocks(stock_list) -> List[StockInfo]:
    infos = []
    for code in stock_list:
        info = fetch_single_stock(code.strip())
        if info:
            infos.append(info)
        else:
            infos.append(StockInfo(f"{code}错误", 0.0, 0.0))
    return infos

# ------------------ Windows 任务栏工具 ------------------
class RECT(ctypes.Structure):
    _fields_ = [('left', ctypes.c_long), ('top', ctypes.c_long),
                ('right', ctypes.c_long), ('bottom', ctypes.c_long)]

def get_taskbar_rect() -> Optional[RECT]:
    hwnd = ctypes.windll.user32.FindWindowW('Shell_TrayWnd', None)
    if hwnd:
        rect = RECT()
        ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect))
        return rect
    return None

def get_taskbar_edge():
    rect = get_taskbar_rect()
    if not rect:
        return 'bottom'
    screen_width = ctypes.windll.user32.GetSystemMetrics(0)
    screen_height = ctypes.windll.user32.GetSystemMetrics(1)
    if rect.top == 0 and rect.left == 0 and rect.right == screen_width:
        return 'top'
    elif rect.left == 0 and rect.top == 0 and rect.bottom == screen_height:
        return 'left'
    elif rect.right == screen_width and rect.top == 0 and rect.bottom == screen_height:
        return 'right'
    else:
        return 'bottom'

def get_screen_size():
    return (ctypes.windll.user32.GetSystemMetrics(0),
            ctypes.windll.user32.GetSystemMetrics(1))

# ------------------ 开机自启辅助 ------------------
def get_startup_folder():
    return os.path.join(os.getenv('APPDATA'),
                        'Microsoft', 'Windows', 'Start Menu', 'Programs', 'Startup')

def get_shortcut_path():
    return os.path.join(get_startup_folder(), 'StockWidget.lnk')

def check_autostart():
    return os.path.exists(get_shortcut_path())

def create_autostart_shortcut():
    # 获取当前可执行文件路径
    if getattr(sys, 'frozen', False):
        target = sys.executable
    else:
        target = sys.argv[0]
    # 确保使用绝对路径
    target = os.path.abspath(target)
    working_dir = os.path.dirname(target)
    shortcut_path = get_shortcut_path()

    # 使用 PowerShell 创建快捷方式（避免额外依赖）
    ps_script = f"""
    $WshShell = New-Object -comObject WScript.Shell
    $Shortcut = $WshShell.CreateShortcut('{shortcut_path}')
    $Shortcut.TargetPath = '{target}'
    $Shortcut.WorkingDirectory = '{working_dir}'
    $Shortcut.Save()
    """
    subprocess.run(['powershell', '-Command', ps_script], capture_output=True)

def remove_autostart_shortcut():
    shortcut_path = get_shortcut_path()
    if os.path.exists(shortcut_path):
        os.remove(shortcut_path)

# ------------------ 主窗口 ------------------
class StockWidget:
    def __init__(self):
        self.config = load_config()
        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.attributes('-topmost', True)
        self.apply_transparent()

        self.win_width = self.config['window_size'][0]
        self.win_height = self.config['window_size'][1]
        self.root.geometry(f'{self.win_width}x{self.win_height}+{self.config["window_pos"][0]}+{self.config["window_pos"][1]}')
        self.root.configure(bg=self.config['bg_color'])

        self.canvas = tk.Canvas(
            self.root, bg=self.config['bg_color'], highlightthickness=0,
            width=self.win_width, height=self.win_height
        )
        self.canvas.pack(fill=tk.BOTH, expand=True)

        # 滚动核心变量
        self.items = []
        self.original_width = 0.0
        self.original_height = 0.0
        self.cycle_width = 0.0
        self.cycle_height = 0.0
        self.offset = 0.0
        self.need_scroll = False
        self.direction = self.config.get('scroll_direction', 'horizontal')
        self.font = ('微软雅黑', self.config['font_size'])
        self.gap = self.config['item_gap']
        self.y_center = self.win_height // 2
        self.x_center = self.win_width // 2

        # 任务栏吸附
        self.dock_taskbar = self.config.get('dock_taskbar', False)
        self.window_offset = self.config.get('window_offset', 2)

        # 开机自启状态
        self.autostart_state = check_autostart()

        # 事件绑定
        self.canvas.bind('<Button-1>', self.start_move)
        self.canvas.bind('<B1-Motion>', self.do_move)
        self.canvas.bind('<Button-3>', self.show_menu)

        # 构建菜单（移除了切换横向/纵向滚动）
        self.menu = tk.Menu(self.root, tearoff=0)
        self.menu.add_command(label="设置股票", command=self.set_stocks)
        self.menu.add_command(label="字体颜色", command=self.set_font_color)
        self.menu.add_command(label="背景设置", command=self.set_background)
        self.menu.add_separator()
        # 开机自启开关（显示当前状态）
        self.autostart_menu_index = self.menu.index('end')  # 占位，后续更新
        self.menu.add_command(label=f"开机自启: {'开' if self.autostart_state else '关'}",
                              command=self.toggle_autostart)
        self.menu.add_command(label="吸附任务栏开/关", command=self.toggle_dock_taskbar)
        self.menu.add_separator()
        self.menu.add_command(label="退出", command=self.quit_app)

        # 更新菜单中自启项的索引（因为前面添加了多个项）
        # 简便方法：重新获取最后第二个项的索引
        self.autostart_menu_index = self.menu.index('end') - 2  # 吸附、分隔符、退出，自启在吸附前

        # 启动任务
        self.update_job = None
        self.scroll_job = None
        self.apply_dock()
        self.schedule_update()
        self.animate()

        self.root.protocol("WM_DELETE_WINDOW", self.quit_app)
        self.root.mainloop()

    def apply_transparent(self):
        if self.config['transparent']:
            self.root.attributes('-transparentcolor', '#010101')
            self.root.configure(bg='#010101')
            self.config['bg_color'] = '#010101'
        else:
            self.root.attributes('-transparentcolor', '')
            self.root.configure(bg=self.config['bg_color'])

    # ---------- 开机自启开关 ----------
    def toggle_autostart(self):
        if self.autostart_state:
            remove_autostart_shortcut()
        else:
            create_autostart_shortcut()
        self.autostart_state = not self.autostart_state
        self.menu.entryconfigure(self.autostart_menu_index,
                                 label=f"开机自启: {'开' if self.autostart_state else '关'}")

    # ---------- 任务栏吸附逻辑 ----------
    def apply_dock(self):
        if not self.dock_taskbar:
            return
        taskbar_rect = get_taskbar_rect()
        if not taskbar_rect:
            return
        screen_w, screen_h = get_screen_size()
        edge = get_taskbar_edge()
        offset = self.window_offset

        if edge == 'top':
            new_y = taskbar_rect.bottom + offset
            new_x = (screen_w - self.win_width) // 2
            self.root.geometry(f'{self.win_width}x{self.win_height}+{new_x}+{new_y}')
            self.direction = 'horizontal'
        elif edge == 'bottom':
            new_y = taskbar_rect.top - self.win_height - offset
            new_x = (screen_w - self.win_width) // 2
            self.root.geometry(f'{self.win_width}x{self.win_height}+{new_x}+{new_y}')
            self.direction = 'horizontal'
        elif edge == 'left':
            new_x = taskbar_rect.right + offset
            new_y = (screen_h - self.win_height) // 2
            new_width, new_height = self.win_height, self.win_width
            self.root.geometry(f'{new_width}x{new_height}+{new_x}+{new_y}')
            self.direction = 'vertical'
            self._swap_wh()
        elif edge == 'right':
            new_x = taskbar_rect.left - self.win_height - offset
            new_y = (screen_h - self.win_height) // 2
            new_width, new_height = self.win_height, self.win_width
            self.root.geometry(f'{new_width}x{new_height}+{new_x}+{new_y}')
            self.direction = 'vertical'
            self._swap_wh()

        self.config['scroll_direction'] = self.direction
        save_config(self.config)

    def _swap_wh(self):
        self.win_width, self.win_height = self.win_height, self.win_width
        self.config['window_size'] = (self.win_width, self.win_height)
        self.canvas.configure(width=self.win_width, height=self.win_height)
        self.y_center = self.win_height // 2
        self.x_center = self.win_width // 2

    def toggle_dock_taskbar(self):
        self.dock_taskbar = not self.dock_taskbar
        self.config['dock_taskbar'] = self.dock_taskbar
        save_config(self.config)
        if self.dock_taskbar:
            self.apply_dock()
            self.refresh_display()
        else:
            self.win_width, self.win_height = 900, 30
            self.config['window_size'] = (self.win_width, self.win_height)
            self.canvas.configure(width=self.win_width, height=self.win_height)
            self.y_center = self.win_height // 2
            self.x_center = self.win_width // 2
            self.direction = 'horizontal'
            self.config['scroll_direction'] = 'horizontal'
            self.root.geometry(f'{self.win_width}x{self.win_height}+100+100')
            save_config(self.config)
            self.refresh_display()

    # ---------- 拖动（非吸附时可用） ----------
    def start_move(self, event):
        if self.dock_taskbar:
            return
        self.last_x, self.last_y = event.x, event.y

    def do_move(self, event):
        if self.dock_taskbar:
            return
        dx = event.x - self.last_x; dy = event.y - self.last_y
        x = self.root.winfo_x() + dx; y = self.root.winfo_y() + dy
        self.root.geometry(f'+{x}+{y}')
        self.config['window_pos'] = (x, y)

    def show_menu(self, event):
        self.menu.post(event.x_root, event.y_root)

    # ---------- 设置对话框 ----------
    def set_stocks(self):
        top = tk.Toplevel(self.root)
        top.title("设置股票代码")
        top.geometry("450x360")
        top.resizable(False, False)
        tk.Label(top, text="每行一个腾讯行情代码（A股/美股/港股）：\n"
                           "A股: sh600036, sz000001\n"
                           "美股: usAAPL, usTSLA (us小写，股票代码全大写)\n"
                           "港股: hk00700, hk09988",
                 justify=tk.LEFT).pack(pady=5)
        text_widget = scrolledtext.ScrolledText(top, width=55, height=12)
        text_widget.pack(padx=10, pady=5)
        current = '\n'.join(self.config['stocks'])
        text_widget.insert('1.0', current)

        def save():
            content = text_widget.get('1.0', tk.END).strip()
            codes = [line.strip() for line in content.split('\n') if line.strip()]
            if not codes:
                messagebox.showwarning("提示", "请至少输入一个股票代码", parent=top)
                return
            self.config['stocks'] = codes
            save_config(self.config)
            top.destroy()
            self.refresh_display()

        tk.Button(top, text="保存", command=save).pack(pady=5)

    def set_font_color(self):
        color = colorchooser.askcolor(color=self.config['font_color'], title="选择名称/价格颜色")
        if color and color[1]:
            self.config['font_color'] = color[1]
            save_config(self.config)
            self.refresh_display()

    def set_background(self):
        top = tk.Toplevel(self.root)
        top.title("背景设置")
        top.geometry("280x180")
        top.resizable(False, False)
        trans_var = tk.BooleanVar(value=self.config['transparent'])
        bg_color = tk.StringVar(value=self.config['bg_color'] if not self.config['transparent'] else '#000000')

        def toggle_trans():
            btn_color.config(state=tk.DISABLED if trans_var.get() else tk.NORMAL)

        tk.Checkbutton(top, text="背景透明", variable=trans_var, command=toggle_trans).pack(pady=10)
        frame = tk.Frame(top)
        frame.pack(pady=5)
        tk.Label(frame, text="背景颜色：").pack(side=tk.LEFT)
        btn_color = tk.Button(frame, text="选择颜色", command=lambda: pick_color(),
                              state=tk.DISABLED if trans_var.get() else tk.NORMAL)
        btn_color.pack(side=tk.LEFT, padx=5)
        color_preview = tk.Label(frame, text="   ", bg=bg_color.get(), relief=tk.SUNKEN, width=4)
        color_preview.pack(side=tk.LEFT)

        def pick_color():
            color = colorchooser.askcolor(color=bg_color.get(), title="选择背景颜色")
            if color and color[1]:
                bg_color.set(color[1])
                color_preview.configure(bg=color[1])

        def apply():
            self.config['transparent'] = trans_var.get()
            if not trans_var.get():
                self.config['bg_color'] = bg_color.get()
            save_config(self.config)
            self.apply_transparent()
            self.canvas.configure(bg=self.root['bg'])
            top.destroy()

        tk.Button(top, text="应用", command=apply).pack(pady=15)

    # ---------- 构建滚动内容 ----------
    def refresh_display(self):
        def task():
            stocks = get_all_stocks(self.config['stocks'])
            self.root.after(0, lambda: self.update_items(stocks))
        threading.Thread(target=task, daemon=True).start()

    def update_items(self, stocks: List[StockInfo]):
        self.canvas.delete("all")
        self.items.clear()

        if not stocks:
            self.canvas.create_text(self.x_center, self.y_center, text="请添加股票代码",
                                    fill=self.config['font_color'], font=self.font, anchor='center')
            self.need_scroll = False
            return

        if self.direction == 'horizontal':
            single_width = 0.0
            for stock in stocks:
                tid = self.canvas.create_text(0, 0, text=f"{stock.name} {stock.price:.2f}", font=self.font, anchor='w')
                bbox = self.canvas.bbox(tid)
                w1 = bbox[2] - bbox[0] if bbox else 0
                self.canvas.delete(tid)

                change_str = (f"+{stock.change_pct:.2f}%" if stock.change_pct > 0 else
                              f"{stock.change_pct:.2f}%" if stock.change_pct < 0 else "0.00%")
                tid = self.canvas.create_text(0, 0, text=change_str, font=self.font, anchor='w')
                bbox = self.canvas.bbox(tid)
                w2 = bbox[2] - bbox[0] if bbox else 0
                self.canvas.delete(tid)
                single_width += w1 + w2 + self.gap
            single_width -= self.gap
            self.original_width = single_width
            if single_width <= 0:
                self.need_scroll = False
                return
            repeat_times = int(self.win_width / (single_width + self.gap)) + 2
            self.cycle_width = single_width + self.gap

            x_cursor = 0.0
            for _ in range(repeat_times):
                for stock in stocks:
                    name_price = f"{stock.name} {stock.price:.2f}"
                    tid1 = self.canvas.create_text(x_cursor, self.y_center, text=name_price,
                                                   fill=self.config['font_color'], font=self.font, anchor='w')
                    bbox1 = self.canvas.bbox(tid1)
                    w1 = bbox1[2] - bbox1[0] if bbox1 else 0
                    self.items.append((tid1, x_cursor, self.config['font_color']))
                    x_cursor += w1

                    if stock.change_pct > 0:
                        change_str = f"+{stock.change_pct:.2f}%"
                        change_color = self.config['up_color']
                    elif stock.change_pct < 0:
                        change_str = f"{stock.change_pct:.2f}%"
                        change_color = self.config['down_color']
                    else:
                        change_str = "0.00%"
                        change_color = self.config['flat_color']
                    tid2 = self.canvas.create_text(x_cursor, self.y_center, text=change_str,
                                                   fill=change_color, font=self.font, anchor='w')
                    bbox2 = self.canvas.bbox(tid2)
                    w2 = bbox2[2] - bbox2[0] if bbox2 else 0
                    self.items.append((tid2, x_cursor, change_color))
                    x_cursor += w2 + self.gap

            total_width = x_cursor - self.gap
            if total_width <= self.win_width:
                self.need_scroll = False
                offset_x = (self.win_width - total_width) / 2
                for (tid, rel_x, _) in self.items:
                    self.canvas.coords(tid, rel_x + offset_x, self.y_center)
                return
            self.need_scroll = True

        else:  # vertical
            line_height = self.font[1] + 4
            single_height = 0.0
            for stock in stocks:
                name_price = f"{stock.name} {stock.price:.2f}"
                if stock.change_pct > 0:
                    change_str = f"+{stock.change_pct:.2f}%"
                elif stock.change_pct < 0:
                    change_str = f"{stock.change_pct:.2f}%"
                else:
                    change_str = "0.00%"
                h1 = line_height
                h2 = line_height
                single_height += h1 + h2 + self.gap
            single_height -= self.gap
            self.original_height = single_height
            if single_height <= 0:
                self.need_scroll = False
                return
            repeat_times = int(self.win_height / (single_height + self.gap)) + 2
            self.cycle_height = single_height + self.gap

            y_cursor = 0.0
            for _ in range(repeat_times):
                for stock in stocks:
                    name_price = f"{stock.name} {stock.price:.2f}"
                    tid1 = self.canvas.create_text(self.x_center, y_cursor, text=name_price,
                                                   fill=self.config['font_color'], font=self.font, anchor='n')
                    self.items.append((tid1, y_cursor, self.config['font_color']))
                    y_cursor += line_height

                    if stock.change_pct > 0:
                        change_str = f"+{stock.change_pct:.2f}%"
                        change_color = self.config['up_color']
                    elif stock.change_pct < 0:
                        change_str = f"{stock.change_pct:.2f}%"
                        change_color = self.config['down_color']
                    else:
                        change_str = "0.00%"
                        change_color = self.config['flat_color']
                    tid2 = self.canvas.create_text(self.x_center, y_cursor, text=change_str,
                                                   fill=change_color, font=self.font, anchor='n')
                    self.items.append((tid2, y_cursor, change_color))
                    y_cursor += line_height + self.gap

            total_height = y_cursor - self.gap
            if total_height <= self.win_height:
                self.need_scroll = False
                offset_y = (self.win_height - total_height) / 2
                for (tid, rel_y, _) in self.items:
                    self.canvas.coords(tid, self.x_center, rel_y + offset_y)
                return
            self.need_scroll = True

        if not hasattr(self, 'offset') or not self.need_scroll:
            self.offset = 0.0
        self._apply_offset()

    def _apply_offset(self):
        if self.direction == 'horizontal':
            for (tid, rel_x, _) in self.items:
                self.canvas.coords(tid, rel_x + self.offset, self.y_center)
        else:
            for (tid, rel_y, _) in self.items:
                self.canvas.coords(tid, self.x_center, rel_y + self.offset)

    # ---------- 动画 ----------
    def animate(self):
        if self.need_scroll:
            self.offset -= self.config['scroll_speed']
            if self.direction == 'horizontal':
                while self.offset <= -self.cycle_width:
                    self.offset += self.cycle_width
            else:
                while self.offset <= -self.cycle_height:
                    self.offset += self.cycle_height
            self._apply_offset()
        self.scroll_job = self.root.after(33, self.animate)

    def schedule_update(self):
        self.refresh_display()
        interval = self.config['refresh_interval'] * 1000
        self.update_job = self.root.after(interval, self.schedule_update)

    def quit_app(self):
        self.config['window_pos'] = (self.root.winfo_x(), self.root.winfo_y())
        save_config(self.config)
        self.root.destroy()

if __name__ == '__main__':
    StockWidget()