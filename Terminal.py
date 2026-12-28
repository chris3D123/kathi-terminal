"""Start KATHI:  python Terminal.py"""
import sys
import traceback

from kathi.app import main

if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception:
        # a double-clicked program closes its window at once, so wait here
        if getattr(sys, 'frozen', False) and len(sys.argv) == 1:
            traceback.print_exc()
            input('KATHI crashed. Press Enter to close.')
        raise
