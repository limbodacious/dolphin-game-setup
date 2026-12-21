"""Run: python tests/test_all.py   (needs the portable Dolphin folder next to the repo; starts nothing)"""
import os, re, shutil, subprocess, sys, tempfile, unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "scripts"))
import games, pads, profile_check, setting_info, specs

X = ["XInput/%d/Gamepad" % i for i in range(4)]
NAMES = list(pads.OFFICIAL.values()) + pads.LATE
FOUR = "".join("WiimoteProfile%d = good\n" % i for i in range(1, 5))
GOOD = "[Controls]\n%s[Wiimote.Controls]\n%s" % (FOUR, FOUR)
PROFILE = "[Profile]\nDevice = XInput/0/Gamepad\nButtons/A = `Button A`\nSource = 1\n"


def check(game, profile=PROFILE):
    """Run the real command on a throwaway Dolphin folder. -> its output"""
    root = os.path.join(REPO, ".cache", "checker")
    os.makedirs(root, exist_ok=True)
    d = tempfile.mkdtemp(dir=root)
    for path, text in (("Sys/GameSettings/TES.ini", "[Core]\nCPUThread = False\n"), ("User/GameSettings/TEST01.ini", game),
                       ("User/Config/Profiles/Wiimote/good.ini", profile)):
        os.makedirs(os.path.dirname(os.path.join(d, path)), exist_ok=True)
        with open(os.path.join(d, path), "w") as f:
            f.write(text)
    r = subprocess.run([sys.executable, "-B", os.path.join(REPO, "scripts", "dolphin_settings.py"), "--dol", d, "check", "TEST01"],
                       capture_output=True, text=True)
    shutil.rmtree(d, ignore_errors=True)
    assert not r.stderr, r.stderr
    return r.stdout



# Evaluate just the generated boolean assignments, in Dolphin poll order.
def pointer_remote(i, keyboard=None):
    expr = pads.pointer_hide([X[i]], None, keyboard if keyboard is not None else i == 0)
    state = {}
    def poll(stick=0, click=0, mouse=0, button=0, reset=0, dpad=0, arrow=0):
        values = {"Thumb R": click, "Shoulder R": reset, "Right X+": stick, "Axis X+": mouse, "Click 0": button,
                  "Pad E": dpad, "RIGHT": arrow}
        for line in expr.split("), ("):
            line = line.removeprefix("(").split("), !$visible")[0]
            name, rhs = line.split(" = ")
            # Dolphin OR on analog inputs takes their maximum.
            def maximum(match):
                return str(max(values.get(key, 0) for key in re.findall(r":([^`]+)`", match[0])))
            rhs = re.sub(r"`[^`]+`(?: \| `[^`]+`)*", maximum, rhs)
            rhs = re.sub(r"\$\w+", lambda m: str(int(state.get(m[0], 0))), rhs)
            rhs = rhs.replace("!", "1-").replace("if(", "choose(")
            state[name] = eval(rhs, {"__builtins__": {}, "choose": lambda c, a, b: a if c else b})
        return tuple(int(state.get(k, 0)) for k in ("$visible", "$mouse", "$blocked"))
    poll.shown = lambda: bool(state.get("$visible")) and not state.get("$gap")
    return poll


class Checker(unittest.TestCase):
    def test_nested_worktree_finds_same_portable_dolphin(self):
        from dolphin_settings import default_dol_dir
        repo = os.path.join("projects", "setup")
        for root in (repo, os.path.join(repo, ".worktrees", "test")):
            self.assertEqual(default_dol_dir(root), os.path.join("projects", "dolphin"))

    def test_good_file_has_no_problems(self):
        out = check(GOOD + "[Core]\nOverclock = 1.5\nCPUThread = true\n[Video_Hacks]\nMissingColorValue = 0xFF00FF00\n[Gecko]\n$x\n04000000 1\n")
        self.assertIn("\n0 problem(s), 1 override(s)", out)

    def test_every_planted_mistake_in_a_game_file(self):
        for line, word in (
                ("[Core]\nOverclockEnable = banana", "True or False"), ("[Core]\nCPUThread = yes", "True or False"),
                ("[Core]\nCPUThread =", "True or False"), ("[Core]\nCPUThread = True # on", "True or False"),
                ("[Core]\nOverclock = 900", "from 0.01 to 5"), ("[Core]\nOverclock = fast", "a number"),
                ("[Video_Settings]\nInternalResolution = -7", "from 0 to 12"), ("[Video_Settings]\nInternalResolution = 1.5", "whole"),
                ("[Video_Settings]\nMSAA = 3", "one of 1, 2, 4, 8"), ("[Video_Settings]\nMSAA = 0", "one of"),
                ("[Video_Enhancements]\nMaxAnisotropy = 99", "one of"), ("[DSP]\nVolume = 5000", "from 0 to 100"),
                ("[DSP]\nBackend = WASAPI", "one of"), ("[Core]\nCPUThread = True\n[Core]\nCPUThread = False", "DOUBLE LINE"),
                ("[Core]\nMSAA = 1", "belongs under [Video_Settings]"), ("[Speedhacks]\nFoo = 1", "does not know this section"),
                ("[Core]\nCpuTread = True", "UNKNOWN KEY"), ("[Core]\nCPUThread True", "BROKEN LINE"), ("[Core\nCPUThread = True", "BROKEN LINE"),
                ("[Core]\nBBA_MAC = x", "MACHINE-ONLY")):
            with self.subTest(line):
                out = check(GOOD + line + "\n")
                self.assertIn(word, out)
                self.assertNotIn("\n0 problem(s)", out)

    def test_profile_lines_of_a_game_file(self):
        self.assertIn("MISSING PROFILE", check(GOOD.replace("good", "gone")))
        self.assertIn("WiimoteProfile3", check(GOOD.replace("WiimoteProfile3 = good\n", "")))
        self.assertIn("[Controls] WiimoteProfile1", check("[Wiimote.Controls]\n" + FOUR))
        self.assertIn("[Wiimote.Controls] WiimoteProfile1", check("[Controls]\n" + FOUR))

    def test_every_planted_mistake_in_a_profile(self):
        for line, word in (
                ("Buttonz/B = `Button B`", "no control group"), ("Buttons/Q = `Button B`", "no control"), ("Buttons/B = `Button Q`", "'Button Q'"),
                ("Buttonz/B = `Button Q`", "'Button Q'"), ("Buttons/B = `Button B", "a ` is missing"), ("Buttons/B = (`Button B`", "brackets"),
                ("Buttons/B = Button", "not a button name"), ("Buttons/B = foo(`Button B`)", "function 'foo'"),
                ("Buttons/B = `SDL/0/Nope:Button B`", "no pad with that name"), ("Buttons/B = `Foo/0/Bar:Button B`", "device type"),
                ("Extension = Nunchuck", "must be one of"), ("Source = 7", "must be 0"), ("Options/Sideways Wiimote = yes", "True or False"),
                ("IR/Total Yaw = lots", "must be a number"), ("IR/Total Yaw = 900", "must be a number"), ("Tilt/Left/Range = x", "must be a number"),
                ("Buttons/A = `Button X`", "there twice")):
            with self.subTest(line):
                self.assertIn(word, check(GOOD, PROFILE + line + "\n"))
        for device in ("SDL/0/Nope", "XInput/7/Gamepad", "XInput/0/Nope", "Gamepad"):
            with self.subTest(device):
                self.assertIn("BAD PROFILE", check(GOOD, PROFILE.replace("XInput/0/Gamepad", device)))
        self.assertIn("no Device line", check(GOOD, "[Profile]\nButtons/A = `Button A`\nSource = 1\n"))


class Pads(unittest.TestCase):
    def players(self, *args):
        return [d[0] for d, on in pads.assign(*args) if on]

    def test_who_gets_which_player(self):
        pro, ps5, ps4 = "Nintendo Switch Pro Controller", "DualSense Wireless Controller", "PS4 Controller"
        self.assertEqual(self.players([0, 1], []), X[:2])
        self.assertEqual(self.players([0, 1, 2, 3], [ps5]), X)
        self.assertEqual(self.players([], [ps5, ps5]), ["SDL/0/" + ps5, "SDL/1/" + ps5])
        self.assertEqual(self.players([2], [pro, ps4]), [X[2], "SDL/0/" + pro, "SDL/0/" + ps4])
        self.assertEqual(self.players([], [pads.JOYCONS[0]]), ["SDL/0/" + pads.JOYCONS[0]])

    def test_an_empty_slot_waits_for_every_kind_of_pad(self):
        free = [d for d, on in pads.assign([0], ["PS4 Controller"], ["Pad X"]) if not on]
        self.assertEqual(len(free), 2)
        self.assertEqual(free[0][0], X[1])
        for name in ("SDL/1/PS4 Controller", "SDL/0/DualSense Wireless Controller", "SDL/0/Nintendo Switch Pro Controller", "SDL/0/Pad X"):
            self.assertIn(name, free[0])

    def test_no_pad_is_shared_by_two_players(self):
        for slots, names in (([], []), ([0, 1], []), ([1], ["PS4 Controller"]), ([], ["PS4 Controller"] * 3), ([], [pads.JOYCONS[0]])):
            devs = [x for d, _ in pads.assign(slots, names) for x in d]
            self.assertEqual(len(devs), len(set(devs)), (slots, names))

    def test_everything_written_passes_the_profile_check(self):
        for slots, names in (([0, 1], []), ([], []), ([0], ["DualSense Wireless Controller"]), ([], ["Nintendo Switch Pro Controller", pads.JOYCONS[0]])):
            for rel, sections in pads.build(pads.assign(slots, names)).items():
                if rel == "Dolphin.ini":
                    continue
                for lines in sections.values():
                    self.assertEqual(profile_check.check_profile(lines, "GCPad" if "GCPad" in rel else "Wiimote", NAMES), ([], 0), rel)

    def test_live_files_pass_the_profile_check(self):
        names = pads.universe({"name:Pad X": "Pad X"})
        for players, seen in (([[0, 1], []], ()), ([[], []], ("Nintendo Switch Pro Controller",))):
            for rel, sections in pads.build(pads.gate(pads.assign(*players), names, seen)).items():
                if rel == "Dolphin.ini":
                    continue
                for lines in sections.values():
                    self.assertEqual(profile_check.check_profile(lines, "GCPad" if "GCPad" in rel else "Wiimote", NAMES + ["Pad X"]), ([], 0), rel)

    def test_every_controller_has_its_own_number(self):
        names = pads.universe({"name:Pad X": "Pad X"})
        devs = ["XInput/%d/Gamepad" % i for i in range(4)] + ["SDL/%d/%s" % (j, n) for n in names for j in range(4)]
        codes = [pads.code(d, names) for d in devs]
        self.assertEqual(len(set(codes)), len(codes))
        self.assertLessEqual(max(codes) * pads.STEP, 255)  # fits in one analog button
        for d, c in zip(devs, codes, strict=True):
            self.assertEqual(pads.group(c, names)[0], d)
        self.assertFalse(pads.code("SDL/0/Never Seen", names))

    def test_controllers_that_connect_while_dolphin_runs(self):
        names, pro = pads.universe({}), "Nintendo Switch Pro Controller"
        t = pads.Players([0, 0, 0, 0], names, {}, 0)
        # Dolphin lists what is already there at the start; players are given after the wait, in the order listed
        t.feed(["N[CI]: Added device: XInput/0/Gamepad", "N[CI]: Added device: SDL/0/" + pro,
                "N[CI]: Added device: SDL/0/Xbox 360 Controller", "N[CI]: Added device: DInput/0/Keyboard Mouse"], 1)
        self.assertEqual(t.codes, [0, 0, 0, 0])
        t.feed([], pads.GRACE + 1)
        self.assertEqual([pads.group(c, names)[0] for c in t.codes[:2]], ["XInput/0/Gamepad", "SDL/0/" + pro])
        self.assertEqual(t.codes[2:], [0, 0])
        # gone and back quickly (Dolphin re-lists controllers): same player; gone for good: player is free
        t.feed(["Removed device: SDL/0/" + pro], 10)
        t.feed(["Added device: SDL/0/" + pro], 10.5)
        t.feed(["Removed device: XInput/0/Gamepad"], 11)
        t.feed([], 11 + pads.LEAVE + 0.1)
        self.assertEqual(t.codes[0], 0)
        self.assertEqual(pads.group(t.codes[1], names)[0], "SDL/0/" + pro)
        # two different kinds join mid-game: lowest free players, in the order they connected
        t.feed(["Added device: SDL/0/PS4 Controller", "Added device: XInput/1/Gamepad"], 20)
        self.assertEqual([pads.group(c, names)[0] for c in t.codes[:3]], ["SDL/0/PS4 Controller", "SDL/0/" + pro, "XInput/1/Gamepad"])
        # a kind never seen is remembered for next time
        t.feed(["Added device: SDL/0/Mystery Pad"], 21)
        self.assertEqual(t.new_kinds, ["Mystery Pad"])
        self.assertIn("Mystery Pad", pads.universe(t.learned))

    def test_live_setup_keeps_other_dsu_servers(self):
        with tempfile.TemporaryDirectory() as user:
            os.makedirs(os.path.join(user, "Config"))
            with open(os.path.join(user, "Config", "DSUClient.ini"), "w") as f:
                f.write("[Server]\nEnabled = False\nEntries = phone:192.168.1.5:26760;\n")
            pads.live_setup(user)
            pads.live_setup(user)
            with open(os.path.join(user, "Config", "DSUClient.ini")) as f:
                text = f.read()
            self.assertIn("Enabled = True", text)
            self.assertEqual(text.count("players:127.0.0.1:%d;" % pads.SIGNAL_PORT), 1)
            self.assertIn("phone:192.168.1.5:26760;", text)
            with open(os.path.join(user, "Config", "Logger.ini")) as f:
                self.assertIn("CI = True", f.read())

    def test_merge_keeps_everything_else(self):
        old = "[Core]\nSIDevice0 = 0\nOther = 5\n[General]\nA = b\n"
        new = pads.merge(old, {"Core": [("SIDevice0", "6")]}, whole=False)
        self.assertEqual(sorted(new.split("\n")), sorted("[Core]\nOther = 5\nSIDevice0 = 6\n[General]\nA = b\n".split("\n")))


    def test_play_starts_dolphin_even_if_controller_setup_fails(self):
        from unittest import mock
        d = tempfile.mkdtemp(dir=os.path.join(REPO, ".cache"))
        started = []
        def broken(*a, **k):
            raise RuntimeError("no controllers readable")
        with mock.patch.object(pads, "dol_dir", return_value=d), mock.patch.object(pads, "running", return_value=False), \
                mock.patch.object(pads, "apply", broken), mock.patch.object(pads, "single_run", return_value=True), \
                mock.patch.object(pads.subprocess, "Popen", lambda cmd, **k: started.append(cmd)), \
                mock.patch.object(sys, "argv", ["pads.py", "play", "game.iso"]), mock.patch("traceback.print_exc"):
            pads.run()
        shutil.rmtree(d, ignore_errors=True)
        self.assertEqual(started, [[os.path.join(d, "Dolphin.exe"), "-e", "game.iso"]])

class Specs(unittest.TestCase):
    def pc(self, cores, mhz, gpu, h):
        return specs.rate({"cores": cores, "mhz": mhz, "gpus": [{"name": gpu, "w": 1, "h": h, "hz": 60}]})

    def test_advice_depends_on_pc_and_game(self):
        weak, strong = self.pc(2, 2000, "Intel(R) UHD Graphics 600", 768), self.pc(8, 4000, "NVIDIA GeForce RTX 4070", 1440)
        nothing = lambda s, k: None
        got = lambda pc, shipped, base=nothing: {k: v for _, k, v, _ in specs.advice(pc, shipped, base)[0]}
        self.assertEqual(got(weak, {}), {"CPUThread": "True", "WaitForShadersBeforeStarting": "True"})
        self.assertEqual(got(strong, {})["InternalResolution"], "4")
        self.assertNotIn("CPUThread", got(strong, {("core", "cputhread"): "False"}))
        self.assertEqual(got(weak, {}, lambda s, k: "3" if k == "InternalResolution" else None)["InternalResolution"], "1")
        slow = specs.advice(weak, {("video_hacks", "efbaccessenable"): "True"}, nothing)[2]
        self.assertNotIn("EFBAccessEnable", str(slow))

    def test_advice_only_uses_valid_values(self):
        info = setting_info.load()
        for pc in (self.pc(2, 2000, "Intel HD", 768), self.pc(8, 4000, "GeForce RTX", 2160), self.pc(4, 3000, "Iris Xe", 1080)):
            for sec, key, val, _ in specs.advice(pc, {}, lambda s, k: "x")[0]:
                row = setting_info.find(info, sec, key)
                self.assertIsNotNone(row)
                kind = "bool" if val in ("True", "False") else "int"
                self.assertIsNone(setting_info.wrong_value(kind, val, row[2] if row else ""))

    def test_worn_sticks(self):
        """A stick that rests at 0.15 must not move the pointer, and a late pad's pointer stays hidden until used."""
        for kind, keys in (("Wiimote", ("IR", "Nunchuk/Stick")), ("GCPad", ("Main Stick", "C-Stick"))):
            lay = dict(pads.read_layout(os.path.join(pads.LAYOUTS, kind, "default.ini")))
            for k in keys:
                self.assertGreaterEqual(int(lay[k + "/Dead Zone"]), 15, k)
        self.assertGreaterEqual(int(dict(pads.read_layout(os.path.join(pads.LAYOUTS, "Wiimote", "default.ini")))["IR/Dead Zone"]), 25)
        lay = pads.read_layout(os.path.join(pads.LAYOUTS, "Wiimote", "default.ini"))
        for on in (False, True):  # the pointer is hidden until its player clicks the right stick or moves it
            hide = dict(pads.expand(lay, "Wiimote", ["XInput/1/Gamepad"], on))["IR/Hide"]
            self.assertIn("XInput/1/Gamepad:Thumb R", hide)
            self.assertIn("XInput/1/Gamepad:Right X-", hide)

    def test_keyboard_when_no_pad(self):
        out = pads.build(pads.assign([], []))
        w1, w2 = out["WiimoteNew.ini"]["Wiimote1"], out["WiimoteNew.ini"]["Wiimote2"]
        w1d = dict(w1)
        self.assertIn("DInput/0/Keyboard Mouse:Click 0`", w1d["Buttons/A"])  # left click = A
        self.assertIn("DInput/0/Keyboard Mouse:Click 1`", w1d["Buttons/B"])  # right click = B
        self.assertIn("DInput/0/Keyboard Mouse:Cursor X+`", w1d["IR/Right"])  # the mouse is the pointer
        self.assertIn("deadzone(`XInput/0/Gamepad:Right X+`, 0.25)", w1d["IR/Right"])  # the stick still works, without drift
        self.assertEqual(w1d["IR/Relative Input"], "True")
        self.assertEqual(dict(w2)["IR/Relative Input"], "True")  # other players: relative stick pointer
        self.assertIn("Keyboard Mouse:Click 0`", w1d["IR/Hide"])
        self.assertNotIn("Keyboard", " ".join(v for _, v in w2))  # only player 1
        self.assertIn("DInput/0/Keyboard Mouse:W`", dict(out["GCPadNew.ini"]["GCPad1"])["Main Stick/Up"])
        rhf = dict(out[os.path.join("Profiles", "Wiimote", "SOME01-p1.ini")]["Profile"])
        self.assertIn("DInput/0/Keyboard Mouse:UP`", rhf["D-Pad/Up"])
        self.assertNotIn("Options/Sideways Wiimote", rhf)  # upright: a sideways remote hides the pointer when the pad is tilted
        self.assertEqual(rhf["Extension"], "None")
        for rel, sections in out.items():
            if rel != "Dolphin.ini":
                for lines in sections.values():
                    self.assertEqual(profile_check.check_profile(lines, "GCPad" if "GCPad" in rel else "Wiimote", NAMES), ([], 0), rel)
        for slots in ([0], [0, 1]):  # a pad plugged in: player 1 still has the keyboard, player 2 never
            files = pads.build(pads.assign(slots, []))["WiimoteNew.ini"]
            self.assertIn("Keyboard", " ".join(v for _, v in files["Wiimote1"]))
            self.assertNotIn("Keyboard", " ".join(v for _, v in files["Wiimote2"]))

    def test_mouse_mode_and_stick_click_recentre(self):
        sw = "SDL/0/Nintendo Switch Pro Controller"
        files = pads.build([([sw], True)] + [(["XInput/%d/Gamepad" % i], False) for i in (1, 2, 3)])["WiimoteNew.ini"]
        w1, w2 = dict(files["Wiimote1"]), dict(files["Wiimote2"])
        self.assertEqual(w1["IR/Relative Input Hold"], "$mouse")
        self.assertIn("!$mouse", w1["IR/Right"])
        self.assertIn("Cursor X+", w1["IR/Right"])
        self.assertIn("!$visible | $mouse", w1["IMUIR/Recenter"])
        self.assertIn("Right X-", w1["IMUIR/Recenter"])
        self.assertNotIn("$mouse", " ".join(w2.values()))
        for mode in ("travel", "position"):
            files = pads.build(pads.assign([], []), pointer=mode)
            for i in range(1, 5):
                for profile in (files["WiimoteNew.ini"]["Wiimote%d" % i],
                                files[os.path.join("Profiles", "Wiimote", "SOME01-p%d.ini" % i)]["Profile"]):
                    self.assertEqual(profile_check.check_profile(profile, "Wiimote", NAMES), ([], 0))
                    lines = dict(profile)
                    self.assertEqual(lines["IR/Relative Input"], str(mode == "travel"))
                    self.assertEqual("IR/Relative Input Hold" in lines, i == 1 and mode == "travel")
                    for key in pads.IR_DIRS:
                        self.assertIn("deadzone(", lines[key])
                        self.assertNotRegex(lines[key], r"[*] +[0-9]")
                        self.assertIn("!$blocked", lines[key])

    def test_reset_and_galaxy_shake(self):
        files = pads.build(pads.assign([], ["Nintendo Switch Pro Controller"] * 4))
        for n in range(1, 5):
            for layout in ("default", "RMGE01", "SOME01"):
                lines = dict(files["WiimoteNew.ini"]["Wiimote%d" % n] if layout == "default" else
                             files[os.path.join("Profiles", "Wiimote", "%s-p%d.ini" % (layout, n))]["Profile"])
                for key in ("IR/Recenter", "IMUIR/Recenter", "IR/Hide"):
                    self.assertIn(":Shoulder R`", lines[key])
                for axis in "XYZ":
                    shake = lines["Shake/" + axis]
                    if layout == "RMGE01":
                        self.assertIn(":Button X`", shake)
                        self.assertIn(":Button Y`", shake)
                        self.assertIn(" | ", shake)
                        self.assertNotIn("Shoulder R", shake)
                        self.assertNotIn("Button", lines["Buttons/1"] + lines["Buttons/2"])
                        if n == 1:
                            self.assertIn("Keyboard Mouse:1`", lines["Buttons/1"])
                            self.assertIn("Keyboard Mouse:Click 2`", shake)
                    else:
                        self.assertIn(":Thumb L`", shake)
                        self.assertIn(" & ", shake)
                        self.assertIn("Button", lines["Buttons/1"])

    def test_visibility_sequence(self):
        remote = pointer_remote
        p, second = remote(0), remote(1)
        self.assertEqual(p(reset=1), (0, 0, 0))
        self.assertEqual(p(mouse=1), (1, 1, 0))
        self.assertEqual(p(reset=1, stick=1), (1, 0, 1))
        self.assertEqual(p(stick=1), (1, 0, 1))
        self.assertEqual(p(), (1, 0, 0))
        self.assertEqual(p(click=1), (0, 0, 0))
        self.assertEqual(p(reset=1), (0, 0, 0))
        p = remote(0)
        self.assertEqual(p(.15), (0, 0, 0))
        self.assertEqual(p(.6), (1, 0, 0))
        for _ in range(20):
            self.assertEqual(p(click=1), (0, 0, 0))
        self.assertEqual(second(click=1), (1, 0, 0))
        self.assertEqual(p(1), (0, 0, 0))
        self.assertEqual(p(mouse=.02), (0, 0, 0))
        self.assertEqual(p(mouse=1), (0, 0, 0))
        self.assertEqual(p(1, 1), (1, 0, 0))  # click while pushing: shown and free to move at once
        self.assertEqual(p(1), (1, 0, 0))
        self.assertEqual(p(1, reset=1), (1, 0, 1))  # a reset still waits for the stick to come back
        self.assertEqual(p(1), (1, 0, 1))
        self.assertEqual(p(), (1, 0, 0))
        self.assertEqual(p(mouse=1), (1, 1, 0))
        # mouse mode: a stick click shows the pointer for the controller (the mouse may have parked it off the picture)
        self.assertEqual(p(click=1, button=1), (1, 0, 0))
        self.assertEqual(p(button=1), (1, 0, 0))  # a held mouse button doesn't take over again
        self.assertEqual(p(click=1, button=1), (0, 0, 0))
        self.assertEqual(p(button=1), (0, 0, 0))
        self.assertEqual(p(click=1), (1, 0, 0))
        self.assertEqual(p(button=1), (1, 1, 0))
        self.assertEqual(p(.8), (1, 0, 0))
        self.assertEqual(second(), (1, 0, 0))
        self.assertEqual(p(click=1), (0, 0, 0))
        self.assertEqual(p(button=1), (1, 1, 0))
        self.assertEqual(p(click=1), (1, 0, 0))  # mouse mode: first click shows it for the controller
        self.assertEqual(p(click=1), (1, 0, 0))  # still held: no new click
        self.assertEqual(p(), (1, 0, 0))
        self.assertEqual(p(click=1), (0, 0, 0))
        self.assertEqual(p(), (0, 0, 0))
        self.assertEqual(p(click=1), (1, 0, 0))
        # the bug from 2026-12-21: mouse moved at game start, then one stick click must show the pointer
        p = remote(0)
        self.assertEqual(p(mouse=1), (1, 1, 0))
        self.assertEqual(p(), (1, 1, 0))
        self.assertEqual(p(click=1), (1, 0, 0))
        self.assertEqual(p(), (1, 0, 0))
        self.assertEqual(p(click=1), (0, 0, 0))

    def test_pointer_wakes_after_dpad(self):
        """Rhythm Heaven's level select hides its pointer when the D-pad is used and brings it back only when the
        pointer comes back onto the screen: after a D-pad press one stick click, stick push or mouse move does that."""
        expr = pads.pointer_hide(["XInput/1/Gamepad"], None, {"D-Pad/Right": "`RIGHT`"})
        self.assertIn("XInput/1/Gamepad:Pad E`", expr)
        self.assertIn("Keyboard Mouse:RIGHT`", expr)
        self.assertTrue(expr.endswith(", !$visible | ($gap > 0)"))
        self.assertEqual(profile_check.check_profile([("Device", "XInput/1/Gamepad"), ("IR/Hide", expr)], "Wiimote", NAMES), ([], 0))
        for keyboard, use in ((False, {"click": 1}), (False, {"stick": 1}), ({"D-Pad/Right": "`RIGHT`"}, {"mouse": 1})):
            p = pointer_remote(1, keyboard)
            p(click=1), p()
            self.assertTrue(p.shown())
            p(dpad=1) if not keyboard else p(arrow=1)
            p()
            self.assertTrue(p.shown())  # the game hid it; our side still has it shown
            p(**use)
            self.assertFalse(p.shown(), use)  # away for a moment...
            for _ in range(pads.WAKE_POLLS):
                p(**{k: v for k, v in use.items() if k != "click"})
            self.assertTrue(p.shown(), use)  # ...and back, so the game shows it
            p(), p(click=1), p()
            if "mouse" in use:  # mouse mode: the first click hands the pointer to the controller (see above)
                self.assertTrue(p.shown())
                p(click=1), p()
            self.assertFalse(p.shown())  # without a new D-pad press, a click hides it as before

    def test_nintendo_pad_buttons_follow_labels(self):
        sw, xb = "SDL/0/Nintendo Switch Pro Controller", "XInput/0/Gamepad"
        for dev, a in ((sw, "Button B"), (xb, "Button A")):
            lines = dict(pads.expand(pads.read_layout(os.path.join(pads.LAYOUTS, "Wiimote", "default.ini")), "Wiimote", [dev], [True]))
            self.assertIn("`%s:%s`" % (dev, a), lines["Buttons/A"])
        for kind, _, fn, _ in pads.layouts():  # every game's layout: label A = Wii A, ZR = B, stick = pointer
            if kind != "Wiimote":
                continue
            lines = dict(pads.expand(pads.read_layout(fn), "Wiimote", [sw], [True]))
            self.assertEqual(lines["Buttons/A"], "`%s:Button B`" % sw, fn)
            self.assertIn("`%s:Trigger R`" % sw, lines["Buttons/B"], fn)
            self.assertIn("`%s:Right X+`" % sw, lines["IR/Right"], fn)
        gc = dict(pads.expand(pads.read_layout(os.path.join(pads.LAYOUTS, "GCPad", "default.ini")), "GCPad", [sw], [True]))
        self.assertEqual(gc["Buttons/A"], "`%s:Button B`" % sw)
        self.assertEqual(gc["Buttons/X"], "`%s:Button Y`" % sw)

    def test_switch_style_pad_on_a_cable_follows_labels_once_told(self):
        xb = "XInput/0/Gamepad"
        layout = pads.read_layout(os.path.join(pads.LAYOUTS, "Wiimote", "default.ini"))
        try:
            pads.XINPUT_NINTENDO = True
            lines = dict(pads.expand(layout, "Wiimote", [xb], [True]))
            self.assertIn("`%s:Button B`" % xb, lines["Buttons/A"])
            self.assertNotIn("`%s:Button B`" % xb, lines["Buttons/B"])
            self.assertIn("`%s:Trigger R`" % xb, lines["Buttons/B"])
            self.assertIn("Nintendo letters", pads.friendly(xb))
        finally:
            pads.XINPUT_NINTENDO = False
        self.assertIn("`%s:Button A`" % xb, dict(pads.expand(layout, "Wiimote", [xb], [True]))["Buttons/A"])

    def test_players_in_the_order_pads_connected(self):
        pro = "Nintendo Switch Pro Controller"
        players = pads.assign([0], [pro, pro])
        saved = dict(pads.ARRIVALS)
        try:
            pads.ARRIVALS.update(xinput=[30], ids={"057e:2009": [20, 10]})
            got = [p[0][0] for p in pads.in_connect_order(players, ["057e:2009"] * 2) if p[1]]
            self.assertEqual(got, ["SDL/0/" + pro, "SDL/1/" + pro, "XInput/0/Gamepad"])
            pads.ARRIVALS.update(xinput=[0], ids={})  # a time missing: usual order
            self.assertEqual(pads.in_connect_order(players, ["057e:2009"] * 2), players)
        finally:
            pads.ARRIVALS.update(saved)

    def test_gyro_only_for_pads_that_have_one(self):
        lay = pads.read_layout(os.path.join(pads.LAYOUTS, "Wiimote", "default.ini"))
        xbox = dict(pads.expand(lay, "Wiimote", ["XInput/0/Gamepad"], True))
        self.assertFalse([k for k in xbox if k.startswith("IMUGyroscope")])
        ps4 = dict(pads.expand(lay, "Wiimote", ["SDL/0/PS4 Controller"], True))
        self.assertEqual(ps4["IMUGyroscope/Pitch Up"], "`SDL/0/PS4 Controller:Gyro Pitch Up`")
        self.assertEqual(profile_check.check_profile(list(ps4.items()), "Wiimote", NAMES), ([], 0))

    def test_pad_message_counts_real_pads(self):
        import io, contextlib
        for slots, text in (([], "No controller connected"), ([0], "1 controller connected"), ([0, 1], "2 controllers connected")):
            pads.xinput_slots = lambda s=slots: s
            pads.other_pads = lambda: []
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                pads.players_now(os.path.join(pads.REPO, "tests"))
            self.assertIn(text, buf.getvalue())
            self.assertIn("Players %d to 4 are free" % (len(slots) + 1), buf.getvalue())


class Addons(unittest.TestCase):
    def test_shipped_addons_load_and_template_is_skipped(self):
        found = {g["id"]: g for g in games.load()}
        self.assertEqual(sorted(found), ["RMGE01", "SOME01"])
        ini = games.game_ini(found["SOME01"])
        self.assertIn("[Controls]\nWiimoteProfile1 = SOME01-p1", ini)
        self.assertIn("[Wiimote.Controls]\nWiimoteProfile1 = SOME01-p1", ini)
        self.assertIn("Backend = WASAPI (Exclusive Mode)", ini)

    def test_bad_addon_is_named(self):
        with tempfile.TemporaryDirectory() as root:
            bad = os.path.join(root, "XYZ-wrong")
            os.makedirs(bad)
            with open(os.path.join(bad, "README.md"), "w") as f:
                f.write("---\nid: abc\nname: X\nconsole: PS2\n---\n")
            with open(os.path.join(bad, "settings.ini"), "w") as f:
                f.write("[Controls]\nWiimoteProfile1 = x\n")
            text = " ".join(games.problems(bad))
            for part in ("not a game ID", "Wii or GameCube", "[Controls]"):
                self.assertIn(part, text)
            with self.assertRaises(SystemExit):
                games.load(root)

    def test_folder_is_name_first_id_last(self):
        with tempfile.TemporaryDirectory() as root:
            for name in ("TEST01-some-game", "some-game-TEST01"):
                d = os.path.join(root, name)
                os.makedirs(d)
                with open(os.path.join(d, "README.md"), "w") as f:
                    f.write("---\nid: TEST01\nname: Some Game\nconsole: Wii\n---\n")
            self.assertIn("end with '-TEST01'", " ".join(games.problems(os.path.join(root, "TEST01-some-game"))))
            self.assertEqual(games.problems(os.path.join(root, "some-game-TEST01")), [])

    def test_shipped_folders_sort_by_game_name(self):
        names = [n for n in sorted(os.listdir(games.GAMES)) if os.path.isdir(os.path.join(games.GAMES, n)) and n[0] != "_"]
        self.assertTrue(names)
        for n in names:
            self.assertRegex(n, r"^[a-z0-9]+(-[a-z0-9]+)*-[A-Z0-9]{3,6}$")
        self.assertIn("super-mario-galaxy-RMGE01", names)

    def test_system_junk_files_are_ignored(self):
        with tempfile.TemporaryDirectory() as root:
            d = os.path.join(root, "some-game-TEST01")
            os.makedirs(d)
            with open(os.path.join(d, "README.md"), "w") as f:
                f.write("---\nid: TEST01\nname: Some Game\nconsole: Wii\n---\n")
            for junk in ("Thumbs.db", "desktop.ini", ".DS_Store"):
                open(os.path.join(d, junk), "w").close()
            self.assertEqual(games.problems(d), [])


if __name__ == "__main__":
    unittest.main()
