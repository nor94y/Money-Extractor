' Lance le service MT5 de Gold_finger sans fenetre.
Set fso = CreateObject("Scripting.FileSystemObject")
dossier = fso.GetParentFolderName(WScript.ScriptFullName)
Set sh = CreateObject("WScript.Shell")
sh.CurrentDirectory = dossier
sh.Run "pythonw """ & dossier & "\mt5_service.py""", 0, False
