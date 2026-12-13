"""A single exported preset enters History in place without borrowing the Quad Cortex."""

import sys as _sys, pathlib as _pathlib; _sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parent))
import isolated  # noqa: E402,F401
import hidden_tk  # noqa: E402,F401
from unittest.mock import patch

from lab.qc import versions
from lab.qc.sim import SimUnit
from lab.sound.sounds import Sound
from lab.tools.common import FileChoice
from support import DEFAULT_SIZE, SMALLEST_SIZE, PLEXI, V30, DeskCase, chain, inside


class ImportPresetTest(DeskCase):
    def imports(self):
        folder = self.studio.folder / "imports"
        folder.mkdir(exist_ok=True)
        return folder

    def picker(self):
        self.desk.choose_sounds("Presets")
        self.desk.toggle_preset_import()
        self.pump()
        return next(child for child in self.desk.tray.winfo_children() if isinstance(child, FileChoice))

    def test_an_export_enters_history_and_keeps_its_exact_bytes_while_the_phrase_plays(self):
        self.put("b", Sound("Playing", chain(PLEXI, V30), {"kind": "designed"}))
        self.studio.play("phrase")
        self.pump()
        sound = self.studio.state.b
        playing = self.studio.state.mode
        self.assertEqual(playing, "phrase")
        source = self.imports() / "Friday.pb"
        preset = SimUnit()._preset("Friday", [(PLEXI, {}), (V30, {})])
        raw = preset.SerializeToString()
        source.write_bytes(raw)
        picker = self.picker()
        for size in (DEFAULT_SIZE, SMALLEST_SIZE):
            self.resize(size)
            self.pump()
            self.assertTrue(picker.action.winfo_ismapped() and inside(picker.action, self.root))
        with patch.object(self.studio.host, "call", wraps=self.studio.host.call) as called:
            picker.list.selection_set(0)
            picker.action.invoke()
            self.pump()
            self.assertFalse({args.args[0] for args in called.call_args_list} & {"read", "show", "quiet", "present"})
        self.assertEqual(self.studio.state.b, sound)
        self.assertEqual(self.studio.state.mode, playing)
        self.assertEqual(self.desk.panel, "History")
        self.assertEqual(source.read_bytes(), raw)
        record, = versions.listed(self.studio.folder)
        self.assertEqual(record["name"], "Friday")
        self.assertEqual((self.studio.folder / "preset-versions" / (record["key"] + ".pb")).read_bytes(), raw)
        self.assertIn("Friday is in History", self.studio.state.status)

    def test_an_unreadable_export_leaves_the_chooser_open_and_adds_no_version(self):
        (self.imports() / "Broken.pb").write_bytes(b"unreadable")
        picker = self.picker()
        picker.list.selection_set(0)
        picker.action.invoke()
        self.pump()
        self.assertIn("Could not import Broken.pb", self.studio.state.status)
        self.assertEqual(versions.listed(self.studio.folder), [])
        self.assertTrue(self.desk.preset_import)
