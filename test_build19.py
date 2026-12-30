"""Tiny offline publication and recovery tests. No game or user profile."""
import json
import os
from pathlib import Path
from unittest import mock

import build19 as build
import workspace19 as work
from test_workspace19 import reject, require


def candidate(folder, data, label=build.LABEL):
    module = folder / build.MODULE
    (module / 'Mod/Data').mkdir(parents=True)
    (module / 'k5-build.txt').write_text(label, encoding='ascii')
    (module / (build.MODULE+'.module')).write_text('[global]', encoding='ascii')
    (module / 'Mod/Data/model.rgd').write_bytes(data)
    state = build.identity(module)
    (folder / build.STAMP).write_text(json.dumps(state), encoding='ascii')
    return state


def main():
    with work.session("publication-check") as raw:
        parent = work.initialize(raw / "isolated")
        active, old = parent / "current", parent / build.OLD
        with mock.patch.dict(os.environ, K5_WORK_ROOT=str(parent)):
            # The previous verified tree stays usable during an upgrade, but
            # the new builder must never publish an older candidate over it.
            previous = "0.19.1 preview"
            require(build.LABEL == "0.19.2 preview")
            with mock.patch.object(build, "LABEL", previous), work.session("build") as tmp:
                build.recover(parent, tmp)
                prior = candidate(tmp / "publish", b"prior", previous)
                require(build.promote(parent, tmp) == prior and not old.exists())
            require(build.verify_current() == prior)
            with work.session("build") as tmp:
                build.recover(parent, tmp)
                first = candidate(tmp / 'publish', b'first')
                require(build.promote(parent, tmp) == first)
                require(not old.exists())
                reject(build.verify_current, (work.Busy,))
            require(build.verify_current() == first)
            with work.session("build") as tmp:
                candidate(tmp / "publish", b"prior", previous)
                reject(lambda: build.promote(parent, tmp))
            require(build.verify_current() == first and not old.exists())
            with work.session("build") as tmp:
                copy = candidate(tmp / "publish", b"first")
                before = work._signature(active)
                require(build.promote(parent, tmp) == copy)
                require(before == work._signature(active))
            with work.session("build") as tmp:
                candidate(tmp / "publish", b"wrong version", "earlier")
                reject(lambda: build.promote(parent, tmp))
            with work.session("build") as tmp:
                candidate(tmp / "publish", b"changes")
                (tmp / "publish" / build.MODULE / "Mod/Data/model.rgd").write_bytes(b"edited")
                reject(lambda: build.promote(parent, tmp))
            require(build.verify_current() == first)
            try:
                with work.session("build") as tmp:
                    staged = tmp / "publish"
                    candidate(staged, b"fail")
                    rename = Path.rename
                    def interrupted(path, target):
                        if path == staged:
                            raise KeyboardInterrupt()
                        return rename(path, target)
                    with mock.patch.object(Path, 'rename', interrupted):
                        build.promote(parent, tmp)
            except KeyboardInterrupt:
                pass
            else:
                raise AssertionError("Simulated interruption missed")
            require(build.verify_current() == first and not old.exists())
            active.rename(old)
            reject(build.verify_current)
            require(old.exists() and not active.exists())
            with work.session("build") as tmp:
                build.recover(parent, tmp)
            require(build.verify_current() == first and not old.exists())
            second = candidate(old, b"previous")
            require(build.verify_current() == first and build.verify(old) == second)
            with work.session("build") as tmp:
                build.recover(parent, tmp)
                require(not old.exists() and not (parent / "temp/build-retired").exists())
                require(not list(tmp.iterdir()))
                third = candidate(tmp / "publish", b"third")
                require(build.promote(parent, tmp) == third)
            require(build.verify_current() == third and not old.exists())
            candidate(old, b"uncertain")
            save = old / build.MODULE / "Mod/Data/profile.cmp"
            save.write_bytes(b"protected")
            with work.session("build") as tmp:
                reject(lambda: build.recover(parent, tmp))
            require(save.read_bytes() == b"protected")
            require(build.verify_current() == third and not list((parent/'temp').iterdir()))
            print("PASS publish | upgrade, downgrade rejected, duplicate, version, changes, interrupted rename, "
                  "recovery, bounded rotation, read-only verify, active owner, protected save")


if __name__ == "__main__":
    main()
