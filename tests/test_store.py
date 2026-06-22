import os
import tempfile

# Use an isolated workspace so tests don't touch the real content/ db.
os.environ.setdefault("UGC_WORKSPACE", tempfile.mkdtemp(prefix="ugc_test_"))

from ugc import store  # noqa: E402
from ugc.models import ContentItem, Status, Trend  # noqa: E402


def test_save_get_roundtrip_and_status_query():
    item = ContentItem(id=store.new_id(), channel="instagram")
    item.trend = Trend(title="test trend", source="unit", score=5)
    item.status = Status.SCRIPTED
    store.save(item)

    fetched = store.get(item.id)
    assert fetched is not None
    assert fetched.channel == "instagram"
    assert fetched.trend.title == "test trend"
    assert fetched.status == Status.SCRIPTED

    listed = store.list_items(status=Status.SCRIPTED, channel="instagram")
    assert any(i.id == item.id for i in listed)


def test_status_transition_persists():
    item = ContentItem(id=store.new_id(), channel="youtube_shorts")
    store.save(item)
    item.status = Status.PENDING_REVIEW
    store.save(item)
    assert store.get(item.id).status == Status.PENDING_REVIEW
