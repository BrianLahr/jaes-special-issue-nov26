$cmd = "D:\brian\Python\.venv\Scripts\python.exe D:\brian\Python\jaes\prof\stop166.py"
$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{CommandLine=$cmd; CurrentDirectory="D:\brian\Python\jaes\prof"}
$r | Format-List ProcessId,ReturnValue
