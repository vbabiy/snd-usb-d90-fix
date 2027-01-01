# snd-usb-audio fix for the Topping D90 III Discrete (152a:8750)

If your D90 III clicks or crackles on Linux whenever its PEQ changes (from
[topping-peq-linux](https://github.com/vbabiy/topping-peq-linux) or anything else that writes to its HID
interface), this is why, and this is the fix. It is on its way upstream; until it lands, the DKMS package below
replaces `snd-usb-audio` on 7.4 kernels.

## Problem
After every HID write (the PEQ control on interrupt OUT ep 0x02), the D90 (fw 0.57) holds the write for ~12 ms. It then
returns a few bogus values on its async feedback endpoint (ep 0x81): the integer part is zero (`0x0000d15b`,
`0x00005040`, ...), while the normal value is `0x00060008` = 6.0 samples per microframe at 48 kHz.

Stock Linux `snd_usb_handle_sync_urb` takes the bogus value as a format change and re-detects the shift from it.
It then plays ~9% too fast for a few ms: one click per write, so dragging an EQ band crackles.
macOS and Windows ignore the bogus values: the Mac tone test had 0/20 clicks, and in the Windows VM capture the
audio packets stayed at 5/6 samples through every bogus value.

## Fix (`d90-feedback.patch`, against Linux v7.4 `sound/usb`)
- Add 152a:8750 to the existing `snap_fb_quirk` (from 7.4-rc1, Mayflower ARC AMP 0493:4170).
- On implausible feedback keep `ep->freqm`, the last accepted value, instead of snapping to `ep->freqn` (nominal).
  Nominal drifted during long drags and left the odd click.
- Run the existing out-of-range check (which resets the format shift) before the quirk. Otherwise a bogus first
  value can leave a wrong shift in place for the whole stream. `test/fbsim.py` models the handler and checks this
  against random bursts of bogus values (`python3 test/fbsim.py`).

At 192 kHz the DAC itself still makes a faint static while a band is being dragged: the USB stream is steady then
(checked with usbmon), so that comes from the DAC applying new coefficients, not from the driver.

## Install (DKMS)
```
sudo cp -r dkms/snd-usb-d90-1.2 /usr/src/
sudo dkms install snd-usb-d90/1.2
modinfo -n snd_usb_audio      # -> .../updates/dkms/snd-usb-audio.ko.zst
```
`dkms/snd-usb-d90-1.2` holds v7.4 `sound/usb/*.[ch]` with the patch applied. It builds `snd-usb-audio.ko` only,
with `LLVM=1` (CachyOS kernels are clang-built).
`BUILD_EXCLUSIVE_KERNEL="^7\.4\."`: on other kernel series DKMS skips it and the stock driver loads (clicks return).

## New kernel series
Sparse-clone that kernel's `sound/usb`, `git apply d90-feedback.patch`, copy `*.[ch]` into a new
`dkms/snd-usb-d90-<ver>`, adjust `BUILD_EXCLUSIVE_KERNEL`, then `dkms remove` the old version and install the new one.
Build check without root: `make -C /usr/lib/modules/$(uname -r)/build M=$PWD LLVM=1 modules`.

## Evidence (`evidence/`)
- `usbmon-bus8-d90-hid-writes-2026-12-23.txt.zst`: Linux usbmon text capture, stock driver, HID writes and the clicks.
- `windows-vm-hid-writes-2026-12-23.pcap.zst`: the same test from a Windows 11 VM, captured on the host.
  Decode with `pcapfb.py <pcap> <devnum>`.
- `wintest.ps1` and `mac_tone_test.py`: a tone plus 20 HID re-sends of `91 05 = 1`, on Windows and macOS.

Sent upstream 2026-12-29 as a 3-patch series (b4, kernel.org web endpoint): https://lore.kernel.org/all/20261229-d90-feedback-v1-0-5733c06a71b6@gmail.com/
v2 sent 2027-01-01 (range check before the snap, keep the last accepted rate): https://lore.kernel.org/all/20270101-d90-feedback-v2-0-5a1b760113b1@gmail.com/

## License
GPL-2.0, like the kernel code in `dkms/` it carries: see `COPYING`.
