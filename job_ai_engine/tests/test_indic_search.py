"""Telugu/Hindi search rules and the /rank path. No real AI model is loaded."""
import time
import numpy as np
import pytest
from fastapi.testclient import TestClient
from job_ai_engine.api.inference_api import create_app
from job_ai_engine.search import indic_terms
from job_ai_engine.search.occupation_search import compatible, normalize, query_roles, query_variants

TOKEN = 'test-token-'+'x'*32


@pytest.mark.parametrize('query,english,original', [
    ('వరి కోత పని కావాలి', 'paddy harvesting work', 'వరి కోత పని'),
    ('వరి కొత్త పని కావాలి', 'paddy harvesting work', 'వరి కొత్త పని'),  # Real misheard transcript.
    ('కొత్త పని కావాలి', 'కొత్త పని', None),
    ('నాకు వ్యవసాయ పని కావాలి', 'agriculture work', 'వ్యవసాయ పని'),
    ('ఇల్లు శుభ్రం చేసే పని కావాలి', 'house cleaning work', 'ఇల్లు శుభ్రం చేసే పని'),
    ('వాచ్\u200cమెన్ పని ఉందా?', 'watchman work', 'వాచ్\u200cమెన్ పని'),
    ('మేస్త్రీ పని', 'mason work', 'మేస్త్రీ పని'),
    ('मुझे खेती का काम चाहिए', 'farming work', 'खेती का काम'),
    ('धान की कटाई का काम चाहिए', 'paddy harvesting work', 'धान की कटाई का काम'),
    ('मुझे ट्रक चलाने का काम चाहिए', 'truck driving work', 'ट्रक चलाने का काम'),
    ('गड्ढा', 'गड्ढा', None),
    # A place name stays; the work is still translated.
    ('గుంటూరులో వరి కోత పని కావాలి', 'గుంటూరులో paddy harvesting work', 'గుంటూరులో వరి కోత పని'),
    ('driver పని కావాలి', 'driver work', 'driver పని'),
])
def test_variants(query, english, original):
    assert query_variants(query) == [english] + ([original] if original else [])


def test_unknown_work_is_not_widened_to_any_work():
    assert query_variants('తేనెటీగల పెంపకం పని కావాలి') == ['తేనెటీగల పెంపకం పని']


@pytest.mark.parametrize('query', ['rice cutting work', 'vari kota pani kavali', 'Pilot', 'driving naukri chahiye'])
def test_latin_queries_are_unchanged(query):
    assert query_variants(query) == [normalize(query)]


@pytest.mark.parametrize('query,english', [
    ('Vari Kotha Pani Ka Wali', 'paddy harvesting work wanted'),  # Real English-mode transcript.
    ('vari kota pani kavali', 'paddy harvesting work wanted'),
    ('Varikotha paani kaavali', 'paddy harvesting work wanted'),
    ('vantha pani kawali', 'cooking work wanted'),
    ('dhaan ki katai kaam chaiye', 'paddy harvesting work wanted'),
    ('driver nokri chahie', 'driver job wanted'),
])
def test_romanized_spellings(query, english):
    assert query_variants(query) == [english]


@pytest.mark.parametrize('query', ['pani', 'kotha illu', 'kota factory work', 'invariant kothari'])
def test_ambiguous_romanized_words_are_left_alone(query):
    assert query_variants(query) == [query]


def test_words_are_not_matched_inside_other_words():
    # వరిగడ్డి (straw) starts with వరి (paddy); वनस्पति contains no known word.
    assert indic_terms.to_english('వరిగడ్డి') == 'వరిగడ్డి'
    assert indic_terms.to_english('वनस्पति') == 'वनस्पति'


def test_no_phrase_has_two_meanings():
    seen = {}
    for kind, group in indic_terms._groups():
        for english, phrases in group.items():
            for phrase in phrases.split('|'):
                assert phrase.strip() == phrase and phrase, (english, phrase)
                scripts = {'te' if '\u0c00' <= c <= '\u0c7f' else 'hi' for c in phrase if indic_terms.has_indic(c)}
                assert len(scripts) == 1, (english, phrase)
                key = tuple(indic_terms._key(w) for w in indic_terms._words(phrase))
                assert seen.setdefault(key, (kind, english)) == (kind, english), phrase


def test_role_rules_work_across_languages():
    car = query_variants('కారు డ్రైవర్ ఉద్యోగం కావాలి')[0]
    assert query_roles(car) == {'car_driver'}
    assert compatible(car, {'title': 'Car driver'})
    assert compatible(car, {'title': 'కారు డ్రైవర్ కావాలి'})
    assert not compatible(car, {'title': 'Bus driver'})
    assert not compatible(car, {'title': 'बस चालक'})
    assert not compatible(query_variants('పైలట్ ఉద్యోగం కావాలి')[0], {'title': 'Car driver'})
    assert query_roles(query_variants('బస్సు డ్రైవర్ లేదా కారు డ్రైవర్')[0]) == set()


class Encoder:
    """Same vector for everything: every job reaches the reranker."""
    device = 'test'

    def encode(self, texts, query=False):
        result = np.zeros((len(texts), 384), dtype=np.float32)
        result[:, 0] = 1.
        return result

    def query(self, text):
        return self.encode([text], True)[0]


class SameLanguageScorer:
    """Worst case: a reranker that only recognizes words shared with the job."""
    device = 'test'

    def score(self, query, jobs):
        generic = {'work', 'job', 'worker', 'పని', 'काम', 'का', 'की'}
        words = set(query.casefold().split()) - generic
        return [.9 if words & set((j['title']+' '+j['description']).casefold().replace('.', ' ').split())
                else .001 for j in jobs]


@pytest.fixture
def search():
    vector = Encoder().query('').tolist()
    documents = [dict(id=i, title=t, description=d, category=c, wage=600., wage_type='daily',
                      created_at=time.time(), content_hash=f'{i:064x}', vector=vector) for i, t, d, c in [
        (1524, 'Paddy harvesting worker', 'Harvest rice crops in the field for 5 days', 'Agriculture'),
        (1519, 'Car driver', 'Drive passengers locally in a car', 'Driving'),
        (1523, 'Warehouse loading worker', 'Load and unload goods for transport', 'Warehouse'),
        (2001, 'పంట కోతకు కార్మికులు', 'పొలంలో వరి కోత పని చేయాలి', 'Agriculture'),
        (2002, 'घर की सफाई', 'कमरे और बर्तन साफ करने का काम', 'Domestic')]]
    app = create_app(encoder=Encoder(), scorer=SameLanguageScorer(), token=TOKEN)
    with TestClient(app) as client:
        def run(query, **extra):
            r = client.post('/rank', headers={'X-AI-Token': TOKEN},
                            json=dict(documents=documents, query=query, **extra))
            assert r.status_code == 200, r.text
            return r.json()
        yield run


def ids(result):
    return {h['id'] for h in result['hits']}


def test_reported_telugu_search(search):
    result = search('వరి కోత పని కావాలి')
    assert result['normalized_query'] == 'paddy harvesting work'
    assert ids(result) == {1524, 2001}  # English and Telugu paddy jobs, nothing else.


def test_reported_english_mode_transcript(search):
    assert 1524 in ids(search('Vari Kotha Pani Ka Wali'))
    assert not ids(search('Vari Kotha Pani Ka Wali')) & {1519, 1523, 2002}


@pytest.mark.parametrize('query,expected', [
    ('धान की कटाई का काम चाहिए', {1524}),
    ('కారు డ్రైవర్ ఉద్యోగం కావాలి', {1519}),
    ('घर की सफाई का काम चाहिए', {2002}),
    ('పైలట్ ఉద్యోగం కావాలి', set()),
    ('డాక్టర్ ఉద్యోగం కావాలి', set()),
    ('वकील की नौकरी चाहिए', set()),
])
def test_related_found_unrelated_rejected(search, query, expected):
    assert ids(search(query)) == expected


def test_weak_results_are_dropped_relative_to_the_best():
    from job_ai_engine.search.occupation_search import MIN_SHARE_OF_BEST, select
    from job_ai_engine.search.rerank_search import RerankedSearch

    def shown(*scores):
        ranked = [dict(id=i, title='Job', reranker_score=s) for i, s in enumerate(scores)]
        return [j['reranker_score'] for j in select(RerankedSearch, ranked, 'work', .01, 10, MIN_SHARE_OF_BEST)]
    assert shown(.993, .032, .017, .013) == [.993, .032]  # Scores measured for "paddy harvesting work".
    assert shown(.05, .012, .009) == [.05, .012]  # Fixed .01 limit still applies.


def test_no_duplicates_and_top_k(search):
    hits = search('వరి కోత పని కావాలి', top_k=1)['hits']
    assert len(hits) == 1
    hits = search('వరి కోత పని కావాలి')['hits']
    assert len(hits) == len({h['id'] for h in hits})


@pytest.mark.parametrize('query,title,description', [
    ('car driver', 'Driver needed', 'Drive our car daily'),
    ('car driver', 'Taxi driver', 'City trips'),
    ('car driver', 'Car drivers needed', ''),
    ('car driver', 'Driver', 'Good salary, food provided'),
    ('truck driver', 'Lorry driver', 'Goods transport'),
    ('lorry driver', 'Truck driver', 'Goods transport'),
    ('లారీ డ్రైవర్', 'Lorry driver', 'Goods transport'),
    ('ट्रक ड्राइवर', 'లారీ డ్రైవర్ కావాలి', ''),
    ('కారు డ్రైవర్', 'డ్రైవర్ కావాలి', ''),
    ('bus driver', 'Driver', 'Drive our school bus'),
    ('van driver', 'Tempo driver', 'Deliver parcels'),
])
def test_driver_searches_keep_matching_jobs(query, title, description):
    assert compatible(query_variants(query)[0], dict(title=title, description=description))


@pytest.mark.parametrize('query,title,description', [
    ('car driver', 'Bus driver', ''), ('car driver', 'Lorry driver', ''), ('truck driver', 'Taxi driver', ''),
    ('car driver', 'Driver', 'Drive a goods truck'), ('car driver', 'Tractor driver', ''),
    ('car driver', 'ఆటో డ్రైవర్', ''), ('car driver', 'Auto driver', ''),
    ('car driver', 'Cook', 'Family with a driver'), ('car driver', 'Shop helper', 'Driving licence useful'),
    ('pilot', 'Driver needed', ''), ('train driver', 'Driver needed', ''),
])
def test_driver_searches_still_reject_other_work(query, title, description):
    assert not compatible(query_variants(query)[0], dict(title=title, description=description))
