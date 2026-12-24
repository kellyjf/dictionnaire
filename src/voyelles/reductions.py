"""Full forms and illustrative spoken variants for recognition practice."""
from typing import NamedTuple


class Reduction(NamedTuple):
    rule: str
    text: str
    ipa: str
    short: str
    spoken: str
    why: str


SCHWA = 'Schwa deletion'
NE = 'Omitted ne'
TU = 'Shortened tu'
YA = 'Shortened il y a'
MERGED = 'Merged sounds'
NOTES = {
    SCHWA: 'Variable pronunciation · The apostrophe marks a missing /ə/. Keep the usual spelling in writing.',
    NE: 'Conversational · The sentence stays negative. Keep ne in formal writing.',
    TU: 'Informal · The /y/ of tu drops before a vowel. Keep tu in formal writing.',
    YA: 'Conversational · Listen for /ja/ instead of /ilja/. Write il y a in formal contexts.',
    MERGED: 'Very informal · These spellings are listening cues. Recognize the form without having to imitate it.',
}

REDUCTIONS = (
    Reduction(SCHWA, 'samedi', 'samədi', 'sam’di', 'samdi', 'Let /m/ lead straight into /d/. The middle vowel can disappear.'),
    Reduction(SCHWA, 'la semaine', 'lasəmɛn', 'la s’maine', 'lasmɛn', 'Listen for /sm/ at the start of semaine.'),
    Reduction(SCHWA, 'ma chemise', 'maʃəmiz', 'ma ch’mise', 'maʃmiz', 'The /ʃ/ and /m/ can meet after the vowel in ma.'),
    Reduction(SCHWA, 'la fenêtre', 'lafənɛtʁ', 'la f’nêtre', 'lafnɛtʁ', 'The /f/ can move directly into /n/.'),
    Reduction(SCHWA, 'un petit café', 'œ̃pətikafe', 'un p’tit café', 'œ̃ptikafe', 'The first vowel of petit can drop, leaving /pt/.'),
    Reduction(SCHWA, 'à demain', 'adəmɛ̃', 'à d’main', 'admɛ̃', 'The /d/ can join /m/ after à. Keep the nasal vowel at the end.'),
    Reduction(SCHWA, 'la pelouse', 'lapəluz', 'la p’louse', 'lapluz', 'The first two consonants of pelouse can form /pl/.'),
    Reduction(SCHWA, 'pas de lait', 'padəlɛ', 'pas d’lait', 'padlɛ', 'The vowel in de can disappear. You can still hear /d/.'),
    Reduction(NE, 'Je ne comprends pas.', 'ʒənəkɔ̃pʁɑ̃pa', 'Je comprends pas.', 'ʒəkɔ̃pʁɑ̃pa', 'Pas signals the negative even when the whole word ne drops.'),
    Reduction(NE, 'On ne bouge pas.', 'ɔ̃nəbuʒpa', 'On bouge pas.', 'ɔ̃buʒpa', 'The negative marker before bouge drops. The vowel in on stays nasal.'),
    Reduction(NE, 'Elle ne veut rien.', 'ɛlnəvøʁjɛ̃', 'Elle veut rien.', 'ɛlvøʁjɛ̃', 'Rien carries the negative meaning without ne.'),
    Reduction(NE, 'Il ne part jamais.', 'ilnəpaʁʒamɛ', 'Il part jamais.', 'ilpaʁʒamɛ', 'Jamais means never here, even when ne is absent.'),
    Reduction(TU, 'Tu as faim ?', 'tyafɛ̃', 'T’as faim ?', 'tafɛ̃', 'The /t/ joins the vowel of as.'),
    Reduction(TU, 'Tu es prêt ?', 'tyɛpʁɛ', 'T’es prêt ?', 'tɛpʁɛ', 'The verb es supplies the vowel after /t/.'),
    Reduction(TU, 'Tu arrives ?', 'tyaʁiv', 'T’arrives ?', 'taʁiv', 'Listen for /ta/ instead of two separate vowels.'),
    Reduction(TU, 'Tu en veux ?', 'tyɑ̃vø', 'T’en veux ?', 'tɑ̃vø', 'The /t/ moves straight into the nasal vowel of en.'),
    Reduction(YA, 'Il y a du pain.', 'iljadypɛ̃', 'Y a du pain.', 'jadypɛ̃', 'The opening /il/ drops. The /j/ glide leads into a.'),
    Reduction(YA, 'Il y a du monde.', 'iljadymɔ̃d', 'Y a du monde.', 'jadymɔ̃d', 'Y a still means there is or there are.'),
    Reduction(YA, 'Il y a deux jours.', 'iljadøʒuʁ', 'Y a deux jours.', 'jadøʒuʁ', 'The reduced form can also introduce a time expression meaning ago.'),
    Reduction(YA, 'Il y a quelqu’un ?', 'iljakɛlkœ̃', 'Y a quelqu’un ?', 'jakɛlkœ̃', 'The question can start directly with /ja/.'),
    Reduction(MERGED, 'Je suis là.', 'ʒəsɥila', 'Chuis là.', 'ʃɥila', 'After /ə/ drops, the consonants of je suis can merge into a single /ʃ/.'),
    Reduction(MERGED, 'Je suis prêt.', 'ʒəsɥipʁɛ', 'Chuis prêt.', 'ʃɥipʁɛ', 'Listen for a single compressed syllable before prêt.'),
    Reduction(MERGED, 'Je ne sais pas.', 'ʒənəsɛpa', 'Chais pas.', 'ʃɛpa', 'Ne disappears and je sais contracts. Pas still signals the negative.'),
    Reduction(MERGED, 'Je ne sais plus.', 'ʒənəsɛply', 'Chais plus.', 'ʃɛply', 'The compressed chais replaces je sais. Plus means no longer here.'),
)
