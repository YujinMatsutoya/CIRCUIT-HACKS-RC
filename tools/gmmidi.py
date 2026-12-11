"""R601SM (the user, 2026-12-11: «expose midi for global macros» -> receive only, channel 14, CC 20-35, relative 64 +- n, always): the global
macros of gmview's macro view (Mixer held + Patterns) move from incoming MIDI.

  * Channel 14, CC 20-27 = page 1 K1-K8, CC 28-35 = page 2 K1-K8 (the grid's columns).  Value 65-127 = up by value - 64 clicks, 0-63 = down by
    64 - value, 64 = nothing: the same event as that many clicks of the panel knob, on every track linked to it.
  * In any view, the macro view open or not, on any page: page 2's CCs always do page 2's job.  The macro view's selected knob, its page, its
    on byte and knob hold are left alone (incoming MIDI is not a panel knob).
  * Only with CC Rx on (the stock's own gate of the CC section: bit 1 of the receiver's [A + 0x14]).  The message then goes on down the chain as
    before (nrpn28, vcf21, the stock): a track set to channel 14 still gets it.

The MIDI input runs in the main loop (0x0801D5B8 -> 0x08020E94 -> the parser -> the subscribers -> 0x08051720), before the loop takes the DSP
service's lock (0x0801D5D4): the track handlers can be called from here, as the stock's own CC path does.

Code: c_gmmin, the head of the CC section of the MIDI-in function (0x08051834: r4 = the receiver A, r5 = the message), in front of nrpn28's
c_nmin.  It enters gmview's own loops over the linked tracks, after their page / selection bookkeeping: page 1 at kn_p1 + 2 (the row loop,
r7 = 0), page 2 at kg_l - 2 (the grid loop's movs r7, #0), each with the 8-word frame c_gmknob pushes (they end with its pop {r0-r2, r4-r7, pc}).
linein3.POST (after knobhold.rethread), at the end of the image; no RAM."""
from __future__ import annotations
import struct
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from thumb import Asm, b, b_cond, b_w, bl, cmp_imm, ldrb_imm, lsls_imm, lsrs_imm, mov_reg, pop_list, push_list, subs_imm8  # noqa: E402

SITE = 0x08051834                 # vcf21.STK_MIDIIN: the CC section of the MIDI-in function
CHAN = 14                         # 1-based
STATUS = 0xB0 | (CHAN - 1)
CC0, N = 20, 16                   # CC 20-27 page 1, 28-35 page 2
ON = False


def use():
    global ON
    ON = True


def code(base, L):
    a = Asm(base); E = a.emit
    a.label("c_gmmin")
    E(ldrb_imm, 0, 5, 0); E(cmp_imm, 0, STATUS); E(b_cond, "mm_pv", "ne")
    E(ldrb_imm, 1, 5, 1); E(subs_imm8, 1, CC0); E(cmp_imm, 1, N); E(b_cond, "mm_pv", "hs")
    E(ldrb_imm, 0, 4, 0x14); E(lsls_imm, 0, 0, 30); E(b_cond, "mm_pv", "pl")        # CC Rx off: the stock's gate
    E(ldrb_imm, 2, 5, 2); E(subs_imm8, 2, 64); E(b_cond, "mm_pv", "eq")              # r2 = the clicks
    E(push_list, [4, 5, 6, 7], lr=True)
    E(mov_reg, 6, 2); E(lsls_imm, 5, 1, 29); E(lsrs_imm, 5, 5, 29); E(lsrs_imm, 7, 1, 3)   # r5 = the knob, r6 = the delta, r7 = the page
    E(bl, L["c_gmst"]); E(mov_reg, 4, 0)                                             # r4 = GM (signed / reset as gmview does)
    E(cmp_imm, 7, 0); E(b_cond, "mm_2", "ne")
    E(bl, "mm_e1"); E(b, "mm_x")
    a.label("mm_2"); E(bl, "mm_e2")
    a.label("mm_x"); E(pop_list, [4, 5, 6, 7]); E(pop_list, [0])                     # lr back
    E(mov_reg, 14, 0)
    a.label("mm_pv"); E(b_w, L["prev"])
    a.label("mm_e1"); E(push_list, [0, 1, 2, 4, 5, 6, 7], lr=True); E(b_w, L["page1"])
    a.label("mm_e2"); E(push_list, [0, 1, 2, 4, 5, 6, 7], lr=True); E(b_w, L["page2"])
    return a.assemble()


def post(img, report):
    """linein3.POST: c_gmmin at the end of the image, the head of SITE."""
    import ct_fw
    import thumb
    BASE = ct_fw.APP_BASE
    assert ON
    g = {k: int(v, 16) for k, v in report["gmview"]["labels"].items()}
    hw = lambda ad: struct.unpack_from("<H", img, ad - BASE)[0]
    # the entries into gmview's loops, checked: page 1 = after kn_p1's strb r5, [r4, #O_LAST]; page 2 = the movs r7, #0 before kg_l
    import gmview as G
    assert hw(g["kn_p1"]) == 0x7000 | G.O_LAST << 6 | 4 << 3 | 5 and hw(g["kn_p1"] + 2) == 0x2700, hex(hw(g["kn_p1"]))
    assert hw(g["kg_l"] - 2) == 0x2700, hex(hw(g["kg_l"] - 2))
    import mpatch as MP
    prev = MP.bw_target(img, SITE, BASE)
    assert prev == int(report["nrpn28"]["labels"]["c_nmin"], 16), hex(prev)
    L = dict(c_gmst=g["c_gmst"], page1=g["kn_p1"] + 2, page2=g["kg_l"] - 2, prev=prev)
    at = (BASE + len(img) + 3) & ~3
    saved, thumb.OUTLINE = thumb.OUTLINE, None
    try: c, labels = code(at, L)
    finally: thumb.OUTLINE = saved
    img += bytes([0xFF]) * (at - BASE - len(img)) + c
    assert BASE + len(img) <= 0x0807FFFC, f"gmmidi: {BASE + len(img) - 0x0807FFFC} B over (the end must leave 0x0807FFFC free)"
    o = SITE - BASE; img[o:o + 4] = b_w(SITE, labels["c_gmmin"])
    report["gmmidi"] = dict(arm_start=hex(at), end=hex(BASE + len(img)), size=len(c), site=hex(SITE), prev=hex(prev),
                            labels={k: hex(v) for k, v in labels.items()}, entries=dict(page1=hex(L["page1"]), page2=hex(L["page2"])),
                            channel=CHAN, cc=[CC0, CC0 + N - 1])
