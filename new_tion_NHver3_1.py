import sys
import os
from time import sleep
import csv
import datetime
import numpy as np
from threading import Thread
from datetime import date, datetime
import RPi.GPIO as GPIO
from p_read import get_p
from gpiozero import LED
GPIO.setmode(GPIO.BCM)
GPIO.setwarnings(False)
#PySide2 module and PyQtGraph
from PyQt5.uic import loadUi
from PyQt5 import QtGui, QtCore, QtWidgets
from PyQt5.QtCore import *
from PyQt5.QtGui import *
from PyQt5.QtWidgets import *
import matplotlib
matplotlib.use('Qt5Agg')
from mplwidget import MplWidget
#solenoid valves
global solenoid
solenoid = [12,13,20,21]


v1_relay = LED(solenoid[0])
v2_relay = LED(solenoid[1])
v3_relay = LED(solenoid[2])
v4_relay = LED(solenoid[3])
v_state = [False,False,False,False]
#Check pins before operating
global counter, counter1, counter2, counter3, counter4
global reaction_times, reaction_info
global ncyc, ncycle
global z_state
z_state = [False, False, False, False]
#Global filenames for DAQ
global filename1
folder1 = '/home/amrelpi/Desktop/ALD_Pi/DAQ/P_Log'
t_date = date.today()
t_string = str(t_date)
filename1 = folder1+t_string+'.csv'

#Temperature controller pins
heaters = [16,17,18,4]
Zone1 = LED(heaters[0])
Zone2 = LED(heaters[1])
Zone3 = LED(heaters[2])
Zone4 = LED(heaters[3])
GPIO.setup(27, GPIO.OUT) # General ground
GPIO.output(27, GPIO.LOW)
#print(heaters)
#print(solenoid)

cycle_count = 0
ncyc = 0
reaction_info = []
counter = 0
counter1 = 0
counter2 = 0
counter3 = 0
counter4 = 0
ncycle = 0
Prec_state = False
#global lists for saving Data, timestamp,
pressures = []
timestamps1 = []

#Classes for Worker threads
try:
    open(filename1, 'r')
except FileNotFoundError:
    with open(filename1, 'w') as file:
        writer = csv.writer(file)
        writer.writerow(['Timestamp', 'Pressure'])    
class Data_record(QObject):
    finished = pyqtSignal(float)
    def __init__(self):
        super(Data_record, self).__init__()
        self.timer = QtCore.QTimer()
        self.timer.timeout.connect(self.run)
        self.timer.start(100)
    
    def run(self):
        global timestamps1, pressures
        p_val = get_p()
        t_st = datetime.now()
        timestamps1.append(t_st)
        pressures.append(p_val)

        if Prec_state == True:
            with open(filename1, 'a') as file:
                writer = csv.writer(file)
                writer.writerow([t_st, p_val])                
        self.finished.emit(p_val)
class rxn_signals(QObject):
    cycleComplete = pyqtSignal(int)
    progressUpdate = pyqtSignal(int)
    valveClosed = pyqtSignal(int)
    valveOpened = pyqtSignal(int)
    finished = pyqtSignal()
class Worker_rxn(QRunnable):
    def __init__(self):
        super(Worker_rxn, self).__init__()
        self.signals = rxn_signals()
    
    def run(self):
        global reaction_info, reaction_times, solenoid, ncyc
        global ncyc, v1_relay, ncycle, counter1, counter2, counter3
        if reaction_info[1] == True:
            L1_vB = v3_relay
        else:
            L1_vB = v2_relay
        if reaction_info[2] == True:
            L2_vB = v3_relay
        else:
            L2_vB = v2_relay
        L1ratio = reaction_info[3]
        L2ratio = reaction_info[4]
        L1Aplt = reaction_times[0]
        L1Aprt = reaction_times[1]
        L1Bplt = reaction_times[2]
        L1Bprt = reaction_times[3]
        L2Aplt = reaction_times[4]
        L2Aprt = reaction_times[5]
        L2Bplt = reaction_times[6]
        L2Bprt = reaction_times[7]
        counter1 = 0
        while (counter1<ncycle):
            counter2 = 0
            counter3 = 0
            while (counter2<L1ratio):
                v1_relay.on()
                self.signals.valveOpened.emit(1)
                v_state[0] = True
                sleep(L1Aplt)
                v1_relay.off()
                self.signals.valveClosed.emit(1)
                v_state[0] = False
                sleep(L1Aprt)
                if reaction_info[1] == True:
                    v3_relay.on()
                    v_state[2] = True
                    self.signals.valveOpened.emit(3)
                    sleep(L1Bplt)
                    v3_relay.off()
                    v_state[2] = False
                    self.signals.valveClosed.emit(3)
                    sleep(L1Bprt)
                else:
                    v2_relay.on()
                    v_state[1] = True
                    self.signals.valveOpened.emit(2)
                    sleep(L1Bplt)
                    v2_relay.off()
                    v_state[1] = False
                    self.signals.valveClosed.emit(2)
                    sleep(L1Bprt)
                counter2+=1
                progress = int((counter1*(counter2+counter3))/(ncycle*(L1ratio+L2ratio))*100)
                self.signals.progressUpdate.emit(progress)
            
            while (counter3<L2ratio):
                v1_relay.on()
                self.signals.valveOpened.emit(1)
                sleep(L2Aplt)
                v1_relay.off()
                self.signals.valveClosed.emit(1)
                sleep(L2Aprt)
                if reaction_info[2] == True:
                    v3_relay.on()
                    v_state[2] = True
                    self.signals.valveOpened.emit(3)
                    sleep(L2Bplt)
                    v3_relay.off()
                    v_state[2] = False
                    self.signals.valveClosed.emit(3)
                    sleep(L2Bprt)
                else:
                    v2_relay.on()
                    v_state[1] = True
                    self.signals.valveOpened.emit(2)
                    sleep(L2Bplt)
                    v2_relay.off()
                    v_state[1] = False
                    self.signals.valveClosed.emit(2)
                    sleep(L2Bprt)
                counter3+=1
                progress = int((counter1*(counter2+counter3))/(ncycle*(L1ratio+L2ratio))*100)
                self.signals.progressUpdate.emit(progress)
            counter1+=1
            self.signals.cycleComplete.emit(counter1)
            progress = int(counter1/ncycle*100)
            self.signals.progressUpdate.emit(progress)
        self.signals.finished.emit()
class MainWindow(QMainWindow):
    def __init__(self):
        super(MainWindow, self).__init__()
        loadUi("newDummy3.ui", self) 
        self.ammonia_toggle.clicked.connect(lambda n:self.v_toggle(3))
        self.oxidizer_toggle.clicked.connect(lambda n:self.v_toggle(2))
        self.precursor_toggle.clicked.connect(lambda n:self.v_toggle(1))
        self.plot_data()
        self.thread1 = QThread()
        self.worker = Data_record()
        self.worker.moveToThread(self.thread1)
        self.worker.finished.connect(self.update_p)
        self.threadpool = QThreadPool()
        self.Z1toggle.clicked.connect(lambda o:self.z_toggle(1))
        self.Z2toggle.clicked.connect(lambda o:self.z_toggle(2))
        self.Z3toggle.clicked.connect(lambda o:self.z_toggle(3))
        self.Z4toggle.clicked.connect(lambda o:self.z_toggle(4))
        self.destroyed.connect(self.clean_exit)
        self.record_P.stateChanged.connect(self.record_p)
        self.start_ALD.clicked.connect(self.start_rxn)
        self.STOP_HEAT.clicked.connect(self.stop_all_heat)
        self.STOP_RXN.clicked.connect(self.stopALD)
        self.thread1.start()
        self.freq = 0
        self.hz = 2
    def plot_data(self):
        global timestamps1, pressures
        self.x = timestamps1[-500:]
        self.y = pressures[-500:]
        if not hasattr(self, "graphWidget"):
            self.graphWidget = MplWidget(self)
            
        self.graphWidget.update_plot(self.x, self.y)
    def update_plot(self):
        global timestamps1, pressures
        self.x.append(timestamps1[-1])
        self.y.append(pressures[-1])
        self.graphWidget.plot(self.x, self.y)
        self.graphWidget.canvas.draw()
    def unlock_app(self):
        self.start_ALD.setEnabled(True)
        self.L1_frame.setEnabled(True)
        self.L2_frame.setEnabled(True)
    def update_Von(self, a):
        global v_state,solenoid
        if a == 1:
            self.v1_state.setText('ON')
            self.v1_state.setStyleSheet('background-color: rgb(0, 255, 0);')
        elif a == 2:
           self.v2_state.setText('ON')
           self.v2_state.setStyleSheet('background-color: rgb(0, 255, 0);')
        elif a == 3:
            self.v3_state.setText('ON')
            self.v3_state.setStyleSheet('background-color: rgb(0, 255, 0);')
    def update_Voff(self, a):
        if a == 1:
            self.v1_state.setText('OFF')
            self.v1_state.setStyleSheet('background-color: rgb(255, 0, 0);')
        elif a == 2:
            self.v2_state.setText('OFF')
            self.v2_state.setStyleSheet('background-color: rgb(255, 0, 0);')
        elif a == 3:
            self.v3_state.setText('OFF')
            self.v3_state.setStyleSheet('background-color: rgb(255, 0, 0);')                
    def stop_all_heat(self):
        Zone1.off()
        Zone2.off()
        Zone3.off()
        Zone4.off()
    def clean_exit(self):
        GPIO.cleanup()
        self.threadpool.clear()
    def stopALD(self):
        self.unlock_app()
        self.threadpool.clear()

#      self.thread2.stop()
    def update_cyc(self, n):
        global ncycle, ncyc
        ncyc = ncycle - n
        self.cycle_left.display(ncyc)
        self.cycle_ID.display(n)
    def update_bar(self, n):
        self.reactionProgress.setValue(n)
    def z_toggle(self,n):
        if n==1:
            if Zone1.is_lit:
                Zone1.off()
                self.Z1toggle.setText("START")
                self.Z1_state.setStyleSheet('background-color: rgb(255, 0, 0);')
            else:
                Zone1.on()
                self.Z1toggle.setText("STOP")
                self.Z1_state.setStyleSheet('background-color: rgb(0, 255, 0);')
        if n==2:
            if Zone2.is_lit:
                Zone2.off()
                self.Z2toggle.setText("START")
                self.Z2_state.setStyleSheet('background-color: rgb(255, 0, 0);')
            else:
                Zone2.on()
                self.Z2toggle.setText("STOP")
                self.Z2_state.setStyleSheet('background-color: rgb(0, 255, 0);')
        if n==3:
            if Zone3.is_lit:
                Zone3.off()
                self.Z3toggle.setText("START")
                self.Z3_state.setStyleSheet('background-color: rgb(255, 0, 0);')
            else:
                Zone3.on()
                self.Z3toggle.setText("STOP")
                self.Z3_state.setStyleSheet('background-color: rgb(0, 255, 0);')
        if n==4:
            if Zone4.is_lit:
                Zone4.off()
                self.Z4toggle.setText("START")
                self.Z4_state.setStyleSheet('background-color: rgb(255, 0, 0);')
            else:
                Zone4.on()
                self.Z4toggle.setText("STOP")
                self.Z4_state.setStyleSheet('background-color: rgb(0, 255, 0);')

    def start_rxn(self):
        global reaction_info, reaction_times, ncycle, ncyc
        self.start_ALD.setEnabled(False)
        self.L1_frame.setEnabled(False)
        self.L2_frame.setEnabled(False)
        self.reactionProgress.setValue(0)
        reaction_info = []
        reaction_times = []
        v1_relay.off()
        v2_relay.off()
        v3_relay.off()
        if self.Layer2Box.isChecked():
            reaction_info.append(True)
        else:
            reaction_info.append(False)
            self.SuperCycle.setValue(self.L1cycle.value())
            self.L1cycle.setValue(1)
            self.L2cycle.setValue(0)
            self.L2_Apulse.setValue(0)
            self.L2_Apurge.setValue(0)
            self.L2_Bpulse.setValue(0)
            self.L2_Bpurge.setValue(0)
        if self.L1_nitride.isChecked():
            reaction_info.append(True)
        else:
            reaction_info.append(False)
        if self.L2_nitride.isChecked():
            reaction_info.append(True)
        else:
            reaction_info.append(False)
        L1_ratio = self.L1cycle.value()
        reaction_info.append(L1_ratio)
        L2_ratio = self.L2cycle.value()
        reaction_info.append(L2_ratio)
        ncycle  = int(self.SuperCycle.value())
        self.cycle_left.display(ncycle)
        self.cycle_ID.display(ncyc)
        reaction_info.append(ncycle)
        L1apulse = self.L1_Apulse.value()
        reaction_times.append(L1apulse)
        L1apurge = self.L1_Apurge.value()
        reaction_times.append(L1apurge)
        L1bpulse = self.L1_Bpulse.value()
        reaction_times.append(L1bpulse)
        L1bpurge = self.L1_Bpurge.value()
        reaction_times.append(L1bpurge)
        L2apulse = self.L2_Apulse.value()
        reaction_times.append(L2apulse)
        L2apurge = self.L2_Apurge.value()
        reaction_times.append(L2apurge)
        L2bpulse = self.L2_Bpulse.value()
        reaction_times.append(L2bpulse)
        L2bpurge = self.L2_Bpurge.value()
        reaction_times.append(L2bpurge)
        print(reaction_info, reaction_times)
        worker2 = Worker_rxn()
        worker2.signals.valveOpened.connect(self.update_Von)
        worker2.signals.valveClosed.connect(self.update_Voff)
        worker2.signals.cycleComplete.connect(self.update_cyc)
        worker2.signals.progressUpdate.connect(self.update_bar)
        worker2.signals.finished.connect(self.unlock_app)
        self.threadpool.start(worker2)
        
#     def record_t(self):
#         global Trec_state
#         if self.record_T.isChecked():
#             Trec_state = True
#         else:
#             Trec_state = False
    def record_p(self):
        global Prec_state
        if self.record_P.isChecked():
            Prec_state = True
        else:
            Prec_state = False
    def update_p(self, n):
        self.p_val.display(n)
        if self.freq==self.hz:
            self.plot_data()
            self.freq = 0
        else:
            self.freq+=1
#     def refresh_Graph(self):
#         global timestamps1, pressures
#         
#         x = np.array(timestamps1[::5])
#         y = np.array(pressures[::5])
#         if len(pressures)>=1000:
#             print("array size excess")
#             self.graphWidget.clear()
#             x1 = timestamps1[::500]
#             y1 = pressures[::500]
#             pressures = []
#             timestamps1 = []
#             pressures = y1
#             timestamps1 = x1
#             axis1 = pg.DateAxisItem()
#             self.graphWidget.setAxisItems({'bottom':axis1})
#             self.p_line = self.graphWidget.plot(x1, y1, pen = self.p1)
#         else:
#             self.p_line.setData(x,y)
        
    def v_toggle(self,n):
        if n==1:
            if v1_relay.is_lit:
                v1_relay.off()
                self.precursor_toggle.setText("OFF")
                self.precursor_toggle.setStyleSheet("QPushButton {background-color:'red'}")
            else:
                v1_relay.on()
                self.precursor_toggle.setText('ON')
                self.precursor_toggle.setStyleSheet("QPushButton {background-color:'green'}")
        if n==2:
            if v2_relay.is_lit:
                v2_relay.off()
                self.oxidizer_toggle.setText("OFF")
                self.oxidizer_toggle.setStyleSheet("QPushButton {background-color:'red'}")
            else:
                v2_relay.on()
                self.oxidizer_toggle.setText('ON')
                self.oxidizer_toggle.setStyleSheet("QPushButton {background-color:'green'}")
        if n==3:
            if v3_relay.is_lit:
                v3_relay.off()
                self.ammonia_toggle.setText("OFF")
                self.ammonia_toggle.setStyleSheet("QPushButton {background-color:'red'}")
            else:
                v3_relay.on()
                self.ammonia_toggle.setText('ON')
                self.ammonia_toggle.setStyleSheet("QPushButton {background-color:'green'}")

if __name__=="__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())    

