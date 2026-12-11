"""Circuit Tracks 4486 - R601SM (marker "R601SM") = R601SK + gmmidi.use(): the global macros move from MIDI (channel 14, CC 20-27 page 1,
CC 28-35 page 2, relative 64 +- n, in any view; a personal build, the user, 2026-12-11).  Still no own writes to the card (rodisk.use_allpacks).
gmmidi.post runs after knobhold.rethread, the build's last steps."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))

if __name__ == "__main__":
    import rodisk, knobhold, linein3, gmmidi
    rodisk.use_allpacks()
    knobhold.use_gmhold()
    gmmidi.use()
    _real = linein3.main
    def _main(*a, **k):
        linein3.POST.append(knobhold.rethread)
        linein3.POST.append(gmmidi.post)
        return _real(*a, **k)
    linein3.main = _main
    src = Path(__file__).resolve().parent / "build_r601.py"
    t = src.read_text(encoding="utf-8")
    assert t.count('MARKER = "R601"') == 1
    t = t.replace('MARKER = "R601"', 'MARKER = "R601SM"')
    sys.argv = [str(src)] + sys.argv[1:]
    exec(compile(t, str(src), "exec"), {"__name__": "__main__", "__file__": str(src)})
