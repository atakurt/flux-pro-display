# flux-pro-display

Shows CPU and NVIDIA GPU temperatures on the Antec Flux Pro case's side-panel display under Linux (CachyOS / Arch).

- **CPU:** `k10temp` `Tctl` via hwmon (AMD Ryzen)
- **GPU:** NVIDIA core temperature via NVML (`libnvidia-ml.so.1`), GPU index 0
- Updates every second, reconnects automatically after unplug or suspend

## Install

```sh
sudo sh install.sh
```

This installs `python-pyusb`, copies the script to `/usr/local/bin/`, and enables `flux-pro-display.service` (a root system service, so no udev rule is needed).

## Configure

Add `Environment=` lines under `[Service]` in `/etc/systemd/system/flux-pro-display.service`, then run `sudo systemctl daemon-reload && sudo systemctl restart flux-pro-display`.

| Variable | Default | Meaning |
|---|---|---|
| `FLUX_CPU_CHIP` | `k10temp` | hwmon chip name |
| `FLUX_CPU_LABEL` | `Tctl` | temperature label (e.g. `Tccd1`) |
| `FLUX_GPU_INDEX` | `0` | NVIDIA GPU index (`nvidia-smi -L`) |
| `FLUX_INTERVAL` | `1.0` | update interval, in seconds |

## Test / debug

```sh
python3 flux-pro-display.py --once     # print readings and the packet; does not touch USB
journalctl -u flux-pro-display -f
```

## Uninstall

```sh
sudo systemctl disable --now flux-pro-display
sudo rm /etc/systemd/system/flux-pro-display.service /usr/local/bin/flux-pro-display.py
sudo systemctl daemon-reload
```

## Protocol

USB `2022:0522`, interface 0, interrupt OUT endpoint (0x03). Each update is a 12-byte packet:

```
55 AA 01 01 06 | C1 C2 C3 | G1 G2 G3 | checksum
```

Each temperature is three raw digits (tens, ones, tenths); `EE EE EE` means no reading. The checksum is the sum of the preceding bytes mod 256.

## Credits

The display protocol comes from **[github.com/Reikooters/antec-flux-pro-display](https://github.com/Reikooters/antec-flux-pro-display)**, a Rust implementation based on nishtahir's original work. This project is a Python rewrite that adds NVIDIA GPU support through NVML.
