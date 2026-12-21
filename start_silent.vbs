' MirrorChat 静默启动器。
' 不显示控制台窗口，直接以 --run 参数启动 start.bat。
' 用于开机自启动任务。

Dim fso, shell, folder, bat
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")

folder = fso.GetParentFolderName(WScript.ScriptFullName)
bat = fso.BuildPath(folder, "start.bat")

shell.CurrentDirectory = folder
shell.Run """cmd.exe"" /c """ & bat & " --run""", 0, False

Set shell = Nothing
Set fso = Nothing
