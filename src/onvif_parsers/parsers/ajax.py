import dataclasses
import typing

from onvif_parsers import model, registry, util

_AJAX_MOTION_TEMPLATE = model.EventEntity(
    uid="",
    name="Motion Detection",
    platform="binary_sensor",
    device_class="motion",
)

_AJAX_PIR_MOTION_TEMPLATE = dataclasses.replace(
    _AJAX_MOTION_TEMPLATE, name="PIR Motion Detection"
)

_AJAX_RING_TEMPLATE = model.EventEntity(
    uid="",
    name="Doorbell Ring",
    platform="binary_sensor",
    device_class="occupancy",
)

_AJAX_OBJECT_TEMPLATES: dict[str, model.EventEntity] = {
    "Human": dataclasses.replace(_AJAX_MOTION_TEMPLATE, name="Person Detection"),
    "Vehicle": dataclasses.replace(_AJAX_MOTION_TEMPLATE, name="Vehicle Detection"),
    "Pet": dataclasses.replace(_AJAX_MOTION_TEMPLATE, name="Pet Detection"),
}


def _extract_source(payload: typing.Any) -> tuple[str, str]:
    """Extract the video source and rule from an AJAX payload."""
    video_source = ""
    rule = ""
    for source in payload.Source.SimpleItem:
        if source.Name == "VideoSourceToken":
            video_source = util.normalize_video_source(source.Value)
        if source.Name == "Rule":
            rule = source.Value
    return video_source, rule


async def _parse_detected(
    uid: str, msg: typing.Any, template: model.EventEntity
) -> list[model.EventEntity]:
    """Parse an AJAX event with a boolean Detected data item."""
    topic, payload = util.extract_message(msg)
    video_source, rule = _extract_source(payload)

    for item in payload.Data.SimpleItem:
        if item.Name == "Detected":
            return [
                dataclasses.replace(
                    template,
                    uid=f"{uid}_{topic}_{video_source}_{rule}",
                    value=item.Value == "true",
                )
            ]

    return []


@registry.register("tns1:RuleEngine/tnsajax:MotionDetector/Detection")
async def async_parse_ajax_motion_detector(
    uid: str, msg: typing.Any
) -> list[model.EventEntity]:
    """Handle parsing AJAX basic motion events."""
    return await _parse_detected(uid, msg, _AJAX_MOTION_TEMPLATE)


@registry.register("tns1:RuleEngine/tnsajax:PirMotionDetector/Detection")
async def async_parse_ajax_pir_motion_detector(
    uid: str, msg: typing.Any
) -> list[model.EventEntity]:
    """Handle parsing AJAX PIR motion events."""
    return await _parse_detected(uid, msg, _AJAX_PIR_MOTION_TEMPLATE)


@registry.register("tns1:RuleEngine/tnsajax:RingDetector/Detection")
async def async_parse_ajax_ring_detector(
    uid: str, msg: typing.Any
) -> list[model.EventEntity]:
    """Handle parsing AJAX doorbell ring events."""
    return await _parse_detected(uid, msg, _AJAX_RING_TEMPLATE)


@registry.register("tns1:RuleEngine/tnsajax:ObjectDetector/Detection")
async def async_parse_ajax_object_detector_detection(
    uid: str, msg: typing.Any
) -> list[model.EventEntity]:
    """
    Ignore AJAX object detector tracking events.

    These are a high-rate stream of per-frame bounding boxes. The same
    classification is reported by tns1:RuleEngine/ObjectDetection/Object.
    """
    return []


@registry.register("tns1:RuleEngine/ObjectDetection/Object")
async def async_parse_ajax_object_detector(
    uid: str, msg: typing.Any
) -> list[model.EventEntity]:
    """Handle parsing AJAX AI object detection events."""
    topic, payload = util.extract_message(msg)
    video_source, rule = _extract_source(payload)

    for item in payload.Data.SimpleItem:
        if item.Name == "ClassTypes":
            detected_classes = set(item.Value.split() if item.Value else [])
            if "Animal" in detected_classes:
                # Treat animal as pet
                detected_classes.add("Pet")
                detected_classes.discard("Animal")

            events = []
            for cls_key, template in _AJAX_OBJECT_TEMPLATES.items():
                is_active = cls_key in detected_classes
                events.append(
                    dataclasses.replace(
                        template,
                        uid=f"{uid}_{topic}_{video_source}_{rule}_{cls_key}",
                        value=is_active,
                    )
                )
            return events

    return []


@registry.register("tns1:RuleEngine/tnsajax:LineDetector/Crossing")
async def async_parse_ajax_line_crossing(
    uid: str, msg: typing.Any
) -> list[model.EventEntity]:
    """
    Ignore AJAX line crossing status events.

    These are a per-line status heartbeat sent roughly every two seconds, with
    a crossed attribute only set briefly after a crossing. They only report a
    single line and can miss crossings. Line crossings are reported reliably,
    per rule, by the standard tns1:RuleEngine/LineDetector/Crossed topic.
    """
    return []
