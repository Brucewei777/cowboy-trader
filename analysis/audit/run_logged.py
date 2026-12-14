"""Wrap an audit script: mirror stdout/stderr to the console and to a UTF-8 log.

Usage:  python run_logged.py <script.py> <log.txt>
"""
import runpy
import sys


class Tee:
    def __init__(self, *streams):
        self.streams = streams

    def write(self, s):
        for st in self.streams:
            try:
                st.write(s)
            except Exception:
                pass
        return len(s)

    def flush(self):
        for st in self.streams:
            try:
                st.flush()
            except Exception:
                pass


script, log = sys.argv[1], sys.argv[2]
f = open(log, "w", encoding="utf-8", newline="")
sys.stdout = Tee(sys.__stdout__, f)
sys.stderr = Tee(sys.__stderr__, f)
sys.argv = [script]
runpy.run_path(script, run_name="__main__")
f.flush()
