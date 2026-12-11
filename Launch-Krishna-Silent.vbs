Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "D:\Krishna"
WshShell.Run """D:\Krishna\Start-Krishna.bat""", 0, False
