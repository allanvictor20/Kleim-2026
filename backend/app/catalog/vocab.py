"""Fixed tag vocabularies (REC-02, SDD §19). Served by GET /catalog/tags."""

OCCASIONS: list[tuple[str, str]] = [
    ("campus", "University / campus"),
    ("wedding", "Wedding"),
    ("kwanjula", "Kwanjula (introduction)"),
    ("party", "Party"),
    ("church", "Church"),
    ("interview", "Interview"),
    ("date", "Date"),
    ("graduation", "Graduation"),
    ("casual", "Casual"),
]

STYLES: list[tuple[str, str]] = [
    ("elegant", "Elegant"),
    ("casual", "Casual"),
    ("streetwear", "Streetwear"),
    ("traditional", "Traditional"),
    ("african-print", "African print"),
    ("minimalist", "Minimalist"),
    ("bold", "Bold"),
    ("vintage", "Vintage"),
    ("office", "Office"),
    ("sporty", "Sporty"),
    ("modest", "Modest"),
    ("boho", "Boho"),
]

OCCASION_KEYS = {k for k, _ in OCCASIONS}
STYLE_KEYS = {k for k, _ in STYLES}
OCCASION_LABEL = dict(OCCASIONS)
STYLE_LABEL = dict(STYLES)
