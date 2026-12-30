# Benchmark: 2 GPUs (i9) vs 2 GPUs (i7) vs 4 GPUs (los dos a la vez)
# El host y el ejecutable remotos se configuran por entorno:
#   GENESIS_4GPU_HOST  nombre o IP del equipo remoto
#   GENESIS_4GPU_EXE   ruta del ejecutable en el equipo remoto
$exe = Join-Path $PSScriptRoot '..\src\backends\cuda\multi_gpu_rango.exe'
$remoto = $env:GENESIS_4GPU_HOST
$exeRemoto = $env:GENESIS_4GPU_EXE
if (-not $remoto -or -not $exeRemoto) {
    Write-Error 'Defina GENESIS_4GPU_HOST y GENESIS_4GPU_EXE para el benchmark remoto'
    exit 1
}
$N = 67108864

Write-Host '== solo i9 (5070 + 5060 Ti) =='
$tI9 = Measure-Command { & $exe 0 $N | Out-Null }
'   {0:N0} ms' -f $tI9.TotalMilliseconds

Write-Host '== solo i7 (2x 2080 Ti) =='
$tI7 = Measure-Command {
    Invoke-Command -ComputerName $remoto -ScriptBlock { param($n, $bin) & $bin 0 $n } -ArgumentList $N, $exeRemoto -ErrorAction SilentlyContinue | Out-Null
}
'   {0:N0} ms  (incluye el viaje por LAN)' -f $tI7.TotalMilliseconds

Write-Host '== los 2 a la vez (4 GPUs en paralelo) =='
$job = Start-Job { param($h, $n, $bin) Invoke-Command -ComputerName $h -ScriptBlock { param($m, $b) & $b 0 $m } -ArgumentList $n, $bin -ErrorAction SilentlyContinue } -ArgumentList $remoto, $N, $exeRemoto
$tTodo = Measure-Command { & $exe 0 $N | Out-Null }
$rem = Receive-Job $job -Wait -AutoRemoveJob
'   {0:N0} ms (i9 medido; i7 en paralelo dio {1})' -f $tTodo.TotalMilliseconds, ($rem | Out-String).Trim()

''
'RESUMEN:'
'   i9 solo ......... {0:N0} ms' -f $tI9.TotalMilliseconds
'   i7 solo ......... {0:N0} ms' -f $tI7.TotalMilliseconds
'   4 GPUs a la vez . {0:N0} ms  (el tiempo del que manda)' -f $tTodo.TotalMilliseconds
