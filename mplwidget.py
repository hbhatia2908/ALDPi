from PyQt5.QtWidgets import QWidget, QVBoxLayout
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas, NavigationToolbar2QT as NavigationToolbar

from matplotlib.figure import Figure
import matplotlib.dates as mdates
from datetime import datetime

class MplWidget(QWidget):
    def __init__(self, parent=None, width=5, height=4, dpi=100):
        super().__init__()
        self.figure = Figure(figsize=(width,height),dpi=dpi)
        self.canvas = FigureCanvas(self.figure)
        self.axes = self.figure.add_subplot(111)
        layout = QVBoxLayout()
        layout.addWidget(self.canvas)
        self.setLayout(layout)
        self.line, = self.axes.plot([],[], 'r')
        self.axes.xaxis.set_major_formatter(mdates.DateFormatter('%H:%M:%S'))
        self.axes.xaxis.set_minor_locator(mdates.MinuteLocator(interval=60))
    def update_plot(self,x,y):
        self.line.set_xdata(x)
        self.line.set_ydata(y)
        self.axes.autoscale_view()
        self.axes.relim()
        self.canvas.draw()