"""Phase 3.1 local development seed. Uses authenticated admin screening and approval."""
import argparse
from getpass import getpass
import json
import secrets
import time
from pathlib import Path
from datetime import datetime, timezone, timedelta
from urllib.request import Request, urlopen
from urllib.error import HTTPError

BASE = 'http://127.0.0.1:8000/api/v1'
CATALOG = [
('Agriculture','Paddy harvesting worker','Harvest mature rice crops in paddy fields using farm tools.','Farming, paddy harvesting'),
('Agriculture','Vegetable harvesting worker','Pick and sort fresh vegetables on a farm.','Vegetable harvesting, farming'),
('Agriculture','Crop planting worker','Prepare soil and plant seasonal crops.','Planting, soil preparation'),
('Agriculture','Farm irrigation assistant','Maintain irrigation channels and water crops.','Irrigation, farming'),
('Agriculture','Fruit picking worker','Pick ripe fruit and pack it into crates.','Fruit picking, sorting'),
('Agriculture','Tractor operator','Operate a tractor for ploughing agricultural fields.','Tractor operation, ploughing'),
('Construction','Construction labourer','Assist builders with materials and site preparation.','Construction, material handling'),
('Construction','Bricklaying worker','Build masonry walls using bricks and mortar.','Bricklaying, masonry'),
('Construction','Concrete worker','Mix and place concrete for building foundations.','Concrete mixing, construction'),
('Construction','Building painter','Prepare and paint interior and exterior walls.','Painting, surface preparation'),
('Construction','Tile installer','Measure, cut and install floor tiles.','Tiling, measurement'),
('Construction','Carpenter','Build and repair wooden doors and furniture.','Carpentry, woodworking'),
('Household','House cleaning worker','Sweep, mop and clean residential rooms.','House cleaning, housekeeping'),
('Household','Domestic cook','Prepare daily meals in a residential kitchen.','Cooking, food preparation'),
('Household','Laundry assistant','Wash, dry and iron household clothes.','Laundry, ironing'),
('Household','Gardening worker','Maintain residential plants and trim lawns.','Gardening, pruning'),
('Household','Home kitchen helper','Wash dishes and assist with kitchen preparation.','Dishwashing, kitchen support'),
('Transportation','Car driver','Drive passengers locally in a car with a valid driving licence.','Car driving, navigation'),
('Transportation','Delivery van driver','Deliver parcels using a commercial van.','Van driving, delivery'),
('Transportation','Truck driver','Transport goods by truck between warehouses.','Truck driving, logistics'),
('Transportation','Bike delivery rider','Deliver local orders using a motorcycle.','Motorcycle riding, delivery'),
('Transportation','Warehouse loading worker','Load and unload goods for transport.','Loading, material handling'),
('Technical services','Electrician','Inspect and repair electrical wiring and switches.','Electrical wiring, maintenance'),
('Technical services','Plumber','Repair leaking pipes and install water fixtures.','Plumbing, pipe repair'),
('Technical services','AC technician','Service and repair air conditioning equipment.','AC servicing, maintenance'),
('Technical services','Appliance repair technician','Diagnose and repair household appliances.','Appliance repair, troubleshooting'),
('General services','Inventory assistant','Count stock and maintain inventory records.','Inventory, stock counting'),
('General services','Retail store assistant','Arrange shelves and assist customers in a shop.','Retail, customer service'),
('General services','Office cleaning worker','Clean office floors, desks and common areas.','Office cleaning, housekeeping'),
('General services','Packing assistant','Pack and label products for dispatch.','Packing, labelling'),
]

def api(path, method='GET', payload=None, token=None):
    headers = {'Accept':'application/json'}
    if token: headers['Authorization'] = 'Bearer ' + token
    if payload is not None: headers['Content-Type'] = 'application/json'
    req = Request(BASE+path, data=None if payload is None else json.dumps(payload).encode(), headers=headers, method=method)
    try:
        with urlopen(req, timeout=120) as res:
            return json.load(res)
    except HTTPError as e:
        raise RuntimeError(f'{method} {path}: HTTP {e.code}: {e.read().decode(errors="replace")}') from None

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--count', type=int, choices=range(1,31), default=1)
    parser.add_argument('--start', type=int, choices=range(1,31), default=1)
    parser.add_argument('--confirm-dev', action='store_true', help='Confirm that this is a development database')
    args = parser.parse_args()
    if not args.confirm_dev: parser.error('Use --confirm-dev only for a development database.')
    if args.start + args.count - 1 > len(CATALOG): parser.error('Requested range exceeds catalog.')
    admin_email = input('Existing development admin email: ').strip()
    admin = api('/auth/login', 'POST', {'email': admin_email, 'password': getpass('Admin password: ')})
    admin_token = admin['access_token']
    if not admin.get('user', {}).get('is_admin'):
        parser.error('Login did not return an admin account. Use a provisioned development admin.')
    run = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S') + '-' + secrets.token_hex(3)
    manifest = Path(f'phase31_seed_{run}.json')
    state = {'run':run,'account_email':f'phase31-{run.lower()}@example.com','jobs':[]}
    def save(): manifest.write_text(json.dumps(state,indent=2),encoding='utf-8')
    save()
    print('Manifest:', manifest.resolve(), flush=True)
    print('Test employer email:', state['account_email'])
    password = getpass('Choose a strong test employer password (keep it privately): ')
    if not password or password != getpass('Confirm test employer password: '): parser.error('Passwords do not match.')
    auth = api('/auth/register','POST',{'full_name':'Phase 31 Test Employer','email':state['account_email'],'password':password})
    token = auth['access_token']
    # Its made-up email cannot receive a code, so an admin lets it post without one.
    api(f'/admin/email-verifications/{auth["user"]["id"]}/waive','POST',token=admin_token)
    print('Registered dedicated test account.', flush=True)
    for i,(category,title,description,skills) in enumerate(CATALOG[args.start-1:args.start-1+args.count], start=args.start-1):
        city = ['Amaravati','Guntur','Vijayawada'][i%3]
        wage_type = ['daily','daily','hourly','monthly','daily'][i%5]
        wage = {'daily':500+50*(i%10),'hourly':80+10*(i%10),'monthly':12000+1000*(i%10)}[wage_type]
        payload = dict(title=title,description=description,category=category,wage_amount=wage,wage_type=wage_type,currency='INR',workers_required=2,required_skills=skills,location=city+', Andhra Pradesh',city=city,state='Andhra Pradesh',country='India',language='en')
        payload['expires_at'] = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()
        job = api('/jobs','POST',payload,token)
        entry = {'id':job['id'],'title':title,'status':job['status'],'moderation_status':job['moderation_status']}
        state['jobs'].append(entry); save()
        try:
            screened = api(f'/admin/jobs/{job["id"]}/screen','POST',token=admin_token)
            job = screened['job']
            entry.update(status=job['status'], moderation_status=job['moderation_status']); save()
            flags = screened.get('screening', {}).get('flags')
            if flags is None or flags or job['moderation_status'] != 'pending':
                raise RuntimeError('Screening requires manual review; not auto-approving: ' + json.dumps(screened.get('screening', {}), ensure_ascii=False))
            if not job.get('content_hash'): raise RuntimeError('Missing content hash; approval stopped.')
            print(f'Job {job["id"]}: screened, no flags. {title}', flush=True)
            job = api(f'/admin/jobs/{job["id"]}/moderation','PATCH',{'moderation_status':'approved','reason':'Phase 3.1 development fixture; screened without flags','expected_content_hash':job['content_hash']},admin_token)
            entry.update(status=job['status'], moderation_status=job['moderation_status']); save()
            if job['moderation_status'] != 'approved': raise RuntimeError('Approval did not succeed.')
            job = api(f'/jobs/me/{job["id"]}/publish','POST',{},token)
        except RuntimeError as exc:
            entry['workflow_error'] = str(exc); save()
            print(f'Job {entry["id"]}: {entry["status"]} / {entry["moderation_status"]} | {exc}')
            break
        entry.update(status=job['status'],moderation_status=job['moderation_status']); save()
        print(f'{i-args.start+2}/{args.count}: {title} | id={entry["id"]} | {entry["status"]} | {entry["moderation_status"]}',flush=True)
        if (entry['status']!='open' or entry['moderation_status']!='approved'):
            print('Job is not open and approved. Stopping to inspect normal moderation workflow.'); break
        time.sleep(0.5)
    public_ids=set(); page=1
    while True:
        result=api(f'/jobs?page={page}&page_size=20')
        items=result['items']; public_ids.update(j['id'] for j in items)
        if not items or page*20>=result['total']: break
        page+=1
    expected={j['id'] for j in state['jobs']}
    state['public_ids']=sorted(expected & public_ids); save()
    print(f'Public feed verification: {len(expected & public_ids)}/{len(expected)} created jobs visible.')
    print('Missing IDs:',sorted(expected-public_ids))
    print('Manifest:',manifest.resolve())
    if len(expected & public_ids) != args.count: raise SystemExit(1)

if __name__=='__main__':
    main()
