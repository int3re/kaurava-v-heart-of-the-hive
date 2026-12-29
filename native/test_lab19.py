"""Miniature offline lifecycle tests. No compiler, game, SDK or real saves."""
import base64
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

import lab19 as lab
import child19
from lab19 import work

FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def require(condition, reason):
    if not condition:
        raise AssertionError(reason)


def send(child, request):
    child.stdin.write(base64.b64encode(json.dumps(request).encode()) + b"\n")
    child.stdin.flush()
    reply = child.stdout.readline()
    return json.loads(reply) if reply else None


@contextmanager
def worker(root, expected=0):
    env = dict(os.environ, K5_WORK_ROOT=str(root), PYTHONDONTWRITEBYTECODE="1")
    child = subprocess.Popen([sys.executable, "-B", "-I", "-S", str(lab.HERE / "lab19.py")],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, env=env, creationflags=FLAGS)
    try:
        yield child
        child.stdin.close()
        status = child.wait(10)
        require(status == expected, f"Unexpected workspace exit {status}: {child.stderr.read()!r}")
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(10)
        for stream in (child.stdin, child.stdout, child.stderr):
            stream.close()


def open_job(child, name, protected, target=None):
    return send(child, dict(name=name, protected=[str(protected)],
                            output=str(target) if target else ""))


def sample(child, name, protected):
    response = send(child, dict(step=name, protected=[str(protected)]))
    folder = Path(response["path"])
    for filename in (lab.PROGRAM[name], "scratch.obj", "generated.hpp", "private.sav",
                     "other.exe", "lua51.lib"):
        (folder / filename).write_bytes(b"sample")
    return folder


def test_protocol(root, top, private):
    job = root / "temp/native"
    # Missing commit or abrupt closure never publishes.
    target = top / "cancelled"
    with worker(root) as child:
        open_job(child, "network19", private, target)
        sample(child, "network19", private)
        with worker(root, 1) as busy:
            require(not open_job(busy, "network19", private), "Second writer accepted")
    require(not job.exists() and not target.exists(), "EOF left files")
    with worker(root, 1) as child:
        open_job(child, "all", private, target)
        sample(child, "network19", private)
        require(not send(child, {"commit": True}), "Committed partial batch")
    require(not job.exists() and not target.exists(), "Incomplete batch left output")
    with worker(root, 1) as child:
        open_job(child, "all", private)
        require(not send(child, {"step": "menu28", "protected": []}), "Out-of-order run")
    if os.name == "nt":
        with worker(root, 1) as child:
            offer = send(child, dict(name="checks", protected=[str(private)], lease=True))
            require(Path(offer["lease"]) == job / "files/.k5-child", "Unexpected lease path")
            failure = send(child, {"step": "checks", "protected": []})
            require(failure == {"failed": True}, "Stage opened before lease acquisition")
        require(not job.exists(), "Unclaimed lease not cleaned")
        with worker(root, 1) as child:
            offer = send(child, dict(name="checks", protected=[str(private)], lease=True, output=str(target)))
            with Path(offer["lease"]).open("rb"):
                sample(child, "checks", private)
                require(send(child, {"commit": True}) == {"failed": True}, "Active job exported")
        require(not job.exists() and not target.exists(), "Rejected export leaked files")
    with worker(root, 1) as child:
        open_job(child, "menu28", private, target)
        sample(child, "menu28", private)
        target.mkdir()
        (target / "unrelated").write_bytes(b"keep")
        require(not send(child, {"commit": True}), "Accepted a changed destination")
    require((target / "unrelated").read_bytes() == b"keep", "Changed existing output")
    for unsafe in (private / "new", target, root / "temp/new",
                   lab.HERE / "new", root / "current/new", root / "locks/new"):
        with worker(root, 1) as child:
            require(not open_job(child, "checks", private, unsafe), "Unsafe export accepted")
    for request in ("checks", "host17", "all"):
        target = top / ("Отчёт " + request)
        steps = lab.BATCH if request == "all" else (request,)
        with worker(root) as child:
            open_job(child, request, private, target)
            for step in steps:
                path = sample(child, step, private)
                require(path.parent == job / "files", "Wrong session")
                if step == "network19":
                    (path / "board34-full.svg").write_bytes(b"svg")
                    (path / "field26-0.svg").write_bytes(b"svg")
                if step == "menu28":
                    (path / "previews").mkdir()
                    (path / "previews/guest-confirm28.png").write_bytes(b"png")
                if step == "scene30":
                    (path / "scene30-idle.png").write_bytes(b"png")
                require(not target.exists(), "Premature export")
            require(send(child, {"commit": True}) == {"complete": True}, "Missing commit")
        for step in steps:
            directory = target / step if request == "all" else target
            produced = {p.relative_to(directory).as_posix() for p in directory.rglob("*") if p.is_file()}
            allowed = {lab.PROGRAM[step], *lab.FILES[step]}
            require(lab.PROGRAM[step] in produced and produced <= allowed, "Unexpected file export")
        require(not job.exists(), "Successful job not cleaned")
    require((target / "menu28/previews/guest-confirm28.png").read_bytes() == b"png", "No preview")
    require((target / "network19/board34-full.svg").is_file(), "No boards")
    require((target / "network19/field26-0.svg").is_file(), "No fields")
    require((target / "scene30/scene30-idle.png").is_file(), "No frame")

    # Terminate only the tiny Python worker created here. Simulate a power loss.
    orphan_code = 1 if os.name == "nt" else -9
    with worker(root, orphan_code) as child:
        open_job(child, "host17", private)
        sample(child, "host17", private)
        (job / "files/.k5-child.pending").write_bytes(b"partial stamp")
        child.kill()
    require((job / ".session").exists(), "Abrupt exit did not leave the intended sample")
    with worker(root) as child:
        open_job(child, "host17", private)
        require(not any((job / "files").iterdir()), "Stale file tree was reused")
        sample(child, "host17", private)
        require(send(child, {"commit": True})["complete"], "Failed default run")
    require(not job.exists(), "Recovery leaked files")


def test_powershell(root, top, private):
    shell = shutil.which("pwsh") or shutil.which("powershell")
    if not shell:
        raise RuntimeError("PowerShell required for test_lab19.py")
    lab_path = lab.HERE / "lab19.ps1"
    env = dict(os.environ, K5_WORK_ROOT=str(root), LAB_SOURCE=str(lab_path), LAB_INPUT=str(private),
               LAB_OUT=str(top / "Стенд с пробелами"), TEMP=str(top), TMP=str(top), TMPDIR=str(top))
    command = r"""
$ErrorActionPreference='Stop'
. $env:LAB_SOURCE
$before=@($env:TEMP,$env:TMP,$env:TMPDIR,$env:PYTHONDONTWRITEBYTECODE) -join '|'
$job=Join-Path $env:K5_WORK_ROOT 'temp/native'
try {
    Invoke-K5Native19 -Name 'menu28' -Protected @($env:LAB_INPUT) -Output $env:LAB_OUT -Run {
        param($lab)
        if((Split-Path -Parent $lab) -ne $env:TEMP){throw 'Wrong compiler TEMP'}
        [IO.File]::WriteAllText("$lab/scratch.obj",'temporary')
        throw 'Simulated compiler failure'
    }
    throw 'Error ignored'
} catch {
    if($_.Exception.Message -ne 'Simulated compiler failure'){throw}
}
if((Test-Path -LiteralPath $env:LAB_OUT) -or (Test-Path -LiteralPath $job)){throw 'Failure leaked output'}
$jobs=[ordered]@{'network19'='loop19';'menu28'='menu28check';'kronus29'='kronus29';'scene30'='scene30'}
$K5NativeGroup19 = Open-K5Native19 -Name 'all' -Output $env:LAB_OUT -Protected @($env:LAB_INPUT)
$success=$false
try {
    foreach($check in $jobs.Keys){
        & {
            . $env:LAB_SOURCE
            Invoke-K5Native19 -Name $check -Protected @($env:LAB_INPUT) -Run {
                param($folder)
                if((Split-Path -Parent $folder) -ne $env:TEMP){throw 'Wrong batch directory'}
                [IO.File]::WriteAllText("$folder/$($jobs[$check]).exe",'sample')
                [IO.File]::WriteAllText("$folder/file.obj",'temporary')
            }
        }
    }
    $success=$true
} finally {
    Close-K5Native19 $K5NativeGroup19 -Publish:$success
}
if(Test-Path -LiteralPath $job){throw 'Batch leaked workspace'}
if((@($env:TEMP,$env:TMP,$env:TMPDIR,$env:PYTHONDONTWRITEBYTECODE) -join '|') -ne $before){throw 'Environment changed'}
"""
    args = [shell, "-NoProfile", "-NoLogo", "-NonInteractive", "-EncodedCommand",
            base64.b64encode(command.encode("utf-16le")).decode("ascii")]
    proc = subprocess.run(args, cwd=top, env=env, stdin=subprocess.DEVNULL,
                          capture_output=True, timeout=40, creationflags=FLAGS)
    require(not proc.returncode, f"PowerShell lifecycle failed: {proc.stderr!r}")
    target = Path(env["LAB_OUT"])
    actual = sorted(p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file())
    require(actual == sorted(f"{key}/{lab.PROGRAM[key]}" for key in lab.BATCH), "Wrong shell export")


def test_survivor(root, top, private, *, lose_worker):
    """Kill our tiny shell only. The foreground child must finish safely."""
    if os.name != "nt":
        return
    shell = shutil.which("pwsh") or shutil.which("powershell")
    home = top / ("lost-worker" if lose_worker else "lost-shell")
    home.mkdir()
    target = home / "unexpected-export"
    slot = root / "temp/native"
    script = home / "tool.py"
    script.write_text(r"""
import os
from pathlib import Path
import time
home = Path(__file__).parent
stage = Path(os.environ["TEMP"]) / "menu28"
(stage / "before.obj").write_bytes(b"before")
(home / "alive").touch()
for _ in range(600):
    if (home / "release").exists():
        break
    time.sleep(.025)
else:
    raise TimeoutError("Test parent stopped")
(stage / "after.obj").write_bytes(b"after")
(home / "finished").touch()
""", encoding="ascii")
    env = dict(os.environ, K5_WORK_ROOT=str(root), LAB_SOURCE=str(lab.HERE / "lab19.ps1"),
               LAB_INPUT=str(private), LAB_TARGET=str(target), LAB_COMMAND=sys.executable,
               LAB_TOOL=str(script), LAB_LOSE=str(int(lose_worker)), TEMP=str(top), TMP=str(top), TMPDIR=str(top))
    command = r"""
$ErrorActionPreference='Stop'
. $env:LAB_SOURCE
Invoke-K5Native19 -Name 'menu28' -Protected @($env:LAB_INPUT) -Output $env:LAB_TARGET -Run {
    param([string]$stage)
    if ($env:LAB_LOSE -eq '1') {
        # Only the workspace worker created for this synthetic stage.
        $handle19.Process.Kill()
        $handle19.Process.WaitForExit()
    }
    & $env:LAB_COMMAND -B -I -S $env:LAB_TOOL
}
"""
    args = [shell, "-NoProfile", "-NoLogo", "-NonInteractive", "-EncodedCommand",
            base64.b64encode(command.encode("utf-16le")).decode("ascii")]
    proc = subprocess.Popen(args, cwd=home, env=env, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=FLAGS)
    try:
        for _ in range(400):
            if (home / "alive").exists() or proc.poll() is not None:
                break
            time.sleep(.025)
        require((home / "alive").exists() and proc.poll() is None, "Tiny tool never started")
        proc.kill()
        proc.wait(10)
        try:
            child19.ensure_idle(slot / "files")
        except child19.Busy:
            pass
        else:
            raise AssertionError("Surviving tool lost its inherited lease")
        with worker(root, 1) as busy:
            require(not open_job(busy, "menu28", private), "Workspace reused under live child")
        require((slot / "files/menu28/before.obj").read_bytes() == b"before", "Live input erased")
    finally:
        (home / "release").touch()
        if proc.poll() is None:
            proc.wait(20)
        _, error = proc.communicate(timeout=20)
    require((home / "finished").exists(), f"Child could not finish: {error!r}")
    if lose_worker:
        require((slot / "files/menu28/after.obj").read_bytes() == b"after", "Abandoned files changed")
        with worker(root) as recover:
            require(open_job(recover, "menu28", private), "Recovery refused after child exit")
            require(not (slot / "files/menu28").exists(), "Interrupted stage leaked into next run")
    require(not slot.exists() and not target.exists(), "Shell failure published or leaked files")


def test_batch_entry(root, top, private):
    """Keep the real parameter lists and dispatcher. Stand in only for MSVC."""
    fake = top / "mock native"
    fake.mkdir()
    shutil.copyfile(lab.HERE / "check-all19.ps1", fake / "check-all19.ps1")
    (fake / "lab19.ps1").write_text(". $env:LAB_SOURCE\n", encoding="ascii")
    for step in lab.BATCH:
        name = f"check-{step}.ps1"
        script = (lab.HERE / name).read_text("utf8")
        parameters = script[:script.index("$ErrorActionPreference=")]
        probe = r"""
$ErrorActionPreference='Stop'
. $env:LAB_SOURCE
if($env:FAIL_STEP -eq 'JOB'){throw 'Simulated middle step failure'}
Invoke-K5Native19 -Name 'JOB' -Protected @($env:LAB_INPUT) -Output $Output -Run {
    param([string]$lab)
    if((Split-Path -Parent $lab) -ne $env:TEMP){throw 'Wrong batch scratch path'}
    [IO.File]::WriteAllText("$lab/PROGRAM",'probe')
    [IO.File]::WriteAllText("$lab/intermediate.obj",'probe')
}
"""
        (fake / name).write_text(parameters + probe.replace("JOB", step).replace("PROGRAM", lab.PROGRAM[step]),
                                 encoding="utf8")
    target = top / "final"
    env = dict(os.environ, K5_WORK_ROOT=str(root), LAB_SOURCE=str(lab.HERE / "lab19.ps1"),
               LAB_INPUT=str(private), TEMP=str(top), TMP=str(top), TMPDIR=str(top))
    shell = shutil.which("pwsh") or shutil.which("powershell")
    args = [shell, "-NoProfile", "-NoLogo", "-NonInteractive", "-File", str(fake / "check-all19.ps1")]
    for key in ("SdkRoot", "OwnershipRoot", "LuaSource", "GameDirectory", "StagedData",
                "DependencyMods", "MapDirectory"):
        args += ["-" + key, str(private)]
    args += ["-Build", "a" * 64, "-Rounds", "2", "-Mutations", "-Output", str(target)]
    for fail in ("kronus29", ""):
        result = subprocess.run(args, cwd=top, env=dict(env, FAIL_STEP=fail), stdin=subprocess.DEVNULL,
                                capture_output=True, timeout=30, creationflags=FLAGS)
        require(bool(result.returncode) == bool(fail), f"Unexpected batch result: {result.stderr!r}")
        require(target.exists() == (not fail), "Wrong batch publication")
        require(not (root / "temp/native").exists(), "Batch leaked scratch files")
    actual = sorted(p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file())
    require(actual == sorted(f"{key}/{lab.PROGRAM[key]}" for key in lab.BATCH), "Batch entry lost output")


if __name__ == "__main__":
    with work.session("native-tests") as top:
        private = top / "Защищённые ресурсы"
        private.mkdir()
        keep = private / "keep.sav"
        keep.write_bytes(b"untouched")
        root = work.initialize(top / "Работа")
        test_protocol(root, top, private)
        test_powershell(root, top, private)
        test_survivor(root, top, private, lose_worker=False)
        test_survivor(root, top, private, lose_worker=True)
        test_batch_entry(root, top, private)
        require(list(private.iterdir()) == [keep] and keep.read_bytes() == b"untouched", "Input modified")
    print("NATIVE LAB OK lock, EOF, abort, surviving tool, stale recovery, atomic export, PowerShell batch, temp restoration")
