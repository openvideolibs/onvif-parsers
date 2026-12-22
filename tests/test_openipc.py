import datetime as dt

import pytest

from . import util

pytestmark = pytest.mark.asyncio


async def test_openipc_face():
    """Tests OpenIPC tns1:RuleEngine/FaceDetector/Face event."""
    events = await util.get_events(
        {
            "SubscriptionReference": {
                "Address": {
                    "_value_1": "http://192.168.1.10:80/onvif/event_service",
                    "_attr_1": None,
                },
                "ReferenceParameters": None,
                "Metadata": None,
                "_value_1": None,
                "_attr_1": None,
            },
            "Topic": {
                "_value_1": "tns1:RuleEngine/FaceDetector/Face",
                "Dialect": "http://docs.oasis-open.org/wsn/t-1/TopicExpression/Concrete",
                "_attr_1": {},
            },
            "ProducerReference": None,
            "Message": {
                "_value_1": {
                    "Source": {
                        "SimpleItem": [{"Name": "Source", "Value": "VideoSourceToken"}],
                        "ElementItem": [],
                        "Extension": None,
                        "_attr_1": None,
                    },
                    "Key": None,
                    "Data": {
                        "SimpleItem": [{"Name": "IsFace", "Value": "false"}],
                        "ElementItem": [],
                        "Extension": None,
                        "_attr_1": None,
                    },
                    "Extension": None,
                    "UtcTime": dt.datetime(
                        2026, 12, 22, 12, 46, 20, tzinfo=dt.timezone.utc
                    ),
                    "PropertyOperation": "Initialized",
                    "_attr_1": {},
                }
            },
        }
    )

    assert len(events) == 1
    event = events[0]
    assert event.name == "Face Detection"
    assert event.platform == "binary_sensor"
    assert event.device_class == "motion"
    assert event.entity_category is None
    assert event.value is False
    assert event.uid == (
        f"{util.TEST_UID}_tns1:RuleEngine/FaceDetector/Face_VideoSourceToken"
    )
