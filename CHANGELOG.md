# Changelog

## v3.6.0 (2026-12-22)

### Features

- Add openipc parser for tns1:ruleengine/facedetector/face ([`2fb63d7`](https://github.com/openvideolibs/onvif-parsers/commit/2fb63d7988e693daf5854c156963745b61ec065f))

## v3.5.0 (2026-12-13)

### Features

- Add read-only onvif camera capability prober script ([`80c76f6`](https://github.com/openvideolibs/onvif-parsers/commit/80c76f6e1035c2ca7fc79e95c3bcedc2190d5ad5))

## v3.4.0 (2026-11-28)

### Features

- Add ignoredtopicerror for intentionally ignored topics ([`470ef55`](https://github.com/openvideolibs/onvif-parsers/commit/470ef55398b601f87cf399ac074e50c6a5e6b4d9))

## v3.3.1 (2026-11-28)

### Bug fixes

- Ignore ajax line crossing status heartbeat ([`3496d3c`](https://github.com/openvideolibs/onvif-parsers/commit/3496d3c8d10832bd4a9ad7b0e42b2582247f6180))

## v3.3.0 (2026-11-12)

### Features

- Add parser for tns1:device/hardwarefailure ([`fecb01d`](https://github.com/openvideolibs/onvif-parsers/commit/fecb01d3fb41a3dc6928371b993e63d8565b07d4))

## v3.2.0 (2026-11-11)

### Features

- Add foscam car and sound detection alarms ([`c34ea9a`](https://github.com/openvideolibs/onvif-parsers/commit/c34ea9aa4fab37663da1ff65f5f1ba402c3a1315))

## v3.1.0 (2026-11-10)

### Features

- Add foscam parser for tns1:device/trigger/motiondetector human detection ([`c2473bd`](https://github.com/openvideolibs/onvif-parsers/commit/c2473bdeda94fba9f0d8c0d5100298cb172518ab))

## v3.0.0 (2026-11-07)

### Bug fixes

- Correct entity types for tamper, line crossing and counter parsers ([`9bff873`](https://github.com/openvideolibs/onvif-parsers/commit/9bff873567a0760e656fbde162d37346a8eadc03))

## v2.5.0 (2026-09-13)

### Features

- Add tapo package pickup and fix package delivery ([`efa4c48`](https://github.com/openvideolibs/onvif-parsers/commit/efa4c48728bf557c35c73268181a4a0f306e0493))

## v2.4.0 (2026-09-02)

### Features

- Add support for tapo doorbell package detection ([`d4c6282`](https://github.com/openvideolibs/onvif-parsers/commit/d4c6282ea9eef9afe93cd5d4005804dbdc453077))

### Documentation

- Fix broken emoji key link ([`6e96e23`](https://github.com/openvideolibs/onvif-parsers/commit/6e96e23363bc22f8108a9fb321914612c44cd775))

## v2.3.1 (2026-08-10)

### Bug fixes

- Add linecrossdetector support for tapo cameras ([`0241c3e`](https://github.com/openvideolibs/onvif-parsers/commit/0241c3ecda82bab172f3a6c0db52b25e8e86357f))
- Duplicate uids for tp-link tapo smart event entities ([`736ceb7`](https://github.com/openvideolibs/onvif-parsers/commit/736ceb76d35cc1d16bac24872f707826e22f4701))

## v2.3.0 (2026-03-13)

### Features

- Add ajax line cross detection ([`b96a449`](https://github.com/openvideolibs/onvif-parsers/commit/b96a449d16b36eb8df8de0c8301dfc79d914a2f9))

## v2.2.2 (2026-03-13)

### Bug fixes

- Parse ajax object events with spaces ([`075fbb3`](https://github.com/openvideolibs/onvif-parsers/commit/075fbb3f7de789df2cc6688f1777a6a3a42635cd))

## v2.2.1 (2026-03-13)

### Bug fixes

- Remove leftover debug print ([`60deb79`](https://github.com/openvideolibs/onvif-parsers/commit/60deb79df267e00ab6f35d9b6c1e0de7dbbcdc05))

## v2.2.0 (2026-03-07)

### Features

- Add a debug utility to serialize unknown event xml ([`0442075`](https://github.com/openvideolibs/onvif-parsers/commit/04420754a938b960a4e490c2eef53df494b2b520))

## v2.1.0 (2026-03-07)

### Features

- Add ajax camera parsing support ([`10f551c`](https://github.com/openvideolibs/onvif-parsers/commit/10f551c12944f9608aa8f1c8c9bcbde2d56668f5))

### Bug fixes

- Catch parsing exceptions in main ([`ece360f`](https://github.com/openvideolibs/onvif-parsers/commit/ece360fdf9c9e11e8dc08dc6f64286b5a911f897))

## v2.0.0 (2026-03-05)

### Features

- Allow parsers to return multiple events ([`38ecaa4`](https://github.com/openvideolibs/onvif-parsers/commit/38ecaa4cfeba1ca0a6eb5600cf187447ac2009b1))

## v1.2.2 (2026-03-01)

### Bug fixes

- Add onvif-zeep-async as dep for main to work ([`dc8f54e`](https://github.com/openvideolibs/onvif-parsers/commit/dc8f54e13f04a7b330760fe9d5bc0a09b72c7b28))

## v1.2.1 (2026-03-01)

### Bug fixes

- Add onvif-zeep-async as dep for main to work ([`4873837`](https://github.com/openvideolibs/onvif-parsers/commit/48738371ff4f30de1c61bbf489a4cfd72c3c7954))

## v1.2.0 (2026-03-01)

### Documentation

- Update readme, usage instructions, and contributors list ([`1a598d8`](https://github.com/openvideolibs/onvif-parsers/commit/1a598d8becdb1a24a49a3247dbf3feb6f462baa4))

### Features

- Add main module to test parsing ([`c1623d3`](https://github.com/openvideolibs/onvif-parsers/commit/c1623d3269637855e742fa4c0c46ad8cb4fb26b2))
- Add top level module parse function ([`bb6228c`](https://github.com/openvideolibs/onvif-parsers/commit/bb6228c6112d3a7e269f0930d865d53d8e6ee458))

## v1.1.0 (2026-02-01)

### Features

- Port parsers over from ha core ([`efda53f`](https://github.com/openvideolibs/onvif-parsers/commit/efda53f9947e20d94c51d2fb179ebb88aae7b8f0))

## v1.0.0 (2026-01-31)

### Features

- Add parser library ([`c28ad1e`](https://github.com/openvideolibs/onvif-parsers/commit/c28ad1e65f3dd8d112204087978704a7830dc9da))

### Bug fixes

- Set up test release workflow ([`9514d19`](https://github.com/openvideolibs/onvif-parsers/commit/9514d19151adb3f04d4706dfff0f10ad37403f2f))

## v0.0.1 (2025-03-15)

### Bug fixes

- Remove unused labels workflow ([`33a9427`](https://github.com/openvideolibs/onvif-parsers/commit/33a9427d0592e17d88cfeeeae7735f0c7ca834fd))
