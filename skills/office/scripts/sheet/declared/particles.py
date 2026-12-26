from __future__ import annotations

import re


# The Unicode Standard, 3.12 Conjoining Jamo Behavior: a Hangul syllable's code point holds its final consonant modulo 28
FIRST_SYLLABLE, LAST_SYLLABLE, FINAL_CONSONANTS, FINAL_RIEUL = ord("가"), ord("힣"), 28, 8
FINAL_CONSONANT_READ = {"0": 21, "1": FINAL_RIEUL, "2": 0, "3": 16, "4": 0, "5": 0, "6": 1, "7": FINAL_RIEUL, "8": FINAL_RIEUL, "9": 0, "%": 0}
AFTER_A_CONSONANT_AND_A_VOWEL = (("은", "는"), ("이", "가"), ("을", "를"), ("과", "와"), ("으로", "로"))
PARTICLE = re.compile(r"(으로|은|는|이|가|을|를|과|와|로)(?=[\s,.]|$)")


def with_fitting_particle(after: str, said: str) -> str:
    written, final = PARTICLE.match(after), final_consonant(said[-1:])
    if written is None or final is None:
        return after
    return fitting_particle(written.group(), final) + after[written.end():]


def fitting_particle(written: str, final: int) -> str:
    after_a_consonant, after_a_vowel = next(pair for pair in AFTER_A_CONSONANT_AND_A_VOWEL if written in pair)
    takes_the_short_form = final == 0 or final == FINAL_RIEUL and after_a_vowel == "로"
    return after_a_vowel if takes_the_short_form else after_a_consonant


def final_consonant(character: str) -> int | None:
    if character and FIRST_SYLLABLE <= ord(character) <= LAST_SYLLABLE:
        return (ord(character) - FIRST_SYLLABLE) % FINAL_CONSONANTS
    return FINAL_CONSONANT_READ.get(character)
