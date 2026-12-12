"""Build a small authored retrieval dataset; no model calls or external libraries.
Each group is assigned to exactly one split. All jobs are fictional.
"""
import json
from pathlib import Path
from itertools import product

# role, two distinct job descriptions, three search phrasings (English/native/mixed)
GROUPS = {
 'transport': [
 ('aircraft_pilot', ['Airline pilot vacancy. Fly scheduled passenger aircraft; commercial pilot licence required.', 'Charter aircraft captain needed to operate fixed-wing flights.'], ['pilot', 'aircraft flying job', 'విమాన పైలట్ పని']),
 ('car_driver', ['Personal chauffeur needed to drive a family sedan.', 'Drive a private car for daily school and office trips.'], ['private car driving', 'కారు డ్రైవర్ పని', 'car driver pani kavali']),
 ('bus_driver', ['Passenger bus driver needed for a school route.', 'Operate a city bus and carry passengers between stops.'], ['drive passenger buses', 'बस चालक की नौकरी', 'bus driving kaam chahiye']),
 ('truck_driver', ['Heavy truck driver needed to transport freight.', 'Drive a licensed goods lorry on delivery routes.'], ['goods lorry driver', 'ట్రక్కు డ్రైవర్ పని', 'truck driving job']),
 ('train_driver', ['Locomotive driver opening for a railway freight service.', 'Qualified train operator required for passenger rail journeys.'], ['train driver', 'लोको पायलट की नौकरी', 'railway locomotive operator']),
 ],
 'farm_machinery': [
 ('tractor_operator', ['Operate a tractor to prepare crop fields and tow farm equipment.', 'Farm tractor driver required for ploughing and tilling soil.'], ['operate a tractor', 'ట్రాక్టర్ నడిపే పని', 'tractor driving pani kavali']),
 ('tractor_mechanic', ['Repair tractor engines and replace worn hydraulic parts.', 'Farm machinery mechanic needed to diagnose broken tractors.'], ['repair tractors', 'ट्रैक्टर मरम्मत का काम', 'tractor mechanic job']),
 ('irrigation_worker', ['Clear irrigation channels and distribute water to vegetable beds.', 'Operate farm water valves and maintain field watering schedules.'], ['farm watering work', 'పొలానికి నీరు పెట్టే పని', 'सिंचाई का काम']),
 ],
 'crops': [
 ('rice_harvester', ['Workers needed to cut mature rice stalks and bundle paddy.', 'Harvest paddy in wet fields and carry the cut crop to collection points.'], ['rice harvesting', 'వరి కోత పని', 'vari kota pani kavali']),
 ('seedling_planter', ['Transplant young rice seedlings into prepared fields.', 'Plant vegetable seedlings in rows and firm the soil around roots.'], ['plant seedlings', 'నారు నాటే పని', 'पौधे लगाने का काम']),
 ('fruit_picker', ['Pick ripe mangoes from orchard trees and sort the fruit.', 'Orchard helper needed to collect guavas and pack fruit baskets.'], ['pick fruit from trees', 'పండ్లు కోసే పని', 'fruit picking kaam chahiye']),
 ],
 'building': [
 ('mason', ['Lay bricks and mortar to construct exterior walls.', 'Skilled masonry worker needed to build block partitions.'], ['brick wall building', 'ఇటుకలతో గోడ కట్టే పని', 'राजमिस्त्री का काम']),
 ('tile_installer', ['Fit ceramic floor tiles and apply grout in bathrooms.', 'Lay vitrified tiles on prepared floors using adhesive.'], ['floor tile fitting', 'टाइल लगाने का काम', 'tiles pani kavali']),
 ('painter', ['Prepare residential walls and apply interior paint.', 'House painter required for sanding, priming and painting rooms.'], ['paint house walls', 'ఇంటికి రంగు వేసే పని', 'पेंटिंग का काम']),
 ],
 'household': [
 ('cook', ['Prepare daily breakfast and dinner for a household.', 'Home cook required to make meals and manage kitchen ingredients.'], ['household cooking job', 'వంట చేసే పని', 'vanta pani kavali']),
 ('cleaner', ['Sweep floors, mop rooms and dust household furniture.', 'Residential cleaner needed to wash bathrooms and clean living areas.'], ['clean a house', 'ఇల్లు శుభ్రం చేసే పని', 'घर की सफाई का काम']),
 ('laundry_worker', ['Wash and iron clothing for a residential laundry service.', 'Sort garments, operate washing machines and press clean clothes.'], ['wash and iron clothes', 'బట్టలు ఉతికే పని', 'कपड़े धोने का काम']),
 ],
 'utilities': [
 ('electrician', ['Install electrical switches and repair faulty sockets.', 'Trace wiring faults and replace damaged electrical fittings.'], ['electrical socket repairs', 'విద్యుత్ వైరింగ్ పని', 'बिजली का काम']),
 ('plumber', ['Repair leaking taps and replace broken water pipes.', 'Install household water supply fittings and fix pipe leaks.'], ['fix leaking water pipes', 'నీటి పైపు మరమ్మతు', 'plumbing kaam chahiye']),
 ('drain_cleaner', ['Clear blocked sewer drains and remove debris from waste pipes.', 'Unblock kitchen drainage lines and clean drain traps.'], ['unblock sewage drains', 'నాళాలు శుభ్రం చేసే పని', 'नाली साफ करने का काम']),
 ],
 'warehouse': [
 ('packer', ['Pack products into cartons and label them for dispatch.', 'Warehouse packing assistant needed to wrap items and seal boxes.'], ['packing boxes job', 'ప్యాకింగ్ పని', 'पैकिंग का काम']),
 ('inventory_clerk', ['Count warehouse stock and record quantities in a register.', 'Check incoming inventory against delivery lists and update stock records.'], ['warehouse stock counting', 'సరుకు లెక్కించే పని', 'स्टॉक गिनने का काम']),
 ('loader', ['Load sacks onto delivery trucks and unload incoming freight.', 'Move goods between the loading bay and storage area.'], ['loading goods job', 'సరుకు ఎక్కించే పని', 'माल लोड करने का काम']),
 ],
 'workshop': [
 ('bike_mechanic', ['Diagnose motorcycle engine faults and replace worn brake pads.', 'Repair scooters and service two-wheeler engines.'], ['motorcycle repair work', 'బైక్ మరమ్మతు పని', 'मोटरसाइकिल मरम्मत का काम']),
 ('welder', ['Join steel components using welding equipment in a fabrication shop.', 'Metal welder needed to fuse steel frames and repair joints.'], ['steel welding job', 'వెల్డింగ్ పని', 'वेल्डिंग का काम']),
 ('carpenter', ['Build and fit wooden cupboards and shelves.', 'Assemble timber furniture and install wooden door frames.'], ['wooden furniture fitting', 'వడ్రంగి పని', 'बढ़ई का काम']),
 ],
}
SPLITS = {'train': ['transport','farm_machinery','crops','building','household','utilities'], 'validation':['warehouse'], 'test':['workshop']}

def write_jsonl(path, rows):
    path.write_text(''.join(json.dumps(row,ensure_ascii=False)+'\n' for row in rows), encoding='utf-8')

def build(out):
    out.mkdir(parents=True, exist_ok=True)
    seen_docs, seen_queries = set(), set()
    for split, groups in SPLITS.items():
        docs, queries, pairs = [], [], []
        for group in groups:
            records = GROUPS[group]
            for role, texts, qs in records:
                ids = [f'{role}_{i+1}' for i in range(len(texts))]
                for doc_id, text in zip(ids,texts):
                    assert text not in seen_docs
                    seen_docs.add(text)
                    docs.append({'id':doc_id,'role':role,'group':group,'text':text,'source':'synthetic_authored'})
                for q in qs:
                    assert q.casefold() not in seen_queries
                    seen_queries.add(q.casefold())
                    queries.append({'query':q,'relevant_ids':ids,'role':role,'group':group})
                    # All same-role documents are positives. Never use one as a negative.
                    for positive, (negative_role, negative_docs, _) in product(texts,records):
                        if negative_role == role:
                            continue
                        for negative in negative_docs:
                            pairs.append({'query':q,'positive':positive,'negative':negative})
        write_jsonl(out/f'{split}.jsonl',pairs)
        write_jsonl(out/f'{split}_jobs.jsonl',docs)
        write_jsonl(out/f'{split}_queries.jsonl',queries)
        print(f'{split}: {len(docs)} jobs, {len(queries)} queries, {len(pairs)} triplets')
    print('No exact query or document overlap across splits. Groups are disjoint.')

if __name__=='__main__':
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument(
        '--out',
        type=Path,
        default=Path(__file__).resolve().parents[1] / 'training_data'
    )
    a = p.parse_args()
    build(a.out)