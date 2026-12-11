"""Recognize text that an earlier package version shipped in a tracked region.

A project that has not upgraded, or a branch that merged an older copy, holds the
packaged text of an earlier version rather than its own edits. Naming that
version turns "this differs" into "the upgrade replaces this". Digests are of the
region text with LF line endings and without its version line, taken from this
repository's release commits by `tools/record_release_digests.py`; versions
before 0.1.0.dev22 are not recorded. Regenerate this file with that tool; do not
edit it by hand.
"""

from __future__ import annotations

import hashlib

from .project import without_package_stamp

# Region key -> SHA-256 of the packaged region text -> versions that shipped it.
EARLIER_PACKAGED_REGIONS: dict[str, dict[str, tuple[str, ...]]] = {
    "description:spctx-literature": {
        "2a64f64bb39d05a516f2b9c4ec106c63d5dbd9800775a98f5393d0c39b447dae": ("0.1.0.dev26", "0.1.0.dev27", "0.1.0.dev28",),
    },
    "description:spctx-project-context": {
        "f9bdfc64c9e2c7b90da0571e2b37a3ac680fc6286b4cf48ada0c148fb3a914f7": ("0.1.0.dev22", "0.1.0.dev23", "0.1.0.dev24",),
        "a96a93e4821b989509fdce533aaf4e4224015cecde0b4b6b3f3d1178fac37ffe": ("0.1.0.dev25", "0.1.0.dev26",),
        "96b99e9c7017a8f6eaf78b3898f0fc6e708d4e0fede7921f213efe4771a8390a": ("0.1.0.dev27",),
        "0d60d99223b79defb12f189685b9b86f9d2d8b78fb55153f1e7f8665a6603aec": ("0.1.0.dev28",),
    },
    "description:spctx-public-writing": {
        "84e39206a57b2a2295cfd13320795a55e65fe593ceb83b7e41c07d6920826b83": ("0.1.0.dev22", "0.1.0.dev23", "0.1.0.dev24", "0.1.0.dev25", "0.1.0.dev26", "0.1.0.dev27", "0.1.0.dev28",),
    },
    "description:spctx-scientific-change": {
        "4a14817e4634dd8f0303163d7030b97b825f1dfe69140f14f63a3201094310b8": ("0.1.0.dev22", "0.1.0.dev23", "0.1.0.dev24", "0.1.0.dev25",),
        "27a1f37b4f046728de17ea596e10209f4ddcb68204b26066da1828647ea55c9e": ("0.1.0.dev26",),
        "bb2b54c4bad727d22d12be2f6c5dba3f50f776e642943f53cc8f1175f5a4e0ac": ("0.1.0.dev27", "0.1.0.dev28",),
    },
    "practice_core": {
        "d5618875b4ffe7d4363f2064fc202bc56c5ea5d48a84bcb537104f02a4a28659": ("0.1.0.dev22",),
        "5c3b8e2aae495850c9fe34f994956121f58872694bb9ab0424d57dce6adbc92f": ("0.1.0.dev23",),
        "3815e94784f58ea0087823854f082378d175706fb00ea0cfaac704b202fa9ab8": ("0.1.0.dev24", "0.1.0.dev25",),
        "8d01930fb723ccd4526ee839ede4cd20e07cb4e34e5b9019e208893928eb0ff1": ("0.1.0.dev26",),
        "6d037ed57a0434e947a5460a54bb9a3cc7901d8f48fa0423ae6cd973b3cc3c9d": ("0.1.0.dev27", "0.1.0.dev28",),
    },
    "routing": {
        "5dad873957e4ee305ec73b5ce46c2154c514bd7b68ac2cea2d6d911ca0440aa5": ("0.1.0.dev22",),
        "ee28b1495f7201b3f8e85c0743e7200a79b8c363ac730192cf8827d8fbf20b0f": ("0.1.0.dev23",),
        "2d3c8944c7769ae870452c3e74d6f5bf3d3235c8a8971044575cc4ed0bb430e7": ("0.1.0.dev24", "0.1.0.dev25",),
        "2b608d27bcab38a39c3cfec774d5902a07d0bfb6ab8154cdda7cadf15bd9c4c0": ("0.1.0.dev26",),
        "d507dfdb1bc2f07a45df6f77dc955bb244bfa72dc47f45805fb856d6f2e1732b": ("0.1.0.dev27",),
        "878e5dfbd521d7e601c0777f7cd1926223b1b4010586c519498f932a865943a4": ("0.1.0.dev28",),
    },
    "skill:spctx-literature": {
        "ec93c0123028578c68d54d3439f9184fa89b3a28f155a0c31c1aa4b2fd78b0e6": ("0.1.0.dev26",),
        "1be6f8dcb30164815468e7e8d4001511ab9973bdc9867458764cbd0e83141e39": ("0.1.0.dev27", "0.1.0.dev28",),
    },
    "skill:spctx-project-context": {
        "adea19f4a969f9cba89bfe1715e041244570fafc233f858ca3dba72f150c9f64": ("0.1.0.dev22",),
        "91e8fdbf106fd6088b0547c68be246e64c86cef0e3d5452c32c1548d2ddfc744": ("0.1.0.dev23",),
        "46ee40a58fa19ed6b343406bfd5eb73b3c0c71d89f5798748958329c381b6a20": ("0.1.0.dev24",),
        "401ebb9114502a87ad3199e3fc21c038e8547fb2ebfdbbb699fa0cbbee1dfbc4": ("0.1.0.dev25",),
        "47380a136e86df398c91b27c4b463e14d54f343fa23486755dd2ff91de80d467": ("0.1.0.dev26",),
        "570b8c3b8e0279fd5e7e96c701bbcc278385d5585e7bb190f2543cd9a62f584c": ("0.1.0.dev27",),
        "5502b60db7774b2741a11cfb5dced2868aaa6b5e6a25b3480f00e6049590c509": ("0.1.0.dev28",),
    },
    "skill:spctx-public-writing": {
        "2b82465e761e66b3d1973b2cf09405256729129bf11014d4bee5eb834cb2d00d": ("0.1.0.dev22",),
        "06b553f374a90669d0df5e7a8a83a0e6a31bc031eeff3daa46d9db2f958f5458": ("0.1.0.dev23",),
        "85eb3ac9a3d07b84df810a5b3c5b8f5e2e20d227cb40e4608f73ec5c674b9a4c": ("0.1.0.dev24", "0.1.0.dev25",),
        "b9ff927c22a277ce71482deb8ae222898ab50dcba317d9a16b022adbbdf0de35": ("0.1.0.dev26",),
        "cf771f95f4093a4ea791c22bf2c36c8ba3457f6cfa48edf00f24699ef6fa7861": ("0.1.0.dev27", "0.1.0.dev28",),
    },
    "skill:spctx-scientific-change": {
        "44cd1dfc23c648e6498aa9a240075a222d2333b4306acbadcebecb6597e05a78": ("0.1.0.dev22",),
        "31491c5caad8b56cd630393d3f0c4fdaa89606227e0721698295af2c3f401aa4": ("0.1.0.dev23",),
        "28d0d15495a4a1fff992312ca913ac3336e43903249053a80ac0418d845efee0": ("0.1.0.dev24", "0.1.0.dev25",),
        "5ba013947131e676962d38375e2441196d28cff96c62c7545708c5190d0727f0": ("0.1.0.dev26",),
        "4a4effb656fad94a394ec38dbb0a58ceee89a8e531b512c1b04aaaec9802ee59": ("0.1.0.dev27", "0.1.0.dev28",),
    },
}


def region_digest(text: str) -> str:
    return hashlib.sha256(text.replace("\r\n", "\n").encode("utf-8")).hexdigest()


def earlier_package_version(region: str, text: str) -> str | None:
    """Return the earlier package version that shipped this exact region text, if any."""

    digest = region_digest(without_package_stamp(text))
    versions = EARLIER_PACKAGED_REGIONS.get(region, {}).get(digest)
    if not versions:
        return None
    if len(versions) == 1:
        return versions[0]
    return f"{versions[0]} to {versions[-1]}"
