"""Tests for the hook scripts. Run with: python3 -m unittest discover tests"""

import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent


def load(tool, hooks_dir):
    """Load a copy of the script in its own folder, so that it logs there."""
    script = hooks_dir / "scripts" / "hooks.py"
    script.parent.mkdir(parents=True)
    shutil.copy(ROOT / tool / "hooks" / "scripts" / "hooks.py", script)
    spec = importlib.util.spec_from_file_location(f"hooks_{tool[1:]}", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class HooksTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dirs = {tool: Path(folder.name) / tool for tool in (".claude", ".codex")}
        self.modules = {tool: load(tool, path) for tool, path in self.dirs.items()}

    def test_log_holds_one_json_object_per_line(self):
        for tool, module in self.modules.items():
            with self.subTest(tool=tool), mock.patch.object(module, "is_logging_disabled", return_value=False):
                for message in ("first\nline", "second"):
                    module.log_hook_data({"last_assistant_message": message})
                lines = (self.dirs[tool] / "logs" / "hooks-log.jsonl").read_text(encoding="utf-8").splitlines()
                self.assertEqual([json.loads(line)["last_assistant_message"] for line in lines], ["first\nline", "second"])

    def test_player_only_gets_a_format_it_can_play(self):
        for tool, module in self.modules.items():
            sounds = self.dirs[tool] / "sounds" / "stop"
            sounds.mkdir(parents=True)
            for player, extension in (("aplay", ".wav"), ("mpg123", ".mp3"), ("afplay", ".wav")):
                for other in (".wav", ".mp3"):
                    (sounds / f"stop{other}").touch()
                with self.subTest(tool=tool, player=player), \
                        mock.patch.object(module, "get_audio_player", return_value=[player]), \
                        mock.patch.object(module.subprocess, "Popen") as popen:
                    self.assertTrue(module.play_sound("stop"))
                    self.assertEqual(popen.call_args.args[0], [player, str(sounds / f"stop{extension}")])

    def test_git_commits_are_recognized(self):
        detect = self.modules[".claude"].detect_bash_command_sound
        for command in ("git commit -m x", "cd a && git commit", 'git -C "my repo" commit', "git -c user.name=x --no-pager commit"):
            self.assertEqual(detect(command), "pretooluse-git-committing", command)
        for command in ("git commit-tree HEAD", "git log commit", "legit commit", "git status"):
            self.assertIsNone(detect(command), command)


if __name__ == "__main__":
    unittest.main()
