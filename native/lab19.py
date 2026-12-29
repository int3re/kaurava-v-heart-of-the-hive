"""One locked workspace shared by offline native diagnostics on Windows.

The PowerShell owner keeps this process's stdin open for the duration of a
single check or a batch. EOF or an exception cancels publication and releases
the workspace after surviving tools release their inherited handle. Never
take cleanup paths from the client.
"""
import base64
from contextlib import contextmanager
import json
import os
from pathlib import Path
import sys
import time

HERE = Path(__file__).absolute().parent
sys.path.insert(0, str(HERE.parent))
import child19
import workspace19 as work

BATCH = ("network19", "menu28", "kronus29", "scene30")
PROGRAM = {
    "checks": "checks.exe",
    "host17": "peer17.exe",
    "network19": "loop19.exe",
    "menu28": "menu28check.exe",
    "kronus29": "kronus29.exe",
    "scene30": "scene30.exe",
}
# Diagnostics intended for use outside the build. Never publish obj, generated
# headers, SDK inputs, private recordings, temporary drivers or partial builds.
FILES = {
    "checks": (),
    "host17": ("checks.exe",),
    "network19": (
        "K5Session.lib", "K5Campaign.lib", "K5Brood.scar", "K5Control20.scar",
        "K5Points23.scar", "test_world20.lua", "test_points23.lua",
        *(f"board{site}.svg" for site in range(31, 36)),
        *(f"board34-{name}.svg" for name in ("full", "empty", "last")),
        *(f"field26-{site}.svg" for site in range(36)), "field26-scene.svg",
    ),
    "menu28": (
        "K5Menu28.lib",
        *(f"previews/{role}{mode}28.png" for role in ("guest", "host")
          for mode in ("", "-confirm")),
    ),
    "kronus29": (),
    "scene30": (
        "K5Scene30.lib", "K5Brood.scar", "K5Control20.scar", "K5Points23.scar",
        "test_world20.lua", "test_points23.lua",
        *(f"scene30-{label}.png" for label in ("idle", "moving", "settled")),
    ),
}


def inputs(paths):
    if not isinstance(paths, list) or not all(isinstance(p, str) and p for p in paths):
        raise ValueError("Invalid input paths")
    roots = {HERE.parent.resolve(strict=True)}
    for item in paths:
        path = Path(item)
        if not path.is_absolute():
            raise ValueError("Inputs must be absolute")
        path = path.resolve(strict=True)
        roots.add(path if path.is_dir() else path.parent)
    return roots


def protect(root, destination, protected):
    # Check before workspace19 can recover a previously interrupted job.
    for source in protected:
        if root.is_relative_to(source) or source.is_relative_to(root / "temp"):
            raise ValueError(f"Native test workspace overlaps an input: {source}")
        if destination and destination.is_relative_to(source):
            raise ValueError(f"Export overlaps an input: {source}")


def checked_destination(root, raw):
    if not raw:
        return None
    target = work._absolute(raw)
    if os.path.lexists(target):
        raise FileExistsError(f"Choose a new diagnostic directory: {target}")
    if not target.parent.is_dir():
        raise FileNotFoundError(f"Create the export parent first: {target.parent}")
    if target.drive.lower() != root.drive.lower():
        raise ValueError("Export to the same volume as K5_WORK_ROOT")
    if target.is_relative_to(root) and target.relative_to(root).parts[0].lower() in {
            "temp", "locks", "current", "resources", "previous"}:
        raise ValueError("Choose a destination outside reserved work directories")
    return target


def paths(root, folder):
    # The helper only creates direct children of the live, checked session.
    work._verify(folder.parent, root)
    work._simple(folder)
    if folder != root / "temp/native/files":
        raise RuntimeError("Unexpected native workspace")
    return folder


def export(root, folder, stages, destination, batch):
    paths(root, folder)
    if destination is None:
        return
    target = checked_destination(root, destination)
    package = folder / "publish"
    package.mkdir()
    for name in stages:
        src = folder / name
        work._simple(src)
        dest = package / name if batch else package
        if batch:
            dest.mkdir()
        for relative in (PROGRAM[name], *FILES[name]):
            member = src / relative
            if member.parent != src:
                if not os.path.lexists(member.parent):
                    continue
                work._simple(member.parent)
            if not os.path.lexists(member) and relative != PROGRAM[name]:
                continue
            work._simple(member, directory=False)
            output = dest / relative
            if output.parent != dest:
                output.parent.mkdir(exist_ok=True)
            member.rename(output)
    paths(root, folder)
    checked_destination(root, target)
    # Windows rename refuses any existing destination. No merge or overwrite.
    package.rename(target)


def receive(stream):
    line = stream.readline(262145)
    if not line:
        return None
    if len(line) > 262144 or not line.endswith(b"\n"):
        raise ValueError("Oversized or incomplete job request")
    data = json.loads(base64.b64decode(line.strip(), validate=True))
    if not isinstance(data, dict):
        raise ValueError("Bad native job request")
    return data


def reply(stream, **fields):
    stream.write(json.dumps(fields, ensure_ascii=True) + "\n")
    stream.flush()


def check_held(folder):
    try:
        child19.ensure_idle(folder)
    except child19.Busy:
        return
    raise RuntimeError("Missing native tool lease")


@contextmanager
def tool_lease(folder, out, requested):
    # PowerShell and every foreground native invocation inherit a handle to
    # this marker. workspace19 inspects it even if this worker itself died.
    # Low-level protocol fixtures that launch no native tools need no lease.
    if not requested:
        yield None
        return
    if os.name != "nt":
        raise OSError("Native tool leases require Windows")
    marker = child19._path(folder)
    # A worker killed halfway through the stamp may leave a disposable temp
    # file, but must never leave a half-formed lease that blocks all recovery.
    pending = marker.with_name(marker.name + ".pending")
    with pending.open("xb") as file:
        file.write(child19._stamp(pending))
        file.flush()
        os.fsync(file.fileno())
    pending.rename(marker)
    child19.ensure_idle(folder)
    try:
        yield marker
    except Exception:
        # A caller blocked in ReadLine must be told to close its own handle
        # before this worker can wait for any remaining child processes.
        try:
            reply(out, failed=True)
        except OSError:
            pass
        raise
    finally:
        deadline = time.monotonic() + 30
        while True:
            try:
                child19.ensure_idle(folder)
                break
            except child19.Busy:
                # Never kill a process. If it is still running, workspace19
                # will also refuse cleanup or re-use until the lease expires.
                if time.monotonic() >= deadline:
                    raise
                time.sleep(.05)


def serve(stream, out):
    request = receive(stream)
    if not request:
        raise ValueError("Missing job declaration")
    kind = request["name"]
    if kind != "all" and kind not in PROGRAM:
        raise ValueError("Unknown native test")
    expected = BATCH if kind == "all" else (kind,)
    protected = inputs(request["protected"])
    root = work.root()
    destination = checked_destination(root, request.get("output"))
    protect(root, destination, protected)
    with work.session("native") as folder, tool_lease(folder, out, request.get("lease") is True) as lease:
        paths(root, folder)
        reply(out, ready=str(folder), lease=str(lease) if lease else "")
        done = []
        while True:
            message = receive(stream)
            if message is None:  # PowerShell error, cancellation or closed pipe
                return
            if message.get("commit") is True:
                if tuple(done) != expected:
                    raise RuntimeError("Incomplete native test run")
                child19.ensure_idle(folder)
                export(root, folder, done, destination, kind == "all")
                break
            name = message["step"]
            if len(done) >= len(expected) or name != expected[len(done)]:
                raise RuntimeError("Unknown, duplicated or out-of-order native test")
            protect(root, destination, inputs(message["protected"]))
            paths(root, folder)
            if lease:
                check_held(folder)
            stage = folder / name
            stage.mkdir()
            done.append(name)
            reply(out, path=str(stage))
    reply(out, complete=True)


if __name__ == "__main__":
    try:
        serve(sys.stdin.buffer, sys.stdout)
    except (OSError, RuntimeError, TypeError, KeyError, ValueError) as error:
        print("Native workspace:", ascii(str(error)), file=sys.stderr)
        raise SystemExit(1)
