"""R601SM test (gmmidi: the global macros from MIDI, channel 14, CC 20-27 page 1, CC 28-35 page 2, relative 64 +- n, in any view).  The emulated
firmware with the track handlers running (emu_khgm.H: emu_sc48_8.ET, knobhold's and gmview's RAM random first); messages through the stock's
MIDI-in dispatcher 0x08051720 (as from DIN / USB).  What a turn does = every call of gmview's c_gmcall (row + track, knob, delta) and c_gmp2
(row, knob, delta), in order.
  * the chain: 0x08051834 -> c_gmmin -> nrpn28's c_nmin;
  * a CC = the same calls as the panel knob turned by value - 64 in the macro view on that page (65, 70, 127, 63, 0; 64 = none), page 1 and 2;
  * in any view: the macro view closed (Synth 1's view, FX, Mixer, Setup), open on the other page; its on / page / selected knob and knob
    hold's block unchanged;
  * other channels, other CCs, other messages: no call; every message (ours too) still reaches c_nmin; CC Rx off: no call;
  * gmview's block unsigned: reset, no call, no fault.

    python tools/emu_gmmidi.py BUILD.bin manifest.json
"""
from __future__ import annotations
import gc, json, struct, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R5, UC_ARM_REG_R6
import emu_khgm as T
import gmview as G
import knobhold as KH
import mpatch as MP

DISPATCH, SITE, CTX = 0x08051720, 0x08051834, 0x200069E4
MSG = 0x2004FF00                                  # scratch for the message (above the mod's RAM, below the stack's use in emulation)
CH = 13                                           # channel 14


class M(T.H):
    def __init__(self, img, man, seed=1):
        super().__init__(img, man, seed)
        R = man["report"]
        self.calls, self.nmin = [], 0
        g = self.gl
        self.uc.hook_add(UC_HOOK_CODE, lambda u, a, s, d: self.calls.append(("call", u.reg_read(UC_ARM_REG_R0), u.reg_read(UC_ARM_REG_R1),
                         u.reg_read(UC_ARM_REG_R2))), begin=g["c_gmcall"], end=g["c_gmcall"])
        self.uc.hook_add(UC_HOOK_CODE, lambda u, a, s, d: self.calls.append(("p2", u.reg_read(UC_ARM_REG_R0), u.reg_read(UC_ARM_REG_R5),
                         u.reg_read(UC_ARM_REG_R6))), begin=g["c_gmp2"], end=g["c_gmp2"])
        cn = int(R["nrpn28"]["labels"]["c_nmin"], 16)
        def nm(u, a, s, d): self.nmin += 1
        self.uc.hook_add(UC_HOOK_CODE, nm, begin=cn, end=cn)
        self.A = self.e.r32(CTX)
        self.ccrx(True)

    def ccrx(self, on):
        fl = self.e.r8(self.A + 0x14)
        self.uc.mem_write(self.A + 0x14, bytes([(fl | 2) if on else (fl & ~2)]))

    def midi(self, *b):
        self.calls.clear(); self.drain()
        self.uc.mem_write(MSG, bytes(list(b) + [0] * (4 - len(b))))
        n0 = self.nmin
        self.e.call(DISPATCH, self.A, MSG, maxins=40_000_000); self.at(10)
        self.passed = self.nmin - n0
        return list(self.calls)

    def cc(self, n, v, ch=CH): return self.midi(0xB0 | ch, n, v)

    def panel(self, page, k, d):
        """The same knob turned on the panel in the macro view on that page (then closed again); the calls."""
        self.rest(); self.open_gm(page); self.calls.clear()
        self.knob(k, d); c = list(self.calls); self.close_gm(); self.rest()
        return c

    def state(self):
        return (self.on(), self.page(), self.e.r8(G.GM + G.O_LAST), bytes(self.uc.mem_read(KH.KH, KH.SIZE)))


def main(a):
    img, man = Path(a[0]).read_bytes(), json.loads(Path(a[1]).read_text())
    fails = 0
    def check(c, m):
        nonlocal fails
        print(("ok  : " if c else "FAIL: ") + m); fails += 0 if c else 1
    assert "gmmidi" in man["report"], "not a gmmidi build"
    KH.use_gmhold() if not KH.GMHOLD else None
    R = man["report"]
    head = MP.bw_target(img, SITE, T.BASE)
    gm = int(R["gmmidi"]["labels"]["c_gmmin"], 16)
    check(head == gm and int(R["gmmidi"]["prev"], 16) == int(R["nrpn28"]["labels"]["c_nmin"], 16),
          f"the chain: CC section -> c_gmmin ({head:#x}) -> nrpn28's c_nmin ({R['gmmidi']['prev']})")

    h = M(img, man, seed=11); h.hold(True)
    # links: page 1 K1 -> Synth 1, MIDI 1, Drum 1; K3 -> Synth 2; page 2 grid K1 rows 1 (K5) and 2 (pan), K2 row 4 (K8)
    h.open_gm(0); h.knob(0); [h.pad(p) for p in (0, 2, 4)]; h.knob(2); h.pad(1)
    h.open_gm(1); h.knob(0); h.pad(0); h.pad(1); h.knob(1); h.pad(3); h.close_gm(); h.rest()

    # ---- a CC = the panel's turn
    for page, cc0 in ((0, 20), (1, 28)):
        for k in (0, 1, 2):
            for v in (65, 70, 127, 63, 0):
                ref = h.panel(page, k, v - 64)
                got = h.cc(cc0 + k, v)
                check(got == ref and h.passed == 1, f"page {page + 1} K{k + 1}, CC {cc0 + k} = {v}: the panel's {v - 64:+d} ({len(got)} calls"
                      f"{'' if got == ref else f'; got {got} want {ref}'}), passed on")
    got = h.cc(20, 64); check(got == [] and h.passed == 1, f"CC 20 = 64: nothing ({got}), passed on")
    ref1, ref2 = h.panel(0, 0, 1), h.panel(1, 0, 1)
    check(len(ref1) == 3 and any(c[0] == "p2" for c in ref2), f"(references: page 1 K1 = {len(ref1)} track calls, page 2 K1 = {ref2})")

    # ---- in any view; the macro view's state and knob hold untouched
    def views():
        yield "Synth 1's view", lambda: h.tap(0)
        yield "FX", lambda: h.tap(15)
        yield "Mixer", lambda: h.tap(14)
        yield "Setup", lambda: (h.e.shift(True), h.tap(T.SHIFT_SAVE), h.e.shift(False))
        yield "the macro view, page 2", lambda: h.open_gm(1)
        yield "the macro view, page 1", lambda: h.open_gm(0)
    for name, go in views():
        h.rest(); go(); s0 = h.state(); scr0 = h.screen()
        g1 = h.cc(20, 65); g2 = h.cc(28, 65)
        s1 = h.state(); scr1 = h.screen()
        check(g1 == ref1 and g2 == ref2,
              f"{name}: CC 20 = 65 does page 1's K1 ({len(g1)} calls), CC 28 page 2's ({len(g2)} calls)")
        check(s0 == s1 and scr0 == scr1, f"{name}: on / page / selected knob / knob hold's block / screen unchanged "
              f"({s0[:3]} -> {s1[:3]}, kh {'same' if s0[3] == s1[3] else 'CHANGED'}, screen {scr0} -> {scr1})")
        h.close_gm()

    # ---- a held panel turn of another knob (K3: linked, so its held job shows), then a CC: knob hold's block unchanged, the held knob still held
    h.rest(); h.open_gm(0); h.knob(2); h.at(200); h.tap(0); kh0 = bytes(h.uc.mem_read(KH.KH, KH.SIZE))
    g = h.cc(20, 65); kh1 = bytes(h.uc.mem_read(KH.KH, KH.SIZE)); j = h.knob(2); st = h.stock
    check(kh0 == kh1 and g == ref1 and j == "p1" and not st,
          f"during a held K3 turn over Synth 1's view: CC 20 leaves knob hold alone, K3 still held (not Synth 1's knob) ({j}; kh {'same' if kh0 == kh1 else 'CHANGED'}; CC {len(g)} calls {'= ref' if g == ref1 else '!= ref'})")
    h.close_gm(); h.rest()

    # ---- not ours
    for desc, msg in (("channel 13, CC 20", (0xB0 | 12, 20, 70)), ("channel 15, CC 20", (0xB0 | 14, 20, 70)), ("channel 16, CC 20", (0xBF, 20, 70)),
                      ("channel 14, CC 19", (0xB0 | CH, 19, 70)), ("channel 14, CC 36", (0xB0 | CH, 36, 70)), ("channel 14, CC 120", (0xB0 | CH, 120, 0)),
                      ("channel 14, note on 20", (0x90 | CH, 20, 70)), ("channel 14, note off 28", (0x80 | CH, 28, 0)),
                      ("channel 14, program change", (0xC0 | CH, 20)), ("channel 14, pitch bend", (0xE0 | CH, 0, 70))):
        got = h.midi(*msg)
        check(got == [] and h.passed == 1, f"{desc}: no macro ({got}), passed on")
    h.ccrx(False); got = h.cc(20, 70); h.ccrx(True)
    check(got == [] and h.passed == 1, f"CC Rx off: CC 20 does nothing ({got}), passed on")

    # ---- an NRPN on channel 16 (Master FX, nrpn28) still reaches nrpn28
    n0 = h.nmin
    for m in ((0xBF, 99, 9), (0xBF, 98, 0), (0xBF, 6, 90)): h.midi(*m)
    check(h.nmin - n0 == 3, f"channel 16 NRPN 9:0 = 90: three messages reach nrpn28 ({h.nmin - n0})")
    del h; gc.collect()

    # ---- gmview's block unsigned (power-up RAM): reset, no call, no fault
    h = M(img, man, seed=12)
    h.uc.mem_write(G.GM, b"\0\0\0\0")
    try: got = h.cc(20, 70); ok = True
    except Exception as ex: got, ok = repr(ex), False
    sig = h.e.r32(G.GM)
    check(ok and got == [] and sig != 0, f"gmview's block unsigned: no fault, no call ({got}), signed after ({sig:#x})")
    del h; gc.collect()

    print(f"{man.get('marker', '?')} GMMIDI RESULT: {'ALL PASS' if not fails else f'{fails} FAIL'}")
    return fails


if __name__ == "__main__":
    sys.exit(1 if main(sys.argv[1:]) else 0)
