from datetime import datetime, timedelta, timezone
from sqlalchemy import create_engine, insert, select
from sqlalchemy.orm import sessionmaker
from app.models import Interaction, RefreshToken
from app.scripts.phase29_maintenance import maintain
import pytest


def test_retention_preview_apply_and_idempotency():
    engine=create_engine('sqlite://')
    Interaction.__table__.create(engine)
    RefreshToken.__table__.create(engine)
    Session=sessionmaker(bind=engine)
    now=datetime.now(timezone.utc).replace(tzinfo=None)
    old=now-timedelta(days=200)
    with Session.begin() as db:
        db.execute(insert(Interaction),[dict(id=1,user_id=1,interaction_type='search',search_query='old',created_at=old),
            dict(id=2,user_id=1,interaction_type='search',search_query='recent',created_at=now),
            dict(id=3,user_id=1,interaction_type='apply',search_query=None,created_at=old)])
        db.execute(insert(RefreshToken),[dict(id=1,user_id=1,token_hash='a'*64,family_id='old',expires_at=old),
            dict(id=2,user_id=1,token_hash='b'*64,family_id='active',expires_at=now+timedelta(days=1)),
            dict(id=3,user_id=1,token_hash='c'*64,family_id='recent',expires_at=now-timedelta(days=1))])
    preview=maintain(Session)
    assert preview['interactions']=={'eligible_at_start':1,'deleted':0}
    assert preview['refresh_tokens']=={'eligible_at_start':1,'deleted':0}
    applied=maintain(Session,apply=True,batch=1)
    assert applied['interactions']['deleted']==1 and applied['refresh_tokens']['deleted']==1
    with Session() as db:
        assert set(db.scalars(select(Interaction.id)))=={2,3}
        assert set(db.scalars(select(RefreshToken.id)))=={2,3}
    assert maintain(Session,apply=True)['refresh_tokens']['deleted']==0
    engine.dispose()


def test_retention_minimum():
    with pytest.raises(ValueError): maintain(None,days=89)
