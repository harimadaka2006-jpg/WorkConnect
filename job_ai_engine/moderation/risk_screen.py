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


def normalize_pattern(pattern):
    """Rules must be in the same form as the text: composed, without joiners."""
    return ''.join(c for c in unicodedata.normalize('NFC', pattern) if unicodedata.category(c) != 'Cf')


# Building blocks for the rules. Every gap is bounded and stays inside one sentence.
FEE_KIND = (r'(?:registration|registeration|joining|processing|security|training|application|verification|enrol?lment|'
            r'interview|document(?:ation)?|uniform|id card|kit|form|placement|consultancy|medical|gate pass|refundable|caution)')
FEE = FEE_KIND + r'\s*(?:fees?|deposits?|charges?|amount|money)'
AMOUNT = r'(?:(?:rs|inr|₹|రూ|रु)\s*\.?\s*(?<!\d)\d{2,7}(?!\d)|(?<!\d)\d{2,7}(?!\d)\s*(?:rs|inr|/-|rupees?|rupa(?:ya|ye|yalu|ylu|y)|రూపాయలు|రూపాయల|రూ|रुपये|रुपए|रूपये|रुपया|रु)|(?<!\d)\d{3,7}(?!\d))'
PURPOSE = (r'(?:before joining|to (?:confirm|get|secure|book|reserve|join|register|apply)\b|'
           r'for (?:(?:the|your|an?) )?(?:id card|uniform|registration|joining|training|kit|form|interview|verification|medical|documents?|gate pass|seat|slot)\b)')
WALLET = r'(?:phone ?pe|g ?pay|google pay|paytm|upi|bhim|(?:this|my|our|below|given) (?:number|account)|\d{10})'
TE_FEE = (r'(?:రిజిస్ట్రేషన్|జాయినింగ్|సెక్యూరిటీ|ట్రైనింగ్|శిక్షణ|ప్రాసెసింగ్|అప్లికేషన్|దరఖాస్తు|నమోదు|ఐడీ కార్డు?|యూనిఫాం)'
          r'\s*(?:ఫీజు|ఫీజ్|రుసుము|ఛార్జీ|చార్జీ|డిపాజిట్)')
HI_FEE = (r'(?:रजिस्ट्रेशन|पंजीकरण|जॉइनिंग|ज्वाइनिंग|जॉइनिंग|सिक्योरिटी|सुरक्षा|ट्रेनिंग|प्रशिक्षण|प्रोसेसिंग|आवेदन|फॉर्म|आईडी कार्ड|यूनिफॉर्म|वर्दी)'
          r'\s*(?:की |का |के )?(?:फीस|फ़ीस|फी|शुल्क|चार्ज|डिपॉजिट|डिपॉज़िट|जमा राशि)')
# Orders to the reader ("pay", "send"), not promises by the employer ("we will pay").
TE_PAY = r'(?:కట్టాలి|కట్టండి|చెల్లించాలి|చెల్లించండి|పంపండి|పంపాలి|పంపించండి|జమ చేయండి|జమ చేయాలి|డిపాజిట్ చేయండి|డిపాజిట్ చేయాలి|ఫోన్ ?పే చేయండి|గూగుల్ ?పే చేయండి)'
HI_PAY = (r'(?:(?:भेजो|भेजें|भेजिए|भेजना|भेज दें|भेज दो|जमा करें|जमा करो|जमा करना|जमा कराएं|देना होगा|देने होंगे|देना पड़ेगा|दीजिए|'
          r'ट्रांसफर करें|ट्रांसफर करो|फोन ?पे करें|फोन ?पे करो|गूगल ?पे करें|पे करें|पे करो)(?![\u0900-\u097f])|(?:दो|दें)(?=\s*(?:[.!?;,]|$)))')
ROMAN_PAY = r'(?:kattali|kattandi|kattaali|chellinchali|chellinchandi|pampandi|pampali|pampinchandi|bhejo|bhejna|bhejiye|jama (?:karo|kare|karna|karein)|dena hoga|dene honge|dena padega)\b'
SECRET = r'(?:otp|pin(?!\s*code)|password|cvv|one[- ]time password|atm card|(?:debit|credit) card|bank (?:account|details|a/c)|account number)'

# Score is an illustrative review priority, not a probability.
RULES = {
    'upfront_payment': (3, (
        # Naming such a fee is enough, unless the post says there is none.
        r'\b' + FEE + r'\b(?!\s+(?:slips?|counter|clerk|receipts?|register)\b)',
        r'\b(?:pay|send|transfer|deposit|submit|give)\b[^.!?;]{0,30}?' + AMOUNT + r'[^.!?;]{0,50}?\b' + PURPOSE,
        r'\b(?:pay|send|transfer|deposit)\b[^.!?;]{0,15}?' + AMOUNT + r'\s*(?:only\s*)?(?:to|on|in)\s+(?:my |our |the )?' + WALLET,
        r'\b(?:send|transfer|deposit)\b[^.!?;]{0,15}?' + AMOUNT + r'\s*(?:only\s*)?(?:by|via|through|using)\s+' + WALLET,
        r'\b(?:pay|transfer|send (?:the )?(?:money|amount))\b(?!\s*(?:is|will|and|details|rate|scale|slip|:))[^.!?;]{0,36}\b(?:before joining|to (?:get|secure|confirm) (?:the |a |your |this )?job)\b',
        TE_FEE, HI_FEE,
        AMOUNT + r'[^.!?;]{0,25}?' + TE_PAY,
        AMOUNT + r'[^.!?;]{0,25}?' + HI_PAY,
        AMOUNT + r'[^.!?;]{0,25}?\b' + ROMAN_PAY,
    )),
    'credential_request': (5, (
        r'\b(?:share|send|provide|tell|submit|enter|give|whatsapp)\s+(?:(?:us|me|your|the|bank|account|upi|card|aadhaa?r|adhaa?r|pan|atm|number|photo|copy|details|and|or|\d-?digit)\s*[,&]?\s+){0,7}' + SECRET + r'\b',
        r'(?:ओटीपी|otp|पिन|पासवर्ड)\s*(?:नंबर |कोड )?(?:भेजें|भेजो|बताएं|बताओ|बताइए|शेयर करें|शेयर करो|दो|दें)(?![\u0900-\u097f])',
        r'(?:ఓటీపీ|ఓటిపి|otp|పిన్|పాస్‌వర్డ్|పాస్వర్డ్)\s*(?:నంబర్ |కోడ్ )?(?:పంపండి|చెప్పండి|ఇవ్వండి|షేర్ చేయండి)',
        r'\b(?:otp|pin|password)\s+(?:number |code )?(?:cheppandi|pampandi|ivvandi|bhejo|batao|bataiye|share chey(?:y)?andi|share karo)\b',
    )),
    'income_claim': (2, (
        r'\b(?:earn|make|get paid)\b[^.!?;]{0,60}\bwithout (?:any )?(?:work|working|effort)\b',
        r'\bguaranteed\s+(?:income|returns|profit)\b',
        r'\b(?:work|job|sitting) (?:from|at) home\b[^.!?;]{0,50}\b(?:earn|income)\b[^.!?;]{0,20}(?<!\d)\d{3,7}(?!\d)',
        r'\bearn\b[^.!?;]{0,30}(?<!\d)\d{3,7}(?!\d)[^.!?;]{0,30}\b(?:from|at) home\b',
        r'\bearn\b[^.!?;\d]{0,20}(?<!\d)(?:[3-9]\d{3}|\d{5,7})(?!\d)\s*(?:rs|inr|rupees|/-)?\s*(?:daily|per day|a day|every day|/ ?day)\b',
        r'बिना\s*(?:काम|मेहनत)\s*(?:किए|किये)',
        r'घर बैठे[^.!?;]{0,40}(?:कमाएं|कमाओ|कमाइए|कमाये|कमाई)',
        r'పని\s*చేయకుండా\s*(?:డబ్బు|సంపాదించండి)',
        r'ఇంటి (?:నుండి|నుంచి|వద్ద)[^.!?;]{0,40}సంపాదించ',
    )),
    'pressure_tactic': (1, (
        r'\b(?:pay|transfer|deposit|send money)\s+(?:right now|immediately|within \d+ (?:minutes|hours))\b(?!\s+(?:after|on|when))',
        r'\b(?:offer|vacancy|job)\s+(?:expires|closes)\s+unless you pay\b',
    )),
}
COMPILED = {key: (weight, tuple(re.compile(normalize_pattern(p)) for p in patterns))
            for key, (weight, patterns) in RULES.items()}

# "No fee" must sit right beside the fee. Only these linking words may come
# between, so "No experience needed, registration fee 500" is still flagged.
_LINK = (r'(?:any|a|an|the|need|to|have|has|pay|paying|take|taking|charge|charging|ask|asking|for|collect|collecting|demand|require|'
         r'kind|type|of|hidden|such|or|and|you|your|us|workers?|candidates?|anyone|anybody|ever|please|send|submit|give|share|'
         r'money|extra|other|fees?|deposits?|charges?|' + FEE_KIND + r')')
NEGATED = re.compile(r"(?:\b(?:no|not|never|without|zero|nil|cannot|don't|don’t|doesn't|won't)|(?<![\u0900-\u097f])(?:कोई|बिना)|(?<![\u0c00-\u0c7f])ఎలాంటి)\s+(?:" + _LINK + r'\s+){0,8}$')
_NOT_AFTER = re.compile(
    r"\s*(?::|-|=)?\s*(?:(?:is|are|will|shall|to)\s+)?(?:be\s+)?(?:(?:not|never)\s+(?:be\s+)?(?:needed|required|necessary|charged|collected|taken|asked|mandatory|applicable|there)\b|no\s*(?=[.!,;]|$)|isn't|aren't|free\b|nil\b|none\b|zero\b|0\b|waived|"
    r"(?:(?:paid|covered|borne|given|provided) by (?:the |our )?(?:company|employer|owner|us|contractor)\b)|"
    r'(?:collection|collected|collect)?\s*from (?:the )?(?:customers?|patients?|students?|parents?|members?|clients?|visitors?|guests?)\b)')
# Telugu and Hindi put "not" at the end, after the fee.
_INDIC_NOT = re.compile(r'(?:లేదు|లేవు|లేకుండా|వద్దు|ఉండదు|ఉండవు|తీసుకోము|తీసుకోం|అడగము|అడగం|नहीं|नही|मुफ्त|मुफ़्त|फ्री|माफ|\bnahi\w*|\bledu\b|\bledhu\b|\bvaddu\b|\blekunda\b)')
_INDIC_DEMAND = re.compile('|'.join(normalize_pattern(p) for p in (TE_PAY, HI_PAY, ROMAN_PAY)))
# The employer promising wages: "we will pay 700 on PhonePe", "pay Rs 700 daily".
_EMPLOYER_PAYS = re.compile(r'\b(?:we|i|company|owner|employer|farmer|contractor|he|she|they)\s+(?:(?:will|shall|can|also|always)\s+){0,2}$')
_WAGE_PERIOD = re.compile(r'\b(?:daily|weekly|monthly|hourly|(?:per|a|every|each) (?:day|week|month|hour|shift))\b|/ ?(?:day|month|hour)\b')


def denied(text, match, key):
    """True when the post says the opposite: no fee, never share, we pay you."""
    before, after = text[max(0, match.start()-90):match.start()], text[match.end():match.end()+60]
    if NEGATED.search(before):
        return True
    if key != 'upfront_payment':
        return False
    if _NOT_AFTER.match(after) or _EMPLOYER_PAYS.search(before):
        return True
    first = match.group().split()[0]
    if first in ('pay', 'transfer', 'send', 'deposit') and _WAGE_PERIOD.search(match.group()):
        return True
    clause = re.split(r'[.!?;,]', after)[0]
    negative = _INDIC_NOT.search(clause)
    if not negative or _INDIC_DEMAND.search(match.group()):
        return False
    return not _INDIC_DEMAND.search(clause[:negative.start()])


def screening_flags(title, description):
    # A new line ends a sentence; "Rs. 2,000" does not.
    text = '. '.join(normalize(line) for line in (title + '\n' + description).splitlines() if line.strip())
    text = re.sub(r'(?<=\d),(?=\d)', '', re.sub(r'(?<!\w)(rs|inr|రూ|रु)\s*\.\s*(?=\d)', r'\1 ', text))
    flags = []
    for key, (weight, patterns) in COMPILED.items():
        match = next((m for p in patterns for m in p.finditer(text) if not denied(text, m, key)), None)
        if match:
            flags.append({'code': key, 'weight': weight, 'evidence': match.group()})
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
