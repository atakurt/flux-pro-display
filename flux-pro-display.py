#!/usr/bin/env python3
"""Show CPU (k10temp Tctl) and NVIDIA GPU temps on the Antec Flux Pro side display.

Protocol (from github.com/Reikooters/antec-flux-pro-display, src/usb.rs):
  USB 2022:0522, interface 0, interrupt OUT endpoint (usually 0x03).
  12 bytes: 55 AA 01 01 06 | cpu d1 d2 d3 | gpu d1 d2 d3 | checksum
  Each temp is three raw digits: tens, ones, tenths (e.g. 47.5 -> 4 7 5).
  0xEE 0xEE 0xEE = no reading. Checksum = sum of the previous bytes mod 256.
"""
import ctypes
import glob
import os
import sys
import time

import usb.core
import usb.util

VID, PID = 0x2022, 0x0522
INTERVAL = float(os.environ.get("FLUX_INTERVAL", "1.0"))
CPU_CHIP = os.environ.get("FLUX_CPU_CHIP", "k10temp")
CPU_LABEL = os.environ.get("FLUX_CPU_LABEL", "Tctl")
GPU_INDEX = int(os.environ.get("FLUX_GPU_INDEX", "0"))


def log(*a):
    print(*a, file=sys.stderr, flush=True)


# ---------- CPU via hwmon ----------
def find_cpu_input():
    for hw in glob.glob("/sys/class/hwmon/hwmon*"):
        try:
            if open(f"{hw}/name").read().strip() != CPU_CHIP:
                continue
        except OSError:
            continue
        for lbl in sorted(glob.glob(f"{hw}/temp*_label")):
            if open(lbl).read().strip() == CPU_LABEL:
                return lbl.replace("_label", "_input")
        inputs = sorted(glob.glob(f"{hw}/temp*_input"))
        if inputs:
            return inputs[0]
    return None


_cpu_path = None


def read_cpu():
    global _cpu_path
    if _cpu_path is None:
        _cpu_path = find_cpu_input()
    if _cpu_path is None:
        return None
    try:
        return int(open(_cpu_path).read()) / 1000.0
    except OSError:
        _cpu_path = None
        return None


# ---------- GPU via NVML ----------
class NVML:
    def __init__(self):
        self.lib = None
        self.handle = None

    def _init(self):
        lib = ctypes.CDLL("libnvidia-ml.so.1")
        if lib.nvmlInit_v2() != 0:
            raise RuntimeError("nvmlInit failed")
        h = ctypes.c_void_p()
        if lib.nvmlDeviceGetHandleByIndex_v2(GPU_INDEX, ctypes.byref(h)) != 0:
            raise RuntimeError(f"no NVIDIA GPU at index {GPU_INDEX}")
        self.lib, self.handle = lib, h

    def read(self):
        try:
            if self.lib is None:
                self._init()
            t = ctypes.c_uint()
            # NVML_TEMPERATURE_GPU = 0
            if self.lib.nvmlDeviceGetTemperature(self.handle, 0, ctypes.byref(t)) != 0:
                raise RuntimeError("nvmlDeviceGetTemperature failed")
            return float(t.value)
        except Exception as e:
            log("GPU read error:", e)
            self.lib = None
            return None


# ---------- Display ----------
def encode(temp):
    if temp is None or temp < 0 or temp >= 100:
        return [0xEE, 0xEE, 0xEE]
    tenths_total = int(round(temp * 10))
    if tenths_total >= 1000:
        tenths_total = 999
    return [tenths_total // 100, (tenths_total // 10) % 10, tenths_total % 10]


def payload(cpu, gpu):
    p = [0x55, 0xAA, 0x01, 0x01, 0x06] + encode(cpu) + encode(gpu)
    p.append(sum(p) & 0xFF)
    return bytes(p)


def open_display():
    dev = usb.core.find(idVendor=VID, idProduct=PID)
    if dev is None:
        raise RuntimeError("display 2022:0522 not found")
    try:
        if dev.is_kernel_driver_active(0):
            dev.detach_kernel_driver(0)
    except (usb.core.USBError, NotImplementedError):
        pass
    try:
        dev.set_configuration()
    except usb.core.USBError:
        pass  # already configured
    usb.util.claim_interface(dev, 0)
    intf = dev.get_active_configuration()[(0, 0)]
    ep = usb.util.find_descriptor(
        intf,
        custom_match=lambda e: usb.util.endpoint_direction(e.bEndpointAddress) == usb.util.ENDPOINT_OUT
        and usb.util.endpoint_type(e.bmAttributes) == usb.util.ENDPOINT_TYPE_INTR,
    )
    addr = ep.bEndpointAddress if ep is not None else 0x03
    log(f"display opened, endpoint 0x{addr:02x}")
    return dev, addr


def main():
    if "--once" in sys.argv:
        nv = NVML()
        c, g = read_cpu(), nv.read()
        print(f"CPU {c}  GPU {g}  packet {payload(c, g).hex(' ')}")
        return
    nv = NVML()
    dev = None
    while True:
        try:
            if dev is None:
                dev, ep = open_display()
            dev.write(ep, payload(read_cpu(), nv.read()), timeout=1000)
        except Exception as e:
            log("display error:", e, "- retrying in 5s")
            if dev is not None:
                try:
                    usb.util.dispose_resources(dev)
                except Exception:
                    pass
            dev = None
            time.sleep(5)
            continue
        time.sleep(INTERVAL)


if __name__ == "__main__":
    main()
