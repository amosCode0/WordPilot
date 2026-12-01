"""Offline word completion and context prediction for WordPilot.

The prediction patterns are deliberately local and transparent: no typed text is
sent to a server and no personal typing history is persisted.
"""
from __future__ import annotations

import threading
import unicodedata
from collections.abc import Iterable

try:
    from wordfreq import top_n_list
except ImportError:  # Keep the application useful when wordfreq is unavailable.
    top_n_list = None

FALLBACK_WORDS = {
    "en": "about above accept account action actually address after again against almost along already also always amazing and another answer any anything app apple application are around as ask available awesome back because become before best better between build business but button can change chat check choose click code color command computer complete configure connection create current customize data day default different display do document easy edit email every example experience explain file find first for from function game get give good great hello help here how idea important improve in include information input install interface into is it just keyboard know language like local make many maybe menu message more mouse name need new next number offer on one only open option or other our output over people performance personal please program project provide python read really recommend remember result run save screen search select setting settings should show simple software some start suggestion suggestions system text than that the their them then there these they thing think this through time to today tool type understand update use user using value very want way we welcome what when where which who with word words work would write you your".split(),
    "el": "αγαθό αγαπημένο αγγλικά αλλαγή αλλά άλλο άλλος αν ανάμεσα ανάγκη ανεβάσω ανοίγω απλό από αποθήκευση αποτέλεσμα εφαρμογή αρχείο αρχική αρκετά αρχή αυτά αυτή αυτό αυτόματα αύριο βάση βελτίωση βρίσκω για γιατί γίνεται γρήγορα γράφω δεδομένα δείγμα δυνατότητα διαβάζω διαφορετικό δουλειά εδώ εκεί εύκολο έχω έκδοση επιλογή επιλέγω επίσης ένα είναι εσύ έτσι εταιρεία κάνω καλή καλό και καλύτερα κάθε κάτι κείμενο κλικ κλείσιμο κώδικας κουμπί κόσμος χρήστης χρήση λίστα λέξη λέξεις λίγο λοιπόν μπορεί μπορώ μόνο μέσα μεγάλο μετά μενού μην μήνυμα μια μικρό να νέο νεότερο χρειάζεται όλα όνομα οθόνη όταν όπου όπως πρόγραμμα πρόταση προτάσεις πρώτο πολύ πως πώς πρέπει ρυθμίσεις ρύθμιση σήμερα συνέχεια σύστημα σωστά τα τεστ τη τι το τώρα τύπος υπολογιστής υπάρχει χρήση χωρίς χρειάζομαι χρώμα χρόνος θέλω θα όχι ωραίο ώρα".split(),
}

# Context-keyed continuations. Values can be one word or a short phrase.
# This is an offline starter language model, not a cloud/LLM service.
NEXT_PHRASES: dict[str, dict[tuple[str, ...], list[str]]] = {
    "en": {
        ("i",): ["think", "want", "would like to", "am", "need", "have", "can"],
        ("i", "would"): ["like to", "love to", "prefer to"],
        ("i", "want"): ["to", "a", "you to"],
        ("i", "need"): ["to", "some", "help"],
        ("i", "am"): ["going to", "looking for", "working on", "trying to"],
        ("i", "think"): ["that", "it is", "we should"],
        ("thank",): ["you", "you very much"],
        ("how",): ["are you", "do I", "can I", "much"],
        ("could",): ["you", "we", "I"],
        ("can",): ["you", "I", "we"],
        ("we",): ["can", "should", "need to", "are"],
        ("this",): ["is", "looks", "will", "should"],
        ("please",): ["help me", "let me", "send me"],
        ("good",): ["morning", "afternoon", "evening", "idea"],
        ("the",): ["best", "same", "new", "first"],
        ("it",): ["is", "will", "would be", "works"],
        ("what",): ["do you think", "is happening", "about"],
    },
    "el": {
        ("θέλω",): ["να", "να φτιάξω", "να μάθω", "το", "μια"],
        ("θέλω", "να"): ["πάω", "κάνω", "δοκιμάσω", "φτιάξω"],
        ("μπορώ",): ["να", "το", "σου"],
        ("θα",): ["ήθελα", "πάω", "κάνω", "είναι"],
        ("είναι",): ["πολύ", "ένα", "καλό", "εύκολο"],
        ("για",): ["να", "το", "την", "τον"],
        ("καλημέρα",): ["σας", "τι κάνετε", "και"],
        ("σε",): ["ένα", "μια", "αυτό", "παρακαλώ"],
        ("μπορείς",): ["να", "μου", "το"],
        ("μπορείς", "να"): ["μου πεις", "βοηθήσεις", "φτιάξεις"],
        ("θέλω", "να", "φτιάξω"): ["μια εφαρμογή", "ένα πρόγραμμα", "κάτι χρήσιμο"],
        ("πολύ",): ["καλό", "ωραίο", "εύκολο", "σημαντικό"],
        ("τι",): ["κάνεις", "είναι αυτό", "χρειάζεσαι"],
        ("ευχαριστώ",): ["πολύ", "για τη βοήθεια", "σου"],
    },
}


class WordEngine:
    """Thread-safe local dictionary and context-aware continuation engine."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._indexes: dict[str, dict[str, list[str]]] = {}

    @staticmethod
    def _normalize_language(language: str) -> str:
        return language if language in ("en", "el") else "en"

    @staticmethod
    def _is_greek_text(value: str) -> bool:
        """Accept only Greek-letter words/phrases in Greek prediction mode."""
        letters = [char for char in value if char.isalpha()]
        if not letters:
            return False
        for char in letters:
            base = unicodedata.normalize("NFD", char)[0]
            if not unicodedata.name(base, "").startswith("GREEK"):
                return False
        return True

    def _build_index(self, language: str) -> dict[str, list[str]]:
        language = self._normalize_language(language)
        words: Iterable[str] = ()
        if top_n_list is not None:
            try:
                words = top_n_list(language, 30000)
            except Exception:
                words = ()
        words = list(words) or FALLBACK_WORDS[language]

        index: dict[str, list[str]] = {}
        seen: set[str] = set()
        for raw in words:
            word = str(raw).strip().lower()
            if not word or not word.isalpha() or len(word) > 28 or word in seen:
                continue
            if language == "el" and not self._is_greek_text(word):
                continue
            seen.add(word)
            for size in range(1, min(len(word), 28) + 1):
                index.setdefault(word[:size], []).append(word)
        return index

    def _get_index(self, language: str) -> dict[str, list[str]]:
        language = self._normalize_language(language)
        with self._lock:
            if language not in self._indexes:
                self._indexes[language] = self._build_index(language)
            return self._indexes[language]

    def suggestions(self, prefix: str, language: str, count: int, personal: list[str] | None = None) -> list[str]:
        prefix = prefix.strip().lower()
        if len(prefix) < 1:
            return []
        index = self._get_index(language)
        candidates = list(index.get(prefix, []))
        results: list[str] = []
        seen = {prefix}
        for raw in personal or []:
            cleaned = str(raw).strip()
            lowered = cleaned.lower()
            if cleaned and lowered != prefix and lowered.startswith(prefix) and lowered not in seen and (language != "el" or self._is_greek_text(cleaned)):
                results.append(cleaned)
                seen.add(lowered)
                if len(results) >= count:
                    return results
        for word in candidates:
            if word not in seen and len(word) > len(prefix):
                results.append(word)
                seen.add(word)
                if len(results) >= max(1, count):
                    break
        return results

    def next_predictions(self, context: list[str], language: str, count: int, personal: list[str] | None = None) -> list[str]:
        """Predict likely next words/phrases using the latest 1–3 context words."""
        language = self._normalize_language(language)
        cleaned = [str(token).strip().lower() for token in context if str(token).strip()]
        bank = NEXT_PHRASES[language]
        candidates: list[str] = []
        for size in (3, 2, 1):
            key = tuple(cleaned[-size:])
            if key in bank:
                candidates.extend(bank[key])
                break

        # When context is unfamiliar, offer language-specific common continuations.
        if not candidates:
            fallback_key = (cleaned[-1],) if cleaned else tuple()
            candidates = bank.get(fallback_key, [])
        if not candidates:
            candidates = ["to", "and", "the", "a", "with"] if language == "en" else ["να", "και", "το", "την", "με"]

        # Personal vocabulary is useful for single-word continuations.
        candidates.extend(str(word).strip() for word in (personal or []) if str(word).strip())
        unique: list[str] = []
        seen: set[str] = set()
        for candidate in candidates:
            if language == "el" and not self._is_greek_text(candidate):
                continue
            key = candidate.casefold()
            if key and key not in seen:
                unique.append(candidate)
                seen.add(key)
            if len(unique) >= max(1, count):
                break
        return unique
