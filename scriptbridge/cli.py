"""Sample Hindi documents and CLI demo."""
from .core import ScriptBridge

SAMPLE_DOCS = [
    ("bharat", "भारत परिचय",
     "भारत की राजधानी नई दिल्ली है। भारत का संविधान 26 जनवरी 1950 को लागू हुआ था। "
     "गंगा भारत की सबसे लंबी नदी है।"),
    ("chandrayaan", "चंद्रयान मिशन",
     "चंद्रयान-3 ने 23 अगस्त 2023 को चंद्रमा के दक्षिणी ध्रुव पर सफल लैंडिंग की। "
     "इसरो भारत की अंतरिक्ष एजेंसी है।"),
    ("kheti", "भारतीय कृषि",
     "भारत में खरीफ फसल जून में बोई जाती है। धान और मक्का प्रमुख खरीफ फसलें हैं। "
     "रबी फसल सर्दियों में उगाई जाती है।"),
]


def build_demo() -> ScriptBridge:
    engine = ScriptBridge()
    for doc_id, title, text in SAMPLE_DOCS:
        engine.add_document(doc_id, title, text)
    return engine


def main() -> None:
    engine = build_demo()
    print("ScriptBridge demo — Hinglish, Devanagari ya English mein poochho (quit to exit)")
    while True:
        try:
            query = input("\n> ").strip()
        except EOFError:
            break
        if query.lower() in {"quit", "exit", ""}:
            break
        result = engine.answer(query)
        if result["abstained"]:
            print(f"जानकारी उपलब्ध नहीं है। (confidence {result['confidence']:.0%})")
        else:
            cite = result["citation"]
            print(f"{result['answer']}")
            print(f"  [{cite['title']} · {cite['chunk_id']} · verified={cite['verified']} "
                  f"· confidence {result['confidence']:.0%}]")
        for rank, item in enumerate(result["ranked"], 1):
            print(f"  #{rank} {item['chunk'].chunk_id} bm25={item['bm25']:.2f} "
                  f"cosine={item['cosine']:.2f} fusion={item['confidence']:.0%}")


if __name__ == "__main__":
    main()
