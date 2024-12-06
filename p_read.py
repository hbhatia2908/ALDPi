import serial 
import time

P_sensor = '/dev/ttyUSB0'
def get_p():
    global P_sensor
    try:
        ser = serial.Serial(P_sensor, baudrate = 9600, timeout=1)
    except FileNotFoundError:
        print("Error! Please Connect sensor")
        return float('NaN')
    else:
        p_raw = ser.readline()
        if ((p_raw ==b'\r\n')or(p_raw ==b'_---. \r\n')):
            time.sleep(0.1)
            p_raw = ser.readline()
        try:
            p_string = p_raw.decode(errors='ignore')
        except:
            time.sleep(0.1)
            p_raw = ser.readline()
            p_string = p_raw.decode(errors='ignore')
        try:
            p_val = float(p_string)
        except:
            time.sleep(0.1)
            p_raw = ser.readline()
            p_string = p_raw.decode(errors='ignore')
        p_val = float(p_string)
        return p_val
