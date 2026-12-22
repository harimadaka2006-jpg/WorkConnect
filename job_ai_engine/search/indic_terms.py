"""Telugu and Hindi job words -> English, for queries written in native script.

A hand-written word list, not a trained model. It only rewrites words it knows;
everything else in the query is left exactly as typed. To support a new word,
add it to OCCUPATIONS and run job_ai_engine/tests/test_indic_search.py.
"""
import re
import unicodedata

# Words that say what the work is. Longer phrases win over shorter ones.
OCCUPATIONS = {
    # The speech model can hear కోత (harvest) as కొత్త (new). Accepted only after "paddy" or "crop".
    'paddy harvesting': 'వరి కొత్త|వరి కొత|వరి కోత|వరి కోతలు|వరి కోతల|వరి కోతకు|వరి కోసే|వరి కోయడం|వరి కోయడానికి|వరి పంట కోత|'
                        'धान की कटाई|धान कटाई|धान काटने|धान काटना|चावल की कटाई',
    'paddy planting': 'వరి నాట్లు|వరి నాటు|వరి నాటే|వరి నాటడం|నాట్లు వేసే|నాట్లు వేయడం|धान की रोपाई|धान रोपाई|धान लगाने',
    'paddy': 'వరి|धान',
    'wheat harvesting': 'గోధుమ కోత|गेहूं की कटाई|गेहूँ की कटाई|गेहूं काटने|गेहूँ काटने',
    'crop harvesting': 'పంట కొత్త|పంట కొత|పంట కోత|పంట కోతలు|పంట కోతకు|పంట కోసే|పంట కోయడం|పంటల కోత|फसल की कटाई|फसल कटाई|फसल काटने|फसल काटना',
    'harvesting': 'కోత|కోతలు|కోతల|కోతకు|కోయడం|కోసే|कटाई',
    'grass cutting': 'గడ్డి కోత|గడ్డి కోసే|గడ్డి కోయడం|घास काटने|घास की कटाई',
    'tree cutting': 'చెట్ల కోత|చెట్లు కొట్టే|చెట్లు నరికే|पेड़ काटने|पेड़ों की कटाई',
    'weeding': 'కలుపు తీసే|కలుపు తీయడం|కలుపు|निराई',
    'crop': 'పంట|పంటలు|పంటల|फसल|फसलों',
    'agriculture': 'వ్యవసాయ|వ్యవసాయం|వ్యవసాయపు|कृषि',
    'farming': 'సేద్యం|खेती|खेती बाड़ी|खेतीबाड़ी|किसानी',
    'farm': 'పొలం|పొలంలో|పొలాల్లో|పొలాలలో|పొలాలు|खेत|खेतों',
    'irrigation': 'నీటిపారుదల|పొలానికి నీళ్లు పెట్టే|सिंचाई',
    'vegetable': 'కూరగాయలు|కూరగాయల|सब्जी|सब्जियां|सब्ज़ी',
    'fruit': 'పండ్లు|పండ్ల|పళ్ళు|फल|फलों',
    'fruit orchard': 'పండ్ల తోట|పండ్ల తోటలో|फलों के बाग|फलों का बाग',
    'tractor operator': 'ట్రాక్టర్ డ్రైవర్|ట్రాక్టర్ ఆపరేటర్|ट्रैक्टर ड्राइवर|ट्रैक्टर चालक|ट्रैक्टर ऑपरेटर',
    'tractor mechanic': 'ట్రాక్టర్ మెకానిక్|ట్రాక్టర్ రిపేర్|ट्रैक्टर मैकेनिक|ट्रैक्टर मिस्त्री',
    'tractor driving': 'ట్రాక్టర్ డ్రైవింగ్|ట్రాక్టర్ నడిపే|ట్రాక్టర్ తోలే|ट्रैक्टर चलाने|ट्रैक्टर चलाना',
    'tractor': 'ట్రాక్టర్|ट्रैक्टर',
    'construction': 'నిర్మాణ|నిర్మాణం|కన్స్ట్రక్షన్|బిల్డింగ్|భవన నిర్మాణ|निर्माण|कंस्ट्रक्शन|बिल्डिंग',
    'house construction': 'ఇల్లు కట్టే|ఇళ్లు కట్టే|ఇల్లు కట్టడం|ఇంటి నిర్మాణ|ఇంటి నిర్మాణం|'
                          'मकान बनाने|घर बनाने|मकान बनाना|मकान निर्माण',
    'masonry': 'తాపీ|राजमिस्त्री का',
    'mason': 'తాపీ మేస్త్రీ|తాపీ మేస్త్రి|మేస్త్రీ|మేస్త్రి|राजमिस्त्री|राज मिस्त्री',
    'bricklaying': 'ఇటుక|ఇటుకలు|ఇటుకల|ఇటుకలు పేర్చే|ईंट|ईंट लगाने',
    'cement': 'సిమెంట్|सीमेंट',
    'tile installation': 'టైల్స్|టైల్స్ వేసే|टाइल्स|टाइल|टाइल्स लगाने|टाइल लगाने',
    'labour': 'కూలి|కూలీ|मजदूरी|मज़दूरी',
    'labourer': 'కూలీలు|కార్మికుడు|కార్మికులు|मजदूर|मज़दूर|लेबर',
    'carpentry': 'వడ్రంగం|చెక్క|बढ़ईगीरी|लकड़ी',
    'carpenter': 'వడ్రంగి|కార్పెంటర్|बढ़ई|कारपेंटर',
    'welding': 'వెల్డింగ్|वेल्डिंग',
    'welder': 'వెల్డర్|वेल्डर',
    'painting': 'పెయింటింగ్|పెయింట్|రంగులు వేసే|రంగులు వేయడం|రంగు వేసే|పెయింట్ వేసే|'
                'पेंटिंग|पुताई|रंगाई|रंगाई पुताई|पेंट|पेंट करने',
    'painter': 'పెయింటర్|पेंटर',
    'household': 'ఇంటి|ఇంట్లో|घरेलू|घर का|घर के',
    'house': 'ఇల్లు|ఇళ్లు|घर|मकान',
    'domestic worker': 'పనిమనిషి|పని మనిషి|ఇంటి పనిమనిషి|ఇంటి పని మనిషి|कामवाली|कामवाली बाई|नौकरानी',
    'house cleaning': 'ఇల్లు శుభ్రం|ఇల్లు శుభ్రం చేసే|ఇల్లు శుభ్రం చేయడం|ఇంటి శుభ్రం|ఇల్లు క్లీనింగ్|ఇల్లు ఊడ్చే|హౌస్ క్లీనింగ్|'
                      'घर की सफाई|घर की सफ़ाई|घर साफ करने|घर साफ|झाड़ू पोछा|झाड़ू पोंछा',
    'cleaning': 'శుభ్రం|శుభ్రం చేసే|శుభ్రం చేయడం|క్లీనింగ్|सफाई|सफ़ाई|साफ सफाई|साफ करने|क्लीनिंग',
    'housekeeping': 'హౌస్ కీపింగ్|హౌస్‌కీపింగ్|हाउसकीपिंग|हाउस कीपिंग',
    'dish washing': 'గిన్నెలు కడిగే|గిన్నెలు తోమే|పాత్రలు కడిగే|పాత్రలు తోమే|बर्तन धोने|बर्तन साफ करने|बर्तन मांजने',
    'laundry': 'బట్టలు ఉతికే|బట్టలు ఉతకడం|లాండ్రీ|कपड़े धोने|कपड़े धोना|लॉन्ड्री',
    'cooking': 'వంట|వంటల|వంట చేసే|వంట చేయడం|कुकिंग|खाना बनाने|खाना बनाना|खाना पकाने|खाना पकाना',
    'cook': 'వంటవాడు|వంట మనిషి|వంటమనిషి|వంట మాస్టర్|కుక్|रसोइया|रसोइये|कुक|बावर्ची',
    'kitchen': 'వంటగది|కిచెన్|వంటగదిలో|रसोई|किचन',
    'catering': 'క్యాటరింగ్|केटरिंग|कैटरिंग',
    'electrician': 'ఎలక్ట్రీషియన్|ఎలక్ట్రిషియన్|కరెంట్ మేస్త్రీ|इलेक्ट्रीशियन|इलेक्ट्रिशियन|बिजली मिस्त्री|बिजली वाला',
    'electrical': 'కరెంట్|విద్యుత్|ఎలక్ట్రికల్|बिजली|इलेक्ट्रिकल',
    'electrical wiring': 'వైరింగ్|ఎలక్ట్రికల్ వైరింగ్|वायरिंग|बिजली की वायरिंग',
    'plumber': 'ప్లంబర్|प्लंबर|प्लम्बर|नल मिस्त्री',
    'plumbing': 'ప్లంబింగ్|పైపు|పైపుల|పైపులు|కుళాయి|प्लंबिंग|प्लम्बिंग|पाइप|पाइप फिटिंग',
    'car driver': 'కారు డ్రైవర్|కార్ డ్రైవర్|कार ड्राइवर|कार चालक',
    'car driving': 'కారు డ్రైవింగ్|కార్ డ్రైవింగ్|కారు నడిపే|कार चलाने|कार चलाना|कार ड्राइविंग',
    'bus driver': 'బస్సు డ్రైవర్|బస్ డ్రైవర్|बस ड्राइवर|बस चालक',
    'bus driving': 'బస్సు నడిపే|బస్సు డ్రైవింగ్|बस चलाने|बस चलाना|बस ड्राइविंग',
    'truck driver': 'లారీ డ్రైవర్|ట్రక్ డ్రైవర్|ట్రక్కు డ్రైవర్|ट्रक ड्राइवर|ट्रक चालक|लॉरी ड्राइवर',
    'truck driving': 'లారీ నడిపే|లారీ డ్రైవింగ్|ట్రక్ నడిపే|ట్రక్ డ్రైవింగ్|ट्रक चलाने|ट्रक चलाना|ट्रक ड्राइविंग',
    'van driver': 'వ్యాన్ డ్రైవర్|వాన్ డ్రైవర్|वैन ड्राइवर|वैन चालक',
    'train driver': 'రైలు డ్రైవర్|ట్రైన్ డ్రైవర్|లోకో పైలట్|ट्रेन ड्राइवर|रेल चालक|ट्रेन चालक|लोको पायलट',
    'pilot': 'పైలట్|पायलट',
    'driver': 'డ్రైవర్|డ్రైవరు|ड्राइवर|चालक',
    'driving': 'డ్రైవింగ్|బండి నడిపే|బండి తోలే|ड्राइविंग|गाड़ी चलाने|गाड़ी चलाना',
    'delivery': 'డెలివరీ|డెలివరి|डिलीवरी|डिलिवरी',
    'delivery worker': 'డెలివరీ బాయ్|डिलीवरी बॉय|डिलिवरी बॉय',
    'gardening': 'తోట|తోటలో|తోట పని|తోటపని|గార్డెనింగ్|बागवानी|गार्डनिंग',
    'gardener': 'తోటమాలి|తోట మాలి|माली',
    'security guard': 'సెక్యూరిటీ గార్డ్|సెక్యూరిటీ|కాపలాదారు|सिक्योरिटी गार्ड|सिक्योरिटी|सुरक्षा गार्ड|सुरक्षा कर्मी',
    'guarding': 'కాపలా|కాపలా కాసే|पहरेदारी|चौकीदारी',
    'watchman': 'వాచ్మెన్|వాచ్మన్|వాచ్ మెన్|వాచ్ మన్|चौकीदार|वॉचमैन|पहरेदार',
    'warehouse': 'గోడౌన్|గోదాం|గోడౌన్లో|గిడ్డంగి|గిడ్డంగిలో|वेयरहाउस|गोदाम',
    'packing': 'ప్యాకింగ్|ప్యాకింగు|पैकिंग',
    'loading': 'లోడింగ్|लोडिंग',
    'loading and unloading': 'లోడింగ్ అన్‌లోడింగ్|లోడింగ్ అన్లోడింగ్|మూటలు మోసే|బరువులు మోసే|लोडिंग अनलोडिंग|माल ढोने|सामान ढोने',
    'tailor': 'టైలర్|దర్జీ|दर्जी|टेलर',
    'tailoring': 'కుట్టు|బట్టలు కుట్టే|టైలరింగ్|सिलाई|कपड़े सिलने|टेलरिंग',
    'mechanic': 'మెకానిక్|मैकेनिक',
    'bike repair': 'బైక్ రిపేర్|బైక్ మెకానిక్|बाइक रिपेयर|बाइक मैकेनिक',
    'repair': 'రిపేర్|మరమ్మతు|మరమ్మత్తు|मरम्मत|रिपेयर',
    # Common jobs the catalog may not have: translating them lets the existing
    # role rules and reranker reject unrelated jobs more reliably.
    'doctor': 'డాక్టర్|వైద్యుడు|डॉक्टर|चिकित्सक',
    'nurse': 'నర్సు|నర్స్|नर्स',
    'teacher': 'టీచర్|ఉపాధ్యాయుడు|शिक्षक|टीचर|अध्यापक',
    'lawyer': 'లాయర్|న్యాయవాది|वकील',
    'software developer': 'సాఫ్ట్వేర్ డెవలపర్|సాఫ్ట్వేర్ ఇంజనీర్|సాఫ్ట్వేర్|सॉफ्टवेयर डेवलपर|सॉफ्टवेयर इंजीनियर|सॉफ्टवेयर',
}

# General words around the occupation.
GENERAL = {
    'work': 'పని|పనులు|పనికి|పనుల|काम|कामों',
    'job': 'ఉద్యోగం|ఉద్యోగాలు|ఉద్యోగ|జాబ్|కొలువు|नौकरी|नौकरियां|जॉब|रोजगार|रोज़गार',
    'worker': 'పనివాడు|పనివారు|कामगार',
    'helper': 'హెల్పర్|సహాయకుడు|हेल्पर|सहायक',
    'or': 'లేదా|या', 'and': 'మరియు|और', 'not': 'వద్దు|కాదు|नहीं|मत',
}

# "I want", "please", "is there": says someone is asking, not what the work is.
NEED = (
    'కావాలి|కావాలండి|కావలెను|కావలి|కావాలి అండి|నాకు|నాకు ఒక|నేను|మాకు|దయచేసి|ఉందా|ఉన్నాయా|ఉంటే చెప్పండి|ఉంటే|చెప్పండి|'
    'చూపించు|చూపించండి|ఇవ్వండి|ఇప్పించండి|వెతుకుతున్నాను|వెతుకుతున్నా|చేయాలి|చేయాలని ఉంది|చేస్తాను|చేస్తా|'
    'चाहिए|चाहिये|चाहता हूं|चाहता हूँ|चाहती हूं|चाहती हूँ|मुझे|मुझको|मैं|हमें|हमको|कृपया|है क्या|है|करना है|करना|'
    'ढूंढ रहा हूं|ढूंढ रहा हूँ|ढूंढ रही हूं|ढूंढ रही हूँ|ढूँढ रहा हूँ|ढूँढ रही हूँ|खोज रहा हूं|खोज रहा हूँ|खोज रही हूं|खोज रही हूँ|'
    'की तलाश है|की तलाश|दीजिए|दे दो|दिखाओ|दिखाइए|बताओ|बताइए'
)
# Grammar words with no English counterpart needed here.
PARTICLES = 'చేసే|చేయడం|చేయడానికి|సంబంధించిన|సంబంధించి|ఏదైనా|ఒక|का|की|के|को|में|से|वाला|वाली|वाले|कोई|एक'

_INDIC = re.compile('[\u0900-\u097f\u0c00-\u0c7f]')
_JOINERS = dict.fromkeys(map(ord, '\u200b\u200c\u200d'))


def _is_word(char):
    # Vowel signs are category M. Regex \w and \b exclude them, which would cut
    # Telugu and Hindi words in half.
    return unicodedata.category(char)[0] in 'LNM' or char in '\u200b\u200c\u200d'


def _words(text):
    return ''.join(c if _is_word(c) else ' ' for c in text).split()


def _key(word):
    return unicodedata.normalize('NFKC', word).translate(_JOINERS)


def _groups():
    return [('occupation', OCCUPATIONS), ('general', GENERAL),
            ('need', {'': NEED}), ('particle', {'': PARTICLES})]


def _phrases():
    table = {}
    for kind, group in _groups():
        for english, phrases in group.items():
            for phrase in phrases.split('|'):
                key = tuple(_key(w) for w in _words(phrase))
                table.setdefault(key, (kind, english))  # Conflicts are caught by the tests.
    return table


PHRASES = _phrases()
_LONGEST = max(map(len, PHRASES))


def has_indic(text):
    return bool(_INDIC.search(text))


def _parse(text):
    """Greedy longest match: [(original words, kind, English)]."""
    words = _words(unicodedata.normalize('NFKC', text))
    keys = [_key(w) for w in words]
    result, i = [], 0
    while i < len(words):
        for size in range(min(_LONGEST, len(words)-i), 0, -1):
            match = PHRASES.get(tuple(keys[i:i+size]))
            if match:
                result.append((words[i:i+size], *match))
                i += size
                break
        else:
            result.append(([words[i]], 'unknown', words[i]))
            i += 1
    return result


def to_english(text):
    """Replace known words, or leave the text alone if the work is not recognized.

    "I need <unknown word> work" must not turn into a general search for "work".
    """
    if not has_indic(text):
        return text
    parsed = _parse(text)
    recognized = any(kind == 'occupation' for _, kind, _ in parsed)
    unknown = any(kind == 'unknown' and has_indic(word) for _, kind, word in parsed)
    if unknown and not recognized:
        return without_request_words(text)
    return ' '.join(english for _, _, english in parsed if english) or text


def without_request_words(text):
    """Drop "I want" and similar words, keep the original script."""
    if not has_indic(text):
        return text
    kept = ' '.join(w for words, kind, _ in _parse(text) if kind != 'need' for w in words)
    return kept or text
