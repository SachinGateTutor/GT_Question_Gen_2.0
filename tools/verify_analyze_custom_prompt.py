"""Offline checks for the optional custom prompt in the Analyze Topic flow."""
import contextlib
import io
import json
import os
import sys
from types import SimpleNamespace
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'app'))
sys.path.insert(0, ROOT)

import main as server
from services import openai_service
from services.net_backend_service import net_backend_service

HEADERS = {'Authorization': 'Bearer test'}
BASE = {'course_id': 1, 'stream_id': 2, 'subject_id': 3, 'topic_id': 4, 'question_type': 'MCQ'}
PROMPT = 'Focus only on entropy'
MIX = {
    'total_questions': 10, 'diagram_questions': 2, 'option_diagram_questions': 0,
    'text_only_questions': 8, 'code_questions': 0, 'reasoning': 'Narrow scope.',
}
TEXT_QUESTION = """Question: What happens to entropy in an isolated system?
A. It never decreases
B. It always decreases
C. It is always zero
D. It is negative
Answer: A
Explanation: The second law forbids a decrease in total entropy.
"""

calls = []


def check(name, condition):
    if not condition:
        raise AssertionError(name)
    print(f"PASS: {name}")


def fake_create(**kwargs):
    calls.append(kwargs)
    prompt = kwargs['messages'][0]['content']
    if 'exam-paper designer' in prompt:
        body = dict(MIX)
        if 'USER CUSTOM PROMPT' in prompt:
            body['focus_areas'] = ['  Entropy change ', 'entropy change', 7, '', 'Irreversibility']
        content = json.dumps(body)
    else:
        content = TEXT_QUESTION
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


class InlineThread:
    def __init__(self, target, args, **_):
        self.target, self.args = target, args

    def start(self):
        self.target(*self.args)


def post(path, **extra):
    calls.clear()
    with contextlib.redirect_stdout(io.StringIO()):
        return server.app.test_client().post(path, json={**BASE, **extra}, headers=HEADERS)


def prompts():
    return [c['messages'][0]['content'] for c in calls]


def plan(count=3, **extra):
    return {'total_questions': count, 'diagram_questions': 0, 'option_diagram_questions': 0,
            'text_only_questions': count, 'code_questions': 0, **extra}


def run_checks():
    for path in ('/api/analyze-topic', '/api/generate-random'):
        for label, bad in (('non-text', 123), ('too-long', 'x' * 2001)):
            res = post(path, question_plan=plan(), custom_prompt=bad)
            body = res.get_json()
            check(f'{path} rejects {label} prompt', res.status_code == 400 and body['success'] is False
                  and 'custom_prompt' in body['error'] and not calls)

    for extra in ({}, {'custom_prompt': None}, {'custom_prompt': '   '}):
        res = post('/api/analyze-topic', **extra)
        check(f'analysis without prompt is unchanged {extra}', res.status_code == 200
              and res.get_json()['analysis'] == MIX and 'focus_areas' not in prompts()[0]
              and calls[0]['max_completion_tokens'] == 500)

    res = post('/api/analyze-topic', custom_prompt=f'  {PROMPT}  ')
    check('analysis receives the custom prompt', f'<<<\n    {PROMPT}\n' in prompts()[0])
    check('analysis cleans focus areas', res.get_json()['analysis']['focus_areas'] == ['Entropy change', 'Irreversibility'])
    check('2000-character prompt is accepted', post('/api/analyze-topic', custom_prompt='x' * 2000).status_code == 200)

    post('/api/generate-random', question_plan=plan(focus_areas=['Ignored area']))
    check('batch without prompt ignores focus areas', len(calls) == 3
          and all('FACULTY DETAIL' not in p and 'Ignored area' not in p
                  and 'Use this specific question format:' in p for p in prompts()))

    post('/api/generate-random', question_plan=plan(focus_areas=['Area one', 'Area two']), custom_prompt=PROMPT)
    check('batch rotates focus areas with the full prompt', [
        p for p, area in zip(prompts(), ['Area one', 'Area two', 'Area one'])
        if f'{PROMPT}\nFocus for this question: {area}\n' in p
    ] == prompts() and len(calls) == 3)

    post('/api/generate-random', question_plan=plan(2, focus_areas='bad'), custom_prompt=PROMPT)
    check('batch falls back to the prompt alone', len(calls) == 2
          and all(PROMPT in p and 'Focus for this question' not in p for p in prompts()))
    code_prompt = openai_service.generate_programming_question_prompt('Pointers', 'MCQ', PROMPT, subject='C Programming')
    check('custom prompt outranks the random question format', all(
        'Use this specific question format:' not in p for p in prompts() + [code_prompt]))

    args = ('Thermodynamics', 'Thermal Engineering', 'Mechanical Engineering', 'MCQ', False, 'matplotlib')
    diagram = openai_service.generate_diagram_question_prompt(*args, 'Use numerical examples')
    check('diagram prompt drops fixed CS templates', 'Choose a question format that fits Thermodynamics' in diagram
          and '{data_structure}' not in diagram)
    check('style instructions are supported', 'use that style' in diagram)
    check('diagram prompt without custom prompt keeps its template',
          'Choose a question format that fits' not in openai_service.generate_diagram_question_prompt(*args, ''))


def main():
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=fake_create)))
    with contextlib.ExitStack() as stack:
        stack.enter_context(mock.patch.object(server, 'verify_jwt_signature', return_value={'sub': '1'}))
        stack.enter_context(mock.patch.object(server, 'threading', SimpleNamespace(Thread=InlineThread)))
        stack.enter_context(mock.patch.object(openai_service, 'get_openai_client', return_value=client))
        for name, value in (
            ('get_topic_by_id', {'success': True, 'topic_name': 'Thermodynamics', 'data': {}}),
            ('get_subject_by_id', {'success': True, 'subject_name': 'Thermal Engineering', 'data': {}}),
            ('get_stream_by_id', {'success': True, 'stream_name': 'Mechanical Engineering'}),
            ('store_question', {'success': True, 'question_id': 1, 'jkuh': 1}),
        ):
            stack.enter_context(mock.patch.object(net_backend_service, name, return_value=value))
        run_checks()
    print('All offline checks passed')


if __name__ == '__main__':
    main()
