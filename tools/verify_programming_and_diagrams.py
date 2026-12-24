"""Offline checks for programming parse, flag aliases, Graphviz labels, and PNG size cap."""
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, 'app')
sys.path.insert(0, APP)
sys.path.insert(0, ROOT)

from main import _payload_flag
from services.openai_service import (
    parse_openai_response,
    generate_programming_question_prompt,
    generate_diagram_question_prompt,
    generate_regular_question_prompt,
    _is_c_programming_topic,
    _programming_language_for_backend,
)
from services.renderers.graphviz_renderer import apply_graphviz_fixes
from services.diagram_service_new import _cap_diagram_png, MAX_DIAGRAM_WIDTH, MAX_DIAGRAM_HEIGHT
from PIL import Image


PROGRAMMING_OK = """Question: What will be the output of the following code?
Code:
```c
#include <stdio.h>
int main(void) {
    int temperature = 25;
    if (temperature > 20) {
        printf("Warm\\n");
    }
    return 0;
}
```
A. Warm
B. Cool
C. Warm Cool
D. No output
Answer: A
Explanation: temperature is 25, so the program prints Warm.
"""

PROGRAMMING_MISSING_CODE = """Question: Which statement about realloc is correct?
A. Option A
B. Option B
C. Option C
D. Option D
Answer: B
Explanation: Use a temporary pointer.
"""

TEXT_OK = """Question: Which statement best describes realloc failure handling?
A. Free the pointer first
B. Store the result in a temporary pointer
C. Ignore the return value
D. Assign realloc directly
Answer: B
Explanation: A temporary pointer preserves the original allocation.
"""

DIAGRAM_PYTHON = """Question: Which path is taken?
A. Left
B. Right
C. Both
D. Neither
Answer: A
Explanation: The left path is taken.
Library: graphviz
PythonCode:
```python
import graphviz
dot = graphviz.Digraph()
dot.node('A', 'Start')
dot.render('x')
```
"""

OPTION_DIAGRAMS = """Question: Which tree is shown for this topic?
A. Balanced tree
B. Left-skewed tree
C. Right-skewed tree
D. Empty tree
Answer: A
Explanation: Option A is balanced.
Library: graphviz
OptionACode:
```
import graphviz
dot = graphviz.Digraph()
dot.node('A', 'Balanced')
dot.render('a')
```
OptionBCode:
```python
import graphviz
dot = graphviz.Digraph()
dot.node('B', 'Left')
dot.render('b')
```
OptionCCode:
```python
import graphviz
dot = graphviz.Digraph()
dot.node('C', 'Right')
dot.render('c')
```
OptionDCode:
```python
import graphviz
dot = graphviz.Digraph()
dot.node('D', 'Empty')
dot.render('d')
```
"""

COMBINED_DIAGRAMS = """Question: Which output matches the shared C buffer diagram?
A. First state
B. Second state
C. Third state
D. Fourth state
Answer: A
Explanation: The shared figure is the given buffer.
Library: graphviz
PythonCode:
```python
import graphviz
dot = graphviz.Digraph()
dot.node('Q', 'Shared buffer')
dot.render('q')
```
OptionACode:
```python
import graphviz
dot = graphviz.Digraph()
dot.node('A', 'First state')
dot.render('a')
```
OptionBCode:
```python
import graphviz
dot = graphviz.Digraph()
dot.node('B', 'Second state')
dot.render('b')
```
OptionCCode:
```python
import graphviz
dot = graphviz.Digraph()
dot.node('C', 'Third state')
dot.render('c')
```
OptionDCode:
```python
import graphviz
dot = graphviz.Digraph()
dot.node('D', 'Fourth state')
dot.render('d')
```
"""


def check(name, condition):
    if not condition:
        raise AssertionError(name)
    print(f"PASS: {name}")


def main():
    check(
        'camelCase programming flag is accepted',
        _payload_flag({'isProgrammingQuestion': True}, 'is_programming_question', 'isProgrammingQuestion'),
    )
    check(
        'string false stays off',
        not _payload_flag({'is_programming_question': 'false'}, 'is_programming_question', 'isProgrammingQuestion'),
    )
    check(
        'missing programming flag stays off',
        not _payload_flag({}, 'is_programming_question', 'isProgrammingQuestion'),
    )
    check(
        'include_option_diagrams alias is accepted',
        _payload_flag({'include_option_diagrams': True}, 'requires_option_diagrams', 'include_option_diagrams'),
    )
    check('Programming in C is treated as C', _is_c_programming_topic('Programming in C'))
    check('C++ is not treated as C', not _is_c_programming_topic('C++'))
    check(
        'backend subject C Programming selects C even when topic is Pointers',
        _programming_language_for_backend('C Programming', 'Pointers') == 'C',
    )
    check(
        'backend subject Java Programming selects Java',
        _programming_language_for_backend('Java Programming', 'Inheritance') == 'Java',
    )
    c_prompt = generate_programming_question_prompt(
        'Pointers', 'MCQ', '', subject='C Programming', stream='Computer Science Engineering'
    )
    check('programming prompt names the backend subject', "Subject: C Programming" in c_prompt)
    check('programming prompt names the backend topic', "Topic: Pointers" in c_prompt)
    check('programming prompt names the backend stream', "Stream: Computer Science Engineering" in c_prompt)
    check('C programming prompt asks for C code', 'code snippet in C and' in c_prompt and '```c' in c_prompt)
    check('C programming prompt does not use the C++ fallback', '```c++' not in c_prompt and 'cout <<' not in c_prompt)

    option_prompt = generate_diagram_question_prompt(
        'Programming in C',
        'C Programming',
        'Computer Science Engineering',
        'MCQ',
        True,
        'graphviz',
        '',
    )
    check('option diagram prompt names the backend subject', "subject 'C Programming'" in option_prompt)
    check('option diagram prompt names the backend topic', "topic 'Programming in C'" in option_prompt)
    check('option diagram prompt names the backend stream', 'Computer Science Engineering' in option_prompt)
    check('option diagram prompt requires four option codes', all(f'Option{letter}Code:' in option_prompt for letter in 'ABCD'))
    check('option diagram prompt keeps diagrams compact', 'compact' in option_prompt.lower())
    check('option-only prompt does not require a main PythonCode section', 'DO NOT include a main PythonCode section' in option_prompt)

    regular_prompt = generate_regular_question_prompt(
        'Thermodynamics',
        'Mechanical Engineering',
        'Mechanical Engineering',
        'MCQ',
        'Focus on entropy and the second law',
        topic_summary='Entropy, heat engines, and the second law.',
    )
    check('regular prompt names the backend stream', 'Stream: Mechanical Engineering' in regular_prompt)
    check('regular prompt names the backend subject', 'Subject: Mechanical Engineering' in regular_prompt)
    check('regular prompt names the backend topic', 'Topic: Thermodynamics' in regular_prompt)
    check('regular prompt keeps optional topic summary', 'Entropy, heat engines, and the second law.' in regular_prompt)
    check('regular prompt keeps optional custom prompt', 'Focus on entropy and the second law' in regular_prompt)

    combined_prompt = generate_diagram_question_prompt(
        'Programming in C',
        'C Programming',
        'Computer Science Engineering',
        'MCQ',
        True,
        'graphviz',
        '',
        requires_diagram=True,
    )
    check('combined diagram prompt requires a main PythonCode section', 'PythonCode:' in combined_prompt)
    check('combined diagram prompt requires four option codes', all(f'Option{letter}Code:' in combined_prompt for letter in 'ABCD'))
    check('combined diagram prompt names the backend subject', "subject 'C Programming'" in combined_prompt or 'Subject: C Programming' in combined_prompt)

    parsed = parse_openai_response(PROGRAMMING_OK, is_programming_question=True)
    check('programming parse has no error', not parsed.get('error'))
    check('programming question keeps fenced snippet', '```' in parsed.get('question_text', '') and '#include' in parsed.get('question_text', ''))
    check('programming options are real', parsed.get('options') == ['Warm', 'Cool', 'Warm Cool', 'No output'])
    check('programming parse does not steal diagram code', not parsed.get('diagram_code'))

    missing = parse_openai_response(PROGRAMMING_MISSING_CODE, is_programming_question=True)
    check('programming parse rejects missing snippet and placeholders', bool(missing.get('error')))

    text = parse_openai_response(TEXT_OK)
    check('text parse still works without programming flag', not text.get('error') and text.get('options')[1].startswith('Store'))
    check('text parse still fills no snippet requirement', '```' not in text.get('question_text', ''))

    diagram = parse_openai_response(DIAGRAM_PYTHON)
    check('diagram parse still extracts drawing code', bool(diagram.get('diagram_code')) and 'graphviz' in diagram.get('diagram_code'))
    check('diagram drawing code is not pasted into question text', 'Digraph' not in diagram.get('question_text', ''))

    option_diagrams = parse_openai_response(OPTION_DIAGRAMS)
    option_codes = option_diagrams.get('option_diagram_codes') or {}
    check('option diagram parse reads untagged fences', 'Balanced' in (option_codes.get('A') or ''))
    check('option diagram parse keeps four option codes', all(option_codes.get(letter) for letter in 'ABCD'))
    check('option-only parse does not steal option A as the question diagram', not option_diagrams.get('diagram_code'))

    combined = parse_openai_response(COMBINED_DIAGRAMS)
    combined_options = combined.get('option_diagram_codes') or {}
    check('combined parse keeps the shared question diagram', 'Shared buffer' in (combined.get('diagram_code') or ''))
    check('combined parse keeps four option codes', all(combined_options.get(letter) for letter in 'ABCD'))
    check('combined parse does not copy option A into the question diagram', 'First state' not in (combined.get('diagram_code') or ''))

    sample = '''
dot = graphviz.Digraph()
dot.node('A', '4096-slot FIFO circular buffer')
buffer = BytesIO()
dot.render(buffer, format='png')
'''
    fixed = apply_graphviz_fixes(sample, os.path.join('out', 'graphviz_testid.png'))
    check('buffer word in label is preserved', 'circular buffer' in fixed)
    check('filename is not injected into label', 'graphviz_testid' not in fixed.split('dot.node')[1].split('dot.render')[0])
    check('render target uses output filename', 'dot.render("graphviz_testid"' in fixed)
    check('graphviz size limit is injected', "dot.attr(size='10,7.5', dpi='96')" in fixed)

    tmp = tempfile.mkdtemp()
    try:
        tall = os.path.join(tmp, 'tall.png')
        Image.new('RGB', (506, 1333), 'white').save(tall)
        _cap_diagram_png(tall)
        with Image.open(tall) as img:
            check('tall diagram is capped', img.size[0] <= MAX_DIAGRAM_WIDTH and img.size[1] <= MAX_DIAGRAM_HEIGHT)

        wide = os.path.join(tmp, 'wide.png')
        Image.new('RGB', (2200, 218), 'white').save(wide)
        _cap_diagram_png(wide)
        with Image.open(wide) as img:
            check('wide diagram is capped', img.size[0] <= MAX_DIAGRAM_WIDTH and img.size[1] <= MAX_DIAGRAM_HEIGHT)

        small = os.path.join(tmp, 'small.png')
        Image.new('RGB', (400, 300), 'white').save(small)
        _cap_diagram_png(small)
        with Image.open(small) as img:
            check('small diagram is left unchanged', img.size == (400, 300))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print('All offline checks passed')


if __name__ == '__main__':
    main()
