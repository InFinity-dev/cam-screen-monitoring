' run_gui.bat을 콘솔 창 깜빡임(flash) 없이 완전히 숨김 상태로 실행한다.
' 바탕화면 바로가기는 run_gui.bat 대신 이 파일을 가리키게 하면 더 깔끔하다.
Dim fso, shell, scriptDir
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
shell.Run """" & scriptDir & "\run_gui.bat" & """", 0, False
