"""Scam wording rules. Made-up posts: this checks the rules, not real-world accuracy."""
import time
import pytest
from job_ai_engine.moderation.risk_screen import screen_post


def codes(text, title='Job'):
    return {f['code'] for f in screen_post(title, text)['flags']}


@pytest.mark.parametrize('text', [
    'Pay 500 rupees registration fee to join', 'Registration fee Rs 500', 'Joining fee 1000 only, call now',
    'Deposit 2000 by UPI to confirm your job', 'Send Rs 500 to PhonePe 9876543210 for ID card',
    'Pay Rs 999 for uniform before joining', 'Pay the security deposit of Rs. 2,000', 'Pay registration fees',
    'No experience needed, registration fee 500', 'No experience registration fee 500',
    'Security deposit is not refundable', 'Refundable deposit Rs 3000 compulsory', 'Registration fee not much, only 200', 'Deposit 5000 as caution money', 'No fee for women.\nRegistration fee 300 for men',
    'రిజిస్ట్రేషన్ ఫీజు 500 కట్టాలి', 'ముందుగా 500 రూపాయలు చెల్లించండి',
    'రిజిస్ట్రేషన్ ఫీజు 500 కట్టాలి అనుభవం అవసరం లేదు',
    'पंजीकरण शुल्क 500 रुपये देना होगा', 'पहले 500 रुपये भेजो', 'रजिस्ट्रेशन फ़ीस 300 रुपये, अनुभव जरूरी नहीं',
    'registration fees 500 kattali', 'mundu 500 rupayalu pampandi', 'pehle 500 rupaye bhejo',
])
def test_upfront_payment(text):
    assert 'upfront_payment' in codes(text)


@pytest.mark.parametrize('text', [
    'Share your OTP', 'Share your Aadhaar and bank account number', 'OTP cheppandi', 'OTP batao',
    'ఓటీపీ నంబర్ చెప్పండి', 'ओटीपी बताओ', 'Send your ATM card PIN',
])
def test_credential_request(text):
    assert 'credential_request' in codes(text)


@pytest.mark.parametrize('text', [
    'Work from home, earn 5000 daily, WhatsApp 9876543210', 'Earn Rs 30,000 per day',
    'घर बैठे 20000 रुपये कमाएं', 'ఇంటి నుండి రోజుకు 5000 సంపాదించండి',
])
def test_income_claim(text):
    assert 'income_claim' in codes(text)


@pytest.mark.parametrize('text', [
    'No fee. We never ask for OTP', 'Security deposit is not needed', 'Registration fee: nil',
    'We do not take any registration fee before joining', 'Workers get paid without any registration fee required',
    'Training deposit will not be charged', 'No registration or joining fee',
    'You must submit security deposit slips at the bank counter as cashier',
    'Hospital receptionist. Collect registration fees from patients', 'Medical charges paid by the company',
    'We will pay Rs 700 to your PhonePe every evening', 'Pay Rs 700 daily by UPI', 'Pay is INR 700 daily. Bring lunch.',
    'We pay 500 for training days', 'Pay will be discussed before joining', 'Send your documents before joining',
    'Send your pin code and address', 'Never share your OTP or bank details with anyone', 'Bring your Aadhaar card',
    'Earn 700 per day', 'రిజిస్ట్రేషన్ ఫీజు లేదు', 'రిజిస్ట్రేషన్ ఫీజు కట్టాల్సిన అవసరం లేదు',
    'రోజుకు 700 రూపాయలు చెల్లిస్తాము', 'ఓటీపీ ఎవరికీ చెప్పవద్దు', 'कोई रजिस्ट्रेशन फीस नहीं', 'रजिस्ट्रेशन फीस नहीं लगेगी',
    'रोज 700 रुपये देंगे', '700 रुपये दो दिन का काम', 'किसी को ओटीपी मत बताएं', 'registration fee ledu',
])
def test_honest_posts_are_not_flagged(text):
    assert codes(text) == set()


def test_long_text_is_fast():
    start = time.perf_counter()
    for text in ('pay 500 '*620, 'registration '*380, 'no any '*700, '500 రూపాయలు '*350, '9'*5000):
        screen_post('Job', text)
    assert time.perf_counter()-start < 2
