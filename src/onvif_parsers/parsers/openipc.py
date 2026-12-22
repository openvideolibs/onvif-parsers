import typing

from onvif_parsers import model, registry, util


@registry.register("tns1:RuleEngine/FaceDetector/Face")
async def async_parse_face_detector(
    uid: str, msg: typing.Any
) -> list[model.EventEntity]:
    """Handle parsing OpenIPC face detection."""
    video_source = ""
    topic, payload = util.extract_message(msg)
    for source in payload.Source.SimpleItem:
        if source.Name == "Source":
            video_source = util.normalize_video_source(source.Value)

    return [
        model.EventEntity(
            f"{uid}_{topic}_{video_source}",
            "Face Detection",
            "binary_sensor",
            "motion",
            None,
            payload.Data.SimpleItem[0].Value == "true",
        )
    ]
