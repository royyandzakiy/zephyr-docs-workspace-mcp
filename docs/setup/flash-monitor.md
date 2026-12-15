# Flashing and monitoring

Getting an image onto a board from inside the devcontainer, and reading its logs over
RTT or a serial port.

The devel image ships `nrfutil device` and the SEGGER J-Link runtime, so a J-Link probe
can be flashed and debugged from the container once it is visible there.

Two interfaces matter on a J-Link, and they have different needs:

| Task | Interface | Needs a kernel driver? |
|---|---|---|
| Flash, debug, RTT monitor | debug probe, via libusb | No, just USB access (`--privileged`, already set) |
| UART console on `/dev/ttyACM*` | CDC-ACM VCOM | Yes, `cdc_acm` in the host kernel (built in on Linux, a module on WSL2) |

So flashing and RTT work with USB access alone, and RTT replaces the serial port for
logs. `apps/emul-shell-gpio` turns RTT on for the nRF5340 DK in
`boards/nrf5340dk_nrf5340_cpuapp.conf`.

## Make the probe visible

The `/dev` mount in [`.devcontainer/devcontainer.json`](../../.devcontainer/devcontainer.json)
is commented out by default. Uncomment it and rebuild the container:

```jsonc
"source=/dev,target=/dev,type=bind,bind-propagation=rslave",
```

It is a live bind, so a probe attached after the container starts still shows up. The
macOS configuration has no USB passthrough, flash from the host there.

## Linux host

The probe is a native USB device and `cdc_acm` is in the stock kernel, so after the
`/dev` mount nothing else is needed:

```bash
west flash --runner nrfutil
```

If the host user is not in the `docker` or `dialout` group, probe access may need it.

## Windows host (WSL2 + usbipd)

1. Forward the probe to WSL2. This detaches it from Windows:

   ```powershell
   usbipd list
   ```

   ```powershell
   usbipd attach --wsl --busid <BUSID>
   ```

2. Flash from the container terminal, or with the nRF Connect extension's Flash action:

   ```bash
   west flash --runner nrfutil
   ```

3. Monitor over RTT: **nRF Connect: Connect to RTT**, or the RTT button on the build.
   RTT goes over the debug probe, so it needs nothing else.

### Serial port instead of RTT

Only needed for a real UART console: MCUboot serial recovery, a UART shell, firmware that
logs only to UART, or an ESP32 board, which has no RTT. It needs the `cdc_acm` module
(J-Link VCOM) or a USB-serial driver (ESP32 boards), which recent WSL2 kernels ship. Load
it before attaching, once per WSL session:

```powershell
wsl -d <your-distro> -- sudo modprobe cdc_acm
```

```powershell
usbipd attach --wsl --busid <BUSID>
```

The port then appears in the container through the `/dev` mount. On the nRF5340 DK the
app core console is usually `/dev/ttyACM1`:

```bash
python3 -m serial.tools.miniterm --raw /dev/ttyACM1 115200
```

If `modprobe` says the module is not found, the WSL2 kernel lacks it. Run `wsl --update`,
or build a kernel with `CONFIG_USB_ACM=y` and point `kernel=` in `.wslconfig` at it. The
kernel is shared by every WSL2 distro and Docker, so no distro reinstall is needed.

## From the host (fallback)

A probe cannot be used by Windows and WSL at the same time. To skip usbipd, build in the
container and flash from the host, which needs `nrfutil` and the J-Link drivers
installed there:

```bash
nrfutil device program --firmware apps/emul-shell-gpio/build/zephyr/zephyr.hex --options chip_erase_mode=ERASE_RANGES_TOUCHED_BY_FIRMWARE
```

Add `--serial-number <id>` when more than one probe is connected. That path is for the
default upstream Zephyr build. An NCS build uses sysbuild and puts `merged.hex` in the
build directory instead. For the UART console, open the J-Link VCOM port in any serial
terminal.
