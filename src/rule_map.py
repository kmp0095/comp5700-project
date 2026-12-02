"""Mapping between CIS Docker Benchmark recommendations (Dockerfile related) and Hadolint rules.

Only CIS recommendations that can be checked statically in a Dockerfile (section 4,
"Container Images and Build File Configuration") are mapped. Each entry has regular
expressions that are matched against the text of the differences reported by Task-2.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Tuple


@dataclass(frozen=True)
class RuleMapping:
    cis_id: str          # CIS recommendation id (section 4)
    cis_title: str
    patterns: Tuple[str, ...]          # regexes (case-insensitive) matched against difference text
    hadolint_rules: Tuple[Tuple[str, str], ...]   # (rule id, short description)


RULE_MAP: List[RuleMapping] = [
    RuleMapping(
        "4.1", "Ensure that a user for the container has been created",
        (r"\buser\b.{0,40}\bcontainer", r"\bcontainer\b.{0,25}\b(non-?root|user)\b", r"\bUSER instruction",
         r"\bnon-?root\b.{0,25}\b(container|image)\b"),
        (("DL3002", "Last USER should not be root"), ("DL3004", "Do not use sudo")),
    ),
    RuleMapping(
        "4.2", "Ensure that containers use only trusted base images",
        (r"trusted base", r"base image", r"\bFROM\b", r"image tag", r"untrusted image"),
        (("DL3006", "Always tag the version of an image explicitly"),
         ("DL3007", "Using latest is prone to errors")),
    ),
    RuleMapping(
        "4.3", "Ensure that unnecessary packages are not installed in the container",
        (r"unnecessary package", r"extra package", r"minimal (image|package)", r"install recommends"),
        (("DL3015", "Avoid additional packages by specifying --no-install-recommends"),),
    ),
    RuleMapping(
        "4.4", "Ensure images are scanned and rebuilt to include security patches",
        (r"security patch", r"rebuilt", r"image scan", r"vulnerab"),
        (("DL3007", "Using latest is prone to errors"),
         ("DL3006", "Always tag the version of an image explicitly")),
    ),
    RuleMapping(
        "4.6", "Ensure that HEALTHCHECK instructions have been added to container images",
        (r"health-?\s?check",),
        (("DL3057", "HEALTHCHECK instruction missing"),),
    ),
    RuleMapping(
        "4.7", "Ensure update instructions are not used alone in Dockerfiles",
        (r"update instruction", r"apt-get update", r"\bupdate\b.{0,30}\balone\b", r"package index"),
        (("DL3009", "Delete the apt-get lists after installing something"),
         ("DL3005", "Do not use apt-get upgrade or dist-upgrade")),
    ),
    RuleMapping(
        "4.9", "Ensure that COPY is used instead of ADD in Dockerfiles",
        (r"\bCOPY\b", r"\bADD\b.{0,30}(instruction|dockerfile)", r"\bADD\b instead"),
        (("DL3020", "Use COPY instead of ADD for files and folders"),),
    ),
    RuleMapping(
        "4.11", "Ensure only verified packages are installed",
        (r"verified package", r"package.{0,30}(verif|signed|trusted)", r"pin.{0,20}version", r"package version"),
        (("DL3008", "Pin versions in apt-get install"),
         ("DL3013", "Pin versions in pip install"),
         ("DL3016", "Pin versions in npm install"),
         ("DL3018", "Pin versions in apk add"),
         ("DL3028", "Pin versions in gem install"),
         ("DL3033", "Pin versions in yum install")),
    ),
]

# Hadolint rules that are disabled by default and must be switched on explicitly.
OPT_IN_RULES = ("DL3057",)

RULE_DESCRIPTIONS: Dict[str, str] = {r: d for m in RULE_MAP for r, d in m.hadolint_rules}


def map_text_to_rules(texts: List[str]) -> Dict[str, List[str]]:
    """Return {rule_id: [cis ids that triggered it]} for a list of difference lines."""
    hits: Dict[str, List[str]] = {}
    for mapping in RULE_MAP:
        regexes = [re.compile(p, re.IGNORECASE) for p in mapping.patterns]
        if any(rx.search(t) for t in texts for rx in regexes):
            for rule_id, _ in mapping.hadolint_rules:
                hits.setdefault(rule_id, [])
                if mapping.cis_id not in hits[rule_id]:
                    hits[rule_id].append(mapping.cis_id)
    return hits
