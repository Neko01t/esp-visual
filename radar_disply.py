import sys
import serial
import signal
import numpy as np
from scipy.signal import butter, lfilter
import pyqtgraph as pg
from PyQt6.QtWidgets import QApplication

signal.signal(signal.SIGINT, signal.SIG_DFL)

FS = 30


def get_bandpass(lowcut, highcut, fs, order=3):
    nyq = 0.5 * fs
    b, a = butter(order, [lowcut / nyq, highcut / nyq], btype="band")
    return b, a


b_bp, a_bp = get_bandpass(0.1, 0.5, FS)


def get_lowpass(cutoff, fs, order=3):
    nyq = 0.5 * fs
    b, a = butter(order, cutoff / nyq, btype="low")
    return b, a


b_lp, a_lp = get_lowpass(0.5, FS)

HISTORY_SIZE = 300
raw_history = np.zeros(HISTORY_SIZE)

try:
    ser = serial.Serial("/dev/ttyUSB0", 115200, timeout=0.01)
except Exception as e:
    print(f"USB ERROR: {e}")
    sys.exit()

app = QApplication(sys.argv)
win = pg.GraphicsLayoutWidget(show=True, title="Aero-Spike: Dual Analysis")
win.resize(1000, 800)

plot_pos = win.addPlot(title="Chest Position (Low-Pass Filter)")
plot_pos.setLabel("left", "Absolute Displacement")
plot_pos.showGrid(x=True, y=True, alpha=0.3)
curve_pos = plot_pos.plot(pen=pg.mkPen("#ffff00", width=3))  # Yellow line

win.nextRow()

plot_rhythm = win.addPlot(title="Biological Rhythm (Bandpass Filter)")
plot_rhythm.setYRange(-3, 3)
plot_rhythm.setLabel("left", "Breathing Velocity")
plot_rhythm.setLabel("bottom", "Time (Last 300 Frames)")
plot_rhythm.showGrid(x=True, y=True, alpha=0.3)
curve_rhythm = plot_rhythm.plot(pen=pg.mkPen("#00ff00", width=3))

binary_buffer = bytearray()


def update():
    global raw_history, binary_buffer
    try:
        if ser.in_waiting > 0:
            binary_buffer += ser.read(ser.in_waiting)
            packet_found = False

            while len(binary_buffer) >= 3:
                if binary_buffer[0] == 0xAA and binary_buffer[1] == 0xBB:
                    payload_length = binary_buffer[2]

                    if len(binary_buffer) >= 3 + payload_length:
                        payload = binary_buffer[3 : 3 + payload_length]
                        binary_buffer = binary_buffer[3 + payload_length :]

                        mean_amp = np.mean(list(payload))

                        raw_history = np.roll(raw_history, -1)
                        raw_history[-1] = mean_amp
                        packet_found = True
                    else:
                        break
                else:
                    binary_buffer.pop(0)

            if packet_found:
                filtered_rhythm = lfilter(b_bp, a_bp, raw_history)

                filtered_pos = lfilter(b_lp, a_lp, raw_history)
                centered_pos = filtered_pos - np.mean(filtered_pos)
                curve_rhythm.setData(filtered_rhythm)
                curve_pos.setData(centered_pos)

    except Exception as e:
        pass


timer = pg.QtCore.QTimer()
timer.timeout.connect(update)
timer.start(10)

print("Dual-Radar Mode Active.")
print("Top Graph: Shows you holding your breath (Position).")
print("Bottom Graph: Shows your biological rhythm (Velocity).")

if __name__ == "__main__":
    sys.exit(app.exec())
