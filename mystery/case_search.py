import math
import re
from functools import lru_cache
from pathlib import Path

FILES = Path(__file__).parent / "data" / "case_files"
SNIPPET_LENGTH = 400
HEADING_WEIGHT = 2.0
STOPWORDS = {
    "a", "an", "and", "are", "at", "be", "by", "did", "do", "for", "from", "had", "has", "have", "he", "her",
    "his", "how", "i", "in", "is", "it", "its", "me", "of", "on", "or", "say", "says", "she", "that", "the",
    "their", "them", "there", "they", "this", "to", "was", "were", "what", "when", "where", "which", "who",
    "why", "with", "you", "about", "any", "anything", "tell", "files", "file",
}
WORD = re.compile(r"[a-z0-9]+")


def words(text):
    return [stem(word) for word in WORD.findall(text.lower()) if word not in STOPWORDS and len(word) > 1]


def stem(word):
    for ending in ("ies", "es", "s"):
        if word.endswith(ending) and len(word) - len(ending) >= 3:
            return word[: -len(ending)] + ("y" if ending == "ies" else "")
    return word


@lru_cache(maxsize=1)
def sections():
    found = []
    for path in sorted(FILES.glob("*.md")):
        heading, lines = None, []
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("## "):
                if heading:
                    found.append((path.name, heading, " ".join(lines).strip()))
                heading, lines = line[3:].strip(), []
            elif heading and line.strip():
                lines.append(line.strip())
        if heading:
            found.append((path.name, heading, " ".join(lines).strip()))
    return found


@lru_cache(maxsize=1)
def document_frequency():
    counts = {}
    for source, heading, body in sections():
        for word in set(words(f"{source} {heading} {body}")):
            counts[word] = counts.get(word, 0) + 1
    return counts


def search(query, top_k=3):
    terms = set(words(query or ""))
    if not terms:
        return []
    total = len(sections())
    frequency = document_frequency()
    scored = []
    for source, heading, body in sections():
        body_words = words(body)
        title_words = set(words(heading) + words(source.replace("_", " ").replace(".md", "")))
        score = 0.0
        for term in terms:
            if term not in frequency:
                continue
            idf = math.log(1 + total / frequency[term])
            score += body_words.count(term) * idf + (HEADING_WEIGHT * idf if term in title_words else 0)
        if score > 0:
            scored.append((score, source, heading, body))
    scored.sort(key=lambda item: (-item[0], item[1], item[2]))
    return [{"source": source, "heading": heading, "snippet": body[:SNIPPET_LENGTH]}
            for _, source, heading, body in scored[:top_k]]
