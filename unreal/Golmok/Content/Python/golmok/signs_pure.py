"""Fictional shop signs for the alley zone - the pure rules of WP-26 (J-56, J-56b).

No `import unreal`; standard library only, so the editor step that places the signs (WP-26) and
tools/tests import the same rules. Nothing here draws: a sign is text fields only (name, an optional
sub-line, the shop kind) - fonts, atlas and placement are WP-26's.

- Which building gets a shop: WP-22 section 7-1 - a neighbourhood-facility building (근린생활시설)
  has a shop on the ground floor; the zone file gives each fronting building its main use (`usage`,
  A9) and the tile builder's use group (`category`, 2 = 근린생활·판매·상가·시장·숙박·위락). Houses
  and flats get none. The use is compared in NFC with no whitespace ("제1종 근린생활시설" is
  제1종근린생활시설).
- The kind comes from the use: 제1종근린생활시설 -> everyday shops, 제2종근린생활시설 (and a bare
  근린생활시설) -> eating, drinking and services, 판매·상가·시장 -> shops; a building with no use name
  but category 2 draws from all of them. Kinds are weighted (`KIND_WEIGHTS`: cafes and eateries are
  the common alley shops, studios and academies the rare ones). The pools and weights are a design
  choice from general knowledge of Seoul alleys, not a reading of the building law or a count.
- The name is made only from the word lists below (a prefix and one of the kind's words; each word
  has its own sub-lines, so a 화실 never advertises 증명사진), picked by a SHA-256 of (seed, building
  id, try) - the same building gets the same sign on every machine, and another seed gives another
  zone. Real shop names are never looked up: `avoid` takes a set of real names to steer clear of
  (compared without spaces); the shipped blocklist is empty until a verified list exists.
  `FAMOUS_NAMES` drops the combinations that spell a well-known broadcast or brand name.
- After `MAX_TRIES` hashed tries a sign walks every name of its kind once, from a hashed start, so a
  kind runs out only when every one of its names is taken.
- In one zone no two signs share a name (`zone_signs` adds each name to the set it avoids, buildings
  in id order).
"""

from __future__ import annotations

import hashlib
import unicodedata

PREFIXES = (
    "골목", "햇살", "모퉁이", "초록", "언덕", "달빛", "연두", "바람", "담장", "계단", "소나무", "별빛",
    "노을", "둥근", "하얀", "파란", "동네", "단골", "봄날", "솔길", "은행나무", "작은창", "빨간문", "돌담",
)  # fmt: skip
# kind -> ((word on the sign, its sub-lines), ...)
KINDS = {
    "cafe": (
        ("커피", ("핸드드립 · 디저트", "테이크아웃")),
        ("다방", ("쌍화차 · 커피", "옛날 커피")),
        ("로스터리", ("직접 볶은 원두", "원두 판매")),
    ),
    "restaurant": (
        ("식당", ("백반 · 찌개", "점심 특선")),
        ("분식", ("떡볶이 · 김밥", "포장 됩니다")),
        ("국수", ("잔치국수 · 비빔국수", "포장 됩니다")),
        ("밥집", ("백반 · 찌개", "점심 특선")),
    ),
    "bar": (
        ("포차", ("저녁 6시부터", "오늘의 안주")),
        ("호프", ("생맥주 · 치킨", "저녁 6시부터")),
        ("주막", ("막걸리 · 전", "오늘의 안주")),
    ),
    "bakery": (
        ("베이커리", ("매일 아침 굽습니다", "식빵 · 케이크")),
        ("빵집", ("매일 아침 굽습니다", "식빵 · 케이크")),
        ("제과", ("케이크 주문", "식빵 · 케이크")),
    ),
    "laundry": (("세탁소", ("수선 · 드라이", "운동화 세탁")), ("빨래방", ("코인 세탁 · 건조", "24시간"))),
    "salon": (("미용실", ("커트 · 펌", "예약 환영")), ("헤어", ("커트 · 펌", "예약 환영"))),
    "shop": (
        ("슈퍼", ("생활용품", "연중무휴")),
        ("상회", ("생활용품", "연중무휴")),
        ("마트", ("생활용품", "연중무휴")),
    ),
    "pharmacy": (("약국", ("처방 조제", "일반 의약품")),),
    "realty": (("부동산", ("원룸 · 투룸", "상가 매매")), ("공인중개사", ("원룸 · 투룸", "상가 매매"))),
    "studio": (
        ("사진관", ("증명사진", "가족사진")),
        ("공방", ("체험 수업", "도자기 · 가죽")),
        ("화실", ("취미 미술", "체험 수업")),
    ),
    "academy": (("학원", ("초 · 중등", "소수 정예")), ("교습소", ("초 · 중등", "소수 정예"))),
}
KIND_WEIGHTS = {
    "cafe": 3, "restaurant": 3, "bar": 2, "salon": 2, "shop": 2,
    "bakery": 1, "laundry": 1, "pharmacy": 1, "realty": 1, "studio": 1, "academy": 1,
}  # fmt: skip
POOL_1 = ("shop", "bakery", "laundry", "salon", "pharmacy", "cafe")  # 제1종근린생활시설
POOL_2 = ("restaurant", "cafe", "bar", "realty", "studio", "academy")  # 제2종근린생활시설
POOL_SALES = ("shop",)  # 판매·상가·시장
POOL_ANY = tuple(sorted(set(POOL_1) | set(POOL_2)))  # no use name, category 2
COMMERCIAL_CATEGORY = 2  # == golmok_tools.basemap.buildings USAGE_CATEGORIES code 2
MAX_TRIES = 64
SUB_CHANCE = 2  # 1 in SUB_CHANCE signs has no sub-line
# combinations that spell a well-known broadcast or brand name (spaceless) - never made
FAMOUS_NAMES = frozenset({"골목식당"})  # SBS '백종원의 골목식당'
REAL_NAME_BLOCKLIST: frozenset[str] = frozenset()  # WP-26 fills it only from a verified list


def _num(*key) -> int:
    text = "\x1f".join(str(k) for k in key)
    return int.from_bytes(hashlib.sha256(text.encode("utf-8")).digest()[:8], "big")


def normalize_name(name: str) -> str:
    """The form names (and uses) are compared in: NFC, no whitespace."""
    return "".join(unicodedata.normalize("NFC", name).split())


def kind_names(kind: str) -> tuple[str, ...]:
    """Every name a sign of this kind can get (prefix order, then word order), FAMOUS_NAMES left out."""
    return tuple(
        f"{p} {w}" for p in PREFIXES for w, _ in KINDS[kind] if normalize_name(f"{p} {w}") not in FAMOUS_NAMES
    )


def shop_pool(usage: str | None, category: int | None = None) -> tuple[str, ...]:
    """The shop kinds a building may get; () for a building with no shop."""
    u = normalize_name(usage or "")
    if "제1종근린생활" in u:
        return POOL_1
    if "제2종근린생활" in u or "근린생활" in u:
        return POOL_2
    if any(w in u for w in ("판매", "상가", "시장")):
        return POOL_SALES
    if not u and category == COMMERCIAL_CATEGORY:
        return POOL_ANY
    return ()


def _kind(pool: tuple[str, ...], seed: int, building_id: str) -> str:
    r = _num(seed, building_id, "kind") % sum(KIND_WEIGHTS[k] for k in pool)
    for k in pool:
        r -= KIND_WEIGHTS[k]
        if r < 0:
            return k
    raise AssertionError(pool)  # pragma: no cover - r < the sum of the weights


def shop_sign(
    building_id: str,
    usage: str | None,
    category: int | None = None,
    *,
    seed: int = 0,
    avoid: frozenset[str] | set[str] = REAL_NAME_BLOCKLIST,
) -> dict | None:
    """The sign of one building: {"building_id", "kind", "name", "sub"} ("sub" may be ""), or None
    when the building has no shop. TypeError when `avoid` is a str; ValueError when every name of the
    kind is in `avoid`."""
    if isinstance(avoid, str):
        raise TypeError("avoid must be a set of names, not a str")
    pool = shop_pool(usage, category)
    if not pool:
        return None
    kind = _kind(pool, seed, building_id)
    words = KINDS[kind]
    banned = {normalize_name(a) for a in avoid} | FAMOUS_NAMES
    tries = []
    for k in range(MAX_TRIES):
        prefix = PREFIXES[_num(seed, building_id, k, "prefix") % len(PREFIXES)]
        tries.append((prefix, words[_num(seed, building_id, k, "word") % len(words)]))
    every = [(p, w) for p in PREFIXES for w in words]
    start = _num(seed, building_id, "walk") % len(every)
    for prefix, (word, subs) in tries + every[start:] + every[:start]:
        name = f"{prefix} {word}"
        if normalize_name(name) not in banned:
            plain = _num(seed, building_id, "sub") % SUB_CHANCE == 0
            sub = "" if plain else subs[_num(seed, building_id, "line") % len(subs)]
            return {"building_id": building_id, "kind": kind, "name": name, "sub": sub}
    raise ValueError(f"no free sign name for {building_id} ({kind}): all {len(every)} names taken")


def zone_signs(
    buildings: list[dict], *, seed: int = 0, avoid: frozenset[str] | set[str] = REAL_NAME_BLOCKLIST
) -> list[dict]:
    """Signs for the zone file's fronting buildings (dicts with id, usage, category), in id order, no
    name twice."""
    if isinstance(avoid, str):
        raise TypeError("avoid must be a set of names, not a str")
    taken = set(avoid)
    out = []
    for b in sorted(buildings, key=lambda b: b["id"]):
        s = shop_sign(b["id"], b.get("usage"), b.get("category"), seed=seed, avoid=taken)
        if s is not None:
            taken.add(s["name"])
            out.append(s)
    return out
