"""Offline checks for MCQ vs NAT explanation prompts. Does not call OpenAI."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'app'))

from services.ai_explanation_service import AIExplanationService


def check(name, condition):
    if not condition:
        raise AssertionError(name)
    print(f"PASS: {name}")


def main():
    service = AIExplanationService()
    nat_prompt = service._build_explanation_prompt({
        'question_text': 'Find the mean of the primes between 30 and 50.',
        'options': [],
        'correct_answer': '39.8',
        'topic': 'Number System',
        'subject': 'Engineering Mathematics',
        'difficulty_level': 'Medium',
        'question_type': 'nat',
        'bloom_level': 'Apply',
    })
    mcq_prompt = service._build_explanation_prompt({
        'question_text': 'What is the time complexity of binary search?',
        'options': ['O(1)', 'O(log n)', 'O(n)', 'O(n log n)'],
        'correct_answer': 'O(log n)',
        'topic': 'Searching',
        'subject': 'Algorithms',
        'difficulty_level': 'Easy',
        'question_type': 'MCQ',
        'bloom_level': 'Understand',
    })

    check('NAT prompt omits the Options block', '**Options:**' not in nat_prompt)
    check(
        'NAT prompt does not ask why other options are wrong',
        'Why other options are wrong' not in nat_prompt,
    )
    check('NAT prompt asks for the stored numerical answer', '39.8' in nat_prompt)
    check(
        'NAT prompt asks for common calculation mistakes',
        'Common calculation mistakes' in nat_prompt,
    )
    check(
        'NAT prompt forbids missing-option uncertainty',
        'Do not mention options, missing choices' in nat_prompt,
    )
    check('MCQ prompt still includes the Options block', '**Options:**' in mcq_prompt)
    check('MCQ prompt still lists option A', 'A) O(1)' in mcq_prompt)
    check(
        'MCQ prompt still asks why other options are wrong',
        'Why other options are wrong' in mcq_prompt,
    )
    print('All NAT explanation prompt checks passed.')


if __name__ == '__main__':
    main()
