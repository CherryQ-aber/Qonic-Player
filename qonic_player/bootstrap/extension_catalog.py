"""Reviewed first-party releases. Paths alone never grant permission to execute."""

# (optional source directory beside the player, stable owner, SHA-256 of manifest bytes)
# Retain approved earlier pins for existing installations during an upgrade.
OFFICIAL = (
    ("achievements", "qonic.achievements", "f0217adf7711f3a8b0f9f1dfefa3b749aa262bf9edd10ce2c085556030f88df3"),
    ("achievements", "qonic.achievements", "29b9cb26159a2b0d3308642fae7606e9336186fefe3467ef7f6990ff0ca2ac74"),
    ("achievements", "qonic.achievements", "5f7014689d776af7ac2d6f8a2f3855930f4d210212ffd5d0b2eec1aa244202da"),
    ("achievements", "qonic.achievements", "fbfb06617d023bd0354f67b743780746b7ef515ed3e1bbb51430c5631c9b71c6"),
    ("achievements", "qonic.achievements", "7bbce0313ad6932c106021da748124163d4edfab48bed217372ec9a9d207f759"),
    ("achievements", "qonic.achievements", "27a6407fdaa17641a3907904cfc2ffac95390ee2c7ad346291cfff9fe0b8a375"),
    ("achievements", "qonic.achievements", "b921f7aa5958efd1f29015e4ce5df857904e2147f56d60a7adc0fb4cc841b15d"),
    ("achievements", "qonic.achievements", "a81fe1ce5c9f4b86787834507c653da4232bbd0ff0d85d614c41062099a7369d"),
    ("collections", "qonic.collections", "f7ede3149a7a5c70d1d3b646f7a0d43cb39657357f454bf9df72f444d639fd22"),
)

# File-only first-party adapters. Never scan the development tree for these.
# Each historical source has one owner. A release maintainer provisions its
# publisher fingerprint ONCE before distribution. No test key is trusted here.
SOURCE_OWNERS = {"qonic.netease": "netease"}
SOURCE_PUBLISHERS: dict[str, str] = {}
SOURCE_PREVIEWS = {
    "qonic.netease": "93091a279463c1a264bbe947917fd12f9eb63caa8f04a8f2b6e211c77d4b3913",
}

# Only revalidate an existing receipted image or a rollback, never a fresh offer.
SOURCE_INSTALLED_PREVIEWS = {
    "3a55197e037facbe50dd20af29ee17ceb0c978728c5cb702b03a07ac52b1105e": "qonic.netease",
}

# Older manifest fingerprints. Installed copies may only be verified during
# maintenance, never offered as install sources or loaded as code.
UPGRADE_ONLY = frozenset((
    "7d00a9a2be77392b4a49f159993aac8ae5da490cca5810ee934b151145d18dca",
    "5a87f3c62a4bde90a3bf39f87d86abaaee5385080589ee01d919f5bc11c4e7f4",
    "bf51853d8b50fe0afee89cfcb92b9ab1a2f99e3d74a239ec7caea7d4e6efe540",
    "9d68e1e6bce7fb3e5164b09326042454be8e6e7960285149f8355072ecda5cbd",
    "77a4f9c7478d9869c1cf7b7d4f221650cf0b65704c01edaf93795d9539fb02ca",
    "a2fbdbacfd67c080c1bd874d5c65dbf505caa1da092f2075dcdb8d24e4807aca",
    "5ef360411329a2886f6bd9cf30c41b414fe657d9a0ae51156e1252a12e678e2b",
    "2497ed59bea6bcc5e76969ed1b4009fe0a9802d76f5c6c57e43566063fc62dc6",
))
