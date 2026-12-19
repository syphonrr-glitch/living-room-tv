"""No web pages or actual user profiles are opened by these tests."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock,patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
import config
import browsers
from commands import valid_action
from playback import SITES


class BrowserTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base=Path(self.temp.name)
        profile=patch.multiple(config,DATA=base,SETTINGS=base/"room.json")
        profile.start()
        self.addCleanup(profile.stop)
        self.launch=Mock()
        self.page=Mock()
        self.picker=browsers.BrowserChoice(self.page,self.launch)

    @patch("browsers.executable",side_effect=lambda value:"/apps/"+value if value else None)
    def test_each_app_and_shortcut(self,find):
        for i,service in enumerate(browsers.SERVICES):
            key=list(browsers.BROWSERS)[i%4]
            self.picker.open(service)
            self.assertEqual(self.picker.pending,(service,service))
            self.picker.handle("room:use-browser:"+key)
            self.launch.assert_called_with(service,key,"/apps/"+key)
            self.picker.open(service)
            self.assertIsNone(self.picker.pending)
        for action,service in browsers.ALIASES.items():
            self.picker.open(action)
            key=browsers.preferences()[service]
            self.launch.assert_called_with(action,key,"/apps/"+key)
        self.assertEqual(len(browsers.preferences()),6)
        self.assertEqual(self.launch.call_count,15)

    @patch("browsers.executable",side_effect=lambda value:"/apps/chrome" if value=="chrome" else None)
    def test_cancel_missing_and_reset(self,find):
        config.update("browsers",{"youtube":"opera","netflix":"firefox"})
        self.picker.open("yt-feed")
        self.picker.handle("room:use-browser:edge")
        self.launch.assert_not_called()
        self.picker.handle("room:cancel-browser")
        self.picker.handle("room:use-browser:chrome")
        self.launch.assert_not_called()
        self.picker.handle("room:browser:youtube")
        self.picker.handle("room:use-browser:chrome")
        self.launch.assert_not_called()
        self.assertEqual(browsers.preferences()["youtube"],"chrome")
        self.picker.handle("room:browser:youtube")
        self.picker.handle("room:use-browser:ask")
        self.assertEqual(browsers.preferences(),{"netflix":"firefox"})

    @patch("browsers.executable",side_effect=lambda value:"/browser" if value in ("chrome","edge") else None)
    def test_first_launch_and_replacement(self,find):
        self.picker.start()
        self.assertEqual(self.picker.pending,("default",None))
        self.picker.handle("room:use-browser:chrome")
        self.launch.assert_not_called()
        self.picker.start()
        self.assertIsNone(self.picker.pending)
        for action in SITES:
            self.picker.open(action)
            self.launch.assert_called_with(action,"chrome","/browser")
        self.picker.handle("room:browser:youtube")
        self.picker.handle("room:use-browser:edge")
        self.picker.open("yt-history")
        self.launch.assert_called_with("yt-history","edge","/browser")
        self.picker.open("nf-list")
        self.launch.assert_called_with("nf-list","chrome","/browser")
        config.update("browsers",{"default":"opera","youtube":"edge"})
        self.picker.start()
        self.assertEqual(self.picker.pending,("default",None))
        self.picker.handle("room:use-browser:chrome")
        self.assertEqual(browsers.preferences(),{"default":"chrome","youtube":"edge"})

    def test_new_windows(self):
        for key in browsers.BROWSERS:
            for action in SITES:
                command=browsers.window_command(key,"/path with spaces/browser",action)
                self.assertEqual(command[0],"/path with spaces/browser")
                self.assertEqual(command[1],"-new-window" if key=="firefox" else "--new-window")
                self.assertTrue(command[2].startswith("https://"))
                self.assertEqual(len(command),3)
        self.assertEqual(browsers.window_command("edge","edge","yt-history")[-1],
                         "https://www.youtube.com/feed/history")
        self.assertTrue(valid_action("room:use-browser:firefox"))
        self.assertFalse(valid_action("room:use-browser:cmd.exe"))
        self.assertFalse(valid_action("room:browser:https://example.com"))
        with self.assertRaises(ValueError):config.update("browsers",{"youtube":"/tmp/another-program"})
        with self.assertRaises(KeyError):browsers.window_command("chrome","chrome","file:///etc")


if __name__=="__main__":unittest.main()
