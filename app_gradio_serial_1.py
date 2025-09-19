import gradio as gr
import serial
import serial.tools.list_ports
import threading
import queue
import time
import os
from datetime import datetime

import numpy as np
import pandas as pd
import random

import matplotlib
import matplotlib.pyplot as plt
matplotlib.rcParams['font.sans-serif'] = ['SimHei']   # 显示中文
matplotlib.rcParams['axes.unicode_minus'] = False     # 正常显示负号

# ============ 全局状态 ============
ser = None
recv_thread = None
recv_flag = False
data_queue = queue.Queue()
plot_queue = queue.Queue()

log_buffer = []          # 保存显示缓冲（用于UI）
recv_bytes_total = 0     # 累计接收字节数

# 自动保存相关
SAVE_DIR = "serial_logs"
os.makedirs(SAVE_DIR, exist_ok=True)
current_file = None
last_data_time = None
current_filepath = ""    # 当前文件完整路径

# ============ 串口操作 ============
def list_ports():
    ports = serial.tools.list_ports.comports()
    return [f"{p.device} - {p.description}" for p in ports]

def open_serial(port, baudrate):
    global ser, recv_thread, recv_flag, log_buffer, recv_bytes_total
    global current_file, last_data_time, current_filepath
    try:
        port_name = port.split(" ")[0]   # 只取前半部分，例如 "COM3"
        ser = serial.Serial(port_name, baudrate, timeout=0.5)
        recv_flag = True
        log_buffer = []
        recv_bytes_total = 0
        current_file = None
        last_data_time = None
        current_filepath = ""
        recv_thread = threading.Thread(target=recv_loop, daemon=True)
        recv_thread.start()
        return f"✅ 串口已打开: {port_name} @ {baudrate}"
    except Exception as e:
        return f"❌ 打开失败: {e}"

def close_serial():
    global ser, recv_flag, current_file, current_filepath
    recv_flag = False
    if ser and ser.is_open:
        ser.close()
    if current_file:
        current_file.close()
        current_file = None
    if current_filepath:
        return f"🔒 串口已关闭，文件已保存：{current_filepath}"
    return "🔒 串口已关闭"

def recv_loop():
    global ser, recv_flag, log_buffer, recv_bytes_total
    while recv_flag and ser and ser.is_open:
        try:
            data = ser.read(64)   # 每次读64字节
            if data:
                data_queue.put(data)      # 左边显示用
                plot_queue.put(data[:])   # 右边绘图用（副本）
                recv_bytes_total += len(data)
                write_data(data)   # 自动写文件
        except Exception:
            break
        time.sleep(0.01)

# ============ 自动文件保存逻辑 ============
def write_data(data: bytes):
    global current_file, last_data_time, current_filepath
    now = time.time()
    if current_file is None or (last_data_time and now - last_data_time > 10):
        if current_file:
            current_file.close()
        filename = datetime.now().strftime("serial_%Y%m%d_%H%M%S.txt")
        current_filepath = os.path.join(SAVE_DIR, filename)
        current_file = open(current_filepath, "wb")
    current_file.write(data)
    current_file.flush()
    last_data_time = now

# ============ UI 回调 ============
def get_data(display_mode):
    """定时刷新，把队列里的新数据取出并拼接，同时返回字节数和文件路径"""
    global log_buffer, recv_bytes_total, current_filepath
    msgs = []
    while not data_queue.empty():
        raw = data_queue.get()
        if display_mode == "字符":
            msgs.append(raw.decode("utf-8", errors="replace"))  # 能转的转，不能的用 "?"
        else:
            msgs.append(" ".join(f"{b:02X}" for b in raw) + " ")
    if msgs:
        log_buffer.extend(msgs)
        if sum(len(s) for s in log_buffer) > 1_000_000:  # 限制显示缓冲最大 ~1MB
            log_buffer = log_buffer[-500:]
    stats = f"累计接收字节数：{recv_bytes_total}"
    if current_filepath:
        stats += f"\n当前保存文件：{current_filepath}"
    return "".join(log_buffer), stats

def save_data():
    global log_buffer
    return "serial_log.txt", "\n".join(log_buffer)

def clear_data():
    global log_buffer, recv_bytes_total
    log_buffer = []
    recv_bytes_total = 0
    return "", "累计接收字节数：0"

def reset_y_axis():
    return "", ""

#=============右方画图=============

WINDOW_SIZE = 200
X_AXIS = np.arange(1, WINDOW_SIZE + 1)   # 固定横轴 1~200

plot_buffer = {
    "f1": np.zeros(WINDOW_SIZE),
    "f2": np.zeros(WINDOW_SIZE),
    "f3": np.zeros(WINDOW_SIZE),
    "f4": np.zeros(WINDOW_SIZE),
    "f5": np.zeros(WINDOW_SIZE),
}
def update_plot_data(f1, f2, f3, f4, f5):
    """滑动窗口：左移一格，追加新值"""
    for key, val in zip(["f1", "f2", "f3", "f4", "f5"], [f1, f2, f3, f4, f5]):
        arr = plot_buffer[key]
        arr[:-1] = arr[1:]   # 整体左移
        arr[-1] = val        # 追加最新值

def parse_bg_frame_sim():
    """模拟解析 BG 段，返回5个浮点数"""
    f1 = random.uniform(-1, 1)
    f2 = random.uniform(-5, 5)
    f3 = random.uniform(0, 10)
    f4 = random.uniform(50, 100)
    f5 = random.uniform(-100, 100)
    return f1, f2, f3, f4, f5

# ============ BG 数据解析缓存 ============
bg_buffer = ""   # 全局缓存字符串
def parse_bg_frames(raw: bytes):
    global bg_buffer
    results = []

    # 拼接缓存
    text = raw.decode("ascii", errors="ignore")
    bg_buffer += text

    # 按 BG 分段
    parts = bg_buffer.split("BG")

    for seg in parts[:-1]:
        seg = seg.strip()
        if not seg:
            continue
        tokens = seg.split()
        if len(tokens) >= 5:
            try:
                vals = list(map(float, tokens[:5]))
                results.append(tuple(vals))
            except Exception as e:
                # 🔥 解析失败就跳过，不影响后面的段
                print("⚠️ 解析错误，跳过：", seg, "错误信息:", e)
                continue

    # 最后一段保留到下次
    bg_buffer = "BG" + parts[-1]

    return results


    return f1, f2, f3, f4, f5
def get_plot(ymin=None, ymax=None, point_count_value=WINDOW_SIZE, selected=None):
    # 1. 更新数据
    # f1, f2, f3, f4, f5 = parse_bg_frame_sim()
    
    while not plot_queue.empty():
        raw = plot_queue.get()
        frames = parse_bg_frames(raw)   # 可能返回多组
        for f1, f2, f3, f4, f5 in frames:
            update_plot_data(f1, f2, f3, f4, f5)


    # 2. 定义标签和颜色
    curves = ["Temperature", "Humility", "E1", "E2", "E3"]
    keys   = ["f1", "f2", "f3", "f4", "f5"]
    colors = ["tab:red", "tab:blue", "tab:green", "tab:orange", "tab:purple"]

    # 3. 创建 5 行子图
    fig, axes = plt.subplots(5, 1, figsize=(12, 10), sharex=True)

    for ax, key, label, color in zip(axes, keys, curves, colors):
        ax.plot(X_AXIS, plot_buffer[key], color=color, label=label)
        ax.legend(loc="upper right")
        ax.grid(True)
        ax.set_xlim(1, WINDOW_SIZE)

    axes[0].set_title("实时采集数据")  # 总标题
    fig.tight_layout()
    plt.close(fig)
    return fig


# def get_plot(ymin=None, ymax=None, point_count_value=WINDOW_SIZE, selected=None):
#     # # 1. 先处理 plot_queue 里的新数据
#     # while not plot_queue.empty():
#     #     raw = plot_queue.get()
#     #     # 这里你需要解析 BG 段，得到 5 个浮点数
#     #     f1, f2, f3, f4, f5 = parse_bg_frame(raw)
#     #     update_plot_data(f1, f2, f3, f4, f5)
    
#     # 1. 先处理 plot_queue 里的新数据


#         # 这里你需要解析 BG 段，得到 5 个浮点数
#     f1, f2, f3, f4, f5 = parse_bg_frame()
#     update_plot_data(f1, f2, f3, f4, f5)
    
#     # 2. 用 matplotlib 画图
#     fig, ax = plt.subplots(figsize=(12,3))
#     ax.plot(X_AXIS, plot_buffer["f1"], label="Temperature")
#     ax.plot(X_AXIS, plot_buffer["f2"], label="Humility")
#     ax.plot(X_AXIS, plot_buffer["f3"], label="E1")
#     ax.plot(X_AXIS, plot_buffer["f4"], label="E2")
#     ax.plot(X_AXIS, plot_buffer["f5"], label="E3")
#     ax.legend(loc="upper right")
#     ax.set_title("实时采集数据")
#     ax.grid(True)

#     ax.set_xlim(1, WINDOW_SIZE)
#     fig.tight_layout()                        # 自动压缩空白
#     # 3. 避免内存泄漏：关闭 pyplot 对 fig 的引用
#     plt.close(fig)

#     # 4. 返回 fig 给 Gradio
#     return fig

# ============ Gradio 界面 ============
with gr.Blocks(
    title="串口接收工具（Gradio）",
    css=".monospace textarea {font-family: monospace;}"
) as demo:
    gr.Markdown("# 📡 串口接收工具（Gradio）")

    with gr.Row():
        # ---------------- 左边：串口接收 ----------------
        with gr.Column(scale=1):
            with gr.Row():
                port_dd = gr.Dropdown(list_ports(), label="串口号")


            with gr.Row():

                refresh_btn = gr.Button("刷新串口列表")
                
            with gr.Row():

                baud_dd = gr.Dropdown([9600, 19200, 38400, 57600, 115200],
                                      label="波特率", value=115200)
                mode_dd = gr.Radio(["字符", "16进制"], value="字符", label="显示模式")


            # 状态信息：预留 2 行，最多 5 行
            status = gr.Textbox(label="状态信息", interactive=False, lines=2, max_lines=5)

            with gr.Row():
                open_btn = gr.Button("打开串口")
                close_btn = gr.Button("关闭串口")
                save_btn = gr.Button("保存数据")
                clear_btn = gr.Button("清空显示")

            # output = gr.Textbox(label="接收数据（自动刷新 & 自动滚动）",
            #                     lines=20, interactive=False)
            output = gr.Textbox(
                            label="接收数据（自动刷新 & 自动滚动）",
                            lines=20,
                            interactive=False,
                            elem_classes="monospace"
                        )

            # 统计信息：预留 3 行，最多 5 行
            byte_count = gr.Textbox(label="统计信息", interactive=False, lines=3, max_lines=5)

            # 串口控制
            open_btn.click(fn=open_serial, inputs=[port_dd, baud_dd], outputs=status)
            close_btn.click(fn=lambda: close_serial(), inputs=None, outputs=status)
            
            # 🔥 刷新串口列表
            refresh_btn.click(fn=lambda: gr.update(choices=list_ports()), inputs=None, outputs=port_dd)

            # 保存按钮
            file_out = gr.File(label="下载链接")
            save_btn.click(fn=save_data, inputs=None, outputs=file_out)

            # 清空按钮
            clear_btn.click(fn=clear_data, inputs=None, outputs=[output, byte_count])

            # 定时刷新数据（100ms）
            timer_display = gr.Timer(0.1)
            timer_display.tick(fn=get_data, inputs=[mode_dd], outputs=[output, byte_count])
            # 自动滚动到底部
            output.change(None, None, None, js="""
                () => {
                    const ta = document.querySelector('textarea');
                    if (ta) {
                        ta.scrollTop = ta.scrollHeight;
                    }
                }
            """)

        # ---------------- 右边：曲线 UI ----------------
        with gr.Column(scale=2):
            
            
            gr.Markdown("### 📈 曲线显示区（占位，逻辑待实现）")           
            
            plot = gr.Plot(label=None,show_label=False)   
            
            with gr.Row():
                curve_select = gr.CheckboxGroup(
                    ["f1", "f2", "f3", "f4", "f5"],
                    value=["f1", "f2", "f3", "f4", "f5"],
                    label="选择显示的曲线",
                    scale=2
                )
                point_count = gr.Number(label="显示点数", value=200, precision=0,scale=1)
                ymin_box = gr.Textbox(label="Y轴最小值", value="", scale=1)
                ymax_box = gr.Textbox(label="Y轴最大值", value="", scale=1)
                
            auto_btn = gr.Button("自动缩放Y轴", scale=1)   
            
         

             # 定时刷新数据（100ms）
            timer_plot = gr.Timer(0.1)
            timer_plot.tick(fn=get_plot, inputs=[ymin_box, ymax_box, point_count, curve_select], outputs=plot)
           
            auto_btn.click(fn=reset_y_axis, inputs=None, outputs=[ymin_box, ymax_box])

if __name__ == "__main__":
    demo.launch(server_port=7860, inbrowser=True)

