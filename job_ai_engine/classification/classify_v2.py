"""Conservative occupation rules plus the existing semantic category suggestion.
Rule decisions are not calibrated confidence scores. Unknown/conflicting jobs
require a human-selected category before automatic publication via unified_api.
"""
import re
import unicodedata

# Patterns run against whitespace-separated Unicode tokens. Keep Indic marks.
RULES = {
    'Agriculture': [r'harvest(?:ing|ers|ed)?', r'farm(?:ing|ers|er|land)?', r'crops?', r'paddy', r'irrigation', r'tractor (?:operator|driver)', r'orchard', r'వ్యవసాయ(?:ం)?', r'పంట', r'వరి కోత', r'పొలం', r'खेती', r'फसल', r'कृषि'],
    'Construction': [r'construction', r'bricklaying', r'brick walls?', r'mason(?:ry)?', r'concrete', r'cement', r'tile installation', r'metal fabrication', r'నిర్మాణ(?:ం)?', r'निर्माण', r'मकान बनाने'],
    'Domestic': [r'house(?:hold)? clean(?:ing|ers|er)?', r'housekeeping', r'domestic (?:assistant|worker|help)', r'laundry', r'utensils', r'ఇంటి పని', r'घर की सफाई'],
    'Electrical': [r'electrician', r'electrical', r'wiring', r'solar panel technician', r'విద్యుత్', r'बिजली'],
    'Plumbing': [r'plumb(?:er|ing)', r'pipe(?:s)? fitting', r'(?:water )?pipes?', r'leaking (?:water )?(?:pipes?|taps?)', r'drain cleaning', r'పైపు', r'प्लंबर'],
    'Driving': [r'(?:car|bus|truck|van|delivery van|taxi) driver', r'driving (?:a )?(?:car|bus|truck|van|taxi)', r'డ్రైవర్', r'चालक'],
    'Painting': [r'painter', r'painting', r'पेंटर'],
    'Cooking': [r'cook(?:ing|s)?', r'chef', r'kitchen', r'catering', r'వంట', r'रसोई', r'खाना बनाना'],
    'Gardening': [r'garden(?:ing|er|s)?', r'lawn', r'pruning', r'తోట', r'बागवानी'],
    'Security': [r'security guard', r'watchman', r'కాపలా', r'सुरक्षा गार्ड'],
    'Warehouse': [r'warehouse', r'inventory', r'logistics', r'loading and unloading', r'loading boxes', r'packing boxes', r'గిడ్డంగి', r'गोदाम'],
    'Other': [r'bike repair', r'motorcycle repair', r'tailoring', r'furniture assembly'],
}
COMPILED = {cat: [re.compile(r'(?<!\S)(?:'+p+r')(?!\S)') for p in patterns] for cat, patterns in RULES.items()}


def normalized(text):
    s = unicodedata.normalize('NFKC', text).casefold()
    return ' '.join(''.join(c if unicodedata.category(c)[0] in 'LNM' else ' ' for c in s).split())


def matches(text):
    s = normalized(text)
    found = {}
    for cat, patterns in COMPILED.items():
        evidence = sorted({m.group() for p in patterns for m in p.finditer(s)})
        if evidence:
            found[cat] = evidence
    return found


def classify_v2(engine, title, description=''):
    """Return category suggestion and confirmation flag; no model retraining."""
    a, b = matches(title), matches(description)
    evidence = {cat: sorted(set(a.get(cat, [])+b.get(cat, []))) for cat in sorted(a.keys() | b.keys())}
    if len(evidence) == 1:
        cat = next(iter(evidence))
        return {'category': cat, 'similarity': None, 'method': 'occupation_rules',
                'needs_confirmation': False, 'evidence': evidence}
    # Semantic model is advisory only if rules are absent or disagree.
    result = engine.classify((title+'. '+description).strip() if description else title)
    cat = next(iter(a)) if len(a) == 1 else result['category']
    # If title preference overrides semantic result, its similarity is unknown.
    return {'category': cat, 'similarity': result['similarity'] if cat == result['category'] else None,
            'method': 'conflicting_rules' if evidence else 'semantic_fallback',
            'needs_confirmation': True, 'evidence': evidence}


def self_test():
    class Stub:
        def classify(self, text):
            return {'category':'Warehouse','similarity':.82}
    e = Stub()
    cases = [
        ('Banana harvesting workers required', '', 'Agriculture'),
        ('Need six workers to harvest bananas and transport crops on a farm', '', 'Agriculture'),
        ('Banana harvesting workers required. Need six workers to harvest bananas and transport crops on a farm', '', 'Agriculture'),
        ('Banana harvesting workers required', 'Need six workers to harvest bananas and transport crops on a farm', 'Agriculture'),
        ('Rice crop planting', '', 'Agriculture'), ('Tractor operator','','Agriculture'),
        ('Loading boxes in a warehouse','','Warehouse'), ('House cleaning assistant','','Domestic'),
        ('Building brick walls','','Construction'), ('Repair electrical wiring','','Electrical'),
        ('Repair leaking water pipes','','Plumbing'), ('Car driver','','Driving'),
        ('Garden maintenance','','Gardening'), ('Cook required','','Cooking'),
        ('Security guard','','Security'), ('Wall painting assistant','','Painting'),
        ('Bike repair helper','','Other'), ('పంట కోతకు కార్మికులు','','Agriculture'),
        ('खेती के लिए मजदूर','','Agriculture'), ('ఇంటి పని','','Domestic'),
        ('घर की सफाई','','Domestic'), ('Worker required','Loading boxes in a warehouse','Warehouse'),
    ]
    for title, desc, expected in cases:
        r = classify_v2(e,title,desc)
        assert r['category']==expected and not r['needs_confirmation'], (title,r)
    for title,desc in [('Workers required',''),('Farm worker','Warehouse packing'),('Painter and electrician','')]:
        assert classify_v2(e,title,desc)['needs_confirmation'], (title,desc)
    print(f'{len(cases)+3}/{len(cases)+3} classification logic checks passed. Synthetic cases, not measured real-world accuracy.')

if __name__ == '__main__':
    self_test()
