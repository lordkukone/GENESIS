# Benchmark: 2 GPUs (i9) vs 2 GPUs (i7) vs 4 GPUs (los dos a la vez)
$exe = 'G:\GENESIS\src\backends\cuda\multi_gpu_rango.exe'
$N = 67108864

Write-Host '== solo i9 (5070 + 5060 Ti) =='
$tI9 = Measure-Command { & $exe 0 $N | Out-Null }
'   {0:N0} ms' -f $tI9.TotalMilliseconds

Write-Host '== solo i7 (2x 2080 Ti) =='
$tI7 = Measure-Command {
    Invoke-Command -ComputerName 192.168.50.2 -ScriptBlock { param($n) & 'H:\pinokio\multi_gpu_rango.exe' 0 $n } -ArgumentList $N -ErrorAction SilentlyContinue | Out-Null
}
'   {0:N0} ms  (incluye el viaje por LAN)' -f $tI7.TotalMilliseconds

Write-Host '== los 2 a la vez (4 GPUs en paralelo) =='
$job = Start-Job { Invoke-Command -ComputerName 192.168.50.2 -ScriptBlock { param($n) & 'H:\pinokio\multi_gpu_rango.exe' 0 $n } -ArgumentList $N -ErrorAction SilentlyContinue }
$tTodo = Measure-Command { & $exe 0 $N | Out-Null }
$rem = Receive-Job $job -Wait -AutoRemoveJob
'   {0:N0} ms (i9 medido; i7 en paralelo dio {1})' -f $tTodo.TotalMilliseconds, ($rem | Out-String).Trim()

''
'RESUMEN:'
'   i9 solo ......... {0:N0} ms' -f $tI9.TotalMilliseconds
'   i7 solo ......... {0:N0} ms' -f $tI7.TotalMilliseconds
'   4 GPUs a la vez . {0:N0} ms  (el tiempo del que manda)' -f $tTodo.TotalMilliseconds
