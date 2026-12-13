' Hipomaid hidden launcher — runs the bot windowless (style 0) plus the tray icon.
' Scheduled task action: wscript.exe //B tools\hipomaid_hidden.vbs
Set sh = CreateObject("Wscript.Shell")
sh.CurrentDirectory = "C:\Users\Shiroul\Documents\REPO MIUL\rohan-bot"
sh.Run "cmd /c .venv\Scripts\python.exe main.py >> .superpowers\hipomaid.log 2>&1", 0, False
sh.Run ".venv\Scripts\pythonw.exe tools\tray.py", 0, False
