"""K5 setup. Passing no options opens the only window. The optional switches
let a tester run the same checks from their Windows profile without a GUI.
"""
from pathlib import Path
import sys
import setup_core as api
import setup_gui

def main(args):
    if not args:
        setup_gui.main(api)
        return 0
    if args[0] not in ('--verify','--install') or len(args) not in (1,2,3):
        return 2
    action=args[0][2:]
    if action=='verify' and len(args)!=1:
        return 2
    try:
        game=Path(args[1]).absolute() if len(args)>1 else api.discover()
        cache=Path(args[2]).absolute() if len(args)==3 else None
        api.run(action,game,cache,lambda msg: None)
        return 0
    except Exception as exc:
        if sys.stderr:
            print(setup_gui.display_text(exc),file=sys.stderr)
        return 1

if __name__=="__main__":
    sys.exit(main(sys.argv[1:]))
