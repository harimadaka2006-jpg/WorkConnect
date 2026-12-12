"""Conservative job-post screening. Flags are review signals, not fraud verdicts.
Run: python risk_screen.py --self-test
     python risk_screen.py
No third-party dependencies. No model or GPU required.
"""
import argparse
import json
import re
import unicodedata


def normalize(text):
    text = unicodedata.normalize('NFKC', text).casefold()
    # Remove invisible format characters, retain marks in Indic scripts.
    return ' '.join(''.join(c for c in text if unicodedata.category(c) != 'Cf').split())


# Score is an illustrative review priority, not a probability.
RULES = {
    'upfront_payment': (3, (
        r'\b(?:pay|send|transfer|deposit|submit)\b[^.!?;\n]{0,45}\b(?:registration|joining|processing|security|training|application)\s*(?:fee|deposit|charge)\b',
        r'\b(?:registration|joining|processing|security|training|application)\s*(?:fee|deposit|charge)\b[^.!?;\n]{0,24}\b(?:required|mandatory|before joining|must be paid)\b',
        r'\b(?:pay|send|transfer)\b[^.!?;\n]{0,36}\b(?:before joining|to get (?:the |a )?job|to secure (?:the |a )?job)\b',
        r'(?:रजिस्ट्रेशन|पंजीकरण|जॉइनिंग)\s*(?:फीस|शुल्क)\s*(?:दो|दें|जमा करें|देना होगा)',
        r'(?:రిజిస్ట్రేషన్|జాయినింగ్)\s*(?:ఫీజు|రుసుము)\s*(?:చెల్లించండి|కట్టాలి|చెల్లించాలి)',
    )),
    'credential_request': (5, (
        r'\b(?:share|send|provide|tell|submit|enter)\s+(?:(?:us|me|your|the|bank|account|upi|card)\s+){0,5}(?:otp|pin|password|cvv|one[- ]time password)\b',
        r'(?:ओटीपी|otp|पिन|पासवर्ड)\s*(?:भेजें|बताएं|शेयर करें|दो)',
        r'(?:ఓటీపీ|ఓటిపి|otp|పిన్|పాస్‌వర్డ్|పాస్వర్డ్)\s*(?:పంపండి|చెప్పండి|ఇవ్వండి)',
    )),
    'income_claim': (2, (
        r'\b(?:earn|make|get paid)\b[^.!?;\n]{0,60}\bwithout (?:any )?(?:work|working|effort)\b',
        r'\bguaranteed\s+(?:income|returns|profit)\b',
        r'बिना\s*(?:काम|मेहनत)\s*(?:किए|किये)',
        r'పని\s*చేయకుండా\s*(?:డబ్బు|సంపాదించండి)',
    )),
    'pressure_tactic': (1, (
        r'\b(?:pay|transfer|deposit|send money)\s+(?:right now|immediately|within \d+ (?:minutes|hours))\b',
        r'\b(?:offer|vacancy|job)\s+(?:expires|closes)\s+unless you pay\b',
    )),
}
COMPILED = {key: (weight, tuple(re.compile(p) for p in patterns))
            for key, (weight, patterns) in RULES.items()}
# Skip only a directly preceding, simple English negation; do not suppress whole posts.
NEGATED = re.compile(r"(?:\b(?:never|don't|do not|must not|should not|no need to)\s+|\bno\s+)$")


def screening_flags(title, description):
    text = normalize(title) + '. ' + normalize(description)
    flags = []
    for key, (weight, patterns) in COMPILED.items():
        for pattern in patterns:
            for match in pattern.finditer(text):
                if (NEGATED.search(text[max(0, match.start()-45):match.start()])
                        or (key == 'upfront_payment' and re.search(r'\b(?:not|never)\s+(?:required|mandatory)\b', match.group()))):
                    continue
                flags.append({'code': key, 'weight': weight, 'evidence': match.group()})
                break
            else:
                continue
            break
    return flags


def fingerprint(title, description):
    # Preserve letters, numbers and Indic combining marks. Exact normalized text only.
    text = normalize(title) + ' ' + normalize(description)
    return ' '.join(''.join(c if unicodedata.category(c)[0] in 'LNM' else ' '
                            for c in text).split())


def screen_post(title, description, recent_same_author_posts=()):
    """recent_same_author_posts: prior posts from same author within chosen window.
    Each element is a dict with title/description. Exclude the post being edited.
    """
    flags = screening_flags(title, description)
    fp = fingerprint(title, description)
    copies = sum(fingerprint(p['title'], p['description']) == fp
                 for p in recent_same_author_posts) if fp else 0
    if copies >= 2:
        flags.append({'code': 'repeated_post', 'weight': 2,
                      'evidence': f'{copies} matching earlier posts by same author'})
    score = sum(f['weight'] for f in flags)
    priority = 'high_review' if score >= 5 else 'review' if score else 'no_flag'
    return {'review_priority': priority, 'rule_score': score, 'flags': flags}


def self_test():
    cases = [
        ('Farm work', 'Need 5 workers for paddy harvesting. INR 700 per day.', set()),
        ('Construction', 'No registration fee required.', set()),
        ('Construction', 'Registration fee is not required.', set()),
        ('Safety notice', 'Never share your OTP.', set()),
        ('Job offer', 'Pay INR 2,000 registration fee before joining.', {'upfront_payment'}),
        ('Job offer', 'Send your bank OTP to confirm employment.', {'credential_request'}),
        ('Job offer', 'Earn INR 50,000 daily without working.', {'income_claim'}),
        ('Job offer', 'Joining fee mandatory.', {'upfront_payment'}),
        ('Job offer', 'Pay immediately.', {'pressure_tactic'}),
        ('Vacancy', 'No registration fee required. Send your OTP.', {'credential_request'}),
        ('काम', 'रजिस्ट्रेशन फीस जमा करें', {'upfront_payment'}),
        ('పని', 'రిజిస్ట్రేషన్ ఫీజు చెల్లించండి', {'upfront_payment'}),
        ('काम', 'ओटीपी भेजें', {'credential_request'}),
        ('పని', 'ఓటీపీ పంపండి', {'credential_request'}),
        ('Farm work', 'Pay is INR 700 daily. Bring lunch.', set()),
    ]
    for title, desc, expected in cases:
        actual = {f['code'] for f in screen_post(title, desc)['flags']}
        assert actual == expected, (title, desc, expected, actual)
    old = {'title': 'Farm work', 'description': 'Harvest paddy.'}
    assert screen_post('Farm work', 'Harvest paddy.', [old])['review_priority'] == 'no_flag'
    assert screen_post('Farm work', 'Harvest paddy.', [old, old])['flags'][0]['code'] == 'repeated_post'
    assert screen_post('Job', 'Share your OTP.')['review_priority'] == 'high_review'
    print(f'{len(cases)+3}/{len(cases)+3} rule assertions passed.')
    print('Synthetic logic checks only, not real fraud detection accuracy.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--self-test', action='store_true')
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return
    print('Job post screening. Enter q as title to quit.')
    while True:
        try:
            title = input('\nTitle: ').strip()
            if title.casefold() == 'q':
                break
            if not title:
                continue
            description = input('Description: ')
        except (EOFError, KeyboardInterrupt):
            break
        print(json.dumps(screen_post(title, description), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
