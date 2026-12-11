# R601SM — device test (personal build, not a release)

R601SM = R601SK + `gmmidi.use()` (`tools/build_r601sm.py`): the global macros of the macro view (Mixer held + Patterns) move from incoming
MIDI. Still no writes of its own to the card.

| Channel 14 | Does |
|---|---|
| CC 20-27 | page 1, K1-K8 (each linked track's knob) |
| CC 28-35 | page 2, K1-K8 (the grid: each lit row of that knob's column) |

Relative values: 65-127 = up by (value − 64) clicks, 0-63 = down by (64 − value), 64 = nothing. Works in any view, macro view open or not;
it does not change the macro view's page, selected knob or knob hold. Needs CC Rx on (Setup). The message still goes on to the rest of the unit,
so a track set to channel 14 also gets it.

Emulation: `emu_gmmidi.py` (59 checks), plus `emu_khgm`, `emu_knobhold`, `emu_gmview`, `emu_ledstack`, `emu_kbin`. Image `0x6FFFA` (2 B free
before `0x0807FFFC`).

1. Setup: CC Rx on. In the macro view, link K1 (page 1) to a track or two, close the view, go to any other view.
2. Send CC 20 = 65 on channel 14 a few times: the linked tracks' knobs go up one click each time; CC 20 = 63 goes down; CC 20 = 64 does nothing.
3. A larger jump (CC 20 = 80 = 16 clicks, CC 20 = 0 = 64 clicks down): moves as far as turning the panel knob that much.
4. Page 2: light a row of K1's column in the grid, send CC 28 = 65: that track's parameter moves, from any view and from page 1.
5. Turn CC Rx off: nothing moves.
6. Controllers in "relative (offset 64 / binary offset)" mode send exactly this; an absolute knob or a DAW lane does not (see the note in the PR).
7. Other channels and other MIDI (notes, Master FX NRPNs on 16, MIDI 1 / 2's own CCs) behave as before.
