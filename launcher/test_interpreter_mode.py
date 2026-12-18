"""The exe's interpreter mode (`YGO-Rogue-Launcher.exe -c code` / `script.py`): errors reach the log, not a window."""
import contextlib, io, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import ygo_launcher


class InterpreterMode(unittest.TestCase):
    def run_code(self, code):
        err, argv, path = io.StringIO(), sys.argv[:], sys.path[:]
        try:
            with contextlib.redirect_stderr(err):
                return ygo_launcher.interpreter_mode(['exe', '-c', code]), err.getvalue()
        finally:
            sys.argv, sys.path[:] = argv, path

    def test_error_prints_traceback_and_returns_1(self):
        code, err = self.run_code('raise ValueError("build broke")')
        self.assertEqual(code, 1)
        self.assertIn('ValueError: build broke', err)

    def test_success_returns_0(self):
        self.assertEqual(self.run_code('x = 1')[0], 0)

    def test_system_exit_passes_through(self):
        with self.assertRaises(SystemExit) as cm:
            self.run_code('raise SystemExit("bye")')
        self.assertEqual(str(cm.exception), 'bye')

    def test_no_args_is_the_gui(self):
        self.assertIsNone(ygo_launcher.interpreter_mode(['exe']))


if __name__ == '__main__':
    unittest.main()
