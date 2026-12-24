# Tone through the default device (the D90) + 20 re-sends of 91 05 = 1, like the Linux/Mac tone test.
$ErrorActionPreference = 'Stop'
Add-Type -TypeDefinition @'
using System; using System.IO; using System.Runtime.InteropServices; using Microsoft.Win32.SafeHandles;
public static class Hid {
  [DllImport("kernel32.dll", SetLastError=true, CharSet=CharSet.Unicode)]
  static extern SafeFileHandle CreateFile(string n, uint a, uint s, IntPtr sa, uint c, uint f, IntPtr t);
  public static FileStream Open(string path) {
    var h = CreateFile(path, 0xC0000000, 3, IntPtr.Zero, 3, 0, IntPtr.Zero);
    if (h.IsInvalid) throw new Exception("open failed " + Marshal.GetLastWin32Error());
    return new FileStream(h, FileAccess.ReadWrite, 17);
  }
}
'@
function Frame([byte]$cmd, [byte]$sub, [int]$val) {
  $v = [BitConverter]::GetBytes($val); [Array]::Reverse($v)
  [byte[]](@(0, 0x22, 0x33, 0x20, 1, 1, $cmd, $sub) + $v + @(0, 0, 0x66, 0x77, 0))
}
$dev = Get-PnpDevice -PresentOnly -Class HIDClass | Where-Object { $_.InstanceId -like 'HID\VID_152A*' } | Select-Object -First 1
$path = '\\?\' + ($dev.InstanceId -replace '\\', '#') + '#{4d1e55b2-f16f-11cf-88cb-001111000030}'
$hid = [Hid]::Open($path)
$f = Frame 0x11 0x01 1; $hid.Write($f, 0, 17); Start-Sleep -Seconds 4   # open a session; the DAC dumps its presets meanwhile
# 12 s, 440 Hz, -20 dBFS, 48 kHz stereo 16-bit WAV
$rate = 48000; $n = $rate * 12; $ms = New-Object IO.MemoryStream; $w = New-Object IO.BinaryWriter($ms)
$w.Write([Text.Encoding]::ASCII.GetBytes('RIFF')); $w.Write([int](36 + $n * 4)); $w.Write([Text.Encoding]::ASCII.GetBytes('WAVEfmt '))
$w.Write([int]16); $w.Write([int16]1); $w.Write([int16]2); $w.Write([int]$rate); $w.Write([int]($rate * 4)); $w.Write([int16]4); $w.Write([int16]16)
$w.Write([Text.Encoding]::ASCII.GetBytes('data')); $w.Write([int]($n * 4))
for ($i = 0; $i -lt $n; $i++) { $s = [int16](3276 * [Math]::Sin(2 * [Math]::PI * 440 * $i / $rate)); $w.Write($s); $w.Write($s) }
$ms.Position = 0; $player = New-Object Media.SoundPlayer($ms); $player.Play()
Start-Sleep -Milliseconds 1500
$f = Frame 0x91 0x05 1
for ($k = 0; $k -lt 20; $k++) { $hid.Write($f, 0, 17); Start-Sleep -Milliseconds 400 }
Start-Sleep -Seconds 3
$hid.Close(); "done: 20 writes"
