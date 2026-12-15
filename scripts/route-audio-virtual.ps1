<#
.SYNOPSIS
    Route a Windows streaming app (e.g. PeaSyo4Desk.exe) to a virtual audio playback device
    (e.g. Steam Streaming Speakers) and switch CouchSub's loopback recognizer to match.

.DESCRIPTION
    Keeps your PC physical speakers silent for PS5 Remote Play audio while delivering full-scale
    loopback audio to CouchSub, without muting or rerouting any other Windows applications.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\scripts\route-audio-virtual.ps1

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\scripts\route-audio-virtual.ps1 -AppName "PeaSyo4Desk.exe" -DeviceMatch "Steam Streaming Speakers"
#>
param(
    [string]$AppName = "PeaSyo4Desk.exe",
    [string]$DeviceMatch = "Steam Streaming Speakers",
    [int]$LocalApiPort = 18766,
    [switch]$SkipRecognizerSwitch
)

$ErrorActionPreference = "Stop"

Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;

[Guid("5CDF2C82-841E-4546-9722-0CF74078229A"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IAudioEndpointVolumeCS {
    int RegisterControlChangeNotify(IntPtr pNotify);
    int UnregisterControlChangeNotify(IntPtr pNotify);
    int GetChannelCount(out uint pnChannelCount);
    int SetMasterVolumeLevel(float fLevelDB, ref Guid pguidEventContext);
    int SetMasterVolumeLevelScalar(float fLevel, ref Guid pguidEventContext);
    int GetMasterVolumeLevel(out float pfLevelDB);
    int GetMasterVolumeLevelScalar(out float pfLevel);
    int SetChannelVolumeLevel(uint nChannel, float fLevelDB, ref Guid pguidEventContext);
    int SetChannelVolumeLevelScalar(uint nChannel, float fLevel, ref Guid pguidEventContext);
    int GetChannelVolumeLevel(uint nChannel, out float pfLevelDB);
    int GetChannelVolumeLevelScalar(uint nChannel, out float pfLevel);
    int SetMute([MarshalAs(UnmanagedType.Bool)] bool bMute, ref Guid pguidEventContext);
    int GetMute(out bool pbMute);
}

[StructLayout(LayoutKind.Sequential)]
struct PROPERTYKEY_CS {
    public Guid fmtid;
    public uint pid;
}

[StructLayout(LayoutKind.Sequential)]
struct PROPVARIANT_CS {
    public ushort vt;
    public ushort wReserved1;
    public ushort wReserved2;
    public ushort wReserved3;
    public IntPtr p;
    public int p2;
}

[Guid("886d8eeb-8cf2-4446-8d02-cdba1dbdcf99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IPropertyStoreCS {
    int GetCount(out uint cProps);
    int GetAt(uint iProp, out PROPERTYKEY_CS pkey);
    int GetValue(ref PROPERTYKEY_CS key, out PROPVARIANT_CS pv);
    int SetValue(ref PROPERTYKEY_CS key, ref PROPVARIANT_CS pv);
    int Commit();
}

[Guid("D666063F-1587-4E43-81F1-B948E807363F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IMMDeviceCS {
    int Activate(ref Guid id, int clsCtx, IntPtr activationParams, [MarshalAs(UnmanagedType.IUnknown)] out object interfacePointer);
    int OpenPropertyStore(uint stgmAccess, out IPropertyStoreCS ppProperties);
    int GetId([MarshalAs(UnmanagedType.LPWStr)] out string ppstrId);
    int GetState(out uint pdwState);
}

[Guid("0BD7A1BE-7A1A-44DB-8397-CC5392387B5E"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IMMDeviceCollectionCS {
    int GetCount(out uint pcDevices);
    int Item(uint nDevice, out IMMDeviceCS ppDevice);
}

[Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IMMDeviceEnumeratorCS {
    int EnumAudioEndpoints(int dataFlow, uint stateMask, out IMMDeviceCollectionCS ppDevices);
    int GetDefaultAudioEndpoint(int dataFlow, int role, out IMMDeviceCS endpoint);
    int GetDevice([MarshalAs(UnmanagedType.LPWStr)] string pwstrId, out IMMDeviceCS ppDevice);
}

[ComImport, Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")]
class MMDeviceEnumeratorCS {}

public class CouchSubAudioRouter {
    [DllImport("combase.dll", PreserveSig = false)]
    static extern void WindowsCreateString([MarshalAs(UnmanagedType.LPWStr)] string sourceString, int length, out IntPtr hstring);
    [DllImport("combase.dll", PreserveSig = false)]
    static extern void WindowsDeleteString(IntPtr hstring);
    [DllImport("combase.dll")]
    static extern int RoGetActivationFactory(IntPtr activatableClassId, ref Guid iid, out IntPtr factory);

    [ComImport, Guid("ab3d4648-e242-459f-b02f-541c70306324"), InterfaceType(ComInterfaceType.InterfaceIsIInspectable)]
    interface IAudioPolicyConfigFactory {
        int _1(); int _2(); int _3(); int _4(); int _5(); int _6(); int _7(); int _8(); int _9(); int _10();
        int _11(); int _12(); int _13(); int _14(); int _15(); int _16(); int _17(); int _18(); int _19();
        [PreserveSig] int SetPersistedDefaultAudioEndpoint(uint processId, int flow, int role, IntPtr deviceId);
        [PreserveSig] int GetPersistedDefaultAudioEndpoint(uint processId, int flow, int role, out IntPtr deviceId);
        [PreserveSig] int ClearAllPersistedApplicationDefaultEndpoints();
    }

    public static string FindDeviceId(string nameMatch, out string friendlyName) {
        friendlyName = "";
        var enumerator = (IMMDeviceEnumeratorCS)(new MMDeviceEnumeratorCS());
        IMMDeviceCollectionCS col;
        enumerator.EnumAudioEndpoints(0, 1, out col);
        uint count; col.GetCount(out count);
        var pkey = new PROPERTYKEY_CS { fmtid = new Guid("a45c254e-df1c-4efd-8020-67d146a850e0"), pid = 14 };
        for (uint i = 0; i < count; i++) {
            IMMDeviceCS dev; col.Item(i, out dev);
            IPropertyStoreCS store; dev.OpenPropertyStore(0, out store);
            PROPVARIANT_CS pv; store.GetValue(ref pkey, out pv);
            string name = pv.vt == 31 ? Marshal.PtrToStringUni(pv.p) : "";
            if (!string.IsNullOrEmpty(name) && name.IndexOf(nameMatch, StringComparison.OrdinalIgnoreCase) >= 0) {
                string id; dev.GetId(out id);
                friendlyName = name;
                return id;
            }
        }
        return null;
    }

    public static void RouteProcess(uint pid, string devId) {
        var enumerator = (IMMDeviceEnumeratorCS)(new MMDeviceEnumeratorCS());
        IMMDeviceCS dev;
        int hrDev = enumerator.GetDevice(devId, out dev);
        if (hrDev != 0) throw new COMException("GetDevice failed", hrDev);

        Guid vid = typeof(IAudioEndpointVolumeCS).GUID;
        object vo; dev.Activate(ref vid, 23, IntPtr.Zero, out vo);
        var vol = (IAudioEndpointVolumeCS)vo;
        Guid ctx = Guid.Empty;
        vol.SetMute(false, ref ctx);
        vol.SetMasterVolumeLevelScalar(1.0f, ref ctx);

        string cls = "Windows.Media.Internal.AudioPolicyConfig";
        IntPtr hCls; WindowsCreateString(cls, cls.Length, out hCls);
        IAudioPolicyConfigFactory factory;
        try {
            Guid iid = typeof(IAudioPolicyConfigFactory).GUID;
            IntPtr ptr;
            int hr = RoGetActivationFactory(hCls, ref iid, out ptr);
            if (hr != 0) throw new COMException("RoGetActivationFactory failed", hr);
            factory = (IAudioPolicyConfigFactory)Marshal.GetObjectForIUnknown(ptr);
        } finally {
            WindowsDeleteString(hCls);
        }

        string full = @"\\?\SWD#MMDEVAPI#" + devId + "#{e6327cad-dcec-4949-ae8a-991e976a79d2}";
        IntPtr hDev; WindowsCreateString(full, full.Length, out hDev);
        try {
            for (int role = 0; role <= 2; role++) {
                int hr = factory.SetPersistedDefaultAudioEndpoint(pid, 0, role, hDev);
                if (hr != 0) throw new COMException("SetPersistedDefaultAudioEndpoint failed for role " + role, hr);
            }
        } finally {
            WindowsDeleteString(hDev);
        }
    }
}
'@

$friendly = ""
$devId = [CouchSubAudioRouter]::FindDeviceId($DeviceMatch, [ref]$friendly)
if (-not $devId) {
    throw "No active playback device matched '$DeviceMatch'. Install a virtual playback device (e.g. Steam Streaming Speakers or VB-Cable) first."
}
Write-Host "Target virtual playback device: $friendly ($devId)"

$procs = Get-CimInstance Win32_Process -Filter ("Name='" + $AppName.Replace("'", "''") + "'")
if (-not $procs) {
    throw "Process '$AppName' is not running. Start the streaming app first and re-run this script."
}
$audioProc = $procs | Where-Object { $_.CommandLine -like "*audio.mojom.AudioService*" } | Select-Object -First 1
if (-not $audioProc) {
    $audioProc = $procs | Select-Object -First 1
}

[CouchSubAudioRouter]::RouteProcess([uint32]$audioProc.ProcessId, $devId)
Write-Host "Routed $AppName (PID=$($audioProc.ProcessId)) -> $friendly (100%, unmuted)."

if (-not $SkipRecognizerSwitch) {
    try {
        $devResp = Invoke-RestMethod -Uri "http://127.0.0.1:$LocalApiPort/api/devices" -TimeoutSec 3
        $targetLoopback = $devResp.devices | Where-Object { $_.is_loopback -and $_.name -like "*$DeviceMatch*" } | Select-Object -First 1
        if ($targetLoopback) {
            $body = @{ device_index = [int]$targetLoopback.index } | ConvertTo-Json -Compress
            $sw = Invoke-RestMethod -Uri "http://127.0.0.1:$LocalApiPort/api/device" -Method Post -ContentType "application/json" -Body $body -TimeoutSec 5
            Write-Host "Switched CouchSub recognizer -> $($sw.device_name) (index=$($sw.device_index))."
        } else {
            Write-Warning "CouchSub local API is running, but no loopback device matched '$DeviceMatch'."
        }
    } catch {
        Write-Host "CouchSub local API on port $LocalApiPort is not currently running; select '$friendly [Loopback]' after starting 02-Live.cmd."
    }
}
