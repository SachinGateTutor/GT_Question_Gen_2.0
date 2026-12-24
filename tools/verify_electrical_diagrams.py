"""Offline verification for electrical diagram rendering quality.

Default mode renders canonical samples through render_diagram() and checks:
- opaque white RGB PNGs
- non-blank images
- intact Schemdraw anchors after cleaning
- retries keep real RLC / logic components

Pass --live to also call OpenAI. Live mode is optional and not the default.
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile

from PIL import Image


ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
APP_DIR = os.path.join(ROOT, 'app')
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from services.diagram_service_new import render_diagram  # noqa: E402
from services.renderers.schemdraw_renderer import (  # noqa: E402
    apply_basic_cleaning,
    simplify_to_basic_elements,
    static_schemdraw_quality_issues,
)


INVERTING_OPAMP = '''
# Topic: inverting amplifier
import schemdraw
import schemdraw.elements as elm

d = schemdraw.Drawing(unit=3.6, fontsize=12)
op = elm.Opamp(leads=True)
d += op
d += elm.Line().left().at(op.in1).length(1)
d += elm.Resistor().left().label('Rin')
d += elm.SourceV().down().reverse().label('Vin')
d += elm.Ground()
d += elm.Line().down().at(op.in2).length(1.2)
d += elm.Ground()
d += elm.Line().up().at(op.in1).length(1.6)
d += elm.Resistor().right().tox(op.out).label('Rf')
d += elm.Line().down().to(op.out)
d += elm.Line().right().at(op.out).length(1.4).label('Vout', loc='right')
d.save(buffer)
'''

NONINVERTING_OPAMP = '''
# Topic: non-inverting amplifier
import schemdraw
import schemdraw.elements as elm

d = schemdraw.Drawing(unit=3.6, fontsize=12)
op = elm.Opamp(leads=True)
d += op
d += elm.Line().left().at(op.in2).length(1.6).label('Vin', loc='left')
d += elm.Line().down().at(op.in1).length(1.4)
d += elm.Resistor().down().label('Rg')
d += elm.Ground()
d += elm.Line().up().at(op.in1).length(1.6)
d += elm.Resistor().right().tox(op.out).label('Rf')
d += elm.Line().down().to(op.out)
d += elm.Line().right().at(op.out).length(1.4).label('Vout', loc='right')
d.save(buffer)
'''

RLC_THEVENIN = '''
# Topic: RLC Thevenin circuit
import schemdraw
import schemdraw.elements as elm

d = schemdraw.Drawing(unit=3.6, fontsize=12)
d += elm.SourceV().up().label('Vth')
d += elm.Resistor().right().label('Rth')
d += elm.Inductor().right().label('L')
d += elm.Capacitor().down().label('C')
d += elm.Line().left().tox(0)
d += elm.Ground()
d.save(buffer)
'''

BJT_DIODE = '''
# Topic: BJT diode circuit
import schemdraw
import schemdraw.elements as elm

d = schemdraw.Drawing(unit=3.6, fontsize=12)
q = elm.BjtNpn(circle=True)
d += q
d += elm.Resistor().up().at(q.collector).label('Rc')
d += elm.Line().right().length(0.8)
d += elm.Diode().right().label('D')
d += elm.Resistor().left().at(q.base).label('Rb')
d += elm.Ground().at(q.emitter)
d.save(buffer)
'''

LOGIC_GATES = '''
# Topic: logic gates
import schemdraw
import schemdraw.elements as elm
import schemdraw.logic as logic

d = schemdraw.Drawing(unit=3.6, fontsize=12)
g = logic.And()
d += g
d += elm.Line().at(g.in1).left().label('A', loc='left')
d += elm.Line().at(g.in2).left().label('B', loc='left')
d += elm.Line().at(g.out).right().label('Y', loc='right')
d.save(buffer)
'''

MATPLOTLIB_LEGEND = '''
# Topic: Bode plot
import matplotlib.pyplot as plt
import numpy as np

fig, ax = plt.subplots(figsize=(8, 5))
freq = np.logspace(1, 5, 200)
gain = 20 * np.log10(1 / np.sqrt(1 + (freq / 1000) ** 2))
ax.semilogx(freq, gain, color='#111827', label='|H(f)|')
ax.set_xlabel('Frequency (Hz)')
ax.set_ylabel('Gain (dB)')
ax.legend(loc='upper right')
ax.grid(True, which='both', alpha=0.3)
plt.savefig('output.png')
'''

ANCHOR_SOURCE = '''
import schemdraw
import schemdraw.elements as elm
d = schemdraw.Drawing()
op = d.add(elm.Opamp(leads=True))
d.add(elm.Resistor().at(op.start).left().label('Rin'))
d.add(elm.Line().at(op.in1).left())
d.add(elm.Line().at(op.out).right())
d.save(buffer)
'''


def _assert(condition, message):
    if not condition:
        raise AssertionError(message)


def _png_ok(path):
    _assert(os.path.exists(path), f'missing PNG: {path}')
    with Image.open(path) as image:
        _assert(image.mode in ('RGB', 'RGBA'), f'{path} mode is {image.mode}')
        rgb = image.convert('RGB')
        width, height = rgb.size
        _assert(width > 20 and height > 20, f'{path} is too small: {rgb.size}')
        corners = [
            rgb.getpixel((0, 0)),
            rgb.getpixel((width - 1, 0)),
            rgb.getpixel((0, height - 1)),
            rgb.getpixel((width - 1, height - 1)),
        ]
        _assert(all(pixel == (255, 255, 255) for pixel in corners), f'{path} corners are not white: {corners}')
        extrema = rgb.getextrema()
        _assert(not all(low == 255 and high == 255 for low, high in extrema), f'{path} is blank')
        rgba = image.convert('RGBA')
        alpha = rgba.getchannel('A')
        _assert(alpha.getextrema() == (255, 255), f'{path} is not opaque')


def _render_sample(name, code, library, output_folder):
    filename = render_diagram(code, library, output_folder)
    _assert(filename, f'{name} failed to render')
    path = os.path.join(output_folder, filename)
    _png_ok(path)
    print(f'  PASS render {name}: {filename}')
    return path


def run_offline():
    print('Electrical diagram offline verification')

    cleaned = apply_basic_cleaning(ANCHOR_SOURCE)
    for anchor in ('.start', '.in1', '.out'):
        _assert(anchor in cleaned, f'cleaning stripped {anchor}:\n{cleaned}')
    _assert('op = elm.Opamp(leads=True)' in cleaned, 'cleaning dropped the op-amp node variable')
    print('  PASS cleaning preserves .start/.in1/.out and node variables')

    retry_src = 'd += elm.Resistor()\nd += elm.Capacitor()\nd += elm.Inductor()\nd += elm.Ground()\nd += elm.Battery()\nd += logic.And()'
    simplified = simplify_to_basic_elements(retry_src)
    for token in ('Resistor', 'Capacitor', 'Inductor', 'Ground', 'Battery', 'logic.And'):
        _assert(token in simplified, f'retry simplification dropped {token}')
    _assert('elm.Line()' not in simplified, 'retry simplification replaced circuit parts with Line')
    print('  PASS forced retry keeps real RLC, source, ground, and logic components')

    wrong_rf = "op = elm.Opamp(leads=True)\nd += elm.Resistor().at(op.out).to(op.in2).label('Rf')"
    _assert(
        static_schemdraw_quality_issues(wrong_rf, 'inverting amplifier'),
        'quality gate missed inverted feedback on in2',
    )
    _assert(
        not static_schemdraw_quality_issues(wrong_rf, 'Schmitt trigger comparator'),
        'quality gate incorrectly flagged a comparator/Schmitt topic',
    )
    print('  PASS op-amp feedback check skips comparator/Schmitt topics')

    with tempfile.TemporaryDirectory(prefix='electrical_verify_') as output_folder:
        _render_sample('inverting op-amp', INVERTING_OPAMP, 'schemdraw', output_folder)
        _render_sample('non-inverting op-amp', NONINVERTING_OPAMP, 'schemdraw', output_folder)
        _render_sample('RLC/Thevenin', RLC_THEVENIN, 'schemdraw', output_folder)
        _render_sample('BJT/diode', BJT_DIODE, 'schemdraw', output_folder)
        _render_sample('logic gates', LOGIC_GATES, 'schemdraw', output_folder)
        _render_sample('matplotlib legend loc', MATPLOTLIB_LEGEND, 'matplotlib', output_folder)

    print('Offline electrical verification passed')


def run_live():
    from services.openai_service import determine_best_library, generate_mcq_and_diagram

    print('Live OpenAI verification')
    library, reason = determine_best_library('Electronics', 'inverting op-amp amplifier', True)
    _assert(library == 'schemdraw', f'expected schemdraw routing, got {library} ({reason})')
    print(f'  PASS live library routing: {library}')

    result = generate_mcq_and_diagram({
        'subject': 'Electronics',
        'topic': 'inverting amplifier',
        'stream': 'Engineering',
        'requires_diagram': True,
        'question_type': 'MCQ',
    })
    _assert(result, 'live generate_mcq_and_diagram returned no result')
    print('  PASS live generate_mcq_and_diagram returned a payload')


def main():
    parser = argparse.ArgumentParser(description='Verify electrical diagram rendering quality')
    parser.add_argument('--live', action='store_true', help='Also call OpenAI; off by default')
    args = parser.parse_args()
    run_offline()
    if args.live:
        run_live()


if __name__ == '__main__':
    main()
