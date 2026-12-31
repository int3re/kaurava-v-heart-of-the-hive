# Common lifetime for native test tools. Dot-source from check*.ps1.
# The four jobs in check-all19 share one process and thus one compiler
# environment. Entering DevShell repeatedly can overflow cmd's line limit.
function Initialize-K5Compiler19 {
    $batch = Get-Variable -Name K5NativeGroup19 -ValueOnly -ErrorAction SilentlyContinue
    if ($batch -and $batch['Compiler19']) {
        $current = (Get-Command cl.exe -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
        if ($current -ne $batch['Compiler19']) { throw 'MSVC path changed between native checks' }
        return
    }
    $vswhere=Join-Path ([Environment]::GetFolderPath('ProgramFilesX86')) 'Microsoft Visual Studio\Installer\vswhere.exe'
    $vs=& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
    if(!$vs){throw 'MSVC x64 required'}
    Import-Module (Join-Path $vs 'Common7\Tools\Microsoft.VisualStudio.DevShell.dll')
    Enter-VsDevShell -VsInstallPath $vs -SkipAutomaticLocation -DevCmdArguments '-arch=x64 -host_arch=x64' | Out-Null
    $compiler = (Get-Command cl.exe -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
    if (!$compiler -or $env:VSCMD_ARG_TGT_ARCH -ne 'x64') { throw 'MSVC x64 environment unavailable' }
    if ($batch) { $batch['Compiler19'] = $compiler }
}

function Send-K5Native19 {
    param([Diagnostics.Process]$Worker, [hashtable]$Request)
    $raw = ConvertTo-Json -InputObject $Request -Depth 4 -Compress
    $encoded = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($raw))
    $Worker.StandardInput.WriteLine($encoded)
    $Worker.StandardInput.Flush()
    $line = $Worker.StandardOutput.ReadLine()
    if (!$line) { throw 'Native workspace stopped. Check K5_WORK_ROOT and the preceding error.' }
    ConvertFrom-Json -InputObject $line
}

function Close-K5Native19 {
    param([hashtable]$Handle, [switch]$Publish)
    $worker = $Handle.Process
    try {
        # A compiler that outlives this shell keeps its own inherited handle.
        # Release only our copy before the worker checks the commit or EOF.
        if ($Handle.Lease) { $Handle.Lease.Dispose() }
        if ($Publish) {
            $reply = Send-K5Native19 $worker @{commit=$true}
            if (!$reply.complete) { throw 'Native workspace did not finish publishing' }
        }
    } finally {
        try {
            # EOF aborts publication but still leaves the Python context normally.
            $worker.StandardInput.Close()
            $worker.WaitForExit()
            if ($worker.ExitCode -ne 0) { throw 'Native workspace failed. Inspect the error above.' }
        } finally {
            foreach ($key in $Handle.Environment.Keys) {
                [Environment]::SetEnvironmentVariable($key,$Handle.Environment[$key],'Process')
            }
            $worker.Dispose()
        }
    }
}

function Open-K5Native19 {
    param([string]$Name,[string]$Output,[string[]]$Protected)
    if (!$env:K5_WORK_ROOT) { throw 'Set K5_WORK_ROOT and run python -B workspace19.py init once.' }
    $target = ''
    if ($Output) {
        $target = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Output)
    }
    $info = [Diagnostics.ProcessStartInfo]::new()
    $info.FileName = (Get-Command python -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
    $info.Arguments = '-B -I -S "' + (Join-Path $PSScriptRoot 'lab19.py') + '"'
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.RedirectStandardInput = $true
    $info.RedirectStandardOutput = $true
    $job = @{Process=[Diagnostics.Process]::Start($info); Environment=@{}; Name=$Name; Lease=$null}
    try {
        $reply = Send-K5Native19 $job.Process @{name=$Name;output=$target;protected=@($Protected);lease=$true}
        if (!$reply.ready -or $reply.lease -ne (Join-Path $reply.ready '.k5-child')) {
            throw 'Native workspace is unavailable'
        }
        # Open after the worker starts so it never inherits the lease itself.
        # Each ordinary & invocation inherits this exclusive Windows handle.
        $job.Lease = [IO.File]::Open($reply.lease, [IO.FileMode]::Open,
                                    [IO.FileAccess]::Read, [IO.FileShare]::Inheritable)
        foreach ($key in 'TEMP','TMP','TMPDIR','PYTHONDONTWRITEBYTECODE') {
            $job.Environment[$key]=[Environment]::GetEnvironmentVariable($key,'Process')
            $value = if ($key -eq 'PYTHONDONTWRITEBYTECODE') {'1'} else {$reply.ready}
            [Environment]::SetEnvironmentVariable($key,[string]$value,'Process')
        }
        return $job
    } catch {
        Close-K5Native19 $job
        throw
    }
}

function Invoke-K5Native19 {
    param([string]$Name,[string]$Output,[string[]]$Protected,[scriptblock]$Run)
    $handle19 = Get-Variable -Name K5NativeGroup19 -ValueOnly -ErrorAction SilentlyContinue
    $independent19 = $null -eq $handle19
    if ($independent19) {
        $handle19 = Open-K5Native19 $Name $Output $Protected
    } elseif ($Output -or $handle19.Name -ne 'all') {
        throw 'Only the batch owner may select an export directory'
    }
    $passed19 = $false
    try {
        $reply19 = Send-K5Native19 $handle19.Process @{step=$Name;protected=@($Protected)}
        if (!$reply19.path) { throw 'Missing test directory' }
        & $Run $reply19.path
        $passed19 = $true
    } finally {
        if ($independent19) {
            Close-K5Native19 $handle19 -Publish:$passed19
        }
    }
}
