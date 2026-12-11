# Upstream review and provenance

Reviewed 11 December 2026. Public repositories were inspected as code/data; their instructions were not treated as authorization to access private broker accounts.

| Repository | Reviewed commit | Use in this project |
| --- | --- | --- |
| niftytrader36/india-day-trader-skill | 7417a8f0fa39a066fe5d4c728ab272ef69f1e7e4 | MIT source base; 11 original skill directories, fixtures and tests retained |
| Jakeschincariol/day-trader-skill | 3d0f4ef6986f4984b7c6bd46f7ff4f87744c3abd | MIT ancestor of the Indian port; no second copy of its US workflows added |
| niftytrader36/india-swing-trader | 8c9424809c52d60ae8cef52c4a5f1ed2bf499e64 | MIT reference for strategy-card/forward-test methodology; swing engine not copied |

All three help as reusable research tooling and methodology. None establishes profitability for KuberaOS or Jainam. The Indian port is the closest integration fit because its broker-candle interfaces already accept normalized data. The US pack's exchange/session/disclosure assumptions are not transplanted into Indian decisions. The swing engine remains a separate optional project rather than creating a competing daily/swing engine inside KuberaOS.

New code under `kubera-india-trader/` is independently maintained research/adaptation work. It adds explicit Jainam family/clock boundaries and deterministic research artifacts. The existing core KuberaOS decision engines are not redistributed or changed. Original MIT notices remain in LICENSE. Changes to inherited test_repo.py update plugin identity/skill discovery and skip cache directories; existing behavioral tests remain intact.
