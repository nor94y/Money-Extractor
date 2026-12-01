' Lance le service Kronos de Gold_finger sans fenetre (Kronos reste arrete jusqu'au bouton Demarrer du site).
Set fso = CreateObject("Scripting.FileSystemObject")
dossier = fso.GetParentFolderName(WScript.ScriptFullName)
Set sh = CreateObject("WScript.Shell")
sh.CurrentDirectory = dossier
sh.Run """" & dossier & "\.venv\Scripts\pythonw.exe"" """ & dossier & "\kronos_service.py""", 0, False
