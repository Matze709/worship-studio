"""Windows PowerPoint COM transport. Runs in a bounded STA PowerShell process.

No global key injection, no macro execution and no changes to other documents.
Only the unique generated session file may be opened, controlled or closed.
"""
import base64
import os
import subprocess

SCRIPT = r'''
$ErrorActionPreference = 'Stop'
$action = $env:WORSHIP_PP_ACTION
$path = $env:WORSHIP_PP_PATH
$terminal = [int]$env:WORSHIP_PP_TERMINAL
$customEnd = [int]$env:WORSHIP_PP_CUSTOM_END

function Write-Result([string]$value) { [Console]::WriteLine($value) }
function Find-Document($app) {
    for ($i=1; $i -le $app.Presentations.Count; $i++) {
        $p = $app.Presentations.Item($i)
        if ([string]::Equals($p.FullName,$path,[StringComparison]::OrdinalIgnoreCase)) { return $p }
    }
    return $null
}
function Find-Show($app) {
    for ($i=1; $i -le $app.SlideShowWindows.Count; $i++) {
        $w = $app.SlideShowWindows.Item($i)
        if ([string]::Equals($w.Presentation.FullName,$path,[StringComparison]::OrdinalIgnoreCase)) { return $w }
    }
    return $null
}
function Get-ClickState($v) {
    $count = [int]$v.GetClickCount()
    $index = [int]$v.GetClickIndex()
    if ($index -eq -2) { $index = $count }
    return @($index,$count)
}
try {
    $app = $null
    try { $app = [Runtime.InteropServices.Marshal]::GetActiveObject('PowerPoint.Application') } catch {
        if ($action -eq 'start') {
            $app = New-Object -ComObject PowerPoint.Application
        } elseif (Get-Process POWERPNT -ErrorAction SilentlyContinue) {
            # Running Office can be temporarily absent from the ROT. Never
            # start another instance for navigation or cleanup.
            if ($action -eq 'stop') { throw 'PowerPoint ist noch geöffnet, aber die COM-Sitzung ist nicht erreichbar.' }
            Write-Result 'pending'; exit 0
        } else {
            Write-Result 'app-closed'; exit 0
        }
    }
    $win = Find-Show $app
    $doc = Find-Document $app
    if ($action -eq 'stop') {
        if ($null -ne $win) { [void]$win.View.Exit() }
        $doc = Find-Document $app
        if ($null -ne $doc) {
            $doc.Saved = -1
            [void]$doc.Close()
        }
        Write-Result 'ended'; exit 0
    }
    if ($action -eq 'start' -and $null -eq $win) {
        if ($null -eq $doc) {
            $security = $app.AutomationSecurity
            try {
                $app.AutomationSecurity = 3
                $doc = $app.Presentations.Open($path,-1,0,0)
            } finally { $app.AutomationSecurity = $security }
        }
        $win = Find-Show $app
        if ($null -eq $win) {
            # ppShowTypeWindow: one native slideshow, no presenter view.
            $doc.SlideShowSettings.ShowType = 2
            $win = $doc.SlideShowSettings.Run()
        }
    }
    if ($null -eq $win) {
        if ($null -ne $doc) { Write-Result 'idle-document' }
        else { Write-Result 'missing' }
        exit 0
    }
    $v = $win.View
    if ([int]$v.State -eq 5) { Write-Result 'show-ended'; exit 0 }
    $position = [int]$v.CurrentShowPosition
    $index = [int]$v.Slide.SlideIndex
    $last = (($customEnd -gt 0 -and $position -ge $customEnd) -or
             ($customEnd -eq 0 -and $index -ge $terminal))
    $clicks = Get-ClickState $v
    $held = $false
    if ($action -eq 'next') {
        if ($clicks[0] -eq -1) {
            # Resume the automatic-animation sequence rather than jump slides.
            [void]$v.GotoClick(0)
        } elseif ($clicks[0] -lt $clicks[1]) {
            [void]$v.GotoClick($clicks[0]+1)
        } elseif ($last) {
            $held = $true
        } else { [void]$v.Next() }
    } elseif ($action -eq 'previous') {
        if ($clicks[0] -gt 0) { [void]$v.GotoClick($clicks[0]-1) }
        elseif ($position -gt 1) { [void]$v.Previous() }
    }
    if ([int]$v.State -eq 5) { Write-Result 'show-ended'; exit 0 }
    $position = [int]$v.CurrentShowPosition
    $index = [int]$v.Slide.SlideIndex
    $last = (($customEnd -gt 0 -and $position -ge $customEnd) -or
             ($customEnd -eq 0 -and $index -ge $terminal))
    $clicks = Get-ClickState $v
    $held = $last -and ($clicks[0] -ge $clicks[1])
    $warning = $false
    $handle = [IntPtr]::Zero
    try { $handle = [IntPtr][long]$win.HWND } catch {}
    if ($env:WORSHIP_PP_BOUNDS) {
        try {
            $b = @($env:WORSHIP_PP_BOUNDS.Split(',') | ForEach-Object { [int]$_ })
            # Use HWND and pixel coordinates if the Office build exposes it.
            Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class WorshipWindow {
    [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
    [DllImport("user32.dll")] public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr context);
    [DllImport("user32.dll", SetLastError=true)] static extern int GetWindowLong(IntPtr h, int index);
    [DllImport("user32.dll", SetLastError=true)] static extern int SetWindowLong(IntPtr h, int index, int value);
    public static bool Borderless(IntPtr h) {
        const int frame = 0x00CF0000, edge = 0x00020300;
        SetWindowLong(h, -16, GetWindowLong(h, -16) & ~frame);
        SetWindowLong(h, -20, GetWindowLong(h, -20) & ~edge);
        return (GetWindowLong(h, -16) & frame) == 0 && (GetWindowLong(h, -20) & edge) == 0;
    }
    [DllImport("user32.dll", SetLastError=true)] public static extern bool SetWindowPos(IntPtr h, IntPtr after, int x, int y, int w, int height, uint flags);
}
"@
            $handle = [IntPtr][long]$win.HWND
            if ($handle -eq [IntPtr]::Zero) { throw 'Kein Fensterhandle' }
            $oldDpi = [WorshipWindow]::SetThreadDpiAwarenessContext([IntPtr](-4))
            try {
                if (-not [WorshipWindow]::Borderless($handle)) { throw "Fensterrahmen konnte nicht entfernt werden" }
                if (-not [WorshipWindow]::SetWindowPos($handle,[IntPtr](-2),$b[0],$b[1],$b[2],$b[3],0x30)) {
                    throw 'Positionierung fehlgeschlagen'
                }
                $r = New-Object WorshipWindow+RECT
                if (-not [WorshipWindow]::GetWindowRect($handle,[ref]$r) -or
                    [Math]::Abs($r.Left-$b[0]) -gt 3 -or [Math]::Abs($r.Top-$b[1]) -gt 3 -or
                    [Math]::Abs(($r.Right-$r.Left)-$b[2]) -gt 3 -or [Math]::Abs(($r.Bottom-$r.Top)-$b[3]) -gt 3) {
                    throw 'Fenstergeometrie nicht bestätigt'
                }
            } finally {
                if ($oldDpi -ne [IntPtr]::Zero) { [void][WorshipWindow]::SetThreadDpiAwarenessContext($oldDpi) }
            }
        } catch {
            # Office COM dimensions are in points. Approximate for 100% DPI;
            # explicitly report that placement must be checked.
            $warning = $true
            try {
                $win.Left = $b[0]*0.75; $win.Top = $b[1]*0.75
                $win.Width = $b[2]*0.75; $win.Height = $b[3]*0.75
            } catch {}
        }
    }
    $value = [string]$index
    if ($held) { $value = 'held:' + $value }
    if ($warning) { $value = 'placement-warning:' + $value }
    if ($handle -ne [IntPtr]::Zero) { $value = "window:" + $handle.ToInt64() + ":" + $value }
    Write-Result $value
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}
'''

def command_arguments(path, action, terminal, custom_end, bounds=None):
    if action not in ('start','status','next','previous','stop'):
        raise ValueError('Unbekannter PowerPoint-Befehl.')
    env=dict(os.environ,WORSHIP_PP_PATH=str(path),WORSHIP_PP_ACTION=action,
             WORSHIP_PP_TERMINAL=str(terminal),WORSHIP_PP_CUSTOM_END=str(custom_end),
             WORSHIP_PP_BOUNDS=','.join(map(str,bounds)) if bounds else '')
    encoded=base64.b64encode(SCRIPT.encode('utf-16-le')).decode('ascii')
    # Explicit Windows PowerShell (COM GetActiveObject is available in .NET Framework).
    exe=os.path.join(os.environ.get('SystemRoot',r'C:\Windows'),'System32','WindowsPowerShell','v1.0','powershell.exe')
    return [exe,'-NoProfile','-NonInteractive','-STA','-EncodedCommand',encoded],dict(
        env=env,capture_output=True,text=True,errors='replace',
        timeout=60 if action=='start' else 12,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))


def reveal_window(hwnd,bounds):
    """Raise only the session's verified native slideshow, without activation."""
    if not isinstance(hwnd,int) or hwnd<=0 or not bounds:return False
    import ctypes as c
    from ctypes import wintypes as t
    u=c.WinDLL('user32',use_last_error=True)
    u.IsWindowVisible.argtypes=[t.HWND];u.IsWindowVisible.restype=t.BOOL
    u.GetWindowRect.argtypes=[t.HWND,c.POINTER(t.RECT)];u.GetWindowRect.restype=t.BOOL
    u.SetWindowPos.argtypes=[t.HWND,t.HWND,c.c_int,c.c_int,c.c_int,c.c_int,t.UINT];u.SetWindowPos.restype=t.BOOL
    u.SetThreadDpiAwarenessContext.argtypes=[t.HANDLE];u.SetThreadDpiAwarenessContext.restype=t.HANDLE
    old=u.SetThreadDpiAwarenessContext(t.HANDLE(-4))
    try:
        rect=t.RECT()
        if not u.IsWindowVisible(hwnd) or not u.GetWindowRect(hwnd,c.byref(rect)):return False
        actual=(rect.left,rect.top,rect.right-rect.left,rect.bottom-rect.top)
        if any(abs(a-b)>3 for a,b in zip(actual,bounds)):return False
        # HWND_TOPMOST, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE.
        return bool(u.SetWindowPos(hwnd,t.HWND(-1),0,0,0,0,0x13))
    finally:
        if old:u.SetThreadDpiAwarenessContext(old)
