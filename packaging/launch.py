"""Program entry of the installed application."""

import multiprocessing

from sermon_editor.cli import main

if __name__ == "__main__":
    # Helper processes of the libraries start this same program. This lets them run, and not the application.
    multiprocessing.freeze_support()
    main()
