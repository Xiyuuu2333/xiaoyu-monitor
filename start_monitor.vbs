Set fso = CreateObject("Scripting.FileSystemObject")
Set WshShell = CreateObject("WScript.Shell")
baseDir = fso.GetParentFolderName(WScript.ScriptFullName)
script = baseDir & "\widget.py"

' Prefer AstrBot bundled pythonw.exe; fall back to pythonw on PATH
astrPythonW = WshShell.ExpandEnvironmentStrings("%LOCALAPPDATA%") & "\AstrBot\backend\python\pythonw.exe"
If fso.FileExists(astrPythonW) Then
    pythonw = astrPythonW
Else
    pythonw = "pythonw.exe"
End If

WshShell.Run """" & pythonw & """ """ & script & """", 0, False
